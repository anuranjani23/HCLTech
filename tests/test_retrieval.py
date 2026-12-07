import json
import shutil
from dataclasses import replace
from datetime import datetime

import numpy as np
import pytest
from chromadb.errors import InternalError

from retrieval import retrieve_context
from retrieval.config import HISTORY, Config
from retrieval.evidence_validator import validate_evidence
from retrieval.pipeline import RetrievalPipeline, get_pipeline
from retrieval.schemas import Complaint, Context

NOW = "2026-12-05T13:00:00+05:30"
BASE = {
    "text_masked": "My Airtel fiber is down with a red LOS light in HSR Layout",
    "category": "Network",
    "intent": "fiber_down",
    "operator": "Airtel",
    "service": "Fiber",
    "location": "Bengaluru",
    "locality": "HSR Layout",
    "timestamp": NOW,
    "as_of": NOW,
    "customer_ref": "TEST-REF-ONE",
}
RECHARGE = {
    **BASE,
    "category": "Recharge",
    "intent": "upi_recharge_not_reflected",
    "text_masked": "UPI money debited but recharge never arrived",
    "service": "Mobile",
    "transaction_ref": "TEST-TRANSACTION-ONE",
}


class DeterministicEncoder:
    """A high-similarity test double for exercising decisions independently of E5."""

    def __init__(self):
        self.passage_count = 0

    def encode(self, texts, *, query=False):
        if not query:
            self.passage_count += len(texts)
        return np.tile(np.array([1.0, 0.0, 0.0], dtype=np.float32), (len(texts), 1))


@pytest.fixture
def isolated(tmp_path):
    source = Config().kb_dir
    data = tmp_path / "data"
    data.mkdir()
    for name in ("kb_faq.json", "kb_bulletins.json", "kb_resolved.json"):
        shutil.copyfile(source / name, data / name)
    history = [
        {**BASE, "complaint_id": "T-HIST-NET", "incident_group": "INC-B01-02"},
        {**RECHARGE, "complaint_id": "T-HIST-RCH", "incident_group": "INC-UNMATCHED"},
    ]
    (data / "historical_complaints.jsonl").write_text(
        "\n".join(map(json.dumps, history)), encoding="utf-8"
    )
    config = replace(Config(), data_dir=data, kb_dir=data, history_dir=data, db_dir=tmp_path / "chroma")
    return RetrievalPipeline(config, encoder=DeterministicEncoder())


@pytest.mark.parametrize(
    ("updates", "expected"),
    [
        ({}, "EXACT_DUPLICATE"),
        (
            {
                "text_masked": "Home optical broadband disconnected and the router shows LOS."
            },
            "SEMANTIC_DUPLICATE",
        ),
        ({"customer_ref": "TEST-REF-TWO"}, "RELATED_INCIDENT"),
        ({"customer_ref": None}, "POSSIBLE_DUPLICATE"),
        ({"location": "Mumbai"}, "NO_MATCH"),
        ({"operator": "Jio"}, "NO_MATCH"),
        ({"complaint_id": "T-HIST-NET"}, "NO_MATCH"),
        ({"location": None, "customer_ref": "TEST-REF-TWO"}, "NO_MATCH"),
        ({"timestamp": "2026-12-04T13:00:00+05:30"}, "NO_MATCH"),
    ],
)
def test_duplicate_decisions(isolated, updates, expected):
    result = isolated.retrieve_context({**BASE, **updates})
    assert result["duplicate_detection"]["match_type"] == expected, {
        "status": result["status"],
        "validation": result["validation"],
        "metrics": result["metrics"],
    }
    if expected == "POSSIBLE_DUPLICATE":
        candidate = result["duplicate_detection"]["ambiguous_candidates"][0]
        assert "customer_ref" in candidate["missing_fields"]
        assert candidate["candidate_incident_id"] is None


def test_billing_identity_and_unmatched_incident(isolated):
    assert (
        isolated.search_duplicates(
            {**RECHARGE, "transaction_ref": "TEST-TRANSACTION-TWO"}
        )
        == []
    )
    result = isolated.retrieve_context(RECHARGE)
    assert result["duplicate_detection"]["match_found"]
    assert (
        result["duplicate_detection"]["candidates"][0]["candidate_incident_id"]
        == "INC-UNMATCHED"
    )
    assert {"FAQ-RCH-001", "RES-002"} <= set(
        result["augmented_context"]["approved_evidence_ids"]
    )
    assert (
        "INC-UNMATCHED"
        in isolated.alignment["historical_incident_ids_without_bulletin"]
    )
    assert not result["knowledge_retrieval"]["evidence_by_type"]["bulletin"]


def test_index_scope_cache_and_reingestion(isolated):
    collection = isolated.store.collections[HISTORY].get(include=["metadatas"])
    assert all("INC-" not in str(meta) for meta in collection["metadatas"])
    assert isolated.ingest_report["excluded_by_status"] == {"draft": 1}
    assert (
        isolated.store.collections["kb_bulletins"].get(ids=["OUT-DRAFT-001"])["ids"]
        == []
    )
    before = isolated.encoder.passage_count
    assert isolated.initialize()["historical_changes"] == {"updated": 0, "removed": 0}
    assert isolated.encoder.passage_count == before
    path = isolated.config.kb_dir / "kb_resolved.json"
    rows = json.loads(path.read_text())
    rows[0]["status"] = "draft"
    path.write_text(json.dumps(rows))
    report = isolated.reingest_knowledge()
    assert report["knowledge_changes"]["kb_resolved"]["removed"] == 1
    assert "RES-001" not in {
        doc["source_id"] for doc in isolated.retrieve_evidence(BASE, 5)
    }
    rows[1]["source_id"] = rows[0]["source_id"]
    path.write_text(json.dumps(rows))
    with pytest.raises(ValueError, match="Duplicate source ID"):
        isolated.reingest_knowledge()
    assert isolated.retrieve_context(BASE)["status"] == "error"


def test_incremental_and_pii(isolated):
    data = {
        **BASE,
        "complaint_id": "RUNTIME-ONE",
        "customer_ref": "TEST-NEW",
        "text_masked": "LOS issue. My name is Jane Doe. Call +91 98765 43210 or jane@example.com. Account: ACCT-4567",
        "incident_group": "INJECTED-INCIDENT",
    }
    assert isolated.store_complaint(data)["inserted"]
    assert not isolated.store_complaint(data)["inserted"]
    assert (
        isolated.store_complaint({**data, "text_masked": "different"})["status"]
        == "conflict"
    )
    result = isolated.retrieve_context({**data, "complaint_id": "A-NEW-QUERY"})
    assert (
        result["duplicate_detection"]["candidates"][0]["complaint_id"] == "RUNTIME-ONE"
    )
    serialized = json.dumps(result, allow_nan=False)
    for secret in (
        "Jane Doe",
        "98765",
        "jane@",
        "ACCT-4567",
        "TEST-NEW",
        "INJECTED-INCIDENT",
    ):
        assert secret not in serialized
    assert "RUNTIME-ONE" not in [
        x["complaint_id"] for x in isolated.search_duplicates(data)
    ]
    assert isolated.initialize()["historical_indexed"] == 3


@pytest.mark.parametrize(
    "bad",
    [
        None,
        {},
        {"text_masked": " "},
        {"text_masked": "x", "timestamp": "bad"},
        {"text_masked": "x", "timestamp": "2026-12-05T13:00:00"},
    ],
)
def test_invalid_input(bad):
    result = retrieve_context(bad)
    assert result["status"] == "invalid_input"
    assert (
        Context.model_validate_json(json.dumps(result)).validation.input_valid is False
    )


def test_evidence_validation_and_provenance(isolated):
    result = isolated.retrieve_context(BASE)
    assert (
        Context.model_validate_json(json.dumps(result, allow_nan=False)).status
        == "success"
    )
    evidence = {
        row["source_id"]: row for row in result["knowledge_retrieval"]["evidence"]
    }
    assert {"FAQ-NET-006", "OUT-DEMO-001", "RES-001"} <= set(evidence)
    assert evidence["OUT-DEMO-001"]["bulletin_assessment"]["supported_history_link"]
    assert not evidence["OUT-DEMO-001"]["bulletin_assessment"][
        "customer_impact_confirmed"
    ]
    assert evidence["OUT-DEMO-001"]["incident_status"] == "unknown"
    assert evidence["RES-001"]["type"] == "resolved"
    assert evidence["RES-001"]["customer_steps"] == ""
    assert evidence["RES-001"]["evidence_role"] == "historical_guidance"
    assert result["augmented_context"]["confirmed_root_cause"] is None
    faq = next(
        doc
        for doc in json.loads((isolated.config.kb_dir / "kb_faq.json").read_text())
        if doc["source_id"] == "FAQ-NET-006"
    )
    assert faq["customer_steps"] == evidence["FAQ-NET-006"]["customer_steps"]
    assert not faq["operator"] and not faq["location"]
    assert "OUT-DEMO-001" not in {
        doc["source_id"]
        for doc in isolated.retrieve_evidence({**BASE, "locality": "Whitefield"}, 5)
    }


@pytest.mark.parametrize(
    ("updates", "expired"),
    [
        (
            {
                "timestamp": "2026-12-05T07:00:00+05:30",
                "as_of": "2026-12-05T07:05:00+05:30",
            },
            0,
        ),
        ({"as_of": "2026-12-07T00:00:00+05:30"}, 1),
        (
            {
                "timestamp": "2026-12-06T13:00:00+05:30",
                "as_of": "2026-12-06T13:00:00+05:30",
            },
            1,
        ),
        ({"location": None}, 0),
    ],
)
def test_bounded_bulletin_rejected(isolated, updates, expired):
    result = isolated.retrieve_context({**BASE, **updates})
    assert "OUT-DEMO-001" not in result["augmented_context"]["approved_evidence_ids"]
    assert result["metrics"]["expired_bulletins_rejected"] == expired


def test_bulletin_lifecycle_and_overlaps(isolated):
    indore = {
        **BASE,
        "operator": "Jio",
        "location": "Indore",
        "locality": None,
        "text_masked": "My Jio fiber line in Indore has stopped working",
    }
    result = isolated.retrieve_context(indore)
    docs = {row["source_id"]: row for row in result["knowledge_retrieval"]["evidence"]}
    for source, other in [("OUT-005", "OUT-007"), ("OUT-007", "OUT-005")]:
        assessment = docs[source]["bulletin_assessment"]
        assert other in assessment["overlapping_bulletin_ids"]
        assert assessment["expiry_unspecified"]
        assert assessment["document_valid_at_processing_time"] is None
    draft_query = {
        **BASE,
        "operator": "Airtel",
        "service": "Mobile",
        "intent": "no_network",
        "location": "Delhi NCR",
        "locality": None,
        "text_masked": "No Airtel mobile signal",
    }
    assert (
        "OUT-DRAFT-001"
        not in isolated.retrieve_context(draft_query)["augmented_context"][
            "approved_evidence_ids"
        ]
    )
    expired_query = {
        **draft_query,
        "operator": "Jio",
        "location": "Mumbai",
        "text_masked": "Jio mobile has no signal",
    }
    assert (
        isolated.retrieve_context(expired_query)["metrics"][
            "expired_bulletins_rejected"
        ]
        == 1
    )


@pytest.mark.parametrize(
    ("body", "status"),
    [
        ("We have scheduled maintenance.", "planned_maintenance"),
        ("The report is under investigation.", "under_investigation"),
        ("Service has been restored.", "resolved"),
    ],
)
def test_lifecycle_explicit_only(isolated, body, status):
    doc = isolated.knowledge.documents["kb_bulletins"]["OUT-DEMO-001"].model_copy(
        update={"body": body}
    )
    rejection, assessment = validate_evidence(
        doc, Complaint.model_validate(BASE), datetime.fromisoformat(NOW), 0.99, Config()
    )
    if status == "resolved":
        assert rejection == "resolved"
    else:
        assert assessment["incident_status"] == status
        assert not assessment["customer_impact_confirmed"]


def test_no_evidence(isolated):
    result = isolated.retrieve_context(
        {**BASE, "intent": "unlisted_issue", "category": "Other"}
    )
    assert result["status"] == "insufficient_evidence"
    assert result["knowledge_retrieval"]["evidence"] == []
    assert result["validation"]["warnings"]


def test_missing_hnsw_segment_recovers(isolated, monkeypatch):
    def missing_segment(*args, **kwargs):
        raise InternalError("Error creating hnsw segment reader: Nothing found on disk")

    collection = isolated.store.collections["kb_resolved"]
    original_get = type(collection).get

    def get_without_vectors(self, *args, **kwargs):
        if "embeddings" in kwargs.get("include", []):
            missing_segment()
        return original_get(self, *args, **kwargs)

    monkeypatch.setattr(type(collection), "query", missing_segment)
    monkeypatch.setattr(type(collection), "get", get_without_vectors)
    result = isolated.retrieve_context(BASE)
    assert result["status"] == "success"
    assert "RES-001" in result["knowledge_retrieval"]["evidence_by_type"]["resolved"]


@pytest.mark.parametrize(
    "text",
    [
        "My Airtel fiber in HSR Layout lost internet and shows a red LOS light.",
        "एचएसआर लेआउट में एयरटेल फाइबर बंद है और राउटर की एलओएस लाइट लाल है।",
        "HSR Layout mein Airtel fiber nahi chal raha, router pe red LOS light aa rahi hai.",
    ],
)
def test_real_e5_fiber_regression(text):
    result = get_pipeline().retrieve_context(
        {**BASE, "text_masked": text, "customer_ref": None}
    )
    assert {"FAQ-NET-006", "RES-001", "OUT-DEMO-001"} <= set(
        result["augmented_context"]["approved_evidence_ids"]
    )


def test_real_e5_recharge_regression():
    docs = get_pipeline().retrieve_evidence(RECHARGE)
    assert {"FAQ-RCH-001", "RES-002"} <= {row["source_id"] for row in docs}
