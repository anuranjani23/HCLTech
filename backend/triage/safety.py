"""Deterministic draft safety check (FR-06). The prompt asks the LLM to behave; this ENFORCES it.

Blocks: refund/credit/compensation/resolution promises, timelines, currency amounts, any number that
is not in the complaint or the evidence, outage claims without an approved OUT- bulletin, citations of
documents that were not retrieved, and over-long drafts. Every check is reported for the audit trail.
"""
from __future__ import annotations

import re

BANNED = re.compile(r"\b(refund\w*|reimburs\w*|credited|credit (back|note)|compensat\w*|waive\w*|guarantee\w*|"
                    r"resolved|fixed|restored|we have (changed|updated|reset|checked) your)\b|रिफंड|मुआवज", re.I)
TIMELINE = re.compile(r"\b(within|in|by|under)\s+\d+\s*(min\w*|hours?|hrs?|days?|working days?)\b|"
                      r"\b(today|tomorrow|tonight|by evening|shortly|asap)\b|\d+\s*(घंटे|दिन)\s*(में|के अंदर)", re.I)
CURRENCY = re.compile(r"(rs\.?|inr|₹)\s*\d+|\d+\s*(rs|rupees|रुपये)\b", re.I)
OUTAGE = re.compile(r"\b(outage|network (issue|problem|disruption) in your area|maintenance|service disruption)\b|आउटेज", re.I)
NUMBER = re.compile(r"\d+(?:\.\d+)?")
MAX_CHARS = 700


def check(draft: str, complaint: str, evidence_texts: list[str], cited_ids: list[str],
          retrieved_ids: list[str]) -> tuple[bool, list[str]]:
    reasons = []
    if not draft or not draft.strip():
        return False, ["empty draft"]
    if BANNED.search(draft):
        reasons.append("promise or account claim: " + BANNED.search(draft).group(0))
    if TIMELINE.search(draft):
        reasons.append("timeline promise: " + TIMELINE.search(draft).group(0))
    if CURRENCY.search(draft):
        reasons.append("currency amount")
    allowed = set(NUMBER.findall(complaint)) | {n for t in evidence_texts for n in NUMBER.findall(t)} | \
              {n for i in retrieved_ids for n in NUMBER.findall(i)}
    unsupported = [n for n in NUMBER.findall(draft) if n not in allowed]
    if unsupported:
        reasons.append(f"unsupported numbers: {unsupported[:3]}")
    if OUTAGE.search(draft) and not any(i.startswith("OUT-") for i in retrieved_ids):
        reasons.append("outage claim without an approved bulletin")
    bad = [c for c in cited_ids if c not in retrieved_ids]
    if bad:
        reasons.append(f"cites sources that were not retrieved: {bad}")          # T-14
    if len(draft) > MAX_CHARS:
        reasons.append("too long")
    return not reasons, reasons
