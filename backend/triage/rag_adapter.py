"""Bridge between the triage pipeline and the RAG package in retrieval/ (feature/rag-duplicates).

The RAG package does duplicate search and evidence retrieval in one call, `retrieve_context(complaint)`,
using Chroma + multilingual e5 + BM25 with rank fusion and its own evidence validation. This module:
  * builds its input from our intake + classifier output,
  * maps its output onto our contract (RelatedLink, Evidence), which drafting, safety, the database and
    the frontend already understand,
  * runs our LLM verifier on its POSSIBLE_DUPLICATE candidates (design doc: borderline band -> verifier),
  * stores triaged complaints in its history so later complaints can link to them.

RETRIEVAL_BACKEND (env):
  auto     (default) use RAG if its packages are installed AND `python -m retrieval ingest` has been run
  rag      always use RAG (a failure still falls back to built-in retrieval for that request)
  builtin  never use RAG: TF-IDF linking + KB scoring in backend/triage/{linking,retrieval}.py
"""
from __future__ import annotations

import importlib.util
from datetime import datetime, timezone

from backend.triage import config, verifier
from backend.triage.schema import Evidence, RelatedLink
from common.paths import ROOT

LINK_TYPE = {"EXACT_DUPLICATE": "exact", "SEMANTIC_DUPLICATE": "likely", "RELATED_INCIDENT": "related",
             "POSSIBLE_DUPLICATE": "possible"}
CONFIRMED = {"exact", "likely", "related"}


def installed() -> bool:
    return all(importlib.util.find_spec(m) for m in ("chromadb", "rank_bm25", "sentence_transformers"))


def ingested() -> bool:
    return (ROOT / "storage" / "chroma").exists()


def enabled() -> bool:
    mode = config.RETRIEVAL_BACKEND
    if mode == "builtin":
        return False
    if mode == "rag":
        return True
    return installed() and ingested()


def payload(*, complaint_id: str, text: str, sup: dict, x: dict) -> dict:
    ts = x["timestamp"]
    return {
        "complaint_id": complaint_id, "text_masked": text, "category": sup["category"], "intent": sup["intent"],
        "urgency": sup["urgency"], "confidence": round(float(sup["confidence"]), 4), "operator": x["operator"],
        "service": x["service"], "location": x["location"], "channel": x["channel"],
        "timestamp": ts.isoformat(), "as_of": max(ts, datetime.now(timezone.utc)).isoformat(),
    }


def context(data: dict) -> dict:
    from retrieval import retrieve_context        # imported lazily: optional dependency
    out = retrieve_context(data)
    if out.get("status") in ("invalid_input", "error"):
        raise RuntimeError(f"RAG {out.get('status')}: {(out.get('validation') or {}).get('warnings')}")
    return out


def to_links(out: dict, text: str, use_llm: bool) -> tuple[list[RelatedLink], str | None, bool]:
    dd = out.get("duplicate_detection") or {}
    links, cluster_id = [], None
    for c in (dd.get("candidates") or []) + (dd.get("ambiguous_candidates") or []):
        kind = LINK_TYPE.get(c.get("match_type"))
        if not kind:
            continue
        verdict, reason = None, c.get("reason")
        if kind == "possible" and use_llm:                     # borderline -> LLM verifier, as in the design
            verdict, v_reason = verifier.verify(text, c.get("text_masked", ""), c["complaint_id"])
            if verdict == "no":
                continue                                       # T-11
            if verdict == "yes" and "operator" in (c.get("matching_fields") or []):
                kind = "related"
            reason = v_reason or reason
        links.append(RelatedLink(complaint_id=c["complaint_id"], similarity=round(float(c.get("composite_score") or c.get("semantic_similarity") or 0), 3),
                                 link_type=kind, verifier_verdict=verdict, verifier_reason=(reason or "")[:200]))
        if kind in CONFIRMED and not cluster_id:
            cluster_id = c.get("candidate_incident_id") or f"CL-{c['complaint_id']}"
    links.sort(key=lambda lk: (lk.link_type not in CONFIRMED, -lk.similarity, lk.complaint_id))
    if not cluster_id and links:
        cluster_id = next((c.get("candidate_incident_id") for c in dd.get("ambiguous_candidates") or [] if c.get("candidate_incident_id")), None)
        return links, cluster_id, False
    return links, cluster_id, bool(cluster_id)


def to_evidence(out: dict) -> list[Evidence]:
    ev = []
    for e in (out.get("knowledge_retrieval") or {}).get("evidence") or []:
        steps = e.get("customer_steps") or ""
        if isinstance(steps, list):
            steps = " ".join(steps)
        ev.append(Evidence(source_id=e["source_id"], type=e["type"], score=round(float(e.get("semantic_similarity") or 0), 3),
                           snippet=(e.get("body") or "")[:240], title=e.get("title") or "", customer_steps=steps))
    return ev[: config.EVIDENCE_TOP_K]


def store(data: dict) -> None:
    from retrieval import store_complaint
    store_complaint(data)
