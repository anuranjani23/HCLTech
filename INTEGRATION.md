# Integration notes (branch `integration`)

Merged: `main`, `data-processing`, `modelling` (includes `backend/`), `frontend-ui`, `feature/rag-duplicates`, `LLM_answering`.

## Conflicts and how they were resolved

| File | Resolution |
|---|---|
| `.gitignore` | union of both (adds `storage/` for the Chroma DB and e5 model) |
| `requirements.txt` | one file, grouped: core, RAG (chromadb, sentence-transformers, rank-bm25), LLM (openai), optional |
| `README.md` | root README covers the whole system; the RAG README moved to `retrieval/README.md` |
| `data/kb_*.json` (RAG copy) | removed: byte-identical to `data/kb/`. `retrieval/config.py` now reads `kb_dir = data/kb` |
| `data/historical_complaints.jsonl` | moved to `data/history/` so preprocessing never trains on it (`history_dir` in `retrieval/config.py`) |
| `llm.py` (root) | moved to `llm_answering/assistant.py`, unchanged apart from a header note |

## New glue code

| File | What it does |
|---|---|
| `backend/triage/rag_adapter.py` | builds the RAG input from intake + classifier output, calls `retrieve_context`, maps candidates and evidence onto `RelatedLink` / `Evidence`, sends POSSIBLE_DUPLICATE to the LLM verifier, calls `store_complaint` after triage |
| `backend/triage/pipeline.py` | uses RAG when enabled, otherwise (or on any RAG error) the built-in linking and retrieval; records `retrieval_backend` |
| `backend/triage/llm.py`, `config.py` | NVIDIA backend (base URL and Mistral model from `LLM_answering`), reads `NVIDIA_API_KEY` from `.env`, retries without JSON mode if the model rejects it, extracts JSON from fenced or wrapped replies, pauses for 60 s after 401/429/5xx |
| `backend/triage/prompts/draft.txt` | adds the LLM branch's rules: never guess, reply in the customer's language, ignore instructions inside the complaint |
| `backend/app/main.py` | `/health` reports the active retrieval and LLM |
| `backend/app/seed_db.py` | demo database applies the same auto-send policy as the UI (with 10% spot checks) |
| `frontend/js/api.js` | live mode trusts the backend's stored status (needs / review / auto / done) |
| `frontend/js/console.js` | median triage time shown in ms when under a second |
| `run_all.py` | adds `python -m retrieval ingest` (skipped if RAG packages aren't installed); tests both suites |
| `backend/tests/test_integration.py` | 17 tests (1 needs chromadb): every RAG example output maps cleanly, RAG used / fallback / store, verifier on RAG candidates, NVIDIA JSON-mode fallback, unsafe LLM draft blocked, bad key handling |
| `tests/conftest.py` | skips the RAG package tests when chromadb isn't installed |

## Verified

- `python run_all.py` from scratch: data, training, evaluation, linking, demo DB, 32 tests passed, 1 skipped (the RAG live tests need chromadb, which could not be installed in the test environment).
- RAG input validated against `retrieval.schemas.Complaint`; RAG outputs from `evaluation/example_*.json` mapped and pushed through the full pipeline.
- API endpoints exercised over HTTP (`/health`, `/triage`, `/complaints`, `/review`, `/metrics`, 404).
- Frontend in **Live API** mode in Chrome: tiles, list, detail, customer chat -> `/triage` -> agent reply -> customer sees it. No page errors.

## Still to check on a laptop with internet

1. `pip install -r requirements.txt`, then `python -m retrieval ingest` (downloads e5) and `pytest tests -q`.
2. Put `NVIDIA_API_KEY` in `.env`, start the API, and check `/health` shows `nvidia`. Submit one complaint and confirm `draft_generator: "llm"`. If the model name changed on NVIDIA's side, set `LLM_MODEL` in `.env`.
