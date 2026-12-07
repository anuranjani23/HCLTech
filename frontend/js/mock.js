/* Demo data and a demo triage engine, used when the API is not running.
 * The shapes match triage/schema.py TriageResult plus status fields, so the
 * UI code is identical in demo and live mode. Owner: P5. */
TR.mock = (() => {
  const minsAgo = (m) => new Date(Date.now() - m * 60000).toISOString();

  const KB = {
    "FAQ-NET-001": ["faq", "Approved escalation procedure for multiple connectivity complaints."],
    "FAQ-NET-002": ["faq", "Mobile data troubleshooting: airplane mode, APN reset, restart."],
    "FAQ-NET-003": ["faq", "Slow broadband: router restart and in-app speed check."],
    "FAQ-NET-004": ["faq", "Call drops: network mode and SIM reseat steps."],
    "FAQ-BIL-004": ["faq", "How to read itemised charges on your bill."],
    "FAQ-BIL-006": ["faq", "Payment made but bill not updated: posting takes one billing cycle."],
    "FAQ-RCH-002": ["faq", "Failed recharge: escalate to the recharge team with the transaction reference."],
    "FAQ-RCH-003": ["faq", "Pack not active: check pack status in the app, then escalate."],
    "FAQ-ACT-001": ["faq", "New SIM activation checks and expected verification steps."],
    "FAQ-ACT-003": ["faq", "eSIM activation troubleshooting steps."],
    "FAQ-GEN-002": ["faq", "Updating contact details and plans in the app."],
    "OUT-003": ["bulletin", "Approved bulletin: planned maintenance, Jaipur broadband, 02:00-04:00."],
  };
  const ev = (id, score) => ({ source_id: id, type: KB[id][0], score, snippet: KB[id][1] });

  const SEED = [
    { complaint_id: "CMP-1042", text_masked: "My mobile data has stopped working since morning. My neighbours are facing the same problem.", service: "Mobile data", location: "Jodhpur", channel: "app", created_at: minsAgo(38), category: "Network", confidence: 0.94, zs_category: "Network", agreement: true, urgency: "Needs review", top_terms: ["mobile data", "stopped working", "neighbours"], needs_human: true, needs_human_reason: "Possible incident. Outage not verified.", related: [{ complaint_id: "CMP-1031", similarity: 0.91, link_type: "likely" }, { complaint_id: "CMP-1036", similarity: 0.86, link_type: "related", verifier_verdict: "yes" }], cluster_id: "INC-008", evidence: [ev("FAQ-NET-001", 0.89)], suggested_action: "Check approved outage information and escalate if unconfirmed", action_reason: "3 related reports in Jodhpur within 24 h, no approved bulletin", draft_text: "Sorry your mobile data has stopped working. We've noted that others nearby have reported a similar issue and have escalated it for checking. We'll update you once we have confirmed information.", draft_safety_passed: true, triage_ms: 612, status: "needs" },
    { complaint_id: "CMP-1043", text_masked: "its not working since yesterday, very bad service. call me [PHONE]", service: null, location: null, channel: "email", created_at: minsAgo(26), category: "Network", confidence: 0.42, zs_category: "Other", agreement: false, urgency: "Medium", top_terms: ["not working", "service"], needs_human: true, needs_human_reason: "Low confidence (0.42) and the two models disagree.", related: [], evidence: [], suggested_action: "Ask the customer a clarifying question", action_reason: "Category unclear, no approved evidence", draft_text: "Sorry for the trouble. To help quickly, could you tell us which service has stopped working (calls, mobile data or broadband) and your area?", draft_safety_passed: true, triage_ms: 455, status: "needs" },
    { complaint_id: "CMP-1045", text_masked: "Rs 299 deducted but recharge not received. Transaction ref [ACCOUNT]", service: "Prepaid", location: "Pune", channel: "chat", created_at: minsAgo(17), category: "Recharge", confidence: 0.90, zs_category: "Recharge", agreement: true, urgency: "High", top_terms: ["deducted", "recharge", "not received"], needs_human: true, needs_human_reason: "Money deducted: account-dependent, escalate.", related: [], evidence: [ev("FAQ-RCH-002", 0.91)], suggested_action: "Escalate to the recharge team (the tool never accesses accounts)", action_reason: "FAQ-RCH-002: failed recharges go to the recharge team", draft_text: "Sorry your recharge hasn't reflected. We've passed this to our recharge team, who will review the transaction. We won't make any changes to your account without your request.", draft_safety_passed: true, triage_ms: 498, status: "needs" },
    { complaint_id: "CMP-1048", text_masked: "Calls keep dropping every few minutes at my office", service: "Calls", location: "Bengaluru", channel: "call", created_at: minsAgo(9), category: "Network", confidence: 0.58, zs_category: "Network", agreement: true, urgency: "Medium", top_terms: ["calls", "dropping"], needs_human: true, needs_human_reason: "Confidence below 0.60.", related: [], evidence: [ev("FAQ-NET-004", 0.85)], suggested_action: "Share the troubleshooting steps from the cited FAQ", action_reason: "FAQ-NET-004 matches call drops", draft_text: "Sorry your calls are dropping. Please try switching your network mode to automatic and reinserting your SIM (FAQ-NET-004). If it continues, reply here and an agent will look into it.", draft_safety_passed: true, triage_ms: 530, status: "needs" },
    { complaint_id: "CMP-1044", text_masked: "Why is there an extra charge on my bill this month?", service: "Postpaid", location: "Delhi", channel: "app", created_at: minsAgo(33), category: "Billing", confidence: 0.91, zs_category: "Billing", agreement: true, urgency: "Medium", top_terms: ["extra charge", "bill"], needs_human: false, related: [], evidence: [ev("FAQ-BIL-004", 0.90)], suggested_action: "Share the troubleshooting steps from the cited FAQ", action_reason: "FAQ-BIL-004 explains itemised charges", draft_text: "Thanks for reaching out. You can see each charge itemised in the bill section of the app (FAQ-BIL-004). If a charge still looks wrong, reply here and an agent will look into it.", draft_safety_passed: true, triage_ms: 402, status: "ai" },
    { complaint_id: "CMP-1046", text_masked: "My eSIM activation failed after scanning the QR code", service: "eSIM", location: "Mumbai", channel: "app", created_at: minsAgo(21), category: "Activation", confidence: 0.92, zs_category: "Activation", agreement: true, urgency: "Medium", top_terms: ["esim", "activation", "failed"], needs_human: false, related: [], evidence: [ev("FAQ-ACT-003", 0.92)], suggested_action: "Share the troubleshooting steps from the cited FAQ", action_reason: "FAQ-ACT-003 covers eSIM failures", draft_text: "Sorry about that. Please restart your phone, connect to Wi-Fi and scan the QR code again from Settings (FAQ-ACT-003). If it still fails, reply here and an agent will help.", draft_safety_passed: true, triage_ms: 388, status: "ai" },
    { complaint_id: "CMP-1047", text_masked: "Internet is very slow in the evenings", service: "Broadband", location: "Chennai", channel: "email", created_at: minsAgo(12), category: "Network", confidence: 0.89, zs_category: "Network", agreement: true, urgency: "Low", top_terms: ["internet", "slow"], needs_human: false, related: [], evidence: [ev("FAQ-NET-003", 0.88)], suggested_action: "Share the troubleshooting steps from the cited FAQ", action_reason: "FAQ-NET-003 covers slow broadband", draft_text: "Thanks for letting us know. Please try restarting your router and running the speed check in the app (FAQ-NET-003). If speeds stay low, reply here and an agent will look into it.", draft_safety_passed: true, triage_ms: 361, status: "ai" },
    { complaint_id: "CMP-1049", text_masked: "Paid my bill on the 3rd but the app still shows it as due", service: "Postpaid", location: "Hyderabad", channel: "chat", created_at: minsAgo(5), category: "Billing", confidence: 0.87, zs_category: "Billing", agreement: true, urgency: "Low", top_terms: ["paid", "bill", "due"], needs_human: false, related: [], evidence: [ev("FAQ-BIL-006", 0.87)], suggested_action: "Share the troubleshooting steps from the cited FAQ", action_reason: "FAQ-BIL-006 covers payment posting", draft_text: "Thanks for paying. Payments can take some time to show in the app (FAQ-BIL-006). If it still shows as due after your next billing cycle, reply here and an agent will check.", draft_safety_passed: true, triage_ms: 344, status: "ai" },
    { complaint_id: "CMP-1031", text_masked: "No internet on my phone since morning", service: "Mobile data", location: "Jodhpur", channel: "app", created_at: minsAgo(140), category: "Network", confidence: 0.93, zs_category: "Network", agreement: true, urgency: "High", top_terms: ["no internet"], needs_human: true, related: [], cluster_id: "INC-008", evidence: [ev("FAQ-NET-002", 0.90)], suggested_action: "Share the troubleshooting steps from the cited FAQ", draft_text: "Sorry about the trouble with mobile data. Please try turning airplane mode on and off and restarting your phone (FAQ-NET-002). If it continues, reply here and an agent will help.", draft_safety_passed: true, triage_ms: 520, status: "done", final_text: "Sorry about the trouble with mobile data. Please try turning airplane mode on and off and restarting your phone (FAQ-NET-002). We're also checking reports from your area.", reviewed_by: "agent", reviewed_at: minsAgo(120) },
    { complaint_id: "CMP-1036", text_masked: "Mobile data down in our colony, everyone has the same issue", service: "Mobile data", location: "Jodhpur", channel: "call", created_at: minsAgo(95), category: "Network", confidence: 0.95, zs_category: "Network", agreement: true, urgency: "High", top_terms: ["data down", "everyone"], needs_human: true, related: [], cluster_id: "INC-008", evidence: [ev("FAQ-NET-001", 0.88)], suggested_action: "Check approved outage information and escalate if unconfirmed", draft_text: "Thanks for letting us know. We've escalated reports from your area for checking and will update you once we have confirmed information.", draft_safety_passed: true, triage_ms: 575, status: "done", final_text: "Thanks for letting us know. We've escalated reports from your area for checking and will update you once we have confirmed information.", reviewed_by: "agent", reviewed_at: minsAgo(80) },
    { complaint_id: "CMP-1038", text_masked: "New SIM not activated after two days", service: "New SIM", location: "Jaipur", channel: "app", created_at: minsAgo(300), category: "Activation", confidence: 0.93, zs_category: "Activation", agreement: true, urgency: "Medium", top_terms: ["sim", "not activated"], needs_human: false, related: [], evidence: [ev("FAQ-ACT-001", 0.90)], suggested_action: "Share the troubleshooting steps from the cited FAQ", draft_text: "Sorry for the delay. Please restart your phone and check the SIM is inserted correctly (FAQ-ACT-001). If it's still inactive, reply here and an agent will help.", draft_safety_passed: true, triage_ms: 410, status: "done", final_text: "Sorry for the delay. Please restart your phone and check the SIM is inserted correctly (FAQ-ACT-001). If it's still inactive, reply here and an agent will help.", reviewed_by: "AI draft, approved", reviewed_at: minsAgo(280) },
    { complaint_id: "CMP-1039", text_masked: "How do I update my email address on my account?", service: "Mobile", location: "Kochi", channel: "chat", created_at: minsAgo(420), category: "Other", confidence: 0.88, zs_category: "Other", agreement: true, urgency: "Low", top_terms: ["update", "email"], needs_human: false, related: [], evidence: [ev("FAQ-GEN-002", 0.89)], suggested_action: "Share the troubleshooting steps from the cited FAQ", draft_text: "You can update your email in the app under Profile (FAQ-GEN-002).", draft_safety_passed: true, triage_ms: 333, status: "done", final_text: "You can update your email in the app under Profile (FAQ-GEN-002).", reviewed_by: "AI draft, approved", reviewed_at: minsAgo(400) },
  ];

  // Spread the seed over the four lanes.
  const set = (id, patch) => Object.assign(SEED.find((c) => c.complaint_id === id), patch);
  set("CMP-1044", { confidence: 0.79, status: "review" });
  set("CMP-1048", { confidence: 0.72, needs_human: false, needs_human_reason: null, status: "review" });
  ["CMP-1046", "CMP-1047", "CMP-1049", "CMP-1038", "CMP-1039"].forEach((id) => {
    const c = SEED.find((x) => x.complaint_id === id);
    Object.assign(c, { status: "auto", final_text: c.draft_text, reviewed_by: "AI (auto-sent)", reviewed_at: c.reviewed_at || c.created_at });
  });
  set("CMP-1046", { spot_check: true });
  set("CMP-1038", { checked: true });
  set("CMP-1039", { checked: true });

  // ---- demo triage: rule-based stand-in for POST /triage ---------------------
  const OTHER_WORDS = {
    Network: /\b(signal|network|data|internet|call drop|slow)\b/i,
    Billing: /\b(bill|charge|invoice|payment)\b/i,
    Recharge: /\b(recharge|top.?up|pack|validity)\b/i,
    Activation: /\b(sim|activate|activation|port)\b/i,
  };
  const CAT_FROM_ISSUE = { "Network": "Network", "Billing": "Billing", "Recharge": "Recharge", "SIM and activation": "Activation", "Something else": "Other" };
  const EVIDENCE_FOR = {
    "No signal": "FAQ-NET-002", "Very slow": "FAQ-NET-003", "Keeps dropping": "FAQ-NET-004", "Not working at all": "FAQ-NET-002",
    "Wrong bill amount": "FAQ-BIL-004", "Extra charge": "FAQ-BIL-004", "Payment not updated": "FAQ-BIL-006", "Can't see my bill": "FAQ-BIL-004",
    "Money deducted, no pack": "FAQ-RCH-002", "Pack not activated": "FAQ-RCH-003", "Wrong validity": "FAQ-RCH-003",
    "Not activated yet": "FAQ-ACT-001", "Stuck in progress": "FAQ-ACT-001", "Activation failed": "FAQ-ACT-003",
    "Change my plan": "FAQ-GEN-002", "Update my details": "FAQ-GEN-002",
  };

  let nextId = 1050;

  function triage(a, store) {
    const t0 = performance.now();
    const category = CAT_FROM_ISSUE[a.issue] || "Other";
    const extra = a.extra ? TR.util.mask(a.extra) : "";
    const text = `${a.problem} on ${a.service.toLowerCase()}, ${a.since.toLowerCase()}` +
      (a.others === "Yes" ? ". Others nearby have the same problem" : "") + (extra ? `. ${extra}` : "");

    // Free text that points to another category -> disagreement -> human.
    let zs = category, agreement = true;
    for (const [cat, rx] of Object.entries(OTHER_WORDS)) {
      if (cat !== category && extra && rx.test(extra) && !(OTHER_WORDS[category] || /$^/).test(extra)) { zs = cat; agreement = false; break; }
    }
    let confidence = agreement ? 0.86 + Math.random() * 0.1 : 0.48 + Math.random() * 0.06;

    const evId = EVIDENCE_FOR[a.problem];
    const evidence = evId ? [ev(evId, +(0.84 + Math.random() * 0.1).toFixed(2))] : [];

    const related = [];
    let cluster_id = null;
    if (category === "Network" && a.others === "Yes") {
      store.filter((c) => c.category === "Network" && c.location === a.city).slice(0, 3)
        .forEach((c, i) => related.push({ complaint_id: c.complaint_id, similarity: +(0.9 - i * 0.03).toFixed(2), link_type: i ? "related" : "likely", verifier_verdict: i ? "yes" : undefined }));
      cluster_id = related.length ? (store.find((c) => c.complaint_id === related[0].complaint_id).cluster_id || "INC-0" + (10 + store.length)) : null;
    }

    let needs_human = false, reason = null, urgency = "Medium";
    let action = "Share the troubleshooting steps from the cited FAQ";
    let action_reason = evId ? `${evId} matches "${a.problem}"` : "No matching FAQ";
    if (/not working at all|no signal/i.test(a.problem) || a.others === "Yes") urgency = "High";
    if (a.issue === "Something else") urgency = "Low";

    if (!agreement) { needs_human = true; reason = `Customer chose ${category} but wrote about ${zs}. Models disagree.`; action = "Ask the customer a clarifying question"; }
    else if (a.problem === "Talk to an agent") { needs_human = true; reason = "Customer asked for an agent."; action = "Route to a human agent"; }
    else if (a.problem === "Money deducted, no pack") { needs_human = true; urgency = "High"; reason = "Money deducted: account-dependent, escalate."; action = "Escalate to the recharge team (the tool never accesses accounts)"; }
    else if (a.others === "Yes") { needs_human = true; urgency = "Needs review"; reason = related.length ? "Possible incident. Outage not verified." : "Several users affected, no approved bulletin."; action = "Check approved outage information and escalate if unconfirmed"; action_reason = `${related.length} related report(s) in ${a.city}, no approved bulletin`; }

    const DRAFTS = {
      faq: `Sorry about the trouble with your ${a.service.toLowerCase()}. ${evId ? `Please try the steps in our help guide (${evId}): ${KB[evId][1].replace(/\.$/, "")}.` : ""} If it continues, reply here and an agent will help.`,
      outage: `Sorry your ${a.service.toLowerCase()} isn't working. We've noted that others nearby have reported a similar issue and have escalated it for checking. We'll update you once we have confirmed information.`,
      clarify: "Sorry for the trouble. To help quickly, could you tell us a little more about what's not working and since when?",
      escalate: "Sorry this hasn't reflected. We've passed this to the relevant team, who will review it. We won't make any changes to your account without your request.",
      human: "Thanks for reaching out. An agent will look at your request personally and reply here.",
    };
    const draft = !agreement ? DRAFTS.clarify : a.problem === "Talk to an agent" ? DRAFTS.human
      : a.problem === "Money deducted, no pack" ? DRAFTS.escalate : a.others === "Yes" ? DRAFTS.outage : DRAFTS.faq;

    return {
      complaint_id: `CMP-${nextId++}`, text_masked: text, service: a.service, location: a.city === "Other" ? null : a.city,
      channel: "chat", created_at: new Date().toISOString(), category, confidence: +confidence.toFixed(2),
      zs_category: zs, agreement, urgency, top_terms: a.problem.toLowerCase().split(/[ ,]+/).filter((w) => w.length > 3).slice(0, 3),
      needs_human, needs_human_reason: reason, related, cluster_id, evidence,
      suggested_action: action, action_reason, draft_text: draft.replace(/\s+/g, " ").trim(), draft_safety_passed: true,
      triage_ms: Math.round(performance.now() - t0 + 300 + Math.random() * 300),
    };
  }

  return { SEED, triage };
})();
