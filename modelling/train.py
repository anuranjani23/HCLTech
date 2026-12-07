"""Train the supervised classifier (FR-02).

    python -m modelling.train              # train on data/processed/train.csv
    python -m modelling.train --C 2.0

Three heads share the same feature recipe:
  category  all training rows (5 classes)
  urgency   rows labelled High or Normal ("Needs review" is decided later by the confidence gate)
  intent    rows with a known intent, if every intent has enough examples

Writes modelling/artifacts/classifier.joblib: a plain dict of sklearn pipelines + metadata.
The backend loads exactly this file.
"""
from __future__ import annotations

import argparse
import time

import joblib
import pandas as pd

from common.labels import UNCLEAR, URGENCY
from common.paths import ARTIFACTS, PROCESSED
from modelling.features import make_pipeline

MIN_PER_INTENT = 5


def train(df: pd.DataFrame, C: float, seed: int) -> dict:
    heads = {"category": make_pipeline(C, seed).fit(df.text_masked, df.category)}

    u = df[df.urgency.isin(URGENCY)]
    heads["urgency"] = make_pipeline(C, seed).fit(u.text_masked, u.urgency)

    i = df[df.intent != UNCLEAR]
    counts = i.intent.value_counts()
    i = i[i.intent.isin(counts[counts >= MIN_PER_INTENT].index)]
    heads["intent"] = make_pipeline(C, seed).fit(i.text_masked, i.intent) if i.intent.nunique() > 1 else None

    # Ambiguity detector: "is there enough information to act on?" Confidence alone misses vague text
    # like "its not working", which looks confidently like Network.
    amb = df.is_ambiguous.astype(bool)
    heads["ambiguity"] = make_pipeline(1.0, seed).fit(df.text_masked, amb) if amb.sum() >= 5 else None

    heads["meta"] = {
        "version": f"tfidf-lr-{time.strftime('%Y%m%d-%H%M%S')}", "C": C, "n_train": len(df),
        "categories": list(heads["category"].classes_), "urgency": list(heads["urgency"].classes_),
        "intents": list(heads["intent"].classes_) if heads["intent"] else [],
        "sources": df.source.value_counts().to_dict(),
    }
    return heads


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--C", type=float, default=4.0)
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()
    df = pd.read_csv(PROCESSED / "train.csv")
    t0 = time.perf_counter()
    model = train(df, a.C, a.seed)
    path = ARTIFACTS / "classifier.joblib"
    joblib.dump(model, path)
    print(f"Trained on {len(df)} rows in {time.perf_counter() - t0:.1f}s -> {path}")
    print("version:", model["meta"]["version"], "| intents:", len(model["meta"]["intents"]))


if __name__ == "__main__":
    main()
