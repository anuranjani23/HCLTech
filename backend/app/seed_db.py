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

    engine = Triage(use_llm=a.llm)
    for r in picked:
        c = ComplaintIn(complaint_id=r["complaint_id"], text=r["text_masked"], channel=r["channel"], service=r["service"],
                        operator=r["operator"], location=r["location"],
                        timestamp=datetime.fromisoformat(r["timestamp"]) if r["timestamp"] else None)
        db.save_result(conn, c, engine.run(c))
    m = db.metrics(conn, config.MANUAL_TRIAGE_SECONDS)
    print(f"Seeded {len(picked)} complaints into {config.DB_PATH}")
    print("status:", m["by_status"], "| incidents:", m["incidents"], "| median ms:", m["median_triage_ms"])


if __name__ == "__main__":
    main()
