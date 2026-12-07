/* Small helpers shared by the console and the chat. */
TR.util = (() => {
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  const timeAgo = (iso) => {
    const mins = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
    if (mins < 1) return "just now";
    if (mins < 60) return `${mins} min ago`;
    const h = Math.round(mins / 60);
    if (h < 24) return `${h} h ago`;
    return `${Math.round(h / 24)} d ago`;
  };

  const STATUS = {
    needs: { label: "Needs your reply", short: "Needs reply", pill: "amber", icon: "ti-pencil", ic: "ic-amber" },
    review: { label: "Needs review", short: "Needs review", pill: "blue", icon: "ti-eye-check", ic: "ic-blue" },
    auto: { label: "Auto-sent by AI", short: "Auto-sent", pill: "teal", icon: "ti-sparkles", ic: "ic-teal" },
    done: { label: "Done by agent", short: "Done", pill: "green", icon: "ti-circle-check", ic: "ic-green" },
  };

  /* Three-tier routing. Keep in step with triage/gate.py (P2).
   *   needs  : agent writes the reply (hard reasons)
   *   auto   : confident and nothing risky -> AI sends, agent can still check or correct
   *   review : everything in between -> agent approves or edits the AI draft */
  function route(c, cfg = TR.config) {
    const evidence = (c.evidence || []).length;
    if (c.needs_human || c.agreement === false || c.confidence < cfg.REVIEW_THRESHOLD ||
        !evidence || c.draft_safety_passed === false) return "needs";
    const risky = c.urgency === "High" || c.urgency === "Needs review" || !c.location;
    if (cfg.AUTO_SEND && c.confidence >= cfg.AUTO_THRESHOLD && !risky) return "auto";
    return "review";
  }
  function routeReason(c, cfg = TR.config) {
    const t = route(c, cfg);
    if (t === "needs") return c.needs_human_reason || (c.agreement === false ? "The two models disagree." :
      c.confidence < cfg.REVIEW_THRESHOLD ? `Confidence ${c.confidence.toFixed(2)} is below ${cfg.REVIEW_THRESHOLD}.` :
      !(c.evidence || []).length ? "No approved evidence." : "Draft failed the safety check.");
    if (t === "auto") return `Confidence ${c.confidence.toFixed(2)} ≥ ${cfg.AUTO_THRESHOLD}, models agree, evidence cited, safety passed.`;
    if (!cfg.AUTO_SEND) return "Auto-send is off, so every confident draft waits for review.";
    if (c.urgency === "High") return "Confident, but urgency is High.";
    if (!c.location) return "Confident, but the location is missing.";
    return `Confidence ${c.confidence.toFixed(2)} is between ${cfg.REVIEW_THRESHOLD} and ${cfg.AUTO_THRESHOLD}.`;
  }
  // Items an agent still has to look at in the "Needs review" list.
  const inReview = (c) => c.status === "review" || (c.status === "auto" && c.spot_check && !c.checked);
  const CATEGORIES = ["Network", "Billing", "Recharge", "Activation", "Other"];
  const CAT_ICON = { Network: "ti-antenna-bars-5", Billing: "ti-receipt", Recharge: "ti-wallet", Activation: "ti-device-sim", Other: "ti-dots" };
  const URG_PILL = { High: "red", Medium: "gray", Low: "gray", "Needs review": "amber" };

  const pill = (text, color, icon) =>
    `<span class="pill ${color}">${icon ? `<i class="ti ${icon}" aria-hidden="true"></i>` : ""}${esc(text)}</span>`;

  const toast = (text, icon = "ti-check") => {
    const t = document.createElement("div");
    t.className = "toast";
    t.innerHTML = `<i class="ti ${icon}" aria-hidden="true"></i>${esc(text)}`;
    document.body.appendChild(t);
    setTimeout(() => t.remove(), 2600);
  };

  // Mask personal data in anything the customer types (mirrors triage/pii.py).
  const mask = (s) => String(s)
    .replace(/[\w.+-]+@[\w-]+\.[\w.]+/g, "[EMAIL]")
    .replace(/(\+91[\s-]?)?[6-9]\d{9}\b/g, "[PHONE]")
    .replace(/\b\d{10,16}\b/g, "[ACCOUNT]");

  // Tiny event bus so the chat and the console stay in sync.
  const bus = new EventTarget();
  const on = (name, fn) => bus.addEventListener(name, (e) => fn(e.detail));
  const emit = (name, detail) => bus.dispatchEvent(new CustomEvent(name, { detail }));

  return { route, routeReason, inReview, esc, timeAgo, STATUS, CATEGORIES, CAT_ICON, URG_PILL, pill, toast, mask, on, emit };
})();
