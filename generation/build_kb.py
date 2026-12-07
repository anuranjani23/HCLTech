"""Build the approved knowledge base used for evidence retrieval (FR-04).

    python -m generation.build_kb

Writes data/kb/kb_faq.json, kb_bulletins.json and kb_resolved.json. Every document has a
source ID, status and validity window, so retrieval can filter unapproved / expired documents
before scoring (T-15). Bulletins cover only SOME generated incidents on purpose: the rest must be
treated as "possible incident, outage not verified".
"""
from __future__ import annotations

import argparse
from collections import defaultdict

from common.io import read_jsonl, write_json
from common.paths import GENERATED, KB

FAQ = [
    ("FAQ-NET-001", "Network", "no_network", "Mobile", "Several customers report no signal",
     "If several customers in one area report no signal, check approved outage bulletins for that area. If none exists, escalate to the network operations team and tell the customer the issue is being checked. Do not confirm an outage or give a restoration time."),
    ("FAQ-NET-002", "Network", "no_network", "Mobile", "No signal on a single phone",
     "Ask the customer to turn airplane mode on and off, restart the phone, check the SIM is seated, and set network mode to automatic. If there is still no signal, escalate with the device and location details."),
    ("FAQ-NET-003", "Network", "slow_data", "Mobile", "Slow mobile data",
     "Ask the customer to run a speed test, reset APN settings to default, and check whether the daily data limit is exhausted. If speeds stay low at one location, escalate a coverage check."),
    ("FAQ-NET-004", "Network", "call_drops_poor_coverage", "Mobile", "Call drops and weak indoor signal",
     "Suggest Wi-Fi calling if available, set network mode to automatic and restart the phone. Record the location and time of drops and raise a coverage complaint."),
    ("FAQ-NET-005", "Network", "5g_volte_drop", "Mobile", "5G or VoLTE switching and dropped calls",
     "Ask the customer to update the phone software, enable VoLTE in SIM settings and select the preferred network as 5G/4G auto. Escalate if drops continue after these steps."),
    ("FAQ-NET-006", "Network", "fiber_down", "Fiber", "Fiber router shows red LOS light",
     "A red LOS light means the optical signal is not reaching the router. Ask the customer to check the fiber cable is not bent or loose and restart the router once. Do not ask them to open the fiber connector. If LOS stays red, raise a technician visit request."),
    ("FAQ-NET-007", "Network", "broadband_down", "Broadband", "Broadband DSL light off",
     "Ask the customer to check the phone line cable and splitter, then restart the modem. If the DSL light stays off and the landline is also dead, raise a line fault complaint."),
    ("FAQ-BIL-001", "Billing", "duplicate_charge", "Mobile", "Charged twice for one bill",
     "Ask for the two transaction references and dates from the customer's payment app. Escalate to the billing team for verification. Do not promise a refund or a timeline."),
    ("FAQ-BIL-002", "Billing", "unwanted_vas_charge", "Mobile", "Unwanted value-added service charges",
     "Value-added services can be deactivated from the app under My Subscriptions or by sending STOP to the service short code. Escalate charge disputes to the billing team."),
    ("FAQ-BIL-003", "Billing", "bill_higher_than_plan", "Mobile", "Bill higher than plan amount",
     "The itemised bill in the app shows plan rental, usage beyond the plan, taxes and one-time charges. Ask the customer to check the itemised view; escalate if a charge is still unexplained."),
    ("FAQ-BIL-004", "Billing", "dispute_charge", "Mobile", "Raising a bill dispute",
     "A bill dispute is raised by the billing team after reviewing the charge. Collect the bill month, the disputed line item and the reason, then escalate."),
    ("FAQ-RCH-001", "Recharge", "upi_recharge_not_reflected", "Mobile", "Recharge paid but plan not active",
     "Ask for the payment app transaction reference and time. Recharges usually reflect after the payment is confirmed by the bank; if it has not reflected, escalate to the recharge team with the reference. Do not promise a refund or timeline."),
    ("FAQ-RCH-002", "Recharge", "data_pack_mismatch", "Mobile", "Data pack or validity does not match",
     "Ask the customer to check the active packs list in the app. If the pack purchased is missing or shows different benefits, escalate to the recharge team with the pack name and payment reference."),
    ("FAQ-ACT-001", "Activation", "mnp_port_in_stuck", "Mobile", "Port-in request pending or rejected",
     "Check that the UPC code was used before expiry and the details match the old operator's records. A rejected port must be re-submitted with a new UPC. Escalate with the port request ID."),
    ("FAQ-ACT-002", "Activation", "esim_activation_pending", "Mobile", "eSIM activation pending",
     "Ask the customer to keep the phone connected to Wi-Fi, restart it and check that the eSIM profile is enabled in settings. If still pending, escalate for profile re-issue."),
    ("FAQ-ACT-003", "Activation", "kyc_pending", "Mobile", "SIM not active, KYC pending",
     "KYC verification must be completed before activation. Ask the customer to check the store confirmation SMS. If verification was done and the SIM is still inactive, escalate with the store details."),
    ("FAQ-ACT-004", "Activation", "fiber_activation_pending", "Fiber", "New fiber connection not activated",
     "If the router shows not registered after installation, the connection must be activated by the provisioning team. Escalate with the installation date and router serial."),
    ("FAQ-OTH-001", "Other", "cancel_service", "Mobile", "Cancelling a connection",
     "Explain that cancellation requests are handled by the retention team, who confirm any dues and the closure date. Route the request; do not close the account from this tool."),
    ("FAQ-OTH-002", "Other", "spam_calls_dnd", "Mobile", "Spam calls despite DND",
     "DND preferences can be checked in the app. Customers can report spam numbers through the app or by SMS to 1909. Collect the spam numbers and escalate a complaint."),
    ("FAQ-OTH-003", "Other", "intl_roaming_query", "Mobile", "International roaming packs",
     "International roaming packs are listed in the app under Roaming. The customer must activate IR before travel. Share the app path; do not quote prices from memory."),
]

RESOLVED = [
    ("RES-001", "Network", "fiber_down", "Fiber", "Red LOS light after cable bend",
     "Customer reported red LOS light. Cable behind the cupboard was bent; after straightening and a router restart the light turned green."),
    ("RES-002", "Recharge", "upi_recharge_not_reflected", "Mobile", "UPI recharge reflected after escalation",
     "Recharge debited but not active. Escalated with the transaction reference; the recharge team applied the plan after verification."),
    ("RES-003", "Activation", "esim_activation_pending", "Mobile", "eSIM profile re-issued",
     "eSIM stuck on pending for 3 days. Profile was re-issued by the activation team and worked after a phone restart."),
    ("RES-004", "Billing", "unwanted_vas_charge", "Mobile", "Caller tune deactivated",
     "Customer charged daily for a caller tune. Service was deactivated from My Subscriptions and the dispute was passed to billing."),
    ("RES-005", "Network", "5g_volte_drop", "Mobile", "VoLTE drops fixed by software update",
     "Calls dropping on 5G. Phone software update and enabling VoLTE in SIM settings resolved it."),
    ("RES-006", "Activation", "mnp_port_in_stuck", "Mobile", "Port rejected for expired UPC",
     "Port-in rejected because the UPC code had expired. A new UPC was generated and the port completed."),
]


def bulletins(share: float, valid_from: str) -> list[dict]:
    """Approved outage bulletins for some generated incidents, plus one expired bulletin (T-15)."""
    rows = []
    for f in sorted(GENERATED.glob("synthetic_*.jsonl")):
        rows += read_jsonl(f)
    groups = defaultdict(list)
    for r in rows:
        if r.get("incident_group"):
            groups[r["incident_group"]].append(r)
    out = []
    for i, (gid, members) in enumerate(sorted(groups.items())):
        if i % round(1 / share) != 0:
            continue                       # leave the rest unconfirmed on purpose
        m = sorted(members, key=lambda x: x["timestamp"])[0]
        out.append({
            "source_id": f"OUT-{len(out) + 1:03d}", "type": "bulletin", "status": "approved",
            "title": f"{m['operator']} {m['service'].lower()} service disruption in {m['location']}",
            "body": (f"Approved bulletin: {m['operator']} {m['service'].lower()} services in parts of {m['location']} are affected. "
                     "Engineering teams are working on it. Do not share a restoration time with customers."),
            "category": "Network", "intent": m["intent"], "operator": m["operator"], "service": m["service"],
            "location": m["location"], "valid_from": m["timestamp"], "valid_to": None, "linked_incident": gid,
        })
    # Demo bulletin for the B01 Bengaluru fiber incident (INC-B01-02), so the demo can show a confirmed outage.
    out.append({
        "source_id": "OUT-DEMO-001", "type": "bulletin", "status": "approved",
        "title": "Airtel fiber service disruption in Bengaluru",
        "body": "Approved bulletin: Airtel fiber services in parts of Bengaluru (including HSR Layout) are affected. "
                "Engineering teams are working on it. Do not share a restoration time with customers.",
        "category": "Network", "intent": "fiber_down", "operator": "Airtel", "service": "Fiber", "location": "Bengaluru",
        "valid_from": "2026-12-05T08:30:00+05:30", "valid_to": "2026-12-05T23:59:00+05:30", "linked_incident": "INC-B01-02",
    })
    out.append({
        "source_id": "OUT-EXP-001", "type": "bulletin", "status": "approved",
        "title": "Jio mobile service disruption in Mumbai (expired)",
        "body": "Old bulletin: Jio mobile services in parts of Mumbai were affected. This bulletin has expired.",
        "category": "Network", "intent": "no_network", "operator": "Jio", "service": "Mobile", "location": "Mumbai",
        "valid_from": "2026-10-01T00:00:00+05:30", "valid_to": "2026-10-02T00:00:00+05:30", "linked_incident": None,
    })
    out.append({
        "source_id": "OUT-DRAFT-001", "type": "bulletin", "status": "draft",
        "title": "Unapproved draft bulletin", "body": "Draft only, must never be used as evidence.",
        "category": "Network", "intent": "no_network", "operator": "Airtel", "service": "Mobile", "location": "Delhi NCR",
        "valid_from": valid_from, "valid_to": None, "linked_incident": None,
    })
    return out


# Customer-facing wording for FAQs whose fix the customer can try themselves (used in drafts).
CUSTOMER_STEPS = {
    "FAQ-NET-002": "turn airplane mode on and off, restart your phone, and set the network mode to automatic.",
    "FAQ-NET-003": "reset your APN settings to default, restart your phone, and run a speed test in the app.",
    "FAQ-NET-004": "set the network mode to automatic, restart your phone, and try Wi-Fi calling if your phone supports it.",
    "FAQ-NET-005": "update your phone software, turn on VoLTE in SIM settings, and set the preferred network to 5G/4G auto.",
    "FAQ-NET-006": "check that the fiber cable to the router is not bent or loose, then restart the router once. Please don't open the fiber connector.",
    "FAQ-NET-007": "check the phone line cable and splitter, then restart the modem.",
    "FAQ-BIL-002": "you can turn off value-added services in the app under My Subscriptions.",
    "FAQ-BIL-003": "the itemised bill in the app shows the plan rental, extra usage, taxes and one-time charges.",
    "FAQ-ACT-002": "keep your phone on Wi-Fi, restart it, and check that the eSIM profile is enabled in settings.",
    "FAQ-OTH-002": "you can report spam numbers in the app or by SMS to 1909.",
    "FAQ-OTH-003": "international roaming packs are listed in the app under Roaming; please activate one before you travel.",
}


def doc(row, typ, valid_from):
    sid, cat, intent, svc, title, body = row
    return {"source_id": sid, "type": typ, "status": "approved", "title": title, "body": body, "category": cat,
            "intent": intent, "operator": None, "service": svc, "location": None, "valid_from": valid_from, "valid_to": None,
            "customer_steps": CUSTOMER_STEPS.get(sid, "")}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--bulletin-share", type=float, default=0.34, help="share of generated incidents that get a bulletin")
    ap.add_argument("--valid-from", default="2026-01-01T00:00:00+05:30")
    a = ap.parse_args()
    faq = [doc(r, "faq", a.valid_from) for r in FAQ]
    res = [doc(r, "resolved", a.valid_from) for r in RESOLVED]
    bul = bulletins(a.bulletin_share, a.valid_from)
    write_json(KB / "kb_faq.json", faq)
    write_json(KB / "kb_resolved.json", res)
    write_json(KB / "kb_bulletins.json", bul)
    print(f"KB: {len(faq)} FAQ, {len(bul)} bulletins (incl. 1 expired, 1 draft), {len(res)} resolved -> {KB}")


if __name__ == "__main__":
    main()
