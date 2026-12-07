# Frontend: TeleResolve AI (owner: P5)

Plain HTML, CSS and JavaScript. No build step, no npm.

```
frontend/
├── index.html            layout: top bar, agent console (left), customer chat (right)
├── css/styles.css        all styling
├── js/config.js          API address and mode
├── js/util.js            helpers: escaping, status labels, PII mask, event bus
├── js/mock.js            demo complaints + demo triage rules (used when the API is off)
├── js/api.js             data layer: live FastAPI or demo store, same functions either way
├── js/console.js         agent console: Home tiles -> list -> complaint detail
├── js/chat.js            customer chat: option-only flow + one optional free-text step
├── js/app.js             start-up
└── streamlit_fallback.py the earlier Streamlit version, if you need it
```

## Run

```bash
cd frontend
python -m http.server 5500
# open http://localhost:5500
```

- **Demo mode** (default when the API is off): 12 seeded complaints, and new complaints from the chat
  are triaged by simple rules in `js/mock.js`. Changes persist in the browser; "Reset demo" restores them.
- **Live mode**: start the API (`uvicorn app.main:app --reload`). The page checks `GET /health`
  and switches automatically. Force a mode with `?mode=demo` or `?mode=live`,
  and point at another server with `?api=http://host:8000`.

## Three tiers (the agent can open and act on every complaint)

| Tier | When (rules in `js/util.js` → `route()`, mirror them in `triage/gate.py`) | Agent can |
|---|---|---|
| **Needs your reply** | confidence < 0.60, models disagree, no evidence, safety failed, money/accounts, possible outage, customer asked for an agent | write and send the reply |
| **Needs review** | confidence 0.60-0.85, or confident but High urgency / missing location; plus a random 10% of auto-sent replies (spot checks) | approve, edit, or reject (moves to Needs your reply) |
| **Auto-sent by AI** | confidence ≥ 0.85, models agree, evidence cited, safety passed, nothing risky, and the **Auto-send** switch is on | mark "Looks good", or "Flag and correct", which sends a follow-up correction and logs the AI mistake |
| **Done by agent** | after an agent sends, approves or corrects | view the full history |

Turning **Auto-send** off in the top bar sends every confident draft to Needs review instead.

## Demo script (3 minutes)

1. Home: point at the five status tiles, the categories and the performance strip ("handled automatically", "auto-replies flagged").
2. Customer side: Activation → eSIM → Activation failed → Just now → Mumbai → Skip → Send.
   The reply arrives instantly; the console shows it under **Auto-sent by AI** with its confidence and cited FAQ. Click **Looks good**.
3. Customer side: Network → Mobile data → Not working at all → Since this morning → **Yes** → Jodhpur →
   type "call me on 9876543210" → Send. The phone number is masked; the console shows "Human reply needed", linked to INC-008,
   with no outage claim in the draft. Edit and **Send reply**; it appears in the chat.
4. Home → **Needs review** → CMP-1044 → **Approve and send**.
5. Home → **Auto-sent by AI** → CMP-1047 → **Flag and correct** → send. The customer gets an "Update from our team" message,
   and the flag rate on Home changes.
6. Switch **Auto-send** off and repeat step 2: the same complaint now waits in Needs review.

## What the backend must return (P4)

`GET /complaints` and `POST /triage` return the `TriageResult` fields from `triage/schema.py`, plus:

| Field | Meaning |
|---|---|
| `status` | `needs`, `review`, `auto` or `done` |
| `created_at`, `service`, `location`, `channel` | from the complaint |
| `final_text`, `reviewed_by`, `reviewed_at` | after `POST /review` |
| `spot_check`, `checked`, `flagged`, `correction_text` | auto-sent quality checks |

`POST /review` dispositions: `approved`, `edited`, `rejected`, `auto_sent`, `checked`, `flagged`
(add the last three to `ReviewIn` in `triage/schema.py`).
For anything not yet reviewed, the UI works out `status` itself with `route()`.
CORS must allow the page's origin (already set in `app/main.py`).

## Rules the UI keeps

- The customer never sees confidence, labels or unapproved drafts.
- Nothing reaches the customer until an agent sends or approves it.
- Everything the customer types is masked before it is shown in the console or sent.
- All text is escaped before it is inserted into the page.
