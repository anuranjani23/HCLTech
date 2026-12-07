"""SQLite persistence (FR-08, FR-09). Tables from design doc section 5, plus triage_results, which keeps the
full result as JSON so the UI can show exactly what the agent saw. Upserts make re-triage idempotent (T-08)."""
from __future__ import annotations

import json
import sqlite3
import statistics
from datetime import datetime, timezone

from backend.triage.schema import ComplaintIn, ReviewIn, TriageResult
from common.pii import hash_ref

SCHEMA = """
CREATE TABLE IF NOT EXISTS complaints (
  id TEXT PRIMARY KEY, text_masked TEXT NOT NULL, channel TEXT, service TEXT, operator TEXT, location TEXT,
  timestamp TEXT, customer_ref_hash TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS predictions (
  complaint_id TEXT PRIMARY KEY REFERENCES complaints(id), category TEXT, intent TEXT, urgency TEXT, confidence REAL,
  zs_category TEXT, zs_score REAL, agreement INTEGER, model_version TEXT, triage_ms REAL);
CREATE TABLE IF NOT EXISTS clusters (
  id TEXT PRIMARY KEY, label TEXT, category TEXT, location TEXT, first_seen TEXT, status TEXT DEFAULT 'open');
CREATE TABLE IF NOT EXISTS cluster_members (
  cluster_id TEXT REFERENCES clusters(id), complaint_id TEXT REFERENCES complaints(id), similarity REAL,
  link_type TEXT, verifier_verdict TEXT, verifier_reason TEXT, UNIQUE (cluster_id, complaint_id));
CREATE TABLE IF NOT EXISTS kb_docs (
  source_id TEXT PRIMARY KEY, type TEXT, title TEXT, body TEXT, status TEXT, service TEXT, location TEXT,
  valid_from TEXT, valid_to TEXT);
CREATE TABLE IF NOT EXISTS suggestions (
  complaint_id TEXT PRIMARY KEY REFERENCES complaints(id), action TEXT, evidence_ids TEXT, reason TEXT, needs_human INTEGER);
CREATE TABLE IF NOT EXISTS drafts (
  complaint_id TEXT PRIMARY KEY REFERENCES complaints(id), draft_text TEXT, generator TEXT, prompt_version TEXT,
  cited_ids TEXT, safety_passed INTEGER, safety_reasons TEXT, status TEXT DEFAULT 'pending_review');
CREATE TABLE IF NOT EXISTS reviews (
  id INTEGER PRIMARY KEY AUTOINCREMENT, complaint_id TEXT REFERENCES complaints(id), agent_id TEXT, edited_text TEXT,
  disposition TEXT, reviewed_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS model_calls (
  id INTEGER PRIMARY KEY AUTOINCREMENT, complaint_id TEXT, stage TEXT, model TEXT, prompt_version TEXT, latency_ms REAL,
  input_hash TEXT, output_hash TEXT, error TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS triage_results (
  complaint_id TEXT PRIMARY KEY REFERENCES complaints(id), result_json TEXT NOT NULL, status TEXT, final_text TEXT,
  reviewed_by TEXT, reviewed_at TEXT, spot_check INTEGER DEFAULT 0, checked INTEGER DEFAULT 0, flagged INTEGER DEFAULT 0,
  correction_text TEXT, created_at TEXT, updated_at TEXT);
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init(conn: sqlite3.Connection, kb_docs: list[dict]) -> None:
    conn.executescript(SCHEMA)
    conn.executemany(
        "INSERT OR REPLACE INTO kb_docs VALUES (?,?,?,?,?,?,?,?,?)",
        [(d["source_id"], d["type"], d["title"], d["body"], d["status"], d.get("service"), d.get("location"),
          d.get("valid_from"), d.get("valid_to")) for d in kb_docs])
    conn.commit()


def save_result(conn: sqlite3.Connection, c: ComplaintIn, r: TriageResult) -> None:
    j = lambda x: json.dumps(x, ensure_ascii=False)   # noqa: E731
    conn.execute("INSERT OR REPLACE INTO complaints (id, text_masked, channel, service, operator, location, timestamp, customer_ref_hash) "
                 "VALUES (?,?,?,?,?,?,?,?)", (r.complaint_id, r.text_masked, r.channel, r.service, r.operator, r.location,
                                              r.created_at, hash_ref(c.customer_ref)))
    conn.execute("INSERT OR REPLACE INTO predictions VALUES (?,?,?,?,?,?,?,?,?,?)",
                 (r.complaint_id, r.category, r.intent, r.urgency, r.confidence, r.zs_category, r.zs_score,
                  None if r.agreement is None else int(r.agreement), r.model_version, r.triage_ms))
    conn.execute("INSERT OR REPLACE INTO suggestions VALUES (?,?,?,?,?)",
                 (r.complaint_id, r.action_key, j([e.source_id for e in r.evidence]), r.action_reason, int(r.needs_human)))
    conn.execute("INSERT OR REPLACE INTO drafts (complaint_id, draft_text, generator, prompt_version, cited_ids, safety_passed, safety_reasons) "
                 "VALUES (?,?,?,?,?,?,?)", (r.complaint_id, r.draft_text, r.draft_generator, "v1", j(r.cited_ids),
                                            int(r.draft_safety_passed), j(r.safety_reasons)))
    confirmed = [lk for lk in r.related if lk.link_type in ("exact", "likely", "related")]
    if r.cluster_id and confirmed:
        conn.execute("INSERT OR IGNORE INTO clusters (id, label, category, location, first_seen) VALUES (?,?,?,?,?)",
                     (r.cluster_id, f"{r.operator or ''} {r.service or ''} {r.location or ''}".strip(), r.category, r.location, r.created_at))
        conn.execute("INSERT OR REPLACE INTO cluster_members VALUES (?,?,?,?,?,?)",
                     (r.cluster_id, r.complaint_id, confirmed[0].similarity, confirmed[0].link_type,
                      confirmed[0].verifier_verdict, confirmed[0].verifier_reason))
        for lk in confirmed:
            if conn.execute("SELECT 1 FROM complaints WHERE id=?", (lk.complaint_id,)).fetchone():
                conn.execute("INSERT OR IGNORE INTO cluster_members VALUES (?,?,?,?,?,?)",
                             (r.cluster_id, lk.complaint_id, lk.similarity, lk.link_type, lk.verifier_verdict, lk.verifier_reason))
    existing = conn.execute("SELECT created_at FROM triage_results WHERE complaint_id=?", (r.complaint_id,)).fetchone()
    conn.execute("INSERT OR REPLACE INTO triage_results (complaint_id, result_json, status, created_at, updated_at) VALUES (?,?,?,?,?)",
                 (r.complaint_id, r.model_dump_json(), r.status, existing["created_at"] if existing else now(), now()))
    conn.commit()


def save_review(conn: sqlite3.Connection, rv: ReviewIn) -> bool:
    row = conn.execute("SELECT * FROM triage_results WHERE complaint_id=?", (rv.complaint_id,)).fetchone()
    if not row:
        return False
    conn.execute("INSERT INTO reviews (complaint_id, agent_id, edited_text, disposition) VALUES (?,?,?,?)",
                 (rv.complaint_id, rv.agent_id, rv.edited_text, rv.disposition))
    draft = json.loads(row["result_json"])["draft_text"]
    text = rv.edited_text or draft
    t = now()
    if rv.disposition == "rejected":
        conn.execute("UPDATE triage_results SET status='needs', updated_at=? WHERE complaint_id=?", (t, rv.complaint_id))
    elif rv.disposition == "auto_sent":
        conn.execute("UPDATE triage_results SET status='auto', final_text=?, reviewed_by='AI (auto-sent)', reviewed_at=?, updated_at=? "
                     "WHERE complaint_id=?", (text, t, t, rv.complaint_id))
    elif rv.disposition == "checked":
        conn.execute("UPDATE triage_results SET checked=1, updated_at=? WHERE complaint_id=?", (t, rv.complaint_id))
    elif rv.disposition == "flagged":
        conn.execute("UPDATE triage_results SET status='done', flagged=1, checked=1, correction_text=?, "
                     "reviewed_by='agent (corrected AI reply)', reviewed_at=?, updated_at=? WHERE complaint_id=?",
                     (text, t, t, rv.complaint_id))
    else:
        by = "agent" if row["status"] == "needs" else ("agent (approved AI draft)" if rv.disposition == "approved" else "agent (edited AI draft)")
        conn.execute("UPDATE triage_results SET status='done', final_text=?, reviewed_by=?, reviewed_at=?, updated_at=? WHERE complaint_id=?",
                     (text, by, t, t, rv.complaint_id))
    conn.execute("UPDATE drafts SET status=? WHERE complaint_id=?", (rv.disposition, rv.complaint_id))
    conn.commit()
    return True


def _view(row: sqlite3.Row) -> dict:
    d = json.loads(row["result_json"])
    d.update({"status": row["status"], "final_text": row["final_text"], "reviewed_by": row["reviewed_by"],
              "reviewed_at": row["reviewed_at"], "spot_check": bool(row["spot_check"]), "checked": bool(row["checked"]),
              "flagged": bool(row["flagged"]), "correction_text": row["correction_text"]})
    return d


def list_complaints(conn, status: str | None = None, category: str | None = None) -> list[dict]:
    rows = [_view(r) for r in conn.execute("SELECT * FROM triage_results ORDER BY created_at DESC")]
    return [r for r in rows if (not status or r["status"] == status) and (not category or r["category"] == category)]


def get(conn, complaint_id: str) -> dict | None:
    row = conn.execute("SELECT * FROM triage_results WHERE complaint_id=?", (complaint_id,)).fetchone()
    return _view(row) if row else None


def all_results(conn) -> list[TriageResult]:
    return [TriageResult.model_validate_json(r["result_json"]) for r in conn.execute("SELECT result_json FROM triage_results ORDER BY created_at")]


def log_model_call(conn, rec: dict) -> None:
    conn.execute("INSERT INTO model_calls (complaint_id, stage, model, prompt_version, latency_ms, input_hash, output_hash, error) "
                 "VALUES (?,?,?,?,?,?,?,?)", tuple(rec.get(k) for k in ("complaint_id", "stage", "model", "prompt_version",
                                                                        "latency_ms", "input_hash", "output_hash", "error")))
    conn.commit()


def metrics(conn, manual_seconds: int) -> dict:
    rows = list_complaints(conn)
    times = [r["triage_ms"] for r in rows if r.get("triage_ms")]
    reviews = [dict(r) for r in conn.execute("SELECT disposition FROM reviews")]
    disp = {k: sum(1 for r in reviews if r["disposition"] == k) for k in ("approved", "edited", "rejected", "auto_sent", "checked", "flagged")}
    decided = disp["approved"] + disp["edited"] + disp["rejected"]
    calls = [dict(r) for r in conn.execute("SELECT stage, latency_ms, error FROM model_calls")]
    return {
        "complaints": len(rows),
        "by_status": {s: sum(1 for r in rows if r["status"] == s) for s in ("needs", "review", "auto", "done")},
        "by_category": {c: sum(1 for r in rows if r["category"] == c) for c in sorted({r["category"] for r in rows})},
        "median_triage_ms": round(statistics.median(times), 1) if times else None,
        "manual_triage_seconds": manual_seconds,
        "speedup_vs_manual": round(manual_seconds * 1000 / statistics.median(times)) if times else None,
        "needs_human_rate": round(sum(r["needs_human"] for r in rows) / len(rows), 3) if rows else None,
        "draft_safety_pass_rate": round(sum(r["draft_safety_passed"] for r in rows) / len(rows), 3) if rows else None,
        "llm_draft_share": round(sum(r["draft_generator"] == "llm" for r in rows) / len(rows), 3) if rows else None,
        "reviews": disp,
        "acceptance_rate": round((disp["approved"] + disp["edited"]) / decided, 3) if decided else None,
        "approved_unedited_rate": round(disp["approved"] / decided, 3) if decided else None,
        "incidents": conn.execute("SELECT COUNT(*) FROM clusters").fetchone()[0],
        "llm_calls": len(calls), "llm_errors": sum(1 for c in calls if c["error"]),
    }
