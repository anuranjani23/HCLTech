import json
from datetime import datetime, timezone
from functools import lru_cache
from threading import RLock
from time import perf_counter

from pydantic import ValidationError

from .augmentation import augment
from .config import HISTORY, KNOWLEDGE, Config
from .duplicates import DUPLICATES, RELIABLE, DuplicateSearch
from .embeddings import E5
from .ingestion import (
    HISTORY_FILE,
    alignment_report,
    historical_record,
    knowledge_records,
    read_history,
    read_knowledge,
    reference_key,
)
from .knowledge_retrieval import KnowledgeSearch
from .preprocessing import extract_locality
from .schemas import (
    Complaint,
    Context,
    DuplicateResult,
    KnowledgeResult,
    Metrics,
    Validation,
)
from .vector_store import VectorStore

METADATA_FIELDS = (
    "operator",
    "service",
    "location",
    "locality",
    "timestamp",
    "as_of",
    "channel",
)
CLASSIFICATION_FIELDS = ("category", "intent", "urgency", "confidence")


def _invalid_input(error):
    fields = sorted(
        {str(item["loc"][0]) if item["loc"] else "complaint" for item in error.errors()}
    )
    return Context(
        status="invalid_input",
        validation=Validation(
            warnings=[f"Invalid or missing field: {field}" for field in fields]
        ),
    ).model_dump(mode="json")


def _recoverable_error(error, query):
    return Context(
        status="error",
        complaint_id=query.complaint_id,
        original_query=query.text_masked,
        classification=query.model_dump(
            mode="json", include=set(CLASSIFICATION_FIELDS)
        ),
        metadata=query.model_dump(mode="json", include=set(METADATA_FIELDS)),
        validation=Validation(
            input_valid=True,
            warnings=[
                f"Retrieval could not complete ({type(error).__name__}). Check local datasets and indexes."
            ],
        ),
    ).model_dump(mode="json")


class RetrievalPipeline:
    def __init__(self, config=None, *, encoder=None):
        self.config = config or Config()
        self.encoder = encoder or E5(self.config)
        self.lock = RLock()
        self.store = VectorStore(self.config, self.encoder)
        self.ingest_report = self.initialize()

    def initialize(self):
        with self.lock:
            records, self.annotations, self.localities = read_history(
                self.config.history_dir / HISTORY_FILE, self.store.key
            )
            history_changes = self.store.sync(
                HISTORY, list(records.values()), scope="seed"
            )
            self.history = DuplicateSearch(self.store, self.config, self.annotations)
            return {
                "historical_indexed": len(self.history.rows),
                "historical_seed_count": len(records),
                "historical_changes": history_changes,
                **self.reingest_knowledge(),
            }

    def reingest_knowledge(self):
        """Refresh approved evidence. Readers share the same lock as updates."""
        with self.lock:
            self.knowledge = None
            docs, excluded, links = read_knowledge(
                self.config.kb_dir, self.localities
            )
            changes = {
                name: self.store.sync(
                    name, list(knowledge_records(rows)), scope="knowledge"
                )
                for name, rows in docs.items()
            }
            self.knowledge = KnowledgeSearch(self.store, self.config, docs)
            self.alignment = alignment_report(self.annotations, links)
            return {
                "knowledge_indexed": {name: len(rows) for name, rows in docs.items()},
                "knowledge_changes": changes,
                "excluded_by_status": dict(excluded),
                "incident_alignment": self.alignment,
            }

    def _query(self, data):
        query = Complaint.model_validate(data)
        if not query.locality:
            query.locality = extract_locality(query.text_masked, self.localities)
        return query

    def _retrieve(self, query, top_k):
        metrics = Metrics()
        started = perf_counter()
        as_of = query.as_of or datetime.now(timezone.utc)
        embedding = self.encoder.encode([query.text_masked], query=True)[0]
        candidates, metrics.historical_candidates_examined = self.history.search(
            query, embedding, min(query.timestamp or as_of, as_of)
        )
        metrics.historical_search_ms = (perf_counter() - started) * 1000
        started = perf_counter()
        if self.knowledge is None:
            raise RuntimeError("Knowledge ingestion must complete before retrieval")
        evidence, diagnostics, clocks = self.knowledge.search(
            query, embedding, as_of, candidates, top_k
        )
        metrics.knowledge_search_ms = (perf_counter() - started) * 1000
        metrics.valid_evidence_count = len(evidence)
        for key, value in clocks.items():
            setattr(metrics, key, value)
        return candidates, evidence, diagnostics, metrics

    def retrieve_context(self, data):
        started = perf_counter()
        try:
            query = Complaint.model_validate(data)
        except ValidationError as error:
            return _invalid_input(error)
        try:
            with self.lock:
                if not query.locality:
                    query.locality = extract_locality(
                        query.text_masked, self.localities
                    )
                if query.as_of is None:
                    query.as_of = datetime.now(timezone.utc)
                candidates, evidence, diagnostics, metrics = self._retrieve(
                    query, self.config.evidence_limit
                )
        except Exception as error:
            return _recoverable_error(error, query)

        reliable = [item for item in candidates if item.match_type in RELIABLE]
        ambiguous = [
            item for item in candidates if item.match_type == "POSSIBLE_DUPLICATE"
        ]
        if reliable:
            path = "historical_match_then_knowledge_base"
        elif ambiguous:
            path = "ambiguous_history_then_knowledge_base"
        else:
            path = "direct_knowledge_base"

        public = query.model_dump(
            mode="json", include=set(METADATA_FIELDS + CLASSIFICATION_FIELDS)
        )
        metadata = {field: public[field] for field in METADATA_FIELDS}
        metadata["as_of"] = (query.as_of or datetime.now(timezone.utc)).isoformat()
        missing = [
            field
            for field in (
                "category",
                "intent",
                "operator",
                "service",
                "location",
                "timestamp",
            )
            if not public[field] or (field == "intent" and public[field] == "unclear")
        ]
        if query.category == "Network" and not query.locality:
            missing.append("locality")
        if (
            ambiguous or query.category in {"Billing", "Recharge"}
        ) and not reference_key(self.store.key, query.customer_ref, "customer"):
            missing.append("customer_ref")
        if query.category in {"Billing", "Recharge"} and not reference_key(
            self.store.key, query.transaction_ref, "transaction"
        ):
            missing.append("transaction_ref")

        warnings = []
        if not evidence:
            warnings.append(
                "No relevant approved evidence passed validation. Service status is unknown."
            )
        if ambiguous and not reliable:
            warnings.append("Complaint similarity needs human verification.")
        if any(item["reason"] == "overlapping_bulletins" for item in diagnostics):
            warnings.append(
                "Multiple bulletin sources remain plausible. Review the overlapping source IDs."
            )
        linked_ids = {doc.linked_incident for doc in evidence if doc.type == "bulletin"}
        if any(
            item.candidate_incident_id and item.candidate_incident_id not in linked_ids
            for item in reliable
        ):
            warnings.append(
                "A historical incident reference has no applicable linked bulletin in the returned evidence."
            )
        if any(
            item.type == "bulletin" and item.bulletin_assessment["expiry_unspecified"]
            for item in evidence
        ):
            warnings.append(
                "A retrieved bulletin has no stated expiry. Current outage status is unknown."
            )
        if (
            query.timestamp
            and datetime.fromisoformat(metadata["as_of"]) < query.timestamp
        ):
            warnings.append(
                "The complaint timestamp is later than the evaluation timestamp."
            )
        output = Context(
            status="success" if evidence else "insufficient_evidence",
            complaint_id=query.complaint_id,
            original_query=query.text_masked,
            classification={field: public[field] for field in CLASSIFICATION_FIELDS},
            metadata=metadata,
            retrieval_path=path,
            duplicate_detection=DuplicateResult(
                match_found=any(item.match_type in DUPLICATES for item in reliable),
                related_incident_found=any(
                    item.match_type == "RELATED_INCIDENT" for item in reliable
                ),
                match_type=candidates[0].match_type if candidates else "NO_MATCH",
                candidates=reliable[:5],
                ambiguous_candidates=ambiguous[:5],
            ),
            knowledge_retrieval=KnowledgeResult(
                evidence_available=bool(evidence),
                collections_searched=list(KNOWLEDGE),
                evidence=evidence,
                evidence_by_type={
                    kind: [item.source_id for item in evidence if item.type == kind]
                    for kind in KNOWLEDGE.values()
                },
            ),
            validation=Validation(
                input_valid=True, evidence_valid=bool(evidence), warnings=warnings
            ),
            metrics=metrics,
        )
        output.augmented_context = augment(output, missing, diagnostics)
        output.metrics.total_latency_ms = (perf_counter() - started) * 1000
        return output.model_dump(mode="json")

    def search_duplicates(self, data, top_k=5):
        try:
            with self.lock:
                query = self._query(data)
                now = query.as_of or datetime.now(timezone.utc)
                embedding = self.encoder.encode([query.text_masked], query=True)[0]
                matches, _ = self.history.search(
                    query, embedding, min(query.timestamp or now, now)
                )
        except ValidationError:
            return []
        return [item.model_dump(mode="json") for item in matches[: max(0, top_k)]]

    def retrieve_evidence(self, data, top_k=3):
        try:
            with self.lock:
                _, evidence, _, _ = self._retrieve(self._query(data), max(0, top_k))
        except ValidationError:
            return []
        return [item.model_dump(mode="json") for item in evidence]

    def store_complaint(self, data):
        try:
            with self.lock:
                query = self._query(data)
                record = historical_record(
                    query, self.store.key, scope="runtime", provenance="runtime_intake"
                )
                existing = self.store.stored_record(HISTORY, record.id)
                if existing:

                    def identity(item):
                        info = json.loads(item.fields["payload"])
                        info.pop("source_file")
                        return (
                            item.text,
                            info,
                            item.fields["customer_key"],
                            item.fields["transaction_key"],
                        )

                    if identity(existing) != identity(record):
                        return {
                            "status": "conflict",
                            "complaint_id": record.id,
                            "inserted": False,
                        }
                    record = existing
                else:
                    self.store.sync(HISTORY, [record])
                self.history.add(
                    record.id,
                    {
                        **json.loads(record.fields["payload"]),
                        "text_masked": record.text,
                        "customer_key": record.fields["customer_key"],
                        "transaction_key": record.fields["transaction_key"],
                    },
                )
                return {
                    "status": "success",
                    "complaint_id": record.id,
                    "inserted": existing is None,
                }
        except ValidationError:
            return {"status": "invalid_input", "complaint_id": None, "inserted": False}
        except Exception:
            return {"status": "error", "complaint_id": None, "inserted": False}


_initialization_lock = RLock()


@lru_cache(maxsize=1)
def _default_pipeline():
    return RetrievalPipeline()


def get_pipeline():
    with _initialization_lock:
        return _default_pipeline()


def retrieve_context(complaint: dict) -> dict:
    try:
        query = Complaint.model_validate(complaint)
    except ValidationError as error:
        return _invalid_input(error)
    try:
        return get_pipeline().retrieve_context(complaint)
    except Exception as error:
        return _recoverable_error(error, query)


def search_duplicates(complaint: dict, top_k: int = 5) -> list:
    try:
        Complaint.model_validate(complaint)
    except ValidationError:
        return []
    return get_pipeline().search_duplicates(complaint, top_k)


def retrieve_evidence(complaint: dict, top_k: int = 3) -> list:
    try:
        Complaint.model_validate(complaint)
    except ValidationError:
        return []
    return get_pipeline().retrieve_evidence(complaint, top_k)


def store_complaint(complaint: dict) -> dict:
    try:
        Complaint.model_validate(complaint)
        return get_pipeline().store_complaint(complaint)
    except ValidationError:
        return {"status": "invalid_input", "complaint_id": None, "inserted": False}
    except Exception:
        return {"status": "error", "complaint_id": None, "inserted": False}
