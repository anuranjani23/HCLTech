# TeleResolve AI — Telecom Complaint Triage Assistant

A hackathon prototype (HCLTech Future Ready AI Engineer Hackathon, Use Case 1) that helps a telecom support agent **classify complaints with confidence**, **link duplicates and related incidents**, **retrieve approved evidence**, **suggest a next action** and **draft a customer-safe reply for review**.

It is decision support, not automation: it never issues refunds, changes accounts or invents service status.

## Problem

Service desks receive large volumes of complaints about network outages, billing errors, recharge failures and activation. Manual triage is slow, duplicate complaints about the same outage are handled one by one, and replies are inconsistent. A naive AI assistant makes this worse if it confidently guesses a category, links unrelated complaints because they share a keyword, or promises a refund or a restoration time it cannot back up.

TeleResolve AI needs to be fast where the evidence is clear, and hand the case to a person, with a reason, where it is not.

## Implemented features

- **PII masking first:** phone numbers, emails, account IDs and names are replaced with `[PHONE]`, `[EMAIL]`, `[ACCOUNT]` and `[NAME]` before anything is stored, logged or sent to a model.
- **Classification with confidence:** category (Network, Billing, Recharge, Activation, Other), 19 intents and urgency from a TF-IDF + logistic regression model trained on English, Hinglish and Hindi complaints. Keyword rules can only *raise* urgency, so a critical case is never hidden.
- **Ambiguity detection:** a separate model and a vague-text rule catch complaints like "its not working" that look confidently like Network but give nothing to act on.
- **Duplicate and incident linking:** exact, semantic and borderline matches, restricted to the same operator, service and city within 24 hours. This stops "same keyword, different incident" false links.
- **Evidence retrieval (RAG):** hybrid search (multilingual e5 + BM25 + rank fusion) over approved FAQs, outage bulletins and resolved cases. Expired and unapproved documents are filtered out before scoring, and every suggestion cites its source ID.
- **Confidence gate and three-tier routing:**
  - **Auto-sent by AI:** confidence ≥ 0.85, the models agree, evidence is cited, the safety check passed and nothing is risky. This is an operator switch, and a random 10% of these replies also go to a spot check.
  - **Needs review:** the agent approves or edits the AI draft.
  - **Needs your reply:** low confidence, ambiguity, a possible outage without a bulletin, money or account issues, or no evidence.
- **Constrained drafting:** an NVIDIA-hosted Mistral model writes the reply only from the retrieved evidence. A deterministic safety check blocks refunds, timelines, amounts, unsupported numbers, uncited sources and outage claims without a bulletin. Any failure falls back to a safe template.
- **Agent console and customer chat:** a dashboard of status and category tiles, complaint lists and a detail view (evidence, related complaints, why-this-label terms, suggested action, editable draft), plus a simulated customer chat that offers tap options instead of free text.
- **Full audit trail:** every prediction, evidence ID, draft, agent decision and LLM call (model, prompt version, latency, hashes) is stored in SQLite.

## Stack

| Layer | Technology |
|---|---|
| Frontend | HTML, CSS, JavaScript (no build step) |
| Backend | Python, FastAPI, Uvicorn, Pydantic |
| Classification | scikit-learn: TF-IDF (word + character n-grams) + logistic regression |
| Retrieval (RAG) | ChromaDB, `intfloat/multilingual-e5-small`, BM25, reciprocal rank fusion |
| LLM | NVIDIA API (OpenAI-compatible), Mistral; temperature 0, JSON output, 20 s timeout |
| Database | SQLite (9 audit tables from the design) |
| Tests | pytest |

## Repository structure

```text
common/            # Shared code: labels, PII masking, text normalization, thresholds, embedder
data/
  raw/             # Hand-written seed complaints (B01): held out, never trained on
  generated/       # Synthetic complaints (708) from generation/
  processed/       # Masked, validated, split data + labelled duplicate pairs
  kb/              # Approved FAQs, outage bulletins, resolved cases (the single knowledge base)
  history/         # 5,000 past complaints for duplicate search
generation/        # Synthetic data generator and knowledge-base builder
preprocessing/     # Mask -> validate -> de-duplicate -> split -> duplicate pairs
modelling/         # Train, evaluate, tune linking thresholds; artifacts/ and reports/
retrieval/         # RAG package: Chroma + e5 + BM25, duplicates + evidence validation
evaluation/        # RAG evaluation queries, results and example outputs
llm_answering/     # NVIDIA / Mistral answering prototype
backend/
  triage/          # Engine: intake, classify, link + retrieve, gate, action, draft, safety
  app/             # FastAPI endpoints, SQLite persistence, demo database seeding
  tests/           # Design test cases T-01..T-15 + integration tests
frontend/          # Agent console + customer chat
tests/             # RAG package tests
run_all.py         # One command: data -> models -> RAG index -> demo database -> tests
INTEGRATION.md     # How the team branches were merged and connected
```

## Run locally

**Requirements:** Python 3.11+.

From the repository root, create and activate a Python environment:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install numpy pandas scikit-learn joblib "pydantic>=2.10" fastapi uvicorn python-dotenv pytest
```

This core install runs the whole system offline. To also enable the RAG package (larger: it installs PyTorch and downloads the e5 model on first use):

```powershell
pip install "chromadb>=1.0,<2" "sentence-transformers>=5,<7" rank-bm25==0.2.2
```

Create a **local** `.env` file from the template. Do not commit it:

```powershell
copy .env.example .env
```

```dotenv
NVIDIA_API_KEY=your-nvidia-api-key    # optional: without it, replies use safe templates
RETRIEVAL_BACKEND=auto                # auto | rag | builtin
```

Build the data, train and evaluate the models, index the knowledge base and seed a demo database:

```powershell
python run_all.py
```

Start the API:

```powershell
python -m uvicorn backend.app.main:app --reload --port 8000
```

Check what is active at **http://localhost:8000/health**:

```json
{"ok": true, "classifier": true, "retrieval": "rag (Chroma + e5 + BM25)", "llm": "nvidia: mistralai/...", "indexed_complaints": 100}
```

In a second terminal:

```powershell
cd frontend
python -m http.server 5500
```

Open **http://localhost:5500**. The badge at the top right shows **Live API**. If the backend is not running, the frontend switches to demo data automatically.

## Demo walkthrough

| Case | What to do | What the system does |
|---|---|---|
| Confident, safe case | Chat: SIM and activation → eSIM → Activation failed → Just now → Mumbai → type *"scanned the eSIM QR but it says activation pending for 2 days"* → Send | Confidence 0.97, cites FAQ-ACT-002, passes safety, **auto-sent**. The reply appears instantly and is listed under *Auto-sent by AI* for checking |
| Possible outage | Chat: Network → Mobile data → Not working at all → Since this morning → **Yes** → Jodhpur → *"call me on 9876543210"* → Send | Phone number masked, urgency **Needs review**, action *"check approved outage information and escalate if unconfirmed"*, no outage claim in the draft. The agent edits and sends |
| Confirmed outage | API or console: Airtel fiber, red LOS light, HSR Layout, Bengaluru | Matches approved bulletin **OUT-DEMO-001**, links the related complaints, action *share bulletin* |
| Ambiguous | Free text: *"its not working"* | Flagged as vague, routed to a human with a clarifying question |
| Safety check | Turn **Auto-send** off and repeat the first case | Same draft now waits in *Needs review*: a human decides |

## Expected results

Run `python run_all.py`. Reports are written to `modelling/reports/`.

| Measure | Result |
|---|---:|
| Complaints after preprocessing | 740 (522 train, 178 test, 40 held-out B01) |
| Complaints with PII masked | 187 |
| Category accuracy, held-out B01 (40) | **0.95** (keyword-rules baseline: 0.83) |
| Category accuracy / macro-F1, generated test (178) | 0.96 / 0.96 |
| Recall on High urgency | 1.00 |
| Misclassifications sent to a human by the gate | 7 of 7 (test), 2 of 2 (B01), flagging 8–10% of complaints |
| Look-alike complaints falsely linked (with metadata filter) | **0** of 511 hard negatives |
| Duplicate retrieval, generated test | precision@3 = 1.00, recall@3 = 0.78 |
| Draft safety pass rate | 100% (unsafe LLM drafts replaced by templates) |
| Median triage time (without LLM) | ~15–30 ms per complaint (vs ~2 min manual) |
| Tests | 32 passed, 1 skipped without chromadb |

The generated test set shares the generator's templates, so its score is optimistic. The B01 set, written separately and never trained on, is the fairer measure, but it has only 40 complaints.

## API overview

- `/docs` — interactive API documentation
- `GET /health` — status: classifier, retrieval mode, LLM, indexed complaints
- `POST /triage` — submit a complaint (text, channel, service, operator, location, timestamp); returns the full triage result
- `GET /complaints` — all complaints with results and status (`?status=needs|review|auto|done`, `?category=`)
- `GET /complaints/{id}` — one complaint
- `GET /queue` — complaints waiting for an agent
- `POST /review` — `approved`, `edited`, `rejected`, `auto_sent`, `checked` or `flagged`, with optional edited text
- `GET /metrics` — triage time, acceptance rate, safety pass rate, LLM usage
- `GET /kb` — approved knowledge-base documents

The API never sends anything to a real customer. The customer chat in the frontend is a simulation.

## Tests

```powershell
python -m pytest backend/tests tests -q
```

These cover the design test cases T-01 to T-15: a normal case with FAQ evidence, duplicates, ambiguity, shared keyword but a different incident, no evidence, blocked promises, PII masking, idempotent reruns, order-independent linking, model disagreement, verifier "no" and invalid JSON, LLM unavailable, uncited sources and expired bulletins. They also cover integration with the RAG package and the NVIDIA LLM. The RAG package's own tests run when `chromadb` is installed.

## Deployment notes

- The frontend is static files and can be hosted anywhere. Point it at a deployed backend with `?api=https://your-backend` or by editing `frontend/js/config.js`.
- Backend start command (from the repository root): `uvicorn backend.app.main:app --host 0.0.0.0 --port $PORT`.
- Add the frontend's origin to the CORS list in `backend/app/main.py`.
- Run `python run_all.py` (or at least `modelling.train` and `retrieval ingest`) on the server before starting. Model files and the Chroma index are not committed.
- SQLite and the Chroma index live on local disk. On hosts with an ephemeral filesystem they disappear on restart, so use persistent storage for anything beyond a demo.
- Keep `NVIDIA_API_KEY` in the host's secret settings, never in the repository.

## Known limitations and future work

- **Synthetic data:** training data is template-generated, and the held-out B01 set is only 40 complaints. Real complaints will be messier, and the reported accuracy should not be read as production accuracy.
- **Chat wording:** the option-only chat turns button taps into short sentences the model rarely saw in training, so those complaints get lower confidence. They are routed to a human safely, but rarely auto-send unless the customer adds a sentence. Next step: train on chat-style text.
- **Cross-language duplicates:** the built-in TF-IDF fallback cannot match a Hindi complaint to an English one about the same outage; those links stay "possible". The RAG package's multilingual e5 model or the LLM verifier closes this gap.
- **Confidence is not calibrated:** thresholds (0.60 gate, 0.85 auto-send) were checked on test data. Temperature scaling is future work.
- **External dependencies:** LLM drafting depends on the NVIDIA API, its key and the configured model name. If the API is unavailable, the system falls back to templates rather than failing.
- **Outage status:** only approved bulletins confirm an outage. Neighbour reports are a signal, not confirmation, and there is no live network-status feed.
- **Prototype scope:** single agent view, no login, SQLite storage.
- **Future enhancements:** live outage-feed integration, fine-tuned multilingual encoder, calibrated confidence, feedback-driven retraining from agent edits, role-based access, production monitoring.
