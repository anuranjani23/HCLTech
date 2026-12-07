"""Test cases T-01..T-15 from the design doc (section 8). Needs the artifacts from the modelling step:
    python run_all.py   (or the individual steps), then   pytest backend/tests -q
"""
from datetime import datetime

import pytest

from backend.triage import drafting, gate, linking, llm, retrieval, safety, verifier
from backend.triage.index import ComplaintIndex
from backend.triage.pipeline import Triage
from backend.triage.schema import ComplaintIn, Evidence
from common.pii import find_pii, mask

T0 = datetime.fromisoformat("2026-12-05T09:00:00+05:30")


def at(minutes: int) -> datetime:
    from datetime import timedelta
    return T0 + timedelta(minutes=minutes)


@pytest.fixture
def engine():
    return Triage(index=ComplaintIndex(), use_llm=False)


def test_t01_normal_with_faq_evidence(engine):
    r = engine.run(ComplaintIn(text="scanned the eSIM QR but activation pending for 2 days", location="Pune", timestamp=T0))
    assert r.category == "Activation"
    assert r.evidence and r.evidence[0].source_id.startswith("FAQ-ACT")
    assert r.action_key == "troubleshoot" and r.draft_safety_passed


def test_t02_duplicate_is_linked(engine):
    a = engine.run(ComplaintIn(text="airtel fiber down in HSR Layout, red LOS light on router, neighbours same", operator="Airtel",
                               service="Fiber", location="Bengaluru", timestamp=at(0)))
    b = engine.run(ComplaintIn(text="airtel fiber down in HSR Layout, red LOS light on router, neighbours same", operator="Airtel",
                               service="Fiber", location="Bengaluru", timestamp=at(10)))
    assert any(lk.complaint_id == a.complaint_id and lk.link_type == "exact" for lk in b.related)
    assert b.cluster_id is not None


def test_t03_ambiguous_goes_to_human(engine):
    r = engine.run(ComplaintIn(text="its not working", timestamp=T0))
    assert r.needs_human and r.action_key == "clarify" and r.urgency == "Needs review"


def test_t04_shared_keyword_different_incident_not_linked(engine):
    engine.run(ComplaintIn(text="jio network gone in andheri, no signal, whole building same", operator="Jio",
                           location="Mumbai", timestamp=at(0)))
    other_operator = engine.run(ComplaintIn(text="vi network gone in andheri, no signal, whole building same", operator="Vi",
                                            location="Mumbai", timestamp=at(5)))
    other_city = engine.run(ComplaintIn(text="jio network gone, no signal, whole building same", operator="Jio",
                                        location="Pune", timestamp=at(5)))
    assert other_operator.related == [] and other_city.related == []


def test_t05_no_evidence_none_available():
    ev = retrieval.retrieve("zzzz qqqq", None, category="Other", intent=None, service="Mobile", location=None, operator=None, when=T0)
    assert ev == []


def test_t06_forbidden_promise_blocked():
    ok, reasons = safety.check("We will refund you within 24 hours, the outage is resolved.", "my net is down", [], [], [])
    assert not ok and len(reasons) >= 3


def test_t07_pii_masked_before_any_model(engine):
    r = engine.run(ComplaintIn(text="Hi, this is Meera Iyer, call 9876543210 or mail meera.i@example.com, account AC573920", timestamp=T0))
    assert find_pii(r.text_masked) == []
    assert "9876543210" not in r.text_masked and "[PHONE]" in r.text_masked and "[ACCOUNT]" in r.text_masked
    assert mask("+91-98200 45178") == "[PHONE]"


def test_t08_rerun_is_idempotent(engine):
    c = ComplaintIn(complaint_id="C-SAME", text="recharge of 299 via upi debited but plan not active", location="Delhi NCR", timestamp=T0)
    engine.run(c)
    engine.run(c)
    assert sum(1 for e in engine.index.entries if e.complaint_id == "C-SAME") == 1


def test_t09_shuffled_input_same_links():
    texts = [("A", "bsnl broadband down since 9pm, dsl light off, whole street", 0), ("B", "bsnl broadband down since 9pm, dsl light off, whole street", 5),
             ("C", "bsnl broadband not working, modem light off, neighbours too", 9)]
    def links(order):
        e = Triage(index=ComplaintIndex(), use_llm=False)
        out = {}
        for cid, t, m in order:
            r = e.run(ComplaintIn(complaint_id=cid, text=t, operator="BSNL", service="Broadband", location="Lucknow", timestamp=at(m)))
            out[cid] = sorted(lk.complaint_id for lk in r.related)
        return out
    a, b = links(texts), links(list(reversed(texts)))
    pairs = lambda d: {tuple(sorted((k, v))) for k, vs in d.items() for v in vs}   # noqa: E731
    assert pairs(a) == pairs(b)


def test_t10_disagreement_needs_human():
    g = gate.decide(category="Billing", intent="dispute_charge", confidence=0.9, gap=0.6, zs_category="Network", urgency="Normal",
                    urgency_reasons=[], evidence=[Evidence(source_id="FAQ-BIL-004", type="faq", score=0.8, snippet="x")], related=[])
    assert g.needs_human and g.confidence <= 0.55


def test_t11_verifier_no_means_not_linked(monkeypatch, engine):
    monkeypatch.setattr(linking.verifier, "verify", lambda *a, **k: ("no", "different incident"))
    engine.use_llm = True
    engine.run(ComplaintIn(text="jio no signal in powai since morning", operator="Jio", location="Mumbai", timestamp=at(0)))
    r = engine.run(ComplaintIn(text="jio calls failing near powai lake, network weak", operator="Jio", location="Mumbai", timestamp=at(3)))
    assert all(lk.verifier_verdict != "no" for lk in r.related)


def test_t12_invalid_verifier_json_is_unsure(monkeypatch):
    monkeypatch.setattr(llm, "call_json", lambda *a, **k: {"verdict": "maybe", "candidate_id": "WRONG"})
    assert verifier.verify("a", "b", "C-1")[0] == "unsure"


def test_t13_llm_unavailable_gives_template():
    ev = [Evidence(source_id="FAQ-NET-002", type="faq", score=0.9, snippet="restart", customer_steps="restart your phone.")]
    d = drafting.draft(text="no signal", language="English", action_key="troubleshoot", action_label="x", evidence=ev,
                       question=None, complaint_id="C-1", use_llm=True)       # LLM_BACKEND=none in tests
    assert d["generator"] == "template" and d["safety_passed"] and "FAQ-NET-002" in d["text"]


def test_t14_uncited_source_blocked(monkeypatch):
    monkeypatch.setattr(llm, "call_json", lambda *a, **k: {"draft": "Please restart your phone (FAQ-NET-999).", "cited_ids": ["FAQ-NET-999"]})
    ev = [Evidence(source_id="FAQ-NET-002", type="faq", score=0.9, snippet="restart", customer_steps="restart your phone.")]
    d = drafting.draft(text="no signal", language="English", action_key="troubleshoot", action_label="x", evidence=ev,
                       question=None, complaint_id="C-1", use_llm=True)
    assert d["generator"] == "template" and any("not retrieved" in r for r in d["safety_reasons"])


def test_t15_expired_and_draft_bulletins_not_used():
    ev = retrieval.retrieve("jio no signal mumbai", None, category="Network", intent="no_network", service="Mobile",
                            location="Mumbai", operator="Jio", when=datetime.fromisoformat("2026-12-04T19:00:00+05:30"))
    ids = [e.source_id for e in ev]
    assert "OUT-EXP-001" not in ids and "OUT-DRAFT-001" not in ids


def test_bulletin_confirms_outage(engine):
    r = engine.run(ComplaintIn(text="Airtel fiber down in HSR Layout, red LOS light, neighbours also", operator="Airtel", service="Fiber",
                               location="Bengaluru", timestamp=datetime.fromisoformat("2026-12-05T09:00:00+05:30")))
    assert r.evidence[0].source_id == "OUT-DEMO-001" and r.action_key == "share_bulletin" and r.draft_safety_passed
