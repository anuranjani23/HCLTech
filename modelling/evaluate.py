"""Evaluate the classifier against baselines (FR-02, FR-07, FR-09).

    python -m modelling.evaluate

Reports, for the generated test set AND the B01 seed test set separately:
  * category: accuracy, macro-F1, per-class precision/recall/F1, confusion matrix
  * baselines: majority class and a keyword-rules classifier (a stand-in for manual triage rules)
  * urgency: accuracy and recall on High (missing a critical case is the costly error)
  * intent accuracy
  * gate: how many real errors and ambiguous complaints the confidence gate sends to a human
  * accuracy per language, latency per complaint, and example errors

Writes modelling/reports/metrics.json and metrics.md (paste the .md into eval/report.md).
"""
from __future__ import annotations

import re
import time
from collections import Counter

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score

from common import policy
from common.io import write_json
from common.labels import CATEGORIES, URGENCY
from common.paths import ARTIFACTS, PROCESSED, REPORTS
from common.urgency_rules import raise_urgency
from common.vague import is_vague

KEYWORDS = {
    "Network": r"network|signal|no service|call drop|calls? (cut|drop)|slow|speed|internet|wifi|fib(er|re)|broadband|5g|volte|coverage|नेटवर्क|सिग्नल|इंटरनेट|ब्रॉडबैंड",
    "Billing": r"\bbill|charge|charged|dispute|late fee|deduct\w* daily|बिल|चार्ज",
    "Recharge": r"recharge|top.?up|pack|validity|booster|रिचार्ज|पैक|वैलिडिटी",
    "Activation": r"activat|port|mnp|upc|kyc|esim|new sim|install|एक्टिव|पोर्ट|केवाईसी|चालू नहीं",
    "Other": r"cancel|dnd|spam|roaming|band karwana|बंद करवाना|रोमिंग",
}


def keyword_baseline(text: str) -> str:
    scores = {c: len(re.findall(rx, text, re.I)) for c, rx in KEYWORDS.items()}
    best = max(scores, key=scores.get)
    return best if scores[best] > 0 else "Other"


def predict(model: dict, texts: list[str]) -> list[dict]:
    out = []
    for t in texts:
        t0 = time.perf_counter()
        p = model["category"].predict_proba([t])[0]
        classes = model["category"].classes_
        order = np.argsort(p)[::-1]
        u_model = model["urgency"].predict([t])[0]
        raised, _ = raise_urgency(t)
        urgency = "High" if raised else u_model
        intent = model["intent"].predict([t])[0] if model.get("intent") else None
        conf, gap = float(p[order[0]]), float(p[order[0]] - p[order[1]])
        amb = model.get("ambiguity")
        amb_prob = float(amb.predict_proba([t])[0][list(amb.classes_).index(True)]) if amb is not None else None
        out.append({"category": classes[order[0]], "confidence": conf, "gap": gap, "urgency": urgency, "intent": intent,
                    "flagged": conf < policy.LOW_CONFIDENCE or gap < policy.AMBIGUITY_GAP or is_vague(t, amb_prob),
                    "ms": (time.perf_counter() - t0) * 1000})
    return out


def evaluate_split(model: dict, df: pd.DataFrame, majority: str) -> dict:
    preds = predict(model, df.text_masked.tolist())
    y, p = df.category.tolist(), [x["category"] for x in preds]
    kw = [keyword_baseline(t) for t in df.text_masked]
    wrong = [a != b for a, b in zip(y, p)]
    flagged = [x["flagged"] for x in preds]
    amb = df.is_ambiguous.astype(bool).tolist()

    u_mask = df.urgency.isin(URGENCY).tolist()
    yu = [u for u, m in zip(df.urgency, u_mask) if m]
    pu = [x["urgency"] for x, m in zip(preds, u_mask) if m]
    high = [(a, b) for a, b in zip(yu, pu) if a == "High"]

    known = (df.intent != "unclear").tolist()
    intent_acc = np.mean([x["intent"] == t for x, t, k in zip(preds, df.intent, known) if k]) if any(known) else None

    by_lang = {}
    for lang in sorted(df.language.unique()):
        idx = [i for i, l in enumerate(df.language) if l == lang]
        by_lang[lang] = {"n": len(idx), "accuracy": round(float(np.mean([not wrong[i] for i in idx])), 3)}

    errors = [{"id": cid, "text": t[:140], "true": a, "pred": b["category"], "confidence": round(b["confidence"], 2),
               "flagged_for_human": b["flagged"]}
              for cid, t, a, b in zip(df.complaint_id, df.text_masked, y, preds) if a != b["category"]]

    return {
        "n": len(df),
        "category": {
            "accuracy": round(accuracy_score(y, p), 3), "macro_f1": round(f1_score(y, p, average="macro", labels=CATEGORIES, zero_division=0), 3),
            "report": classification_report(y, p, labels=CATEGORIES, output_dict=True, zero_division=0),
            "confusion": {"labels": CATEGORIES, "matrix": confusion_matrix(y, p, labels=CATEGORIES).tolist()},
        },
        "baselines": {
            "majority": {"accuracy": round(np.mean([t == majority for t in y]), 3),
                         "macro_f1": round(f1_score(y, [majority] * len(y), average="macro", labels=CATEGORIES, zero_division=0), 3)},
            "keyword_rules": {"accuracy": round(accuracy_score(y, kw), 3),
                              "macro_f1": round(f1_score(y, kw, average="macro", labels=CATEGORIES, zero_division=0), 3)},
        },
        "urgency": {"n": len(yu), "accuracy": round(accuracy_score(yu, pu), 3) if yu else None,
                    "high_recall": round(np.mean([a == b for a, b in high]), 3) if high else None, "n_high": len(high)},
        "intent_accuracy": None if intent_acc is None else round(float(intent_acc), 3),
        "gate": {
            "flag_rate": round(float(np.mean(flagged)), 3),
            "errors": sum(wrong), "errors_flagged": sum(f and w for f, w in zip(flagged, wrong)),
            "ambiguous": sum(amb), "ambiguous_flagged": sum(f and a for f, a in zip(flagged, amb)),
            "accuracy_when_not_flagged": round(float(np.mean([not w for w, f in zip(wrong, flagged) if not f])), 3) if not all(flagged) else None,
        },
        "by_language": by_lang,
        "latency_ms_median": round(float(np.median([x["ms"] for x in preds])), 2),
        "errors": errors[:8],
    }


def to_markdown(res: dict) -> str:
    lines = ["# Classification results", ""]
    lines += ["| Set | n | Majority acc | Keyword rules acc / F1 | TF-IDF + LR acc / macro-F1 | Urgency acc | High recall | Intent acc | Gate flag rate | Errors sent to human |",
              "|---|---|---|---|---|---|---|---|---|---|"]
    for name, r in res["sets"].items():
        b, c, u, g = r["baselines"], r["category"], r["urgency"], r["gate"]
        lines.append(f"| {name} | {r['n']} | {b['majority']['accuracy']} | {b['keyword_rules']['accuracy']} / {b['keyword_rules']['macro_f1']} | "
                     f"**{c['accuracy']} / {c['macro_f1']}** | {u['accuracy']} | {u['high_recall']} ({u['n_high']}) | {r['intent_accuracy']} | "
                     f"{g['flag_rate']} | {g['errors_flagged']}/{g['errors']} |")
    for name, r in res["sets"].items():
        lines += ["", f"## {name}: per class", "", "| Class | Precision | Recall | F1 | Support |", "|---|---|---|---|---|"]
        for cat in CATEGORIES:
            m = r["category"]["report"].get(cat, {})
            lines.append(f"| {cat} | {m.get('precision', 0):.2f} | {m.get('recall', 0):.2f} | {m.get('f1-score', 0):.2f} | {int(m.get('support', 0))} |")
        lines += ["", "Confusion matrix (rows = true, columns = predicted: " + ", ".join(CATEGORIES) + ")", "```"]
        for cat, row in zip(CATEGORIES, r["category"]["confusion"]["matrix"]):
            lines.append(f"{cat:<11} {row}")
        lines += ["```", "", "By language: " + ", ".join(f"{k} {v['accuracy']} (n={v['n']})" for k, v in r["by_language"].items())]
        lines += ["", "Example errors:", ""] + [f"- `{e['id']}` true **{e['true']}**, predicted {e['pred']} "
                                                f"({e['confidence']}, {'flagged' if e['flagged_for_human'] else 'NOT flagged'}): {e['text']}" for e in r["errors"][:5]]
    return "\n".join(lines) + "\n"


def main() -> None:
    model = joblib.load(ARTIFACTS / "classifier.joblib")
    train = pd.read_csv(PROCESSED / "train.csv")
    majority = Counter(train.category).most_common(1)[0][0]
    res = {"model": model["meta"], "policy": {"low_confidence": policy.LOW_CONFIDENCE, "ambiguity_gap": policy.AMBIGUITY_GAP}, "sets": {}}
    for name in ("test", "seed_test"):
        path = PROCESSED / f"{name}.csv"
        if path.exists():
            df = pd.read_csv(path)
            if len(df):
                res["sets"][name] = evaluate_split(model, df, majority)
    write_json(REPORTS / "metrics.json", res)
    (REPORTS / "metrics.md").write_text(to_markdown(res), encoding="utf-8")
    for name, r in res["sets"].items():
        c, g = r["category"], r["gate"]
        print(f"{name:<9} n={r['n']:<4} acc={c['accuracy']} macroF1={c['macro_f1']} | keyword acc={r['baselines']['keyword_rules']['accuracy']} "
              f"| urgency acc={r['urgency']['accuracy']} highRecall={r['urgency']['high_recall']} | intent acc={r['intent_accuracy']} "
              f"| gate caught {g['errors_flagged']}/{g['errors']} errors, {g['ambiguous_flagged']}/{g['ambiguous']} ambiguous")
    print(f"-> {REPORTS / 'metrics.md'}")


if __name__ == "__main__":
    main()
