"""Fill the demo database by triaging held-out complaints in time order (so incidents link up).

    python -m backend.app.seed_db                  # B01 seed_test + 60 generated test complaints, no LLM (fast)
    python -m backend.app.seed_db --llm --n 30     # use the LLM for verifier and drafts
    python -m backend.app.seed_db --reset          # start from an empty database

Uses only held-out rows (never training rows), so what the demo shows is not memorized.
"""
from __future__ import annotations

import argparse
import os
import random
from datetime import datetime

from common.io import read_jsonl
from common.paths import PROCESSED


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--n", type=int, default=60, help="generated test complaints to add after B01")
    ap.add_argument("--llm", action="store_true")
    ap.add_argument("--reset", action="store_true")
    ap.add_argument("--no-auto", action="store_true", help="don't apply the auto-send policy to seeded complaints")
    a = ap.parse_args()

    from backend.triage import config
    if a.reset and os.path.exists(config.DB_PATH):
        os.remove(config.DB_PATH)
    if not a.llm:
        config.LLM_BACKEND = "none"

    from backend.app import db
    from backend.triage import retrieval
    from backend.triage.pipeline import Triage
    from backend.triage.schema import ComplaintIn

    conn = db.connect(config.DB_PATH)
    db.init(conn, retrieval.kb()[0])
    rows = read_jsonl(PROCESSED / "complaints.jsonl")
    seed = [r for r in rows if r["split"] == "seed_test"]
    test = [r for r in rows if r["split"] == "test"]
    random.Random(1).shuffle(test)
    picked = sorted(seed + test[: a.n], key=lambda r: r["timestamp"] or "")

    from common.policy import AUTO_SEND_THRESHOLD
    from backend.triage.schema import ReviewIn

    engine = Triage(use_llm=a.llm)
    rng = random.Random(2)
    for r in picked:
        c = ComplaintIn(complaint_id=r["complaint_id"], text=r["text_masked"], channel=r["channel"], service=r["service"],
                        operator=r["operator"], location=r["location"],
                        timestamp=datetime.fromisoformat(r["timestamp"]) if r["timestamp"] else None)
        res = engine.run(c)
        db.save_result(conn, c, res)
        # Same auto-send policy as the UI switch: confident, evidence-backed, safe, nothing risky.
        if (not a.no_auto and not res.needs_human and res.draft_safety_passed and res.evidence and res.location
                and res.confidence >= AUTO_SEND_THRESHOLD and res.urgency not in ("High", "Needs review")):
            db.save_review(conn, ReviewIn(complaint_id=res.complaint_id, disposition="auto_sent", edited_text=res.draft_text, agent_id="ai"))
            if rng.random() < 0.10:                           # random quality spot check
                conn.execute("UPDATE triage_results SET spot_check=1 WHERE complaint_id=?", (res.complaint_id,))
                conn.commit()
    m = db.metrics(conn, config.MANUAL_TRIAGE_SECONDS)
    print(f"Seeded {len(picked)} complaints into {config.DB_PATH}")
    print("status:", m["by_status"], "| incidents:", m["incidents"], "| median ms:", m["median_triage_ms"])


if __name__ == "__main__":
    main()
