"""Is a complaint too vague to act on? Shared by evaluation and the backend gate."""
from __future__ import annotations

import re

SPECIFIC = re.compile(
    r"network|signal|service|data|internet|wifi|fib(er|re)|broadband|call|5g|volte|bill|charge|recharge|pack|validity|"
    r"sim|esim|port|kyc|activat|dnd|spam|roaming|cancel|router|modem|plan|balance|upi|payment|debit|"
    r"नेटवर्क|सिग्नल|इंटरनेट|ब्रॉडबैंड|बिल|रिचार्ज|पैक|सिम|कॉल", re.I)


def is_vague(text: str, ambiguity_prob: float | None = None, threshold: float = 0.5) -> bool:
    words = re.findall(r"\w+", text or "")
    if len(words) <= 3:
        return True
    if ambiguity_prob is not None and ambiguity_prob >= threshold:
        return True
    return len(words) <= 6 and not SPECIFIC.search(text or "")
