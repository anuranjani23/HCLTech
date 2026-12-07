from collections import defaultdict
from datetime import datetime, timedelta

from .config import HISTORY
from .ingestion import NETWORK_SCOPE_FIELDS, reference_key
from .preprocessing import exact_key
from .schemas import Candidate

DUPLICATES = {"EXACT_DUPLICATE", "SEMANTIC_DUPLICATE"}
RELIABLE = DUPLICATES | {"RELATED_INCIDENT"}
PRIORITY = {
    "EXACT_DUPLICATE": 0,
    "SEMANTIC_DUPLICATE": 1,
    "RELATED_INCIDENT": 2,
    "POSSIBLE_DUPLICATE": 3,
}
COMPATIBILITY = (
    "category",
    "intent",
    "operator",
    "service",
    "location",
    "locality",
    "timestamp",
    "customer_ref",
    "transaction_ref",
)


def _same(left, right):
    return left.casefold() == right.casefold()


class DuplicateSearch:
    def __init__(self, store, config, annotations):
        self.store = store
        self.config = config
        self.annotations = annotations
        self.rows = {}
        self.exact = defaultdict(set)
        for key, row in store.history().items():
            self.add(key, row)

    def add(self, key, row):
        if key in self.rows:
            self.exact[exact_key(self.rows[key]["text_masked"])].discard(key)
        self.rows[key] = row
        normalized = exact_key(row["text_masked"])
        if normalized:
            self.exact[normalized].add(key)

    def search(self, query, embedding, cutoff, *, semantic_only=False):
        time_filter = {"timestamp_epoch": {"$lte": cutoff.timestamp()}}
        # Exclude self by ID below, with one additional ANN slot to preserve the limit.
        scores = self.store.search(
            HISTORY, embedding, self.config.historical_limit + 1, where=time_filter
        )
        scores.pop(query.complaint_id, None)
        scores = dict(list(scores.items())[: self.config.historical_limit])
        exact_ids = self.exact.get(exact_key(query.text_masked), set()) - {
            query.complaint_id
        }
        customer = reference_key(self.store.key, query.customer_ref, "customer")
        transaction = reference_key(
            self.store.key, query.transaction_ref, "transaction"
        )
        if not semantic_only:
            for field, value in (
                ("customer_key", customer),
                ("transaction_key", transaction),
            ):
                if value:
                    scores.update(
                        self.store.search(
                            HISTORY,
                            embedding,
                            self.config.historical_limit,
                            where={"$and": [time_filter, {field: value}]},
                        )
                    )
            # The global neighbor list can be dominated by repeated templates from
            # other regions. Search nearby compatible cases independently.
            if (
                query.category == "Network"
                and query.timestamp
                and query.intent != "unclear"
                and all(getattr(query, field) for field in NETWORK_SCOPE_FIELDS)
            ):
                earliest = query.timestamp - timedelta(hours=self.config.related_hours)
                scope = [
                    time_filter,
                    {"timestamp_epoch": {"$gte": earliest.timestamp()}},
                    *(
                        {f"{field}_key": getattr(query, field).casefold()}
                        for field in NETWORK_SCOPE_FIELDS
                    ),
                ]
                scores.update(
                    self.store.search(
                        HISTORY,
                        embedding,
                        self.config.historical_limit,
                        where={"$and": scope},
                    )
                )
            eligible_exact = {
                key
                for key in exact_ids
                if not self.rows[key]["timestamp"]
                or datetime.fromisoformat(self.rows[key]["timestamp"]) <= cutoff
            }
            scores.update(
                self.store.scores_for(
                    HISTORY, embedding, eligible_exact - scores.keys()
                )
            )
        scores.pop(query.complaint_id, None)

        candidates = []
        for key, similarity in scores.items():
            if similarity < self.config.semantic_min and (
                semantic_only or key not in exact_ids
            ):
                continue
            if semantic_only:
                candidates.append((key, similarity))
                continue
            candidate = self._candidate(
                query, key, similarity, key in exact_ids, customer, transaction
            )
            if candidate:
                candidates.append(candidate)
        if semantic_only:
            return sorted(candidates, key=lambda item: (-item[1], item[0])), len(scores)
        return sorted(
            candidates,
            key=lambda item: (
                PRIORITY[item.match_type],
                -item.composite_score,
                -item.semantic_similarity,
                item.complaint_id,
            ),
        ), len(scores)

    def _candidate(self, query, key, similarity, exact, customer, transaction):
        row = self.rows[key]
        matched, conflicting, missing = [], [], []
        row_time = (
            datetime.fromisoformat(row["timestamp"]) if row["timestamp"] else None
        )
        hours = (
            abs((query.timestamp - row_time).total_seconds()) / 3600
            if query.timestamp and row_time
            else None
        )
        for field in COMPATIBILITY:
            if field == "timestamp":
                if hours is None:
                    missing.append(field)
                elif hours <= self.config.duplicate_hours:
                    matched.append(field)
                else:
                    conflicting.append(field)
                continue
            left, right = {
                "customer_ref": (customer, row["customer_key"]),
                "transaction_ref": (transaction, row["transaction_key"]),
            }.get(field, (getattr(query, field), row.get(field)))
            if (
                not left
                or not right
                or (field == "intent" and "unclear" in (left, right))
            ):
                missing.append(field)
            elif _same(left, right):
                matched.append(field)
            else:
                conflicting.append(field)

        if set(conflicting) - {"customer_ref"}:
            return None
        time_score = (
            0.0
            if hours is None
            else max(0.0, 1 - 0.35 * hours / self.config.duplicate_hours)
        )
        location_score = (
            1.0 if "locality" in matched else 0.85 if "location" in matched else 0.0
        )
        config = self.config
        score = (
            config.semantic_weight * similarity
            + config.location_weight * location_score
            + config.temporal_weight * time_score
            + config.service_weight * ("service" in matched)
        )
        same_customer = "customer_ref" in matched
        same_transaction = "transaction_ref" in matched
        distinct = "customer_ref" in conflicting
        same_issue = exact or "intent" in matched
        transaction_sensitive = query.category == "Recharge" or query.intent in {
            "duplicate_charge",
            "dispute_charge",
        }
        enough_context = hours is not None and {"service", "operator"} <= set(matched)
        if query.category == "Network":
            enough_context = enough_context and "location" in matched
        duplicate = (
            same_issue
            and not distinct
            and (
                same_transaction
                and (query.category in {"Billing", "Recharge"} or same_customer)
                or same_customer
                and not transaction_sensitive
                and enough_context
                and (
                    score >= config.strong_match
                    or (exact and score >= config.ambiguous_match)
                )
            )
        )
        related = (
            distinct
            and query.category == "Network"
            and hours is not None
            and hours <= config.related_hours
            and {"operator", "service", "location", "intent"} <= set(matched)
            and score >= config.strong_match
        )
        if duplicate:
            kind = "EXACT_DUPLICATE" if exact else "SEMANTIC_DUPLICATE"
            reason = "Same issue with a matching customer or transaction reference and compatible case details."
        elif related:
            kind = "RELATED_INCIDENT"
            reason = "Different customers reported similar network symptoms with matching service, operator, area and time."
        elif not distinct and (
            exact
            or similarity >= config.text_only_min
            or score >= config.ambiguous_match
        ):
            kind = "POSSIBLE_DUPLICATE"
            reason = "Similar complaint text with insufficient corroboration for a reliable duplicate."
        else:
            return None
        return Candidate(
            complaint_id=key,
            text_masked=row["text_masked"],
            source_file=row["source_file"],
            match_type=kind,
            semantic_similarity=round(similarity, 6),
            composite_score=round(score, 6),
            candidate_incident_id=self.annotations.get(key)
            if kind in RELIABLE
            else None,
            matching_fields=matched,
            conflicting_fields=conflicting,
            missing_fields=missing,
            issue_characteristics={
                field: row[field]
                for field in ("category", "intent", "service")
                if row.get(field)
            },
            reason=reason,
        )
