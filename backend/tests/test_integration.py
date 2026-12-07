"""Integration tests: RAG package <-> triage pipeline, and the NVIDIA/OpenAI-compatible LLM path.

The RAG mapping is tested on the RAG team's own recorded outputs (evaluation/example_*.json), so these
tests run without chromadb or the e5 model. The live RAG tests are in tests/test_retrieval.py.
"""
import json
import urllib.error
from datetime import datetime
from pathlib import Path

import pytest

from backend.triage import config, drafting, llm, rag_adapter
from backend.triage.index import ComplaintIndex
from backend.triage.pipeline import Triage
from backend.triage.schema import ComplaintIn, Evidence, TriageResult

EXAMPLES = sorted((Path(__file__).resolve().parents[2] / "evaluation").glob("example_*.json"))


def example(name: str) -> dict:
    return json.loads((Path(__file__).resolve().parents[2] / "evaluation" / f"example_{name}.json").read_text(encoding="utf-8"))


# ------------------------------------------------------------------ RAG output -> our contract
@pytest.mark.parametrize("path", EXAMPLES, ids=lambda p: p.stem)
def test_every_rag_example_maps_cleanly(path):
    out = json.loads(path.read_text(encoding="utf-8"))["output"]
    links, cluster, joined = rag_adapter.to_links(out, "text", use_llm=False)
    ev = rag_adapter.to_evidence(out)
    assert all(lk.link_type in {"exact", "likely", "related", "possible"} for lk in links)
    assert all(isinstance(e, Evidence) and e.source_id and e.type in {"faq", "bulletin", "resolved"} for e in ev)
    assert len(ev) <= config.EVIDENCE_TOP_K
    if joined:
        assert cluster


def test_rag_related_incident_and_bulletin():
    out = example("related_fiber")["output"]
    links, cluster, joined = rag_adapter.to_links(out, "text", use_llm=False)
    assert [lk.link_type for lk in links][:2] == ["related", "related"] and joined
    assert "OUT-DEMO-001" in [e.source_id for e in rag_adapter.to_evidence(out)]


def test_rag_exact_duplicate_and_possible():
    links, _, joined = rag_adapter.to_links(example("exact_recharge")["output"], "t", use_llm=False)
    assert links[0].link_type == "exact" and joined
    links, _, joined = rag_adapter.to_links(example("ambiguous_duplicate")["output"], "t", use_llm=False)
    assert {lk.link_type for lk in links} == {"possible"} and not joined


def test_rag_possible_rejected_by_verifier(monkeypatch):
    monkeypatch.setattr(rag_adapter.verifier, "verify", lambda *a: ("no", "different incident"))
    links, _, _ = rag_adapter.to_links(example("ambiguous_duplicate")["output"], "t", use_llm=True)
    assert links == []                                     # T-11 holds on the RAG path too


# ------------------------------------------------------------------ pipeline uses RAG when enabled
def test_pipeline_uses_rag_output(monkeypatch):
    out = example("related_fiber")["output"]
    stored = []
    monkeypatch.setattr(rag_adapter, "enabled", lambda: True)
    monkeypatch.setattr(rag_adapter, "context", lambda data: out)
    monkeypatch.setattr(rag_adapter, "store", lambda data: stored.append(data["complaint_id"]))
    r = Triage(index=ComplaintIndex(), use_llm=False).run(ComplaintIn(
        complaint_id="C-RAG-1", text="Airtel fiber down in HSR Layout, red LOS light, neighbours also", operator="Airtel",
        service="Fiber", location="Bengaluru", timestamp=datetime.fromisoformat("2026-12-05T13:00:00+05:30")))
    assert r.retrieval_backend == "rag" and r.evidence[0].source_id == "OUT-DEMO-001"
    assert r.action_key == "share_bulletin" and r.draft_safety_passed and r.related
    assert stored == ["C-RAG-1"]                           # later complaints can link to it


def test_pipeline_falls_back_when_rag_fails(monkeypatch):
    monkeypatch.setattr(rag_adapter, "enabled", lambda: True)
    monkeypatch.setattr(rag_adapter, "context", lambda data: (_ for _ in ()).throw(RuntimeError("chroma down")))
    r = Triage(index=ComplaintIndex(), use_llm=False).run(ComplaintIn(
        text="scanned the eSIM QR but activation pending for 2 days", location="Pune"))
    assert r.retrieval_backend == "builtin" and "rag" in r.fallbacks and r.evidence


def test_rag_payload_carries_classification():
    data = rag_adapter.payload(complaint_id="C-1", text="t", sup={"category": "Network", "intent": "fiber_down", "urgency": "High",
                               "confidence": 0.9}, x={"operator": "Airtel", "service": "Fiber", "location": "Bengaluru",
                               "channel": "App", "timestamp": datetime.fromisoformat("2026-12-05T13:00:00+05:30")})
    pytest.importorskip("chromadb")                         # retrieval/ imports chromadb at package level
    from retrieval.schemas import Complaint                 # the RAG package's own input model accepts it
    Complaint.model_validate(data)


# ------------------------------------------------------------------ LLM (NVIDIA / OpenAI-compatible)
def test_parse_json_handles_fences_and_prose():
    assert llm.parse_json('```json\n{"draft": "Hi", "cited_ids": []}\n```')["draft"] == "Hi"
    assert llm.parse_json('Sure! {"verdict": "yes", "candidate_id": "C-1"} hope this helps')["verdict"] == "yes"
    assert llm.parse_json("no json here") is None


@pytest.fixture
def nvidia(monkeypatch):
    monkeypatch.setattr(config, "LLM_BACKEND", "nvidia")
    monkeypatch.setattr(config, "LLM_API_BASE", config.NVIDIA_BASE)
    monkeypatch.setattr(config, "LLM_API_KEY", "test-key")
    monkeypatch.setattr(llm, "_down_until", 0.0)
    monkeypatch.setattr(llm, "_json_mode", True)


def test_nvidia_draft_without_json_mode(nvidia, monkeypatch):
    calls = []

    def fake_post(url, body, headers):
        calls.append(body)
        assert url.startswith("https://integrate.api.nvidia.com/v1") and headers["Authorization"] == "Bearer test-key"
        if "response_format" in body:
            raise urllib.error.HTTPError(url, 400, "response_format not supported", {}, None)
        return {"choices": [{"message": {"content": '```json\n{"draft": "Sorry about the red light. Please check the fiber cable is not bent, then restart the router once.", "cited_ids": ["FAQ-NET-006"]}\n```'}}]}

    monkeypatch.setattr(llm, "_post", fake_post)
    ev = [Evidence(source_id="FAQ-NET-006", type="faq", score=0.9, snippet="Red LOS light ...", title="Fiber LOS",
                   customer_steps="check the fiber cable is not bent, then restart the router once.")]
    d = drafting.draft(text="fiber down, red LOS light", language="English", action_key="troubleshoot", action_label="x",
                       evidence=ev, question=None, complaint_id="C-1", use_llm=True)
    assert d["generator"] == "llm" and d["cited_ids"] == ["FAQ-NET-006"] and d["safety_passed"]
    assert len(calls) == 2 and "response_format" not in calls[1]          # retried without JSON mode


def test_nvidia_unsafe_draft_falls_back(nvidia, monkeypatch):
    monkeypatch.setattr(llm, "_post", lambda *a: {"choices": [{"message": {"content":
        '{"draft": "We will refund you within 24 hours.", "cited_ids": ["FAQ-NET-006"]}'}}]})
    ev = [Evidence(source_id="FAQ-NET-006", type="faq", score=0.9, snippet="x", customer_steps="restart the router once.")]
    d = drafting.draft(text="fiber down", language="English", action_key="troubleshoot", action_label="x", evidence=ev,
                       question=None, complaint_id="C-1", use_llm=True)
    assert d["generator"] == "template" and any("LLM draft blocked" in r for r in d["safety_reasons"])


def test_bad_key_disables_llm_for_a_minute(nvidia, monkeypatch):
    def unauthorized(url, body, headers):
        raise urllib.error.HTTPError(url, 401, "unauthorized", {}, None)
    monkeypatch.setattr(llm, "_post", unauthorized)
    assert llm.call_json("p", "draft") is None and not llm.available()


def test_result_serializes_for_frontend():
    r = Triage(index=ComplaintIndex(), use_llm=False).run(ComplaintIn(text="did a recharge of 719 thru phonepe, amount debited but plan not active", location="Chennai"))
    d = json.loads(TriageResult.model_dump_json(r))
    for field in ("complaint_id", "text_masked", "category", "confidence", "urgency", "evidence", "related", "suggested_action",
                  "draft_text", "draft_safety_passed", "status", "triage_ms", "retrieval_backend"):
        assert field in d
