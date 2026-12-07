/* Agent console: Home (tiles) -> List -> Detail. The agent can open and act on
 * every complaint, including the ones the AI sent on its own. Owner: P5. */
TR.console = (() => {
  const { esc, timeAgo, STATUS, CATEGORIES, CAT_ICON, URG_PILL, pill, toast, routeReason, inReview } = TR.util;
  const el = () => document.getElementById("console");
  const state = { page: "home", filter: "all", query: "", urgency: "all", sel: null, correcting: false };

  const FILTERS = {
    all: { label: "All complaints", fn: () => true },
    needs: { label: STATUS.needs.label, fn: (c) => c.status === "needs" },
    review: { label: STATUS.review.label, fn: inReview },
    auto: { label: STATUS.auto.label, fn: (c) => c.status === "auto" },
    done: { label: STATUS.done.label, fn: (c) => c.status === "done" },
  };
  const filterDef = () => state.filter.startsWith("cat:")
    ? { label: state.filter.slice(4), fn: (c) => c.category === state.filter.slice(4) }
    : FILTERS[state.filter];

  function go(page, patch = {}) {
    Object.assign(state, { page, correcting: false }, patch);
    render();
    el().scrollTop = 0;
  }

  const crumbs = (parts) => `<nav class="crumbs">${parts.map((p, i) =>
    (i ? '<i class="ti ti-chevron-right" aria-hidden="true"></i>' : "") +
    (p.go ? `<a data-go="${p.go}">${esc(p.label)}</a>` : `<span>${esc(p.label)}</span>`)).join("")}</nav>`;

  const statusPill = (c) => {
    const st = STATUS[c.status];
    let extra = "";
    if (c.status === "auto") extra = c.spot_check && !c.checked ? " · spot check" : c.checked ? " · checked" : " · unchecked";
    if (c.flagged) return pill("Corrected", "red", "ti-flag");
    return pill(st.short + extra, st.pill);
  };

  // ---------------------------------------------------------------- home
  function home() {
    const s = TR.api.stats();
    const hour = new Date().getHours();
    const greet = hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening";
    const statusTile = (key, n, foot) => {
      const st = key === "all" ? { label: "All complaints", icon: "ti-inbox", ic: "ic-gray" } : STATUS[key];
      return `<button class="tile" data-filter="${key}">
        <div class="tile-top"><span class="tile-icon ${st.ic}"><i class="ti ${st.icon}" aria-hidden="true"></i></span>${esc(st.label)}</div>
        <div class="tile-num">${n}</div>
        <div class="tile-foot">${foot}</div>
      </button>`;
    };
    const catTile = (k) => {
      const n = s.byCategory[k];
      const pct = s.total ? Math.round((n / s.total) * 100) : 0;
      return `<button class="tile cat" data-filter="cat:${k}">
        <div class="tile-top"><span class="tile-icon ic-gray"><i class="ti ${CAT_ICON[k]}" aria-hidden="true"></i></span>${k}</div>
        <div class="tile-num">${n}</div>
        <div class="bar"><span style="width:${pct}%"></span></div>
      </button>`;
    };
    const speedup = s.medianMs ? Math.round((TR.config.MANUAL_TRIAGE_SECONDS * 1000) / s.medianMs) : 0;
    const todo = [s.needs && `${s.needs} to write`, s.review && `${s.review} to review`, s.autoUnchecked && `${s.autoUnchecked} auto-sent to check`].filter(Boolean);

    return `
      <div class="hello">
        <h1>${greet}</h1>
        <div class="muted">${todo.length ? "Waiting on you: " + todo.join(", ") + "." : "You're all caught up."}</div>
      </div>
      <div class="section-label">By status</div>
      <div class="tiles status">
        ${statusTile("all", s.total, `${s.incidents} linked incident${s.incidents === 1 ? "" : "s"}`)}
        ${statusTile("needs", s.needs, "You write the reply")}
        ${statusTile("review", s.review, `${s.review - s.spot} draft${s.review - s.spot === 1 ? "" : "s"} · ${s.spot} spot check${s.spot === 1 ? "" : "s"}`)}
        ${statusTile("auto", s.auto, `${s.autoUnchecked} not yet checked`)}
        ${statusTile("done", s.done, "Replied by an agent")}
      </div>
      <div class="section-label">By category</div>
      <div class="tiles cats">${CATEGORIES.map(catTile).join("")}</div>
      <div class="section-label">Performance</div>
      <div class="perf">
        <div class="perf-card"><div class="k">Median triage time</div><div class="v">${s.medianMs < 1000 ? `${Math.round(s.medianMs)} ms` : `${(s.medianMs / 1000).toFixed(1)} s`}</div><div class="s">vs ~${TR.config.MANUAL_TRIAGE_SECONDS / 60} min manual${speedup ? ` · ${speedup}× faster` : ""}</div></div>
        <div class="perf-card"><div class="k">Handled automatically</div><div class="v">${s.autoShare}%</div><div class="s">of replied complaints</div></div>
        <div class="perf-card"><div class="k">Auto-replies flagged</div><div class="v">${s.flagRate}%</div><div class="s">of ${s.checkedAuto} checked by agents</div></div>
        <div class="perf-card"><div class="k">Draft safety pass rate</div><div class="v">${s.safetyRate}%</div><div class="s">No refunds, ETAs or unverified claims</div></div>
      </div>`;
  }

  // ---------------------------------------------------------------- list
  function list() {
    const f = filterDef();
    const q = state.query.trim().toLowerCase();
    let rows = TR.api.all().filter(f.fn);
    if (state.urgency !== "all") rows = rows.filter((c) => (state.urgency === "High" ? c.urgency === "High" || c.urgency === "Needs review" : c.urgency === state.urgency));
    if (q) rows = rows.filter((c) => [c.complaint_id, c.text_masked, c.location, c.category].join(" ").toLowerCase().includes(q));

    const row = (c) => {
      const low = c.confidence < TR.config.REVIEW_THRESHOLD;
      return `<div class="tr row" data-open="${esc(c.complaint_id)}" role="button" tabindex="0">
        <span class="mono">${esc(c.complaint_id)}</span>
        <span class="snip">${esc(c.text_masked)}<small>${esc([c.location, c.service, timeAgo(c.created_at)].filter(Boolean).join(" · "))}</small></span>
        <span>${esc(c.category)}</span>
        <span class="conf"><span class="bar ${low ? "low" : ""}"><span style="width:${Math.round(c.confidence * 100)}%"></span></span>${Math.round(c.confidence * 100)}%</span>
        <span>${pill(c.urgency, URG_PILL[c.urgency] || "gray")}</span>
        <span>${statusPill(c)}</span>
      </div>`;
    };

    const hint = {
      needs: "Low confidence, disagreement, money, accounts or possible outages. You write these.",
      review: "AI drafts between the thresholds, plus a random sample of auto-sent replies for quality checks.",
      auto: "Sent by the AI. Open any of them to mark it checked, or flag it and send a correction.",
    }[state.filter];

    return `
      ${crumbs([{ label: "Home", go: "home" }, { label: f.label }])}
      <h1 class="page-title">${esc(f.label)} <span class="count">${rows.length}</span></h1>
      ${hint ? `<div class="muted" style="font-size:13px">${hint}</div>` : ""}
      <div class="toolbar">
        <label class="search"><i class="ti ti-search" aria-hidden="true"></i><input id="q" placeholder="Search by ID, text or city" value="${esc(state.query)}"></label>
        <div class="chips">${["all", "High", "Medium", "Low"].map((u) => `<button class="chip ${state.urgency === u ? "on" : ""}" data-urg="${u}">${u === "all" ? "Any urgency" : u}</button>`).join("")}</div>
      </div>
      ${rows.length ? `<div class="table">
        <div class="tr head"><span>ID</span><span>Complaint</span><span>Category</span><span>Confidence</span><span>Urgency</span><span>Status</span></div>
        ${rows.map(row).join("")}
      </div>` : `<div class="empty"><i class="ti ti-mood-check" aria-hidden="true"></i>Nothing here right now.</div>`}`;
  }

  // ---------------------------------------------------------------- detail
  const editor = (text, { note, buttons }) => `
    <div class="editor">
      <textarea id="draft" aria-label="Reply text">${esc(text)}</textarea>
      <div class="editor-foot">${note}<span class="grow"></span>${buttons}</div>
    </div>
    <div class="err" id="err"></div>`;
  const btn = (act, label, icon, cls = "") => `<button class="btn ${cls}" data-act="${act}"><i class="ti ${icon}" aria-hidden="true"></i>${label}</button>`;

  function replyBlock(c) {
    const safety = c.draft_safety_passed ? pill("Safety check passed", "green", "ti-shield-check") : pill("Safety check failed, template used", "red", "ti-shield-x");
    const cites = (c.evidence || []).map((e) => e.source_id).join(", ");

    if (c.status === "needs") {
      return `<div class="section-label">Your reply</div>
        ${editor(c.draft_text, { note: `${safety}<span class="faint" style="font-size:12px">Starts from the AI draft. Edit freely.</span>`, buttons: btn("edited", "Send reply", "ti-send", "primary") })}
        <div class="review-note"><i class="ti ti-lock" aria-hidden="true"></i>Nothing reaches the customer until you send it.</div>`;
    }
    if (c.status === "review") {
      return `<div class="section-label">AI draft</div>
        ${editor(c.draft_text, { note: `${safety}<span class="faint" style="font-size:12px">Cites ${esc(cites || "no sources")}</span>`, buttons: btn("rejected", "Reject", "ti-x", "danger") + btn("approved", "Approve and send", "ti-send", "primary") })}
        <div class="review-note"><i class="ti ti-lock" aria-hidden="true"></i>Nothing reaches the customer until you approve it.</div>`;
    }
    if (c.status === "auto") {
      const checked = c.checked ? `<div class="review-note"><i class="ti ti-user-check" aria-hidden="true"></i>Checked by an agent ${timeAgo(c.checked_at || c.reviewed_at)}</div>` : "";
      const correction = state.correcting
        ? `<div class="section-label">Correction to send</div>
           ${editor(c.draft_text, { note: '<span class="faint" style="font-size:12px">Sent as a follow-up message. The original stays in the audit log.</span>', buttons: btn("cancel", "Cancel", "ti-arrow-back-up") + btn("flagged", "Send correction", "ti-send", "primary") })}`
        : `<div class="editor-foot" style="border:1px solid var(--border);border-radius:var(--radius);margin-top:8px">
             <span class="faint" style="font-size:12px">${c.spot_check && !c.checked ? "Picked for a random quality check." : "Open to any agent for checking."}</span><span class="grow"></span>
             ${btn("correct", "Flag and correct", "ti-flag", "danger")}${c.checked ? "" : btn("checked", "Looks good", "ti-check", "primary")}
           </div>`;
      return `<div class="section-label">Reply sent by AI</div>
        <div class="sent">${esc(c.final_text || c.draft_text)}</div>
        <div class="review-note"><i class="ti ti-sparkles" aria-hidden="true"></i>Auto-sent ${timeAgo(c.reviewed_at)} · cites ${esc(cites)} · ${safety}</div>
        ${checked}${correction}`;
    }
    // done
    return `<div class="section-label">${c.flagged ? "Original AI reply (flagged)" : "Sent reply"}</div>
      <div class="sent" ${c.flagged ? 'style="background:var(--red-soft);color:var(--red);text-decoration:line-through"' : ""}>${esc(c.final_text || c.draft_text)}</div>
      ${c.flagged ? `<div class="section-label">Correction sent</div><div class="sent">${esc(c.correction_text)}</div>` : ""}
      <div class="review-note"><i class="ti ti-user-check" aria-hidden="true"></i>By ${esc(c.reviewed_by || "agent")} · ${timeAgo(c.reviewed_at || c.created_at)}</div>`;
  }

  function detail() {
    const c = TR.api.get(state.sel);
    if (!c) return list();
    const f = filterDef();
    const conf = Math.round(c.confidence * 100);
    const match = c.related?.length
      ? `${c.related.some((r) => r.link_type === "likely" || r.link_type === "exact") ? "Likely" : "Possible"} · ${esc(c.cluster_id || c.related[0].complaint_id)}`
      : "None";

    const evidence = c.evidence?.length
      ? c.evidence.map((e) => `<div class="ev"><i class="ti ${e.type === "bulletin" ? "ti-speakerphone" : e.type === "resolved" ? "ti-history" : "ti-file-text"}" aria-hidden="true"></i>
          <div><div class="id">${esc(e.source_id)}</div><div class="txt">${esc(e.snippet)}</div></div><span class="score">${e.score.toFixed(2)}</span></div>`).join("")
      : `<div class="ev"><i class="ti ti-file-off" aria-hidden="true"></i><div class="txt">No approved evidence available. The reply must not claim any service status.</div></div>`;

    const related = c.related?.length
      ? c.related.map((r) => `<div class="ev"><i class="ti ti-link" aria-hidden="true"></i>
          <div><div class="id">${esc(r.complaint_id)}</div><div class="txt">${esc(r.link_type)}${r.verifier_verdict ? ` · verifier: ${esc(r.verifier_verdict)}` : ""}</div></div><span class="score">${r.similarity.toFixed(2)}</span></div>`).join("")
      : "";

    const banner = {
      needs: ["amber", "ti-alert-triangle", "Human reply needed."],
      review: ["blue", "ti-eye-check", "Review the AI draft."],
      auto: ["teal", "ti-sparkles", "Sent automatically."],
    }[c.status];
    const reason = c.status === "auto" ? `Confidence ${c.confidence.toFixed(2)} ≥ ${TR.config.AUTO_THRESHOLD}, models agree, evidence cited, safety passed.`
      : c.status === "needs" ? (c.needs_human_reason || routeReason(c)) : c.status === "review" ? routeReason(c) : "";

    return `
      ${crumbs([{ label: "Home", go: "home" }, { label: f.label, go: "list" }, { label: c.complaint_id }])}
      <div class="detail-head">
        <h1 class="page-title" style="margin:0">Incoming complaint · ${esc(c.complaint_id)}</h1>
        ${statusPill(c)}
      </div>
      <div class="quote">
        <p>${esc(c.text_masked)}</p>
        <div class="meta"><span><i class="ti ti-map-pin" aria-hidden="true"></i> ${esc(c.location || "Location missing")}</span><span><i class="ti ti-device-mobile" aria-hidden="true"></i> ${esc(c.service || "Service missing")}</span><span><i class="ti ti-message" aria-hidden="true"></i> ${esc(c.channel || "-")}</span><span><i class="ti ti-clock" aria-hidden="true"></i> ${timeAgo(c.created_at)}</span><span><i class="ti ti-bolt" aria-hidden="true"></i> triaged in ${c.triage_ms} ms</span></div>
      </div>
      <div class="grid2">
        <div class="field"><div class="k">Category</div><div class="v">${esc(c.category)}</div></div>
        <div class="field"><div class="k">Classification score</div><div class="v">${conf}% ${c.zs_category ? `<small>· zero-shot ${c.agreement ? "agrees" : "says " + esc(c.zs_category)}</small>` : ""}</div></div>
        <div class="field"><div class="k">Urgency</div><div class="v">${pill(c.urgency, URG_PILL[c.urgency] || "gray")}</div></div>
        <div class="field"><div class="k">Incident match</div><div class="v">${match}</div></div>
      </div>
      ${c.top_terms?.length ? `<div class="terms">Why this label: ${c.top_terms.map((t) => pill(t, "gray")).join("")}</div>` : ""}
      ${banner ? `<div class="banner ${banner[0]}"><i class="ti ${banner[1]}" aria-hidden="true"></i><div><b>${banner[2]}</b> ${esc(reason)}</div></div>` : ""}
      <div class="section-label">Retrieved evidence</div>${evidence}
      ${related ? `<div class="section-label">Related complaints</div>${related}` : ""}
      <div class="section-label">Suggested action</div>
      <div class="action-box"><i class="ti ti-route" aria-hidden="true"></i><div><b>${esc(c.suggested_action)}</b>${c.action_reason ? `<div class="muted" style="font-size:13px">${esc(c.action_reason)}</div>` : ""}</div></div>
      ${replyBlock(c)}`;
  }

  // ---------------------------------------------------------------- render + events
  function render() {
    const root = el();
    root.innerHTML = state.page === "home" ? home() : state.page === "list" ? list() : detail();
    root.querySelectorAll("[data-filter]").forEach((b) => b.onclick = () => go("list", { filter: b.dataset.filter, query: "", urgency: "all" }));
    root.querySelectorAll("[data-go]").forEach((a) => a.onclick = () => go(a.dataset.go));
    root.querySelectorAll("[data-open]").forEach((r) => {
      const open = () => go("detail", { sel: r.dataset.open });
      r.onclick = open;
      r.onkeydown = (e) => { if (e.key === "Enter") open(); };
    });
    root.querySelectorAll("[data-urg]").forEach((b) => b.onclick = () => go("list", { urgency: b.dataset.urg }));
    const q = root.querySelector("#q");
    if (q) q.oninput = () => { state.query = q.value; const pos = q.selectionStart; render(); const n = el().querySelector("#q"); n.focus(); n.setSelectionRange(pos, pos); };
    root.querySelectorAll("[data-act]").forEach((b) => b.onclick = () => act(b.dataset.act));
    const ta = root.querySelector("#draft");
    if (ta) ta.oninput = () => { root.querySelector("#err").textContent = ""; };
  }

  async function act(action) {
    if (action === "correct") { state.correcting = true; render(); el().querySelector("#draft")?.focus(); return; }
    if (action === "cancel") { state.correcting = false; render(); return; }
    const c = TR.api.get(state.sel);
    const ta = el().querySelector("#draft");
    const text = ta ? ta.value.trim() : "";
    if (ta && action !== "rejected" && !text) { el().querySelector("#err").textContent = "Write a reply before sending."; return; }
    let disposition = action;
    if (action === "approved" && text !== c.draft_text.trim()) disposition = "edited";
    el().querySelectorAll("[data-act]").forEach((b) => (b.disabled = true));
    try {
      await TR.api.review(c.complaint_id, disposition, text);
      state.correcting = false;
      const msg = { rejected: ["Draft rejected. Moved to Needs your reply.", "ti-x"], checked: ["Marked as checked", "ti-check"],
        flagged: ["Correction sent and AI reply flagged", "ti-flag"] }[disposition] || [`Reply sent for ${c.complaint_id}`, "ti-send"];
      toast(...msg);
      render();
    } catch (e) {
      el().querySelectorAll("[data-act]").forEach((b) => (b.disabled = false));
      const err = el().querySelector("#err");
      if (err) err.textContent = "Couldn't save. Check the API and try again.";
    }
  }

  // Keep the console in sync, but don't wipe a reply the agent is typing.
  TR.util.on("changed", () => {
    if (state.page === "detail" && document.activeElement?.id === "draft") return;
    render();
  });
  TR.util.on("open", (id) => go("detail", { sel: id, filter: "all" }));

  return { render, go };
})();
