/* Bootstraps the app. Owner: P5. */
(async () => {
  const { config, util } = TR;
  const modeEl = document.getElementById("mode");
  const mode = await TR.api.init();
  modeEl.innerHTML = mode === "live"
    ? `<span class="dot live"></span><span>Live API · ${util.esc(config.API_BASE)}</span>`
    : `<span class="dot demo"></span><span>Demo data</span>`;

  const sw = document.getElementById("autosend");
  const swLabel = document.getElementById("autosend-label");
  const paint = () => { swLabel.textContent = config.AUTO_SEND ? `Auto-send ≥ ${config.AUTO_THRESHOLD}` : "Auto-send off"; };
  sw.checked = config.AUTO_SEND;
  paint();
  sw.onchange = () => {
    TR.api.setAutoSend(sw.checked);
    paint();
    util.toast(sw.checked ? `Confident, low-risk replies (≥ ${config.AUTO_THRESHOLD}) will be sent by the AI` : "Every reply now waits for an agent", sw.checked ? "ti-sparkles" : "ti-user-check");
  };

  const reset = document.getElementById("reset-demo");
  reset.style.display = mode === "demo" ? "" : "none";
  reset.onclick = () => { TR.api.resetDemo(); TR.console.go("home"); TR.chat.start(); };

  TR.console.render();
  TR.chat.start();
})();
