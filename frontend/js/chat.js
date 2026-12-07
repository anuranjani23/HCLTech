/* Customer chat: guided, option-only flow with one optional free-text step.
 * The customer never sees confidence, labels or unapproved drafts. Owner: P5. */
TR.chat = (() => {
  const { esc } = TR.util;
  const body = () => document.getElementById("chat");
  const foot = () => document.getElementById("chat-foot");

  const ISSUES = {
    "Network": { svc: ["Mobile data", "Calls", "Broadband", "SMS"], prob: ["No signal", "Very slow", "Keeps dropping", "Not working at all"] },
    "Billing": { svc: ["Postpaid", "Broadband", "DTH"], prob: ["Wrong bill amount", "Extra charge", "Payment not updated", "Can't see my bill"] },
    "Recharge": { svc: ["Prepaid mobile", "DTH"], prob: ["Money deducted, no pack", "Pack not activated", "Wrong validity"] },
    "SIM and activation": { svc: ["New SIM", "Port-in", "eSIM"], prob: ["Not activated yet", "Stuck in progress", "Activation failed"] },
    "Something else": { svc: ["Mobile", "Broadband", "DTH"], prob: ["Change my plan", "Update my details", "Talk to an agent"] },
  };
  const CITIES = ["Delhi", "Mumbai", "Bengaluru", "Jodhpur", "Chennai", "Pune", "Other"];

  let answers = {};
  let mine = new Set();       // complaint IDs raised in this chat
  let shown = new Set();      // replies already displayed

  const scroll = () => { const b = body(); b.scrollTop = b.scrollHeight; };
  function msg(html, cls) { const d = document.createElement("div"); d.className = `msg ${cls}`; d.innerHTML = html; body().appendChild(d); scroll(); return d; }
  const sys = (t) => { const d = document.createElement("div"); d.className = "sys"; d.textContent = t; body().appendChild(d); scroll(); };

  async function bot(text) {
    const t = msg('<span class="typing"><span></span><span></span><span></span></span>', "bot");
    t.style.padding = "0";
    await new Promise((r) => setTimeout(r, 450));
    t.style.padding = "";
    t.innerHTML = text;
    scroll();
  }
  const me = (t) => msg(esc(t), "me");

  function options(list, onPick, hint) {
    foot().innerHTML = `${hint ? `<div class="hint">${esc(hint)}</div>` : ""}<div class="options">${list.map((o, i) =>
      `<button class="opt ${o.cls || ""}" data-i="${i}">${esc(o.label || o)}</button>`).join("")}</div>`;
    foot().querySelectorAll(".opt").forEach((b) => b.onclick = () => {
      const o = list[+b.dataset.i];
      foot().innerHTML = "";
      onPick(o.value ?? o.label ?? o);
    });
  }

  async function ask(question, choices, key, hint) {
    await bot(esc(question));
    return new Promise((resolve) => options(choices, (v) => { me(v); answers[key] = v; resolve(v); }, hint));
  }

  async function freeText() {
    await bot("Anything else you'd like to tell us? This is optional.");
    return new Promise((resolve) => {
      foot().innerHTML = `<div class="options"><button class="opt ghost" id="skip">Skip</button></div>
        <form class="freetext" id="ft"><input id="ftin" maxlength="300" placeholder="Add details in your own words" autocomplete="off"><button class="opt solid" type="submit">Add</button></form>
        <div class="hint" style="margin:6px 0 0">Please don't share passwords or card numbers.</div>`;
      foot().querySelector("#skip").onclick = () => { foot().innerHTML = ""; me("Skip"); resolve(""); };
      foot().querySelector("#ft").onsubmit = (e) => {
        e.preventDefault();
        const v = foot().querySelector("#ftin").value.trim();
        if (!v) { foot().querySelector("#ftin").focus(); return; }
        foot().innerHTML = "";
        me(v);
        answers.extra = v;
        resolve(v);
      };
    });
  }

  async function flow() {
    answers = {};
    await ask("Hi! I'm here to help. What do you need help with?", Object.keys(ISSUES), "issue", "Tap an option");
    await ask("Which service is it about?", ISSUES[answers.issue].svc, "service");
    await ask("What's happening?", ISSUES[answers.issue].prob, "problem");
    await ask("Since when?", ["Just now", "Since this morning", "Since yesterday", "More than 2 days"], "since");
    if (answers.issue === "Network") await ask("Are people near you facing the same problem?", ["Yes", "No", "Not sure"], "others");
    await ask("Where are you?", CITIES, "city");
    await freeText();

    const summary = `${answers.problem} on ${answers.service.toLowerCase()}, ${answers.since.toLowerCase()}, in ${answers.city}` +
      (answers.others === "Yes" ? ", others nearby affected" : "");
    await bot(`Here's your complaint:<br><b>${esc(summary)}</b>${answers.extra ? `<br><span style="color:var(--text-2)">"${esc(TR.util.mask(answers.extra))}"</span>` : ""}<br>Shall I send it?`);
    options([{ label: "Send complaint", value: "send", cls: "solid" }, { label: "Start over", value: "restart", cls: "ghost" }], async (v) => {
      if (v === "restart") { me("Start over"); sys("Starting over"); return flow(); }
      me("Send complaint");
      try {
        const c = await TR.api.triage(answers);
        mine.add(c.complaint_id);
        if (c.status === "auto") {
          await bot(`Thanks. Your complaint <span class="ref">${esc(c.complaint_id)}</span> has been received.`);
          showReplies();
        } else {
          await bot(`Thanks. Your complaint <span class="ref">${esc(c.complaint_id)}</span> has been received. An agent is reviewing it and will reply here.`);
          sys("Waiting for an agent");
        }
        TR.util.emit("open", c.complaint_id);   // demo: the agent console jumps to it
      } catch (e) {
        await bot("Sorry, we couldn't send that right now. Please try again in a moment.");
      }
      options([{ label: "New complaint", value: "new", cls: "ghost" }], () => { sys("New conversation"); flow(); });
    });
  }

  // Show replies (sent by an agent or auto-sent) and any corrections, once each.
  function showReplies() {
    mine.forEach((id) => {
      const c = TR.api.get(id);
      if (!c) return;
      if ((c.status === "done" || c.status === "auto" || c.flagged) && !shown.has(id)) {
        shown.add(id);
        msg(`<div class="from"><i class="ti ti-headset" aria-hidden="true"></i>Support team · ${esc(id)}</div>${esc(c.final_text || c.draft_text)}`, "reply");
      }
      if (c.flagged && c.correction_text && !shown.has(id + ":fix")) {
        shown.add(id + ":fix");
        msg(`<div class="from"><i class="ti ti-refresh" aria-hidden="true"></i>Update from our team · ${esc(id)}</div>${esc(c.correction_text)}`, "reply");
      }
    });
  }
  TR.util.on("changed", showReplies);

  function start() { body().innerHTML = ""; sys("Today"); flow(); }
  return { start };
})();
