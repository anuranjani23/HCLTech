"""Run the whole data -> model -> backend chain in order. Takes under a minute on a laptop.

    python run_all.py                 # everything
    python run_all.py --from train    # start at a later step
    python run_all.py --use-weak      # also train on weakly labelled corpus sentences

Steps:
  generate   generation.generate_synthetic   data/raw (seeds) -> data/generated/synthetic_G01.jsonl
  kb         generation.build_kb             -> data/kb/*.json
  mine       generation.mine_corpus          data/raw/telecom_corpus_supplimental.csv -> data/seeds/corpus_weak.jsonl
  preprocess preprocessing.build_dataset     -> data/processed/{complaints.jsonl, train/test/seed_test.csv, dup_pairs.csv}
  train      modelling.train                 -> modelling/artifacts/classifier.joblib
  evaluate   modelling.evaluate              -> modelling/reports/metrics.{json,md}
  link       modelling.tune_linking          -> modelling/artifacts/{linking_thresholds.json, embedder_tfidf.joblib}
  rag        retrieval ingest                -> storage/chroma (RAG index: history + KB; needs chromadb, e5)
  seed       backend.app.seed_db --reset     -> backend/triage.db (demo data for the UI)
  test       pytest backend/tests tests
"""
from __future__ import annotations

import argparse
import subprocess
import sys

STEPS = [
    ("generate", [sys.executable, "-m", "generation.generate_synthetic", "--batch", "G01", "--seed", "7"]),
    ("kb", [sys.executable, "-m", "generation.build_kb"]),
    ("mine", [sys.executable, "-m", "generation.mine_corpus"]),
    ("preprocess", [sys.executable, "-m", "preprocessing.build_dataset"]),
    ("train", [sys.executable, "-m", "modelling.train"]),
    ("evaluate", [sys.executable, "-m", "modelling.evaluate"]),
    ("link", [sys.executable, "-m", "modelling.tune_linking"]),
    ("rag", [sys.executable, "-m", "retrieval", "ingest"]),          # skipped if the RAG packages aren't installed
    ("seed", [sys.executable, "-m", "backend.app.seed_db", "--reset"]),
    ("test", [sys.executable, "-m", "pytest", "backend/tests", "tests", "-q"]),
]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--from", dest="start", default="generate", choices=[s for s, _ in STEPS])
    ap.add_argument("--use-weak", action="store_true")
    a = ap.parse_args()
    started = False
    for name, cmd in STEPS:
        started = started or name == a.start
        if not started:
            continue
        if name == "rag":
            import importlib.util
            if not all(importlib.util.find_spec(m) for m in ("chromadb", "rank_bm25", "sentence_transformers")):
                print("\n=== rag: skipped (pip install chromadb sentence-transformers rank-bm25 to enable)")
                continue
        if name == "preprocess" and a.use_weak:
            cmd = cmd + ["--use-weak"]
        print(f"\n=== {name}: {' '.join(cmd[1:])}", flush=True)
        if subprocess.run(cmd).returncode != 0:
            sys.exit(f"Step '{name}' failed.")
    print("\nAll steps done. Start the API:  uvicorn backend.app.main:app --reload --port 8000")


if __name__ == "__main__":
    main()
