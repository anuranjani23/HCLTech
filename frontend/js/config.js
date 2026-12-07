/* Frontend settings. Owner: P5. */
window.TR = window.TR || {};

TR.config = {
  // FastAPI backend (P4). Override with ?api=http://host:port in the URL.
  API_BASE: new URLSearchParams(location.search).get("api") || "http://localhost:8000",
  // "auto": use the API if /health answers, otherwise demo data.
  // Force a mode with ?mode=demo or ?mode=live.
  MODE: new URLSearchParams(location.search).get("mode") || "auto",
  HEALTH_TIMEOUT_MS: 1500,
  MANUAL_TRIAGE_SECONDS: 120,   // stated manual baseline, same as triage/config.py
  POLL_MS: 4000,                // live mode: refresh the console this often

  // ---- three-tier routing (keep in step with triage/config.py) ----
  AUTO_SEND: true,              // the top-bar switch changes this at run time
  AUTO_THRESHOLD: 0.85,         // >= this, and nothing risky -> AI sends the reply itself
  REVIEW_THRESHOLD: 0.60,       // below this -> the agent writes the reply
  SPOT_CHECK_RATE: 0.10,        // share of auto-sent replies also put in "Needs review"
};
