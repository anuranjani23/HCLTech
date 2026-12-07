"""Checks every processed row. Errors drop the row; warnings are only reported."""
from __future__ import annotations

from common.labels import CATEGORIES, NEEDS_REVIEW, UNCLEAR, URGENCY
from common.pii import find_pii


def check(row: dict) -> tuple[list[str], list[str]]:
    errors, warnings = [], []
    if not row["text_masked"] or len(row["text_masked"].split()) < 2:
        errors.append("text too short")
    if row["category"] not in CATEGORIES:
        errors.append(f"unknown category {row['category']!r}")
    if row["urgency"] not in URGENCY + [NEEDS_REVIEW]:
        errors.append(f"unknown urgency {row['urgency']!r}")
    leftover = find_pii(row["text_masked"])
    if leftover:
        errors.append(f"PII left after masking: {leftover}")          # T-07: never let this through
    if row["intent"] != UNCLEAR and row["intent_category"] is None:
        warnings.append(f"intent {row['intent']!r} not in taxonomy")
    elif row["intent_category"] and row["intent_category"] != row["category"]:
        warnings.append(f"intent {row['intent']} belongs to {row['intent_category']}, labelled {row['category']}")
    if row["incident_group"] and not row["timestamp"]:
        warnings.append("incident without timestamp")
    for f in ("service", "location", "timestamp"):
        if not row[f]:
            warnings.append(f"missing {f}")
    return errors, warnings
