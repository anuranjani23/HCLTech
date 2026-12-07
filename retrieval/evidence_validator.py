import re


def _same(a, b):
    return a.casefold() == b.casefold()


def validate_evidence(doc, complaint, as_of, similarity, config):
    if doc.status != "approved":
        return "unapproved", None
    if similarity < config.evidence_min:
        return "low_relevance", None
    known_intent = complaint.intent and complaint.intent != "unclear"
    if not known_intent and similarity < config.unclassified_evidence_min:
        return "low_relevance", None
    for field in ("category", "intent", "operator", "service", "location", "locality"):
        actual, expected = getattr(complaint, field), getattr(doc, field)
        if field == "intent" and not known_intent:
            actual = None
        if actual and expected and not _same(actual, expected):
            return f"incompatible_{field}", None
        if (
            expected
            and not actual
            and (
                field in {"operator", "location", "locality"} and doc.type != "bulletin"
            )
        ):
            return f"missing_{field}", None

    if doc.type == "bulletin":
        if (
            not all(
                getattr(complaint, field) and getattr(doc, field)
                for field in ("operator", "service", "location", "category", "intent")
            )
            or not known_intent
        ):
            return "missing_bulletin_metadata", None
        if not complaint.timestamp or not doc.valid_from:
            return "missing_bulletin_timestamp", None
        status = lifecycle(doc)
        if status in {"expired", "resolved"}:
            return status, None
    if doc.valid_to and doc.valid_to < as_of:
        return "expired", None
    if doc.valid_from and doc.valid_from > as_of:
        return "future", None
    if doc.type != "bulletin":
        return None, None

    if complaint.timestamp > as_of:
        return "complaint_after_evaluation", None
    if complaint.timestamp < doc.valid_from:
        return "predates_bulletin", None
    if doc.valid_to and complaint.timestamp > doc.valid_to:
        return "expired", None
    return None, {
        "incident_status": status,
        "document_valid_at_processing_time": True if doc.valid_to else None,
        "document_applied_at_complaint_time": True if doc.valid_to else None,
        "expiry_unspecified": doc.valid_to is None,
        "applicability": "possible_area_disruption"
        if status != "planned_maintenance"
        else "planned_maintenance",
        "customer_impact_confirmed": False,
    }


def lifecycle(doc):
    explicit = getattr(doc, "incident_status", None) or getattr(
        doc, "lifecycle_status", None
    )
    aliases = {
        "planned": "planned_maintenance",
        "planned maintenance": "planned_maintenance",
        "investigating": "under_investigation",
        "under investigation": "under_investigation",
        "resolved": "resolved",
        "restored": "resolved",
        "closed": "resolved",
        "expired": "expired",
        "active": "reported_active",
    }
    if (
        isinstance(explicit, str)
        and explicit.casefold().strip().replace("_", " ") in aliases
    ):
        return aliases[explicit.casefold().strip().replace("_", " ")]
    text = f"{doc.title} {doc.body}".casefold()
    patterns = {
        "expired": r"\b(?:bulletin has expired|bulletin expired)\b|\(expired\)",
        "resolved": r"\b(?:issue (?:has been |was )?resolved|service (?:has been |was )?restored|incident closed)\b",
        "planned_maintenance": r"\b(?:planned|scheduled) maintenance\b",
        "under_investigation": r"\b(?:under investigation|investigation ongoing|teams are investigating)\b",
    }
    for status, pattern in patterns.items():
        if re.search(pattern, text):
            return status
    return "unknown"
