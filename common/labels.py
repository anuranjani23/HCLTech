"""Label taxonomy. Matches synthetic_complaints_B01.jsonl."""

CATEGORIES = ["Network", "Billing", "Recharge", "Activation", "Other"]

# Urgency as labelled in the data. "Needs review" means "unconfirmed / unclear":
# the model is trained on High vs Normal, and the confidence gate decides "Needs review".
URGENCY = ["Normal", "High"]
NEEDS_REVIEW = "Needs review"

INTENTS = {
    "Network": ["no_network", "fiber_down", "broadband_down", "call_drops_poor_coverage", "5g_volte_drop", "slow_data"],
    "Billing": ["duplicate_charge", "unwanted_vas_charge", "bill_higher_than_plan", "dispute_charge"],
    "Recharge": ["upi_recharge_not_reflected", "data_pack_mismatch"],
    "Activation": ["mnp_port_in_stuck", "esim_activation_pending", "kyc_pending", "fiber_activation_pending"],
    "Other": ["cancel_service", "spam_calls_dnd", "intl_roaming_query"],
}
UNCLEAR = "unclear"
INTENT_TO_CATEGORY = {i: c for c, lst in INTENTS.items() for i in lst}

# Intents that describe a service going down for many people at once.
OUTAGE_INTENTS = {"no_network", "fiber_down", "broadband_down"}

OPERATORS = ["Jio", "Airtel", "Vi", "BSNL"]
SERVICES = ["Mobile", "Fiber", "Broadband"]
CHANNELS = ["App", "Chat", "Call", "Email"]
LANGUAGES = ["English", "Hinglish", "Hindi"]

# Plain-language descriptions used by the zero-shot model (backend) as hypotheses.
CATEGORY_DESCRIPTIONS = {
    "Network": "no signal, calls dropping, mobile data, broadband or fiber internet not working or slow",
    "Billing": "wrong bill amount, extra or duplicate charges, unwanted value-added service charges, bill dispute",
    "Recharge": "recharge or top-up paid but plan, data pack or validity not received",
    "Activation": "new SIM, eSIM, number port, KYC or fiber connection not activated",
    "Other": "a request unrelated to network, billing, recharge or activation, like cancelling, spam calls or roaming",
}

REQUIRED_FIELDS = ["complaint_id", "text_masked", "category", "intent", "urgency"]
OPTIONAL_FIELDS = ["operator", "language", "service", "location", "timestamp", "channel",
                   "incident_group", "is_ambiguous", "source"]
