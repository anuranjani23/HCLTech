"""FastAPI app. Run from the repo root:

    uvicorn backend.app.main:app --reload --port 8000

Endpoints (the frontend uses the first five):
  GET  /health                 liveness + which models / LLM are active
  GET  /complaints             every complaint with its result and status (?status=needs|review|auto|done, ?category=)
  GET  /complaints/{id}
  POST /triage                 ComplaintIn -> triage result (stored)
  POST /review                 ReviewIn (approved | edited | rejected | auto_sent | checked | flagged)
  GET  /queue                  complaints waiting for an agent (needs + review)
  GET  /metrics                FR-09 operational metrics
  GET  /kb                     approved knowledge base documents
The API never sends anything to a customer, changes accounts or issues refunds.
"""
from __future__ import annotations

import threading

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from backend.app import db
from backend.triage import config, llm, models, rag_adapter, retrieval
from backend.triage.index import ComplaintIndex
from backend.triage.pipeline import Triage, entry_from_result
from backend.triage.schema import ComplaintIn, ReviewIn

app = FastAPI(title="Telecom Complaint Triage Assistant", version="1.0")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5500", "http://127.0.0.1:5500", "null"],
                   allow_methods=["*"], allow_headers=["*"])

conn = db.connect(config.DB_PATH)
db.init(conn, retrieval.kb()[0])
llm.on_call = lambda rec: db.log_model_call(conn, rec)
_lock = threading.Lock()


def _rebuild_index() -> ComplaintIndex:
    """Restore the linking index from stored results, so incidents survive a restart."""
    idx = ComplaintIndex()
    results = db.all_results(conn)
    emb = models.embedder()
    if results and emb:
        vecs = emb.encode([r.text_masked for r in results])
        for r, v in zip(results, vecs):
            idx.add(entry_from_result(r, v))
    return idx


engine = Triage(index=_rebuild_index())


@app.get("/health")
def health() -> dict:
    return {"ok": True, "classifier": models.classifier() is not None,
            "retrieval": "rag (Chroma + e5 + BM25)" if rag_adapter.enabled() else f"builtin ({config.EMBEDDER})",
            "zeroshot": config.USE_ZEROSHOT,
            "llm": f"{config.LLM_BACKEND}: {config.LLM_MODEL}" if llm.available() else "off (templates)",
            "indexed_complaints": len(engine.index)}


@app.post("/triage")
def triage(c: ComplaintIn) -> dict:
    with _lock:                                    # the linking index is shared state
        result = engine.run(c)
        db.save_result(conn, c, result)
    return db.get(conn, result.complaint_id)


@app.get("/complaints")
def complaints(status: str | None = None, category: str | None = None) -> list[dict]:
    return db.list_complaints(conn, status, category)


@app.get("/complaints/{complaint_id}")
def complaint(complaint_id: str) -> dict:
    row = db.get(conn, complaint_id)
    if not row:
        raise HTTPException(404, "complaint not found")
    return row


@app.get("/queue")
def queue() -> list[dict]:
    return [r for r in db.list_complaints(conn) if r["status"] in ("needs", "review")]


@app.post("/review")
def review(rv: ReviewIn) -> dict:
    if not db.save_review(conn, rv):
        raise HTTPException(404, "complaint not found")
    return {"ok": True}


@app.get("/metrics")
def metrics() -> dict:
    return db.metrics(conn, config.MANUAL_TRIAGE_SECONDS)


@app.get("/kb")
def kb() -> list[dict]:
    return retrieval.kb()[0]
