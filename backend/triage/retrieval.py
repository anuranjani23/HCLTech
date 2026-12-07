"""FR-04: evidence retrieval over the approved knowledge base.

Unapproved and expired documents are removed BEFORE scoring (T-15). An outage bulletin only counts
if it matches the complaint's service and location (and operator when known) and is valid at the
complaint time. FAQ and resolved documents are scored by embedding similarity plus a bonus when the
document's intent / category matches the classifier's prediction (KB text is English, complaints are
often Hindi or Hinglish, so the classifier route keeps retrieval working across languages).
Below the cutoff -> no evidence ("none available").
"""
from __future__ import annotations

from datetime import datetime
from functools import lru_cache

import numpy as np

from backend.triage import config, models
from backend.triage.schema import Evidence
from common.io import read_json

INTENT_BONUS = 0.35
CATEGORY_BONUS = 0.10


@lru_cache(maxsize=None)
def kb() -> tuple[list[dict], np.ndarray | None]:
    docs = []
    for f in sorted(config.KB_DIR.glob("kb_*.json")):
        docs += read_json(f)
    docs = [d for d in docs if d.get("status") == "approved"]                 # drafts never used
    emb = models.embedder()
    vecs = emb.encode([f"{d['title']}. {d['body']}" for d in docs], kind="passage") if emb and docs else None
    return docs, vecs


def _valid(d: dict, when: datetime) -> bool:
    start = datetime.fromisoformat(d["valid_from"]) if d.get("valid_from") else None
    end = datetime.fromisoformat(d["valid_to"]) if d.get("valid_to") else None
    return (start is None or start <= when) and (end is None or when < end)


def retrieve(text: str, vector: np.ndarray | None, *, category: str, intent: str | None, service: str | None,
             location: str | None, operator: str | None, when: datetime) -> list[Evidence]:
    docs, vecs = kb()
    cutoff = config.thresholds()["evidence_cutoff"]
    scored = []
    for i, d in enumerate(docs):
        if not _valid(d, when):
            continue
        if d["type"] == "bulletin":
            if not (location and d["location"] == location and d["service"] == service and category == "Network"):
                continue
            if operator and d.get("operator") and d["operator"] != operator:
                continue
            score = 1.0                                                   # exact metadata match
        else:
            sim = float(vector @ vecs[i]) if vector is not None and vecs is not None else 0.0
            score = sim + (INTENT_BONUS if intent and d.get("intent") == intent else 0) + (CATEGORY_BONUS if d.get("category") == category else 0)
            if d.get("service") and service and d["service"] != service and d.get("intent") != intent:
                score -= 0.1
        if score >= cutoff:
            scored.append((round(min(score, 1.0), 3), d))
    scored.sort(key=lambda p: (-p[0], p[1]["source_id"]))
    return [Evidence(source_id=d["source_id"], type=d["type"], score=s, snippet=d["body"][:240], title=d["title"],
                     customer_steps=d.get("customer_steps", ""))
            for s, d in scored[: config.EVIDENCE_TOP_K]]
