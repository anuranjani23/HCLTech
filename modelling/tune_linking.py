"""Tune and evaluate duplicate / incident linking (FR-03).

    python -m modelling.tune_linking                 # TF-IDF char embedder (offline)
    python -m modelling.tune_linking --embedder e5   # needs sentence-transformers + model download

1. Fit the embedder (TF-IDF: on train texts + KB), save it for the backend.
2. On TRAIN pairs, pick t_high (link without the LLM) for >= 95% precision among pairs that pass
   the metadata pre-filter, and t_low (start of the borderline band sent to the LLM verifier).
3. On TEST and SEED_TEST, report pair precision/recall and precision@k / recall@k retrieval,
   with and without the metadata filter, to show the filter is what stops keyword-only matches (T-04).

Writes modelling/artifacts/linking_thresholds.json and embedder_<name>.joblib,
and modelling/reports/linking.json + linking.md.
"""
from __future__ import annotations

import argparse
from datetime import datetime

import numpy as np
import pandas as pd

from common import policy
from common.embed import Embedder, available
from common.io import read_json, read_jsonl, write_json
from common.paths import ARTIFACTS, KB, PROCESSED, REPORTS


def passes_filter(a: dict, b: dict, window_h: float = policy.LINK_WINDOW_HOURS) -> bool:
    """Metadata pre-filter from the design doc: same service, same operator AND same location, within the window.
    (Operator is required because a Jio outage and a Vi outage in the same street are different incidents.)"""
    if a["service"] != b["service"] or a["operator"] != b["operator"] or a["location"] != b["location"]:
        return False
    if not a["timestamp"] or not b["timestamp"]:
        return False
    hours = abs((datetime.fromisoformat(a["timestamp"]) - datetime.fromisoformat(b["timestamp"])).total_seconds()) / 3600
    return hours <= window_h


def pr(y_true, y_pred):
    tp = sum(1 for t, p in zip(y_true, y_pred) if t and p)
    fp = sum(1 for t, p in zip(y_true, y_pred) if not t and p)
    fn = sum(1 for t, p in zip(y_true, y_pred) if t and not p)
    return (round(tp / (tp + fp), 3) if tp + fp else None, round(tp / (tp + fn), 3) if tp + fn else None)


def retrieval(rows: list[dict], vecs: dict, k: int, use_filter: bool) -> dict:
    """For every complaint in an incident group, retrieve top-k earlier/other complaints of the same split."""
    p_at_k, r_at_k = [], []
    for a in rows:
        if not a["incident_group"]:
            continue
        cands = [b for b in rows if b["complaint_id"] != a["complaint_id"] and not b["is_ambiguous"]
                 and (not use_filter or passes_filter(a, b))]
        if not cands:
            p_at_k.append(0.0)
            r_at_k.append(0.0)
            continue
        sims = np.array([float(vecs[a["complaint_id"]] @ vecs[b["complaint_id"]]) for b in cands])
        top = [cands[i] for i in np.argsort(sims)[::-1][:k]]
        relevant = sum(1 for b in rows if b["incident_group"] == a["incident_group"] and b["complaint_id"] != a["complaint_id"])
        hits = sum(1 for b in top if b["incident_group"] == a["incident_group"])
        p_at_k.append(hits / len(top))
        r_at_k.append(hits / relevant if relevant else 0.0)
    return {"precision_at_k": round(float(np.mean(p_at_k)), 3) if p_at_k else None,
            "recall_at_k": round(float(np.mean(r_at_k)), 3) if r_at_k else None, "queries": len(p_at_k), "k": k}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--embedder", default="tfidf", choices=["tfidf", "e5"])
    ap.add_argument("--target-precision", type=float, default=0.95)
    ap.add_argument("--k", type=int, default=3)
    a = ap.parse_args()
    if not available(a.embedder):
        raise SystemExit(f"Embedder {a.embedder!r} not available (pip install sentence-transformers).")

    rows = read_jsonl(PROCESSED / "complaints.jsonl")
    by_id = {r["complaint_id"]: r for r in rows}
    pairs = pd.read_csv(PROCESSED / "dup_pairs.csv")

    emb = Embedder(a.embedder)
    if a.embedder == "tfidf":
        kb_texts = [d["title"] + " " + d["body"] for f in sorted(KB.glob("kb_*.json")) for d in read_json(f)]
        emb.fit([r["text_masked"] for r in rows if r["split"] == "train"] + kb_texts)
    emb.save(ARTIFACTS / f"embedder_{a.embedder}.joblib")
    ids = list(by_id)
    mat = emb.encode([by_id[i]["text_masked"] for i in ids], kind="query")
    vecs = dict(zip(ids, mat))

    pairs["sim"] = [float(vecs[x] @ vecs[y]) for x, y in zip(pairs.id_a, pairs.id_b)]
    pairs["filter_ok"] = [passes_filter(by_id[x], by_id[y]) for x, y in zip(pairs.id_a, pairs.id_b)]

    # ---- tune on train pairs that pass the filter
    tr = pairs[(pairs.split == "train") & pairs.filter_ok]
    grid = np.round(np.arange(0.0, 0.99, 0.01), 2)
    # t_high: link without the LLM. Needs strong text similarity AND the metadata filter.
    t_high = next((t for t in grid if t >= 0.3 and (pr(tr.label, tr.sim >= t)[0] or 0) >= a.target_precision), grid[-1])
    # t_low: lowest similarity that, together with the filter, still has >= 90% precision. Pairs in
    # [t_low, t_high) are "possible" links sent to the LLM verifier. With TF-IDF, cross-language
    # pairs (Hindi vs English about one outage) score low, so the band is wide; e5 narrows it.
    t_low = next((t for t in grid if (pr(tr.label, tr.sim >= t)[0] or 0) >= 0.90), t_high)
    t_low = float(min(max(t_low, 0.05), t_high))   # never link texts with no overlap at all
    defaults = policy.DEFAULT_THRESHOLDS[a.embedder]
    thresholds = {"t_high": float(t_high), "t_low": float(t_low), "evidence_cutoff": defaults["evidence_cutoff"],
                  "tuned_on_pairs": int(len(tr)), "target_precision": a.target_precision}

    path = ARTIFACTS / "linking_thresholds.json"
    allt = read_json(path) if path.exists() else {}
    allt[a.embedder] = thresholds
    write_json(path, allt)

    # ---- evaluate
    report = {"embedder": a.embedder, "thresholds": thresholds, "sets": {}}
    for split_name in ("train", "test", "seed_test"):
        p = pairs[pairs.split == split_name]
        if not len(p):
            continue
        part = [r for r in rows if r["split"] == split_name]
        linked_filter = (p.sim >= t_low) & p.filter_ok      # band + high: linked or sent to verifier
        hard = p[p.kind == "hard_negative"]
        report["sets"][split_name] = {
            "pairs": int(len(p)), "positives": int(p.label.sum()),
            "no_filter_at_t_high": dict(zip(("precision", "recall"), pr(p.label, p.sim >= t_high))),
            "filter_at_t_high": dict(zip(("precision", "recall"), pr(p.label, (p.sim >= t_high) & p.filter_ok))),
            "filter_at_t_low": dict(zip(("precision", "recall"), pr(p.label, linked_filter))),
            "hard_negatives_falsely_linked_no_filter": int(((hard.sim >= t_high)).sum()),
            "hard_negatives_falsely_linked_with_filter": int(((hard.sim >= t_high) & hard.filter_ok).sum()),
            "n_hard_negatives": int(len(hard)),
            "retrieval_with_filter": retrieval(part, vecs, a.k, True),
            "retrieval_no_filter": retrieval(part, vecs, a.k, False),
        }
    write_json(REPORTS / "linking.json", report)

    md = [f"# Duplicate linking ({a.embedder})", "", f"t_high = {t_high} (link, no LLM), t_low = {t_low} (borderline band -> LLM verifier), "
          f"tuned on {len(tr)} train pairs for >= {a.target_precision} precision.", "",
          "| Set | Pairs (pos) | P/R no filter @t_high | P/R with filter @t_high | P/R with filter @t_low | Hard negatives falsely linked (no filter -> filter) | P@k / R@k with filter | P@k / R@k no filter |",
          "|---|---|---|---|---|---|---|---|"]
    for s, r in report["sets"].items():
        f = lambda d: f"{d['precision']} / {d['recall']}"   # noqa: E731
        rw, rn = r["retrieval_with_filter"], r["retrieval_no_filter"]
        md.append(f"| {s} | {r['pairs']} ({r['positives']}) | {f(r['no_filter_at_t_high'])} | {f(r['filter_at_t_high'])} | {f(r['filter_at_t_low'])} | "
                  f"{r['hard_negatives_falsely_linked_no_filter']} -> {r['hard_negatives_falsely_linked_with_filter']} of {r['n_hard_negatives']} | "
                  f"{rw['precision_at_k']} / {rw['recall_at_k']} | {rn['precision_at_k']} / {rn['recall_at_k']} |")
    (REPORTS / "linking.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    print(f"{a.embedder}: t_high={t_high} t_low={t_low} -> {path}")
    for s, r in report["sets"].items():
        print(f"  {s:<9} filter@t_high P/R={r['filter_at_t_high']} | no-filter P/R={r['no_filter_at_t_high']} | "
              f"hard negs linked {r['hard_negatives_falsely_linked_no_filter']}->{r['hard_negatives_falsely_linked_with_filter']} | "
              f"P@{a.k}={r['retrieval_with_filter']['precision_at_k']} R@{a.k}={r['retrieval_with_filter']['recall_at_k']}")


if __name__ == "__main__":
    main()
