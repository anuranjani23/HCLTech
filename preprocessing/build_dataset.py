"""Build the processed dataset.

    python -m preprocessing.build_dataset            # B01 + every data/generated/*.jsonl
    python -m preprocessing.build_dataset --use-weak # also add corpus / Comcast weak labels to train

Steps: load -> standardize + mask PII -> validate -> de-duplicate -> split -> duplicate pairs -> write.

Writes to data/processed/:
  complaints.jsonl   every kept row, masked, with its split (the file the backend seeds its DB from)
  train.csv          training rows
  test.csv           held-out generated rows
  seed_test.csv      held-out B01 rows (report these metrics separately)
  dup_pairs.csv      labelled pairs for linking thresholds
  data_report.json   counts, dropped rows, warnings
"""
from __future__ import annotations

import argparse
from collections import Counter

import pandas as pd

from common.io import read_jsonl, write_json, write_jsonl
from common.paths import B01, GENERATED, PROCESSED, SEEDS
from common.text import exact_key
from preprocessing import pairs, split, validate
from preprocessing.clean import standardize

COLUMNS = ["complaint_id", "text_masked", "category", "intent", "urgency", "is_ambiguous", "language", "operator",
           "service", "location", "timestamp", "channel", "incident_group", "source", "origin", "split"]


def load(use_weak: bool) -> list[dict]:
    rows = [standardize(r, "b01") for r in read_jsonl(B01)] if B01.exists() else []
    for f in sorted(GENERATED.glob("*.jsonl")):
        rows += [standardize(r, "generated") for r in read_jsonl(f)]
    if use_weak:
        for f in sorted(SEEDS.glob("*_weak.jsonl")):
            rows += [standardize(r, "weak") for r in read_jsonl(f)]
    return rows


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--use-weak", action="store_true")
    ap.add_argument("--test-share", type=float, default=0.25)
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()

    rows = load(a.use_weak)
    kept, dropped, warn_counts, seen = [], [], Counter(), set()
    for r in rows:
        errors, warnings = validate.check(r)
        warn_counts.update(w.split(" ")[0] + " " + w.split(" ")[1] if w.startswith("missing") else w.split(":")[0] for w in warnings)
        if errors:
            dropped.append({"complaint_id": r["complaint_id"], "errors": errors})
            continue
        key = exact_key(r["text_masked"], r["service"])
        if key in seen:                         # B01 loads first, so it wins over generated copies
            dropped.append({"complaint_id": r["complaint_id"], "errors": ["exact duplicate text"]})
            continue
        seen.add(key)
        kept.append(r)

    split.assign(kept, a.test_share, a.seed)
    dup = pairs.build([r for r in kept if r["origin"] != "weak"], a.seed)

    write_jsonl(PROCESSED / "complaints.jsonl", [{k: r.get(k) for k in COLUMNS} for r in kept])
    df = pd.DataFrame(kept)[COLUMNS]
    for name in ("train", "test", "seed_test"):
        df[df.split == name].to_csv(PROCESSED / f"{name}.csv", index=False)
    pd.DataFrame(dup).to_csv(PROCESSED / "dup_pairs.csv", index=False)

    report = {
        "rows_in": len(rows), "rows_kept": len(kept), "dropped": dropped[:50], "dropped_total": len(dropped),
        "pii_masked_rows": sum(r["had_pii"] for r in kept),
        "by_split": dict(Counter(r["split"] for r in kept)),
        "by_split_category": {s: dict(Counter(r["category"] for r in kept if r["split"] == s)) for s in ("train", "test", "seed_test")},
        "by_language": dict(Counter(r["language"] for r in kept)),
        "by_urgency": dict(Counter(r["urgency"] for r in kept)),
        "ambiguous": sum(r["is_ambiguous"] for r in kept),
        "incident_groups": len({r["incident_group"] for r in kept if r["incident_group"]}),
        "dup_pairs": dict(Counter(p["kind"] for p in dup)),
        "warnings": dict(warn_counts.most_common(15)),
    }
    write_json(PROCESSED / "data_report.json", report)
    print(f"Kept {len(kept)}/{len(rows)} rows ({len(dropped)} dropped), {report['pii_masked_rows']} had PII masked")
    print("split:", report["by_split"])
    for s, c in report["by_split_category"].items():
        print(f"  {s:<9}", c)
    print("languages:", report["by_language"], "| urgency:", report["by_urgency"])
    print("dup pairs:", report["dup_pairs"])
    if dropped:
        print("dropped examples:", dropped[:3])


if __name__ == "__main__":
    main()
