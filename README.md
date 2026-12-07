# Telecom Complaint Triage Assistant (TeleResolve AI)

HCLTech Future Ready AI Engineer Hackathon, Use Case 1. A decision-support tool for a human agent:
it masks personal data, classifies a complaint with confidence, links duplicates, retrieves approved
evidence, suggests a next action and drafts a customer-safe reply **for agent review**. It never sends
messages, issues refunds, changes accounts or invents service status.

## Layout: one folder per part of the team

```
common/          shared code: label taxonomy, PII masking, text normalization, thresholds, embedder
data/
  raw/           given data: synthetic_complaints_B01.jsonl (+ telecom_corpus_supplimental.csv, not committed)
  seeds/         weak labels mined from the corpus (optional)
  generated/     synthetic batches (G01 = 708 complaints)
  processed/     masked, validated, split data + duplicate pairs   <- modelling and the backend read this
  kb/            approved FAQ, outage bulletins, resolved cases     <- the ONE knowledge base everyone uses
  history/       5,000 past complaints indexed by the RAG package  (never used for training)
generation/      expands the dataset and builds the KB                         [data-processing]
preprocessing/   mask PII -> validate -> de-duplicate -> split -> pairs        [data-processing]
modelling/       train, evaluate, tune linking thresholds                      [modelling]
retrieval/       RAG: Chroma + multilingual e5 + BM25, duplicates + evidence   [feature/rag-duplicates]
evaluation/      RAG evaluation set, results and example outputs               [feature/rag-duplicates]
llm_answering/   NVIDIA / Mistral answering prototype                          [LLM_answering]
backend/
  triage/        the engine: intake, classify, link+retrieve (RAG or built-in), gate, action, draft, safety
  app/           FastAPI + SQLite, the API the frontend calls
  tests/         T-01..T-15 + integration tests
frontend/        agent console + customer chat                                 [frontend-ui]
tests/           RAG package tests (run when chromadb is installed)
run_all.py       data -> models -> RAG index -> demo database -> tests
```

How one complaint flows through everyone's part:

```
frontend chat ──POST /triage──▶ backend/app ──▶ backend/triage/pipeline.py
   1 intake + PII mask (common/pii.py)
   2 classify: modelling/artifacts/classifier.joblib (category, intent, urgency, ambiguity)
   3 duplicates + evidence: retrieval/ RAG package via triage/rag_adapter.py
                           (falls back to built-in TF-IDF linking + KB scoring if RAG isn't installed or fails)
   4 confidence gate + next-best action (rules)
   5 draft: NVIDIA Mistral via triage/llm.py, checked by triage/safety.py (template if anything fails)
   6 store in SQLite ──▶ frontend agent console (GET /complaints, POST /review)
```

## Run it

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows   (Mac/Linux: source .venv/bin/activate)
pip install -r requirements.txt     # includes the RAG packages; first RAG run downloads e5 (~470 MB)
copy .env.example .env              # then put your NVIDIA_API_KEY in .env (optional)

python run_all.py                   # data -> models -> RAG index -> demo database -> tests (a few minutes the first time)
uvicorn backend.app.main:app --reload --port 8000
```

In a second terminal: `cd frontend` then `python -m http.server 5500`, and open http://localhost:5500.
The badge at the top right shows **Live API**. Check http://localhost:8000/health to see what is active:

```json
{"classifier": true, "retrieval": "rag (Chroma + e5 + BM25)", "llm": "nvidia: mistralai/...", ...}
```

Every part degrades safely, so the demo never breaks:

| Part | Full mode | If it's missing or fails |
|---|---|---|
| Duplicates + evidence | `retrieval/` RAG package (`RETRIEVAL_BACKEND=auto` uses it once `python -m retrieval ingest` has run) | built-in TF-IDF linking and KB scoring (`retrieval_backend: "builtin"` in the result) |
| Drafts + duplicate verifier | NVIDIA API (`NVIDIA_API_KEY` in `.env`), Mistral | safe template drafts; borderline duplicates stay "possible" |
| Zero-shot second opinion | `pip install transformers torch`, `USE_ZEROSHOT=1` | gate runs on the supervised model alone |

Without the RAG packages or an API key, `pip install -r requirements.txt` can be cut down to the "core"
block, and everything still runs offline.

## The data

| Set | Rows | What it is |
|---|---|---|
| `data/raw/synthetic_complaints_B01.jsonl` | 40 | your hand-written seeds. **Never trained on**: kept as the `seed_test` set |
| `data/generated/synthetic_G01.jsonl` | 708 | template generator: 24 incident clusters, 38 look-alike hard negatives, 45 ambiguous, 3 languages, PII in ~20% |
| `data/seeds/corpus_weak.jsonl` | 330 | client sentences from the call-centre corpus, keyword-labelled (weak, opt-in with `--use-weak`) |
| `data/kb/` | 37 docs | 20 FAQ, 11 bulletins (one expired, one unapproved draft), 6 resolved cases |
| `data/history/historical_complaints.jsonl` | 5,000 | RAG team's search history (B01 + 4,960 variants); only indexed by `retrieval/`, never trained on |

More data: `python -m generation.generate_synthetic --batch G02 --seed 8`, then re-run from `preprocess`.
For more natural wording: `python -m generation.llm_paraphrase --in data/generated/synthetic_G01.jsonl`.

## Results (from `modelling/reports/`)

| Set | Keyword rules (manual-triage stand-in) | TF-IDF + LR | Urgency: recall on High | Errors the gate sends to a human |
|---|---|---|---|---|
| Generated test (178) | 0.71 acc | **0.96 acc / 0.96 macro-F1** | 1.00 | 7 of 7 (flags 8% of complaints) |
| B01 seed test (40) | 0.83 acc | **0.95 acc / 0.93 macro-F1** | 1.00 | 2 of 2 (flags 10%) |

Duplicate linking (TF-IDF): the metadata filter (same operator, service, city, within 24 h) cuts falsely
linked look-alikes from up to 13 to **0** of 511 hard negatives; precision@3 = 1.0, recall@3 = 0.78 on the generated test.
Median triage time is about 13 ms per complaint without an LLM.

**Read these honestly.** The generated test shares the generator's templates, so it is optimistic; B01 is the
fairer number but has only 40 rows. TF-IDF cannot match a Hindi complaint to an English one about the same
outage; those pairs are only shown as "possible" until the e5 embedder or the LLM verifier is enabled.

## How the backend decides (design doc sections 2-3)

1. **Intake**: mask phone numbers, emails, account IDs and names before anything else; detect language; read operator and service from the text when missing.
2. **Classify**: TF-IDF + logistic regression heads for category, intent and urgency (keyword rules can only raise urgency), an ambiguity detector, and optional zero-shot.
3. **Link + retrieve (RAG)**: the `retrieval/` package searches history and the KB with e5 + BM25 + rank fusion, applies its compatibility gates and evidence validation, and `rag_adapter.py` maps the result to our links and evidence (POSSIBLE_DUPLICATE candidates go to the LLM verifier). **Built-in fallback**: pre-filter by service, location, 24 h window, top-2 categories and operator; then exact match, cosine ≥ t_high is "likely", the borderline band goes to the LLM verifier, and with no LLM it stays "possible". The LLM never creates a link the filter rejected.
4. **Retrieve**: only approved, unexpired KB docs. Bulletins must match operator, service and location. FAQ scoring combines embedding similarity with the classifier's intent.
5. **Gate**: vague, low confidence, ambiguous, disagreement, possible incident without a bulletin, account-dependent, or no evidence means needs a human.
6. **Action**: a rule lookup (share bulletin, check outage, troubleshoot, escalate, clarify), always citing its source.
7. **Draft (NVIDIA Mistral)**: the LLM sees only the masked complaint, evidence and action, and returns JSON that is validated. `safety.py` blocks refunds, timelines, amounts, unsupported numbers, uncited sources and outage claims without a bulletin. Any failure falls back to a template.
8. **Store**: everything goes to SQLite (9 tables from the design doc), with every LLM call in `model_calls`.
