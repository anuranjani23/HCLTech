"""Keyword rules that can only RAISE urgency to High (never lower it), in English, Hinglish and Hindi.
A missed keyword never hides a case the model already flagged."""
from __future__ import annotations

import re

RULES = [
    (r"\b(no|zero)\s+(network|signal|service|internet)\b|no service|emergency calls only", "no-service wording"),
    (r"\b(network|internet|fib(er|re)|broadband|line|wifi)\b.{0,25}\b(down|dead|gone|band|gayab|not working)\b", "service-down wording"),
    (r"\b(outage|los light|red light|dsl light)\b", "outage wording"),
    (r"\b(neighbou?rs?|padosi|society|building|whole|entire|everyone|sabka|sabke|puri|pure|full street)\b", "several users affected"),
    (r"\b(emergency|hospital|urgent|urgently)\b", "urgent wording"),
    (r"नेटवर्क.{0,20}(नहीं|गायब)|इंटरनेट.{0,15}(बंद|नहीं)|बंद है|नो सर्विस", "no-service wording (Hindi)"),
    (r"पड़ोस|मोहल्ले|पूरी (गली|बिल्डिंग)|सबका|सबके", "several users affected (Hindi)"),
    (r"इमरजेंसी|अस्पताल|जरूरी", "urgent wording (Hindi)"),
]
_COMPILED = [(re.compile(rx, re.I), why) for rx, why in RULES]


def raise_urgency(text: str) -> tuple[bool, list[str]]:
    reasons = [why for rx, why in _COMPILED if rx.search(text or "")]
    return bool(reasons), reasons
