"""Text normalization shared by training and inference.

The trained TF-IDF pipelines reference normalize() by import path, so modelling and the
backend must both import it from here (never copy it).
"""
from __future__ import annotations

import re
import unicodedata

_MASK = re.compile(r"\[(EMAIL|ACCOUNT|PHONE|NUMBER|NAME)\]")
_NUM = re.compile(r"\d+")
_SPACE = re.compile(r"\s+")


def normalize(text: str) -> str:
    """Lowercase, keep Devanagari, turn mask tokens into words and numbers into '0'."""
    t = unicodedata.normalize("NFC", str(text or ""))
    t = _MASK.sub(lambda m: f" {m.group(1).lower()}tok ", t)
    t = t.lower()
    t = _NUM.sub("0", t)
    return _SPACE.sub(" ", t).strip()


def exact_key(text: str, service: str | None = None) -> str:
    """Key for exact-duplicate detection: normalized text without punctuation + service."""
    t = re.sub(r"[^\w\s]", "", normalize(text))
    return f"{(service or '').lower()}|{_SPACE.sub(' ', t)}"


_DEVANAGARI = re.compile(r"[ऀ-ॿ]")
_HINGLISH = re.compile(r"\b(hai|nahi|nahin|kya|kar|raha|rahi|ho|gaya|mera|mere|kuch|bhi|abhi|tak|se|ka|ki|ke|mein|me|par|aur|bhai|yaar|kab|kyu|kyun)\b", re.I)


def detect_language(text: str) -> str:
    """Cheap language guess: Hindi (Devanagari), Hinglish (romanized Hindi markers) or English."""
    t = text or ""
    if len(_DEVANAGARI.findall(t)) >= 3:
        return "Hindi"
    if len(_HINGLISH.findall(t)) >= 2:
        return "Hinglish"
    return "English"
