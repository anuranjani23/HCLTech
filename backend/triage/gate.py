"""FR-07: confidence gate and three-tier status. First matching rule wins (flowchart 3)."""
from __future__ import annotations

from dataclasses import dataclass

from backend.triage import config
from common.labels import OUTAGE_INTENTS
from common.policy import AUTO_SEND_THRESHOLD

ACCOUNT_INTENTS = {"duplicate_charge", "unwanted_vas_charge", "bill_higher_than_plan", "dispute_charge",
                   "upi_recharge_not_reflected", "data_pack_mismatch"}

QUESTIONS = {
    "Network": "Which service has stopped working (calls, mobile data or broadband), since when, and in which area?",
    "Billing": "Which bill month and which charge looks wrong to you?",
    "Recharge": "Which recharge did you make, when, and through which payment app?",
    "Activation": "Is this a new SIM, a port-in, an eSIM or a fiber connection, and when was it started?",
    "Other": "Could you tell us a little more about what you need help with?",
}


@dataclass
class GateDecision:
    needs_human: bool
    reason: str | None
    confidence: float
    urgency: str
    ambiguous: bool
    clarifying_question: str | None
    account_dependent: bool
    possible_incident: bool


def decide(*, category: str, intent: str | None, confidence: float, gap: float, zs_category: str | None,
           urgency: str, urgency_reasons: list[str], evidence: list, related: list, vague: bool = False) -> GateDecision:
    has_bulletin = any(e.type == "bulletin" for e in evidence)
    crowd = any("several users" in r for r in urgency_reasons)
    ambiguous = gap < config.AMBIGUITY_GAP or vague
    # A possible incident: an outage-type complaint with related reports, or any Network complaint saying
    # others are affected. Neighbour reports are a signal, not confirmation (design doc section 3).
    possible_incident = (not vague and not has_bulletin and
                         ((intent in OUTAGE_INTENTS and (bool(related) or crowd)) or (category == "Network" and crowd)))
    account = intent in ACCOUNT_INTENTS and not vague
    conf = confidence
    question = None

    if vague:
        reason = "Too little information to classify or act on."
    elif zs_category and zs_category != category:
        conf = min(conf, config.DISAGREEMENT_CAP)
        reason = f"Classifier says {category}, zero-shot says {zs_category}."
    elif confidence < config.LOW_CONFIDENCE:
        reason = f"Low confidence ({confidence:.2f} < {config.LOW_CONFIDENCE})."
    elif ambiguous:
        reason = f"Ambiguous: top two categories within {config.AMBIGUITY_GAP}."
    elif possible_incident:
        reason = "Possible incident (others affected or related complaints), outage not verified by an approved bulletin."
    elif account:
        reason = "Account-dependent issue: escalate to the relevant team. The tool never accesses accounts."
    elif not evidence and urgency == "High":
        reason = "High urgency with no approved evidence."
    elif not evidence:
        reason = "No approved evidence available."
    else:
        reason = None

    if reason and (conf < config.LOW_CONFIDENCE or ambiguous or (zs_category and zs_category != category) or not evidence):
        question = QUESTIONS.get(category)
    final_urgency = "Needs review" if (possible_incident or ambiguous or conf < config.LOW_CONFIDENCE) else urgency
    return GateDecision(needs_human=reason is not None, reason=reason, confidence=round(conf, 4), urgency=final_urgency,
                        ambiguous=ambiguous or conf < config.LOW_CONFIDENCE, clarifying_question=question,
                        account_dependent=account, possible_incident=possible_incident)


def status(g: GateDecision, safety_passed: bool, evidence: list, location: str | None) -> str:
    """needs -> agent writes it; review -> agent approves the AI draft. ("auto" is decided by the UI's
    auto-send switch, using the same AUTO_SEND_THRESHOLD; the backend never sends anything.)"""
    if g.needs_human or not safety_passed or not evidence:
        return "needs"
    return "review"


def auto_eligible(g: GateDecision, safety_passed: bool, evidence: list, location: str | None) -> bool:
    return (not g.needs_human and safety_passed and bool(evidence) and g.confidence >= AUTO_SEND_THRESHOLD
            and g.urgency != "High" and bool(location))
