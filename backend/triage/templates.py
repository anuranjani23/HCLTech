"""Safe template drafts: used when the LLM is off, fails, or its draft fails safety. Safety first, fluency second.
Each template only states facts present in the cited evidence, so it always passes safety.check()."""
from __future__ import annotations

EN = {
    "share_bulletin": "Thank you for letting us know, and sorry for the trouble. We have an approved notice ({src}) about a service disruption affecting your area, and our teams are working on it. We'll update you when we have more information.",
    "check_outage": "Sorry for the trouble. We've noted that others nearby may be facing a similar issue and have escalated it for checking. We'll update you once we have confirmed information.",
    "troubleshoot": "Sorry for the trouble. From our help guide ({src}): {steps} If the issue continues, reply here and an agent will help further.",
    "escalate_billing": "Thank you for reaching out. We've passed your concern to our billing team, who will review it. We won't make any changes to your account without your request.",
    "escalate_recharge": "Sorry this hasn't reflected yet. We've passed it to our recharge team, who will review the transaction. Please keep your payment reference handy.",
    "route_retention": "Thank you for reaching out. Our team will contact you about your request.",
    "clarify": "Sorry for the trouble. To help quickly, could you tell us: {question}",
    "route_to_human": "Thank you for contacting us. An agent will review your complaint personally.",
}
HI_LATIN = {
    "check_outage": "Asuvidha ke liye khed hai. Humne note kiya hai ki aas-paas ke kuch logon ko bhi yeh samasya ho sakti hai, aur ise jaanch ke liye aage bhej diya hai. Pukki jaankari milte hi hum aapko batayenge.",
    "clarify": "Asuvidha ke liye khed hai. Jaldi madad ke liye, kripya batayein: {question}",
    "route_to_human": "Sampark karne ke liye dhanyavaad. Ek agent aapki shikayat khud dekhega.",
}
HI = {
    "check_outage": "असुविधा के लिए खेद है। हमने नोट किया है कि आस-पास के अन्य लोगों को भी यह समस्या हो सकती है, और इसे जांच के लिए आगे भेज दिया है। पुष्ट जानकारी मिलते ही हम आपको बताएंगे।",
    "clarify": "असुविधा के लिए खेद है। जल्दी मदद के लिए कृपया बताएं: {question}",
    "route_to_human": "संपर्क करने के लिए धन्यवाद। एक एजेंट आपकी शिकायत खुद देखेगा।",
}


def render(action_key: str, language: str, evidence: list, question: str | None) -> tuple[str, list[str]]:
    if action_key == "share_bulletin":
        src_doc = next((e for e in evidence if e.type == "bulletin"), None)
    else:
        src_doc = next((e for e in evidence if e.type != "bulletin" and e.customer_steps), None)
    table = {"Hindi": HI, "Hinglish": HI_LATIN}.get(language, {})
    tpl = table.get(action_key) or EN[action_key]
    if action_key in ("share_bulletin", "troubleshoot") and not src_doc:
        tpl = table.get("route_to_human") or EN["route_to_human"]
    steps = src_doc.customer_steps[:1].upper() + src_doc.customer_steps[1:] if src_doc and src_doc.customer_steps else ""
    if language == "Hinglish":
        question = "kaunsi service kaam nahi kar rahi (call, data, broadband, recharge ya bill), kab se, aur aap kahan hain?"
    elif language == "Hindi":
        question = "कौन सी सेवा काम नहीं कर रही (कॉल, डेटा, ब्रॉडबैंड, रिचार्ज या बिल), कब से, और आप कहाँ हैं?"
    text = tpl.format(src=src_doc.source_id if src_doc else "", steps=steps, question=question or "what's not working and since when?")
    cited = [src_doc.source_id] if src_doc and "{src}" in (table.get(action_key) or EN[action_key]) else []
    return " ".join(text.split()), cited
