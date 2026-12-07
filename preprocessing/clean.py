"""Standardize one raw row into the processed schema. Raw text never leaves this function unmasked."""
from __future__ import annotations

from datetime import datetime

from common.labels import CATEGORIES, INTENT_TO_CATEGORY, NEEDS_REVIEW, UNCLEAR
from common.pii import mask
from common.text import detect_language

URGENCY_MAP = {"high": "High", "critical": "High", "normal": "Normal", "medium": "Normal", "low": "Normal",
               "needs review": NEEDS_REVIEW, "needs_review": NEEDS_REVIEW}
LANG_MAP = {"english": "English", "en": "English", "hinglish": "Hinglish", "hindi": "Hindi", "hi": "Hindi"}


def _title(v):
    return v.strip() if isinstance(v, str) and v.strip() else None


def standardize(row: dict, origin: str) -> dict:
    raw = row.get("text") if row.get("text") else row.get("text_masked", "")
    text_masked = mask(str(raw).strip())

    category = _title(row.get("category"))
    category = next((c for c in CATEGORIES if category and c.lower() == category.lower()), category)
    intent = (_title(row.get("intent")) or UNCLEAR).lower()
    urgency = URGENCY_MAP.get(str(row.get("urgency", "")).strip().lower(), _title(row.get("urgency")))
    ambiguous = bool(row.get("is_ambiguous")) or intent == UNCLEAR or urgency == NEEDS_REVIEW
    language = LANG_MAP.get(str(row.get("language", "")).lower()) or detect_language(text_masked)

    ts = row.get("timestamp")
    try:
        ts = datetime.fromisoformat(ts).isoformat(timespec="seconds") if ts else None
    except ValueError:
        ts = None

    return {
        "complaint_id": row["complaint_id"],
        "text_masked": text_masked,
        "category": category,
        "intent": intent,
        "intent_category": INTENT_TO_CATEGORY.get(intent),   # for consistency checks
        "urgency": urgency,
        "is_ambiguous": ambiguous,
        "language": language,
        "operator": _title(row.get("operator")),
        "service": _title(row.get("service")),
        "location": _title(row.get("location")),
        "timestamp": ts,
        "channel": _title(row.get("channel")),
        "incident_group": _title(row.get("incident_group")),
        "source": row.get("source") or origin,
        "origin": origin,                                     # b01 | generated | weak
        "gen_kind": row.get("gen_kind"),
        "had_pii": text_masked != str(raw).strip(),
    }
