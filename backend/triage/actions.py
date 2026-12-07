"""FR-05: next-best action. A lookup over evidence and the gate, never free generation."""
from __future__ import annotations

from backend.triage.gate import GateDecision

ACTIONS = {
    "share_bulletin": "Share the approved outage bulletin (no restoration time)",
    "check_outage": "Check approved outage information and escalate if unconfirmed",
    "troubleshoot": "Share the troubleshooting steps from the cited FAQ",
    "escalate_billing": "Escalate to the billing team (the tool never accesses accounts)",
    "escalate_recharge": "Escalate to the recharge team (the tool never accesses accounts)",
    "route_retention": "Route to the retention team",
    "clarify": "Ask the customer a clarifying question",
    "route_to_human": "Route to a human agent",
}


def next_action(category: str, intent: str | None, g: GateDecision, evidence: list) -> tuple[str, str, str]:
    """Return (action_key, label, reason). The reason names the source that justifies it."""
    bulletin = next((e for e in evidence if e.type == "bulletin"), None)
    faq = next((e for e in evidence if e.type in ("faq", "resolved")), None)
    cite = lambda e: f"{e.source_id}: {e.title}" if e else "no approved evidence"   # noqa: E731

    if g.ambiguous or (g.needs_human and g.clarifying_question and not g.possible_incident and not g.account_dependent):
        key, why = "clarify", g.reason or "Not enough information to act."
    elif bulletin:
        key, why = "share_bulletin", cite(bulletin)
    elif g.possible_incident:
        key, why = "check_outage", (g.reason or "") + (f" Procedure: {cite(faq)}" if faq else "")
    elif g.account_dependent:
        key = "escalate_recharge" if category == "Recharge" else "escalate_billing"
        why = cite(faq)
    elif intent == "cancel_service":
        key, why = "route_retention", cite(faq)
    elif faq:
        key, why = "troubleshoot", cite(faq)
    else:
        key, why = ("route_to_human" if g.urgency == "High" else "clarify"), "No approved evidence available."
    return key, ACTIONS[key], why.strip()
