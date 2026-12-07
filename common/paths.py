"""Every folder in one place, so scripts never hard-code paths."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

DATA = ROOT / "data"
RAW = DATA / "raw"                 # files you were given (B01, corpus CSV, optional Comcast CSV)
SEEDS = DATA / "seeds"             # seed phrases mined from raw data
GENERATED = DATA / "generated"     # synthetic batches written by generation/
PROCESSED = DATA / "processed"     # cleaned, masked, split data written by preprocessing/
KB = DATA / "kb"                   # approved knowledge base (FAQ, bulletins, resolved)

ARTIFACTS = ROOT / "modelling" / "artifacts"   # trained models + metrics + thresholds
REPORTS = ROOT / "modelling" / "reports"

B01 = RAW / "synthetic_complaints_B01.jsonl"
CORPUS = RAW / "telecom_corpus_supplimental.csv"
COMCAST = RAW / "Comcast_telecom_complaints_data.csv"   # optional, from Kaggle

for p in (RAW, SEEDS, GENERATED, PROCESSED, KB, ARTIFACTS, REPORTS):
    p.mkdir(parents=True, exist_ok=True)
