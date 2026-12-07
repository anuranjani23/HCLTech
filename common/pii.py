"""PII masking. Runs before anything is stored, logged, trained on or sent to a model (T-07).

Order matters: emails first (they contain digits), then account IDs, then phone numbers,
then long digit runs, then names introduced by common phrases.
"""
from __future__ import annotations

import hashlib
import re

EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
ACCOUNT = re.compile(r"\b(?:AC|ACC|CUST|CRN|CAN)[-\s]?\d{5,12}\b", re.I)
ACCOUNT_LABELLED = re.compile(r"\b(account|a/c|acct|customer id|crn)(\s*(?:id|no\.?|number)?\s*[:#-]?\s*)(\d{6,16})\b", re.I)
PHONE = re.compile(r"(?<!\d)(?:\+?91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}(?!\d)")
LONG_DIGITS = re.compile(r"(?<!\d)\d{11,18}(?!\d)")       # card / txn-like numbers
NAME_INTRO = re.compile(
    r"\b(this is|my name is|i am|i'm|mera naam|मेरा नाम)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)", re.U)

TOKENS = ("[EMAIL]", "[ACCOUNT]", "[PHONE]", "[NUMBER]", "[NAME]")


def mask(text: str) -> str:
    if not text:
        return text
    t = EMAIL.sub("[EMAIL]", text)
    t = ACCOUNT.sub("[ACCOUNT]", t)
    t = ACCOUNT_LABELLED.sub(lambda m: f"{m.group(1)}{m.group(2)}[ACCOUNT]", t)
    t = PHONE.sub("[PHONE]", t)
    t = LONG_DIGITS.sub("[NUMBER]", t)
    t = NAME_INTRO.sub(lambda m: f"{m.group(1)} [NAME]", t)
    return t


def find_pii(text: str) -> list[str]:
    """What mask() would remove; used by validation to prove nothing slipped through."""
    hits = []
    for rx in (EMAIL, ACCOUNT, PHONE, LONG_DIGITS):
        hits += [m.group(0) for m in rx.finditer(text or "")]
    hits += [m.group(2) for m in NAME_INTRO.finditer(text or "")]
    return hits


def hash_ref(ref: str | None) -> str | None:
    """Store only a hash of a customer reference."""
    if not ref:
        return None
    return hashlib.sha256(ref.strip().lower().encode()).hexdigest()[:16]
