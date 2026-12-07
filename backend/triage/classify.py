"""FR-02: category, intent and urgency with confidence, plus the zero-shot second opinion."""
from __future__ import annotations

import numpy as np

from backend.triage import config, models
from common.labels import CATEGORY_DESCRIPTIONS
from common.urgency_rules import raise_urgency
from common.vague import is_vague
from modelling.features import top_terms


def supervised(text: str) -> dict:
    m = models.classifier()
    if m is None:
        raise RuntimeError("classifier unavailable")
    probs = m["category"].predict_proba([text])[0]
    classes = list(m["category"].classes_)
    order = np.argsort(probs)[::-1]
    category = classes[order[0]]
    u_model = m["urgency"].predict([text])[0]
    raised, reasons = raise_urgency(text)
    amb_prob = None
    if m.get("ambiguity") is not None:
        amb_prob = float(m["ambiguity"].predict_proba([text])[0][list(m["ambiguity"].classes_).index(True)])
    intent = None
    if m.get("intent") is not None:
        ip = m["intent"].predict_proba([text])[0]
        intent = str(m["intent"].classes_[int(np.argmax(ip))])
    return {
        "category": category,
        "confidence": float(probs[order[0]]),
        "gap": float(probs[order[0]] - probs[order[1]]),
        "probs": {c: round(float(p), 4) for c, p in zip(classes, probs)},
        "top2": [classes[i] for i in order[:2]],
        "urgency": "High" if raised else str(u_model),
        "urgency_reasons": reasons,
        "intent": intent,
        "vague": is_vague(text, amb_prob),
        "ambiguity_prob": amb_prob,
        "top_terms": top_terms(m["category"], text, category),
        "model_version": m["meta"]["version"],
    }


def zero_shot(text: str, language: str) -> tuple[str, float] | None:
    name = config.ZEROSHOT_MODEL_MULTI if language in ("Hindi", "Hinglish") else config.ZEROSHOT_MODEL_EN
    pipe = models.zeroshot(name)
    if pipe is None:
        return None
    desc = list(CATEGORY_DESCRIPTIONS.values())
    out = pipe(text, candidate_labels=desc, hypothesis_template="This complaint is about {}.")
    best = out["labels"][0]
    category = next(c for c, d in CATEGORY_DESCRIPTIONS.items() if d == best)
    return category, float(out["scores"][0])
