/* Data layer. The UI only calls TR.api.*; this file decides between the live
 * FastAPI backend and the in-browser demo store.
 *
 * Live endpoints used (P4 implements them in app/main.py):
 *   GET  /health                      -> {"ok": true}
 *   GET  /complaints                  -> [Complaint]  (TriageResult fields + status, created_at, service, location,
 *                                                      channel, final_text, reviewed_by, reviewed_at, spot_check, checked,
 *                                                      flagged, correction_text)
 *   POST /triage   ComplaintIn        -> Complaint
 *   POST /review   ReviewIn           -> {"ok": true}
 *       disposition: approved | edited | rejected | auto_sent | checked | flagged
 */
TR.api = (() => {
  const { config, util } = TR;
  const KEY = "teleresolve-demo-v2";
  let mode = "demo";
  let store = [];

  // Trust the status the backend stored (needs / review / auto / done). Only a complaint with no status yet
  // is routed here; auto-send for NEW complaints is decided in triage() below and recorded as auto_sent.
  const STATUSES = ["needs", "review", "auto", "done"];
  const withStatus = (c) => (STATUSES.includes(c.status) ? c : { ...c, status: util.route(c) });

  // ---------- demo store ----------
  const load = () => {
    try { const s = JSON.parse(localStorage.getItem(KEY)); if (Array.isArray(s) && s.length) return s; } catch (e) { /* storage unavailable */ }
    return structuredClone(TR.mock.SEED);
  };
  const save = () => { try { localStorage.setItem(KEY, JSON.stringify(store)); } catch (e) { /* ignore */ } };
  const changed = () => { if (mode === "demo") save(); util.emit("changed"); };

  // ---------- live helpers ----------
  async function http(path, opts = {}) {
    const res = await fetch(config.API_BASE + path, { headers: { "Content-Type": "application/json" }, ...opts });
    if (!res.ok) throw new Error(`${res.status} ${res.statusText}`);
    return res.json();
  }
  const post = (path, body) => http(path, { method: "POST", body: JSON.stringify(body) });
  async function healthy() {
    const ctl = new AbortController();
    const timer = setTimeout(() => ctl.abort(), config.HEALTH_TIMEOUT_MS);
    try { await fetch(config.API_BASE + "/health", { signal: ctl.signal }); return true; }
    catch { return false; }
    finally { clearTimeout(timer); }
  }

  async function init() {
    try { const s = localStorage.getItem("teleresolve-autosend"); if (s !== null) config.AUTO_SEND = s === "1"; } catch (e) { /* ignore */ }
    if (config.MODE === "live" || (config.MODE === "auto" && await healthy())) {
      mode = "live";
      await refresh();
      setInterval(() => refresh().catch(() => {}), config.POLL_MS);
    } else {
      mode = "demo";
      store = load();
    }
    return mode;
  }

  async function refresh() {
    if (mode !== "live") return;
    store = (await http("/complaints")).map(withStatus);
    util.emit("changed");
  }

  // ---------- reads ----------
  const all = () => store.slice().sort((a, b) => new Date(b.created_at) - new Date(a.created_at));
  const get = (id) => store.find((c) => c.complaint_id === id);

  function stats() {
    const by = (fn) => store.filter(fn).length;
    const times = store.map((c) => c.triage_ms).filter(Boolean).sort((a, b) => a - b);
    const auto = store.filter((c) => c.status === "auto" || c.flagged);
    const closed = store.filter((c) => c.status === "auto" || c.status === "done");
    const checkedAuto = auto.filter((c) => c.checked || c.flagged);
    return {
      total: store.length,
      needs: by((c) => c.status === "needs"),
      review: by(util.inReview),
      spot: by((c) => c.status === "auto" && c.spot_check && !c.checked),
      auto: by((c) => c.status === "auto"),
      autoUnchecked: by((c) => c.status === "auto" && !c.checked),
      done: by((c) => c.status === "done"),
      byCategory: Object.fromEntries(util.CATEGORIES.map((k) => [k, by((c) => c.category === k)])),
      incidents: new Set(store.map((c) => c.cluster_id).filter(Boolean)).size,
      medianMs: times.length ? times[Math.floor(times.length / 2)] : 0,
      autoShare: closed.length ? Math.round((auto.length / closed.length) * 100) : 0,
      flagRate: checkedAuto.length ? Math.round((auto.filter((c) => c.flagged).length / checkedAuto.length) * 100) : 0,
      checkedAuto: checkedAuto.length,
      safetyRate: store.length ? Math.round((by((c) => c.draft_safety_passed) / store.length) * 100) : 0,
    };
  }

  // ---------- writes ----------
  function applyAuto(c) {
    Object.assign(c, { status: "auto", final_text: c.draft_text, reviewed_by: "AI (auto-sent)", reviewed_at: new Date().toISOString(),
      spot_check: Math.random() < config.SPOT_CHECK_RATE });
  }

  async function triage(answers) {
    let c;
    if (mode === "live") {
      const extra = answers.extra ? ` ${answers.extra}` : "";
      c = await post("/triage", {
        text: `${answers.problem} on ${answers.service.toLowerCase()}, ${answers.since.toLowerCase()}` +
          (answers.others === "Yes" ? ". Others nearby have the same problem." : ".") + extra,
        channel: "chat", service: answers.service, location: answers.city === "Other" ? null : answers.city,
      });
      c.created_at = c.created_at || new Date().toISOString();
      c.status = util.route(c);
      if (c.status === "auto") { applyAuto(c); await post("/review", { complaint_id: c.complaint_id, disposition: "auto_sent", edited_text: c.draft_text, agent_id: "ai" }); }
    } else {
      await new Promise((r) => setTimeout(r, 700));   // feels like real processing
      c = TR.mock.triage(answers, store);
      c.status = util.route(c);
      if (c.status === "auto") applyAuto(c);
    }
    store.push(c);
    changed();
    return c;
  }

  /* disposition:
   *   approved / edited : agent sends the reply (needs or review)
   *   rejected          : review draft rejected -> agent writes it (needs)
   *   checked           : agent confirms an auto-sent reply was fine
   *   flagged           : auto-sent reply was wrong -> agent sends a correction */
  async function review(id, disposition, text) {
    const c = get(id);
    if (mode === "live") await post("/review", { complaint_id: id, disposition, edited_text: text });
    const now = new Date().toISOString();
    if (disposition === "rejected") {
      Object.assign(c, { status: "needs", needs_human: true, needs_human_reason: "AI draft rejected by agent. Write a new reply." });
    } else if (disposition === "checked") {
      Object.assign(c, { checked: true, checked_at: now });
    } else if (disposition === "flagged") {
      Object.assign(c, { status: "done", flagged: true, checked: true, correction_text: text, reviewed_by: "agent (corrected AI reply)", reviewed_at: now });
    } else {
      const from = c.status === "review" ? (disposition === "approved" ? "agent (approved AI draft)" : "agent (edited AI draft)") : "agent";
      Object.assign(c, { status: "done", final_text: text, reviewed_by: from, reviewed_at: now });
    }
    changed();
    return c;
  }

  function setAutoSend(on) {
    config.AUTO_SEND = on;
    try { localStorage.setItem("teleresolve-autosend", on ? "1" : "0"); } catch (e) { /* ignore */ }
    util.emit("changed");
  }

  function resetDemo() {
    try { localStorage.removeItem(KEY); } catch (e) { /* ignore */ }
    store = structuredClone(TR.mock.SEED);
    changed();
  }

  return { init, all, get, stats, triage, review, setAutoSend, resetDemo, mode: () => mode };
})();
