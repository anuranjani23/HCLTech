import hashlib
import hmac
import json
import re
from collections import Counter

from .config import HISTORY, KNOWLEDGE
from .preprocessing import clean, extract_locality, mask
from .schemas import Complaint, KnowledgeDocument
from .vector_store import Record, digest

HISTORY_FILE = HISTORY + ".jsonl"
PRIVATE_FIELDS = {
    "as_of",
    "complaint_id",
    "customer_ref",
    "transaction_ref",
    "text_masked",
}
NETWORK_SCOPE_FIELDS = ("operator", "service", "location", "intent")


def reference_key(secret, value, kind):
    value = clean(value).casefold() if value else ""
    if (
        not value
        or value
        in {"unknown", "redacted", "masked", "none", "null", "n/a", "na", "anonymous"}
        or re.fullmatch(r"[\s*#x-]+", value)
        or re.search(r"[*#]{2,}|x{3,}\d", value)
        or value.startswith(("[", "<", "masked", "redact"))
    ):
        return ""
    return hmac.new(secret, f"{kind}:{value}".encode(), hashlib.sha256).hexdigest()


def historical_record(query, key, *, scope, provenance):
    data = query.model_dump(mode="json", exclude=PRIVATE_FIELDS)
    data.update({"source_file": provenance})
    customer = reference_key(key, query.customer_ref, "customer")
    transaction = reference_key(key, query.transaction_ref, "transaction")
    payload = json.dumps(data, sort_keys=True, ensure_ascii=False)
    stable = "\n".join((query.text_masked, payload, customer, transaction))
    record_id = query.complaint_id or "CMP-" + digest(stable)[:32]
    return Record(
        record_id,
        query.text_masked,
        {
            "payload": payload,
            "customer_key": customer,
            "transaction_key": transaction,
            "scope": scope,
            "timestamp_epoch": query.timestamp.timestamp()
            if query.timestamp
            else -1e20,
            **{
                f"{field}_key": (getattr(query, field) or "").casefold()
                for field in NETWORK_SCOPE_FIELDS
            },
        },
    )


def read_history(path, key):
    records, incidents, localities = {}, {}, set()
    for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not line.strip():
            continue
        try:
            raw = json.loads(line)
            query = Complaint.model_validate(raw)
        except ValueError:
            raise ValueError(
                f"Invalid historical record at {path.name}:{number}"
            ) from None
        record = historical_record(query, key, scope="seed", provenance=path.name)
        if not query.complaint_id:
            stable_id = "CMP-" + digest(f"{path.name}:{number}:{record.id}")[:32]
            record = Record(stable_id, record.text, record.fields)
        if record.id in records:
            raise ValueError(
                f"Duplicate historical complaint ID at {path.name}:{number}"
            )
        records[record.id] = record
        if query.locality:
            localities.add(query.locality)
        if isinstance(raw.get("incident_group"), str) and raw["incident_group"]:
            incidents[record.id] = raw["incident_group"]
    names = tuple(sorted(localities))
    # Recover a known locality only when the complaint explicitly names it.
    for record_id, record in records.items():
        meta = json.loads(record.fields["payload"])
        if not meta["locality"]:
            meta["locality"] = extract_locality(record.text, names)
            records[record_id] = Record(
                record.id,
                record.text,
                {
                    **record.fields,
                    "payload": json.dumps(meta, sort_keys=True, ensure_ascii=False),
                },
            )
    return records, incidents, names


def read_knowledge(data_dir, localities):
    documents, excluded, all_bulletins, seen = {}, Counter(), {}, {}
    for collection, kind in KNOWLEDGE.items():
        path = data_dir / (collection + ".json")
        raw_docs = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(raw_docs, list):
            raise ValueError(f"Expected an array in {path.name}")
        approved = {}
        for number, raw in enumerate(raw_docs, 1):
            try:
                if not isinstance(raw, dict):
                    raise ValueError("Expected an object")
                doc = KnowledgeDocument.model_validate(
                    {**raw, "source_file": path.name}
                )
                if doc.type != kind:
                    raise ValueError("Unexpected type")
            except ValueError:
                raise ValueError(
                    f"Invalid knowledge document at {path.name} entry {number}"
                ) from None
            if doc.source_id in seen:
                raise ValueError(
                    f"Duplicate source ID {doc.source_id} in {seen[doc.source_id]} and {path.name}"
                )
            seen[doc.source_id] = path.name
            if kind == "bulletin":
                all_bulletins[doc.source_id] = doc.linked_incident
                explicit = re.search(r"\(\s*including\s+([^()]+)\)", doc.body, re.I)
                doc.locality = (
                    doc.locality
                    or extract_locality(f"{doc.title} {doc.body}", localities)
                    or (clean(mask(explicit.group(1))) if explicit else None)
                )
            if doc.status != "approved":
                excluded[doc.status] += 1
                continue
            approved[doc.source_id] = doc
        documents[collection] = approved
    return documents, excluded, all_bulletins


def knowledge_records(documents):
    for doc in documents.values():
        fields = [
            doc.title,
            doc.body,
            doc.category,
            doc.intent,
            doc.operator,
            doc.service,
            doc.location,
            doc.locality,
        ]
        text = clean(
            mask(" ".join(field.replace("_", " ") for field in fields if field))
        )
        # Also strip literal copies of identifiers appearing in descriptive fields.
        for identifier in (doc.source_id, doc.linked_incident):
            if identifier:
                text = re.sub(re.escape(identifier), "", text, flags=re.I)
        yield Record(
            doc.source_id,
            clean(text),
            {"payload": doc.model_dump_json(), "scope": "knowledge"},
        )


def alignment_report(incidents, bulletin_links):
    counts = Counter(incidents.values())
    linked = set(bulletin_links.values()) - {None}
    return {
        "historical_incident_counts": dict(sorted(counts.items())),
        "aligned_incident_ids": sorted(counts.keys() & linked),
        "historical_incident_ids_without_bulletin": sorted(counts.keys() - linked),
        "bulletin_incident_ids_without_history": sorted(linked - counts.keys()),
        "bulletin_source_links": bulletin_links,
    }
