"""FR-01: validate, mask, and fill what can be read from the text itself."""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

from backend.triage.schema import ComplaintIn
from common.pii import mask
from common.text import detect_language

IST = timezone(timedelta(hours=5, minutes=30))
OPTIONAL = ["channel", "service", "location", "timestamp"]

OPERATORS = {"Jio": r"\bjio(fiber)?\b|जियो", "Airtel": r"\bairtel\b|एयरटेल", "Vi": r"\b(vi|vodafone|idea)\b|वोडाफोन",
             "BSNL": r"\bbsnl\b|बीएसएनएल"}
SERVICES = {"Fiber": r"\bfib(er|re)\b|xstream|\blos\b|फाइबर", "Broadband": r"broadband|\bdsl\b|landline|ब्रॉडबैंड"}


def detect_operator(text: str) -> str | None:
    hits = [op for op, rx in OPERATORS.items() if re.search(rx, text, re.I)]
    return hits[0] if len(hits) == 1 else None


def normalize_service(service: str | None, text: str) -> str | None:
    s = (service or "").lower()
    if "fib" in s:
        return "Fiber"
    if "broad" in s:
        return "Broadband"
    if s in {"mobile", "mobile data", "calls", "sms", "prepaid", "postpaid", "prepaid mobile", "esim", "new sim", "port-in"}:
        return "Mobile"
    for svc, rx in SERVICES.items():
        if re.search(rx, text, re.I):
            return svc
    return "Mobile" if s or text else None


def intake(c: ComplaintIn) -> dict:
    text = mask(c.text.strip())                             # T-07: nothing downstream sees raw PII
    missing = [f for f in OPTIONAL if getattr(c, f) in (None, "")]
    ts = (c.timestamp or datetime.now(IST))
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=IST)
    return {
        "text": text,
        "language": detect_language(text),
        "operator": c.operator or detect_operator(text),
        "service": normalize_service(c.service, text),
        "location": c.location,
        "channel": c.channel,
        "timestamp": ts,
        "missing_fields": missing,
    }
