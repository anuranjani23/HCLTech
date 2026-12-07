import re
import unicodedata

KNOWN = {
    "category": ("Network", "Billing", "Recharge", "Activation", "Other"),
    "operator": ("Airtel", "Jio", "Vi", "BSNL"),
    "service": ("Mobile", "Fiber", "Broadband"),
}
ALIASES = {
    "operator": {
        "reliance jio": "Jio",
        "vodafone idea": "Vi",
        "bharti airtel": "Airtel",
    },
    "service": {
        "fibre": "Fiber",
        "ftth": "Fiber",
        "mobile data": "Mobile",
        "fixed broadband": "Broadband",
    },
    "location": {
        "bangalore": "Bengaluru",
        "bombay": "Mumbai",
        "calcutta": "Kolkata",
        "madras": "Chennai",
    },
}
PII = (
    re.compile(r"(?i)\b(?:https?://|www\.)\S+"),
    re.compile(r"(?i)\b[\w.+-]+@[\w.-]+\b"),
    re.compile(r"(?<!\w)(?:\+?\d[\s().-]*){7,15}(?![\s().-]*\d)(?<!\s)"),
    re.compile(
        r"\b(?i:my name is|customer name|full name|name)\s*[:=-]?\s+[^\W\d_]+(?:[ \t]+[A-Z][a-z]+){0,2}"
    ),
    re.compile(
        r"(?i)\b(?:my address is|home address|billing address|address\s*:)\s*[^;\n]+"
    ),
    re.compile(
        r"(?i)\b(?:account|a/c|customer|transaction|order|subscriber|phone|mobile|contact)"
        r"(?:\s*(?:id|number|no\.?|ref(?:erence)?))?\s*[:#=-]\s*[\w/-]+"
    ),
    re.compile(
        r"(?i)\b(?:account|a/c|customer|transaction|order|subscriber|phone|mobile|contact)"
        r"\s+(?:id|number|no\.?|ref(?:erence)?)\s+[\w/-]*\d[\w/-]*"
    ),
    re.compile(r"(?i)\b(?:CUST|TXN|ACC|ACCT|SUB|ORD|UPI|UTR)[-_][\w-]*\d[\w-]*\b"),
    re.compile(r"(?i)\b(?:CMP|INC|C-HIST|C-B01)[-_][\w-]*\d[\w-]*\b"),
    re.compile(r"\b(?=[A-Z0-9]{8,}\b)(?=[A-Z0-9]*[A-Z])(?=[A-Z0-9]*\d)[A-Z0-9]+\b"),
)


def clean(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).split())


def mask(value: str) -> str:
    for pattern in PII:
        value = pattern.sub("[REDACTED]", value)
    return value


def normalize(value: str, field: str) -> str:
    value = clean(mask(clean(value)))
    key = value.casefold()
    if field == "intent":
        return re.sub(r"[\s-]+", "_", key)
    if key in ALIASES.get(field, {}):
        return ALIASES[field][key]
    for option in KNOWN.get(field, ()):
        if key == option.casefold():
            return option
    if field in {"location", "locality"}:
        return (
            value.upper()
            if value.isupper() and len(value) <= 4
            else value.title().replace("Hsr ", "HSR ").replace(" Ncr", " NCR")
        )
    return value


def exact_key(value: str) -> str:
    # Retain combining marks for Hindi and ignore redaction tokens as match signals.
    value = clean(value).casefold().replace("[redacted]", " ")
    return " ".join(
        "".join(
            c if unicodedata.category(c)[0] in "LMN" else " " for c in value
        ).split()
    )


def extract_locality(text: str, localities: tuple[str, ...]) -> str | None:
    matches = [
        name
        for name in localities
        if re.search(rf"(?<!\w){re.escape(name)}(?!\w)", text, re.IGNORECASE)
    ]
    return matches[0] if len(matches) == 1 else None
