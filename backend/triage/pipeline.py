"""Runs every stage in order (design doc section 2). Each stage is timed; if it raises, its fallback is
used and recorded in result.fallbacks, so one failing model never crashes a request.

    from backend.triage.pipeline import Triage
    t = Triage()                       # holds the linking index
    result = t.run(ComplaintIn(text="jio network gone since 7pm, neighbours too", location="Mumbai"))
"""
from __future__ import annotations

import logging
import time
from datetime import datetime
from typing import Any, Callable

from backend.triage import actions, classify, drafting, gate, linking, models, rag_adapter, retrieval
from backend.triage.index import ComplaintIndex, Entry
from backend.triage.intake import intake
from backend.triage.schema import ComplaintIn, TriageResult, new_complaint_id
from common.text import exact_key

log = logging.getLogger(__name__)


class Triage:
    def __init__(self, index: ComplaintIndex | None = None, use_llm: bool = True):
        self.index = index or ComplaintIndex()
        self.use_llm = use_llm

    def _stage(self, name: str, fn: Callable[[], Any], fallback: Any, timings: dict, fallbacks: list) -> Any:
        t0 = time.perf_counter()
        try:
            return fn()
        except Exception as e:  # noqa: BLE001 - every stage must degrade, never crash
            log.warning("stage %s failed: %s", name, e)
            fallbacks.append(name)
            return fallback
        finally:
            timings[name] = round((time.perf_counter() - t0) * 1000, 2)

    def run(self, c: ComplaintIn, *, add_to_index: bool = True) -> TriageResult:
        t_start = time.perf_counter()
        timings: dict[str, float] = {}
        fb: list[str] = []
        cid = c.complaint_id or new_complaint_id()

        # 1. intake + PII mask (always runs, before any model)
        x = self._stage("intake", lambda: intake(c), None, timings, fb)
        text = x["text"]

        # 2. classify: supervised + zero-shot second opinion
        sup = self._stage("classify", lambda: classify.supervised(text), {
            "category": "Other", "confidence": 0.0, "gap": 0.0, "probs": {}, "top2": ["Other"], "urgency": "Normal",
            "urgency_reasons": [], "intent": None, "vague": True, "top_terms": [], "model_version": "unavailable"}, timings, fb)
        zs = self._stage("zeroshot", lambda: classify.zero_shot(text, x["language"]), None, timings, fb)
        zs_cat, zs_score = (zs if zs else (None, None))

        # 3. embed once (used for linking and evidence)
        emb = models.embedder()
        vec = self._stage("embed", lambda: emb.encode([text])[0] if emb else None, None, timings, fb)

        entry = Entry(complaint_id=cid, text=text, exact_key=exact_key(text, x["service"]), vector=vec,
                      category=sup["category"], intent=sup["intent"], service=x["service"], operator=x["operator"],
                      location=x["location"], timestamp=x["timestamp"])

        # 4 + 5. duplicate linking and evidence retrieval.
        # RAG package (Chroma + e5 + BM25) when available; otherwise, or if it fails, the built-in versions.
        rag_in = rag_adapter.payload(complaint_id=cid, text=text, sup=sup, x=x)
        rag_out = self._stage("rag", lambda: rag_adapter.context(rag_in), None, timings, fb) if rag_adapter.enabled() else None
        if rag_out is not None:
            related, cluster_id, joined = rag_adapter.to_links(rag_out, text, self.use_llm)
            evidence = rag_adapter.to_evidence(rag_out)
            retrieval_used = "rag"
        else:
            # 4. duplicate / incident linking (+ LLM verifier in the borderline band)
            related, cluster_id, joined = self._stage("link", lambda: linking.link(entry, sup["top2"], self.index, self.use_llm),
                                                      ([], None, False), timings, fb)
            # 5. evidence retrieval over approved, unexpired KB documents
            evidence = self._stage("retrieve", lambda: retrieval.retrieve(
                text, vec, category=sup["category"], intent=sup["intent"], service=x["service"], location=x["location"],
                operator=x["operator"], when=x["timestamp"]), [], timings, fb)
            retrieval_used = "builtin"

        # 6. confidence gate, 7. next-best action
        g = self._stage("gate", lambda: gate.decide(
            category=sup["category"], intent=sup["intent"], confidence=sup["confidence"], gap=sup["gap"], zs_category=zs_cat,
            urgency=sup["urgency"], urgency_reasons=sup["urgency_reasons"], evidence=evidence, related=related,
            vague=sup.get("vague", False)),
            gate.GateDecision(True, "Gate unavailable.", min(sup["confidence"], 0.5), "Needs review", True,
                              "Could you tell us what's not working and since when?", False, False), timings, fb)
        action_key, action_label, action_reason = self._stage(
            "action", lambda: actions.next_action(sup["category"], sup["intent"], g, evidence),
            ("route_to_human", actions.ACTIONS["route_to_human"], "Action rules unavailable."), timings, fb)

        # 8. constrained draft + safety check (template fallback inside)
        d = self._stage("draft", lambda: drafting.draft(
            text=text, language=x["language"], action_key=action_key, action_label=action_label, evidence=evidence,
            question=g.clarifying_question, complaint_id=cid, use_llm=self.use_llm),
            {"text": "Thank you for contacting us. An agent will review your complaint personally.", "generator": "template",
             "cited_ids": [], "safety_passed": True, "safety_reasons": ["drafting failed, safe fallback used"]}, timings, fb)

        if add_to_index and not sup.get("vague"):          # vague text can't anchor an incident
            if vec is not None:
                entry.cluster_id = cluster_id if joined else None
                self.index.add(entry)
            if retrieval_used == "rag":                    # later complaints can link to this one
                self._stage("rag_store", lambda: rag_adapter.store(rag_in), None, timings, fb)

        return TriageResult(
            complaint_id=cid, text_masked=text, missing_fields=x["missing_fields"], language=x["language"],
            operator=x["operator"], service=x["service"], location=x["location"], channel=x["channel"],
            created_at=x["timestamp"].isoformat(timespec="seconds"),
            category=sup["category"], category_probs=sup["probs"], intent=sup["intent"], urgency=g.urgency,
            urgency_reasons=sup["urgency_reasons"], confidence=g.confidence, zs_category=zs_cat, zs_score=zs_score,
            agreement=None if zs_cat is None else zs_cat == sup["category"], ambiguous=g.ambiguous, top_terms=sup["top_terms"],
            needs_human=g.needs_human, needs_human_reason=g.reason, clarifying_question=g.clarifying_question,
            suggested_action=action_label, action_key=action_key, action_reason=action_reason,
            related=related, cluster_id=cluster_id, evidence=evidence,
            draft_text=d["text"], draft_generator=d["generator"], cited_ids=d["cited_ids"],
            draft_safety_passed=d["safety_passed"], safety_reasons=d["safety_reasons"],
            status=gate.status(g, d["safety_passed"], evidence, x["location"]), model_version=sup["model_version"],
            retrieval_backend=retrieval_used,
            stage_ms=timings, triage_ms=round((time.perf_counter() - t_start) * 1000, 2), fallbacks=fb,
        )


def entry_from_result(r: TriageResult, vector) -> Entry:
    """Rebuild an index entry from a stored result (used when the app restarts)."""
    return Entry(complaint_id=r.complaint_id, text=r.text_masked, exact_key=exact_key(r.text_masked, r.service), vector=vector,
                 category=r.category, intent=r.intent, service=r.service, operator=r.operator, location=r.location,
                 timestamp=datetime.fromisoformat(r.created_at), cluster_id=r.cluster_id if any(
                     lk.link_type in ("exact", "likely", "related") for lk in r.related) else None)
