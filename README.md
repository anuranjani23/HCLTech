# Telecom Complaint Triage Assistant: data, models and backend

HCLTech Future Ready AI Engineer Hackathon, Use Case 1. A decision-support tool for a human agent:
it masks personal data, classifies a complaint with confidence, links duplicates, retrieves approved
evidence, suggests a next action and drafts a customer-safe reply **for agent review**. It never sends
messages, issues refunds, changes accounts or invents service status.

## Layout: each stage is its own folder

```
common/          shared code: label taxonomy, PII masking, text normalization, thresholds, embedder
data/
  raw/           what you were given: synthetic_complaints_B01.jsonl, telecom_corpus_supplimental.csv
  seeds/         weak labels mined from the corpus (optional)
  generated/     synthetic batches (G01 = 708 complaints)
  processed/     masked, validated, split data + duplicate pairs   <- modelling and the backend read this
  kb/            approved FAQ, outage bulletins, resolved cases     <- RAG evidence
generation/      expands the dataset and builds the KB (writes only to data/)
preprocessing/   clean -> mask PII -> validate -> de-duplicate -> split -> pairs (writes only to data/processed)
modelling/       train, evaluate, tune linking thresholds (writes only to modelling/artifacts and reports)
backend/
  triage/        the engine: intake, classify, link, retrieve, gate, action, draft, safety
  app/           FastAPI + SQLite, the API the frontend calls
  tests/         T-01..T-15 from the design doc
frontend/        (already in the repo) agent console + customer chat
run_all.py       runs generation -> preprocessing -> modelling -> seed DB -> tests
```

The stages only talk through files, so each person can work on their folder independently:

```
data/raw ──generation──▶ data/generated, data/kb ──preprocessing──▶ data/processed ──modelling──▶ modelling/artifacts
                                                                                                        │
frontend ◀──── HTTP ────▶ backend/app (FastAPI, SQLite) ◀── backend/triage (loads artifacts + data/kb) ◀┘
```

## Run it

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows   (Mac/Linux: source .venv/bin/activate)
pip install -r requirements.txt
# put telecom_corpus_supplimental.csv in data/raw/ (optional; only the corpus-mining step uses it)

python run_all.py                  # about 1 minute: data -> models -> demo database -> 16 tests
uvicorn backend.app.main:app --reload --port 8000
```

Then open the frontend (`cd frontend && python -m http.server 5500`). It switches from demo data to
**Live API** automatically. Optional upgrades are switched on in `.env` (see `.env.example`):

| Upgrade | How | What it improves |
|---|---|---|
| LLM drafts and duplicate verifier | install Ollama, `ollama pull qwen2.5:3b-instruct` | fluent drafts; borderline duplicates confirmed as "related" |
| Multilingual embeddings | `pip install sentence-transformers`, `EMBEDDER=e5`, `python -m modelling.tune_linking --embedder e5` | links Hindi and English complaints about the same outage |
| Zero-shot second opinion | `pip install transformers torch`, `USE_ZEROSHOT=1` | model disagreement check (T-10) |

Without any of them, everything still works: templates replace LLM drafts, TF-IDF replaces e5, and the
gate runs without the second opinion.

## The data

| Set | Rows | What it is |
|---|---|---|
| `data/raw/synthetic_complaints_B01.jsonl` | 40 | your hand-written seeds. **Never trained on**: kept as the `seed_test` set |
| `data/generated/synthetic_G01.jsonl` | 708 | template generator: 24 incident clusters, 38 look-alike hard negatives, 45 ambiguous, 3 languages, PII in ~20% |
| `data/seeds/corpus_weak.jsonl` | 330 | client sentences from the call-centre corpus, keyword-labelled (weak, opt-in with `--use-weak`) |
| `data/kb/` | 37 docs | 20 FAQ, 11 bulletins (one expired, one unapproved draft), 6 resolved cases |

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
3. **Link**: pre-filter by service, location, 24 h window, top-2 categories and operator; then exact match, cosine ≥ t_high is "likely", the borderline band goes to the LLM verifier, and with no LLM it stays "possible". The LLM never creates a link the filter rejected.
4. **Retrieve**: only approved, unexpired KB docs. Bulletins must match operator, service and location. FAQ scoring combines embedding similarity with the classifier's intent.
5. **Gate**: vague, low confidence, ambiguous, disagreement, possible incident without a bulletin, account-dependent, or no evidence means needs a human.
6. **Action**: a rule lookup (share bulletin, check outage, troubleshoot, escalate, clarify), always citing its source.
7. **Draft**: the LLM sees only the masked complaint, evidence and action, and returns JSON that is validated. `safety.py` blocks refunds, timelines, amounts, unsupported numbers, uncited sources and outage claims without a bulletin. Any failure falls back to a template.
8. **Store**: everything goes to SQLite (9 tables from the design doc), with every LLM call in `model_calls`.
