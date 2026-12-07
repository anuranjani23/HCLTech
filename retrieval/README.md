# Telecom complaint retrieval

This module takes a masked, upstream-classified telecom complaint and returns candidate historical relationships and validated knowledge evidence as JSON. The application decides whether to persist a complaint after review.

## Setup

Use Python 3.11 or newer. These commands use the existing Windows virtual environment.

~~~powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m retrieval ingest
.\.venv\Scripts\python.exe -m retrieval query evaluation/sample_input.json --output storage/context.json
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m evaluation.evaluate_retrieval
~~~

Initial ingestion downloads the public multilingual E5 model and builds the four persistent Chroma collections. The model and Chroma state live under the ignored `storage/` directory. After downloading, set `$env:HF_HUB_OFFLINE='1'` to run from the local model cache. Repeated ingestion reuses unchanged embeddings. The supplied seed files live under `data/` and stay unchanged during operation.

## Downstream integration

~~~python
import json
from pathlib import Path

from retrieval import retrieve_context, retrieve_evidence, search_duplicates, store_complaint

complaint = json.loads(Path("evaluation/sample_input.json").read_text(encoding="utf-8"))
context = retrieve_context(complaint)
~~~

- `retrieve_context(complaint)` searches history first and returns a versioned JSON-compatible dictionary. Its statuses are `success`, `insufficient_evidence`, `invalid_input`, and `error`. `duplicate_detection.candidates` contains supported relationships and `ambiguous_candidates` contains hypotheses for review. `knowledge_retrieval.evidence` carries the complete validated source text, applicable steps, provenance, and bulletin assessment. `augmented_context` groups the evidence by role and includes review constraints and clarification fields.
- `search_duplicates(complaint, top_k=5)` returns ranked candidates, including possible duplicates. `retrieve_evidence(complaint, top_k=3)` applies the history-first workflow, evidence validation, and cross-source ranking. These list APIs return an empty list for invalid complaint input. Operational errors propagate.
- `store_complaint(complaint)` adds an accepted complaint to historical search. Repeating the same accepted request returns the existing ID with `inserted: false`. Reusing a ticket ID for different data returns `conflict`. Persist and reuse the returned ID for self-match protection. Keep ticket IDs opaque and use upstream pseudonymous references.
- `as_of` controls the processing clock for historical replay. If omitted, processing uses the current UTC time. Supply timezone-aware ISO 8601 timestamps. Geography, service, and classification metadata are optional. Missing fields can reduce the support for a relationship or make a bulletin ineligible.
- After approved knowledge files change, run `python -m retrieval ingest` before starting the integration process. A running integration can refresh with `from retrieval.pipeline import get_pipeline` followed by `get_pipeline().reingest_knowledge()`. Reingestion removes deleted and newly unapproved records and refreshes BM25. Run one writing process per embedded database directory.

## Retrieval and evidence policy

1. Pydantic validates the complaint and preserves the upstream category, intent, urgency, and confidence. Normalization maps known aliases and can recover an explicitly named known locality. Common PII patterns are masked. References are compared using keyed digests and omitted from returned JSON. Preserve `storage/chroma/reference.key` with the database.
2. Historical search uses multilingual E5 cosine search and an independent normalized exact-text lookup. Scoped searches cover matching customer or transaction references and recent network reports with the same operator, service, city, and intent. The cutoff uses the earlier of the complaint timestamp and evaluation time. Reranking combines similarity, area, proximity, and service with weights `0.55`, `0.20`, `0.15`, and `0.10`. Category, intent, operator, and relevant references are compatibility gates. `retrieval/config.py` holds the thresholds and windows. Scores are heuristics.
3. Reliable history provides issue terms for retrieval and may identify a linked bulletin. The `incident_group` annotations stay outside the index and are looked up after a relationship has been established. A bulletin reached by a link must pass the same gates as a direct search hit. The three knowledge collections are searched on every context request. Eligibility is checked before global semantic and BM25 rankings are fused using `1 / (60 + rank)`.
4. FAQs support approved procedure. `resolved` records support historical guidance. Bulletins require a compatible operator, service, city, issue, and time. A bounded bulletin must be within its validity window at both the complaint and processing timestamps. A bulletin with an unspecified expiry can supply qualified area-level context and yields unknown current status. Overlapping plausible bulletins carry each other's source IDs. The output keeps individual customer impact and root cause unconfirmed.

E5 inputs use the model’s query and passage prefixes and unit-normalized vectors. Chroma collections use cosine distance, converted to similarity as `1 - distance`. [Model usage](https://huggingface.co/intfloat/multilingual-e5-small) · [Chroma collection configuration](https://docs.trychroma.com/docs/collections/configure)

If Chroma reports that an HNSW segment is unavailable, the pipeline scores stored vectors directly. If vector reads hit the same error, it re-encodes the selected stored passages for that request. [Chroma HNSW reader issue](https://github.com/chroma-core/chroma/issues/7946)

## Evaluation and limitations

The evaluation set contains manually labelled synthetic repeat contacts, new complaints, related incidents, and evidence validity challenges. Its query IDs and expected labels are outside the index. `evaluation/results.json` contains measurements and case-level results. The `evaluation/example_*.json` files contain complete example inputs and outputs.

The corpus contains 40 synthetic seed complaints and 4,960 generated variants. The 16 evaluation queries include three labelled repeats and two positive related-incident cases. The cosine-only comparator linked an identical recharge message for the wrong transaction and surfaced the expired bulletin `OUT-EXP-001`. Metadata-aware retrieval rejected both. At three results, the Indore query kept both plausible bulletins and the matching FAQ, leaving the historical resolution below the cutoff. Both bulletin assessments preserve the ambiguity.

The semantic-only comparator interprets top historical neighbors above the threshold as duplicate candidates and retrieves top knowledge neighbors by cosine similarity. The full mode adds compatibility checks, evidence validation, BM25, and rank fusion. Precision@K divides correct returns by the total K slots across all queries. Returned precision divides by items actually returned, which shows the effect of abstaining. Recall uses labelled relevant items. Hit rate and reciprocal rank use queries with a positive label. Duplicate false-positive rate uses queries without an expected duplicate. Related linking accuracy gives a positive query credit for finding a labelled incident candidate and a negative query credit for returning no related candidate. Invalid evidence rate measures returned items rejected by the deterministic eligibility policy. Latency measures warm local CPU retrieval and excludes startup, ingestion, and final JSON serialization.

This sample has limited coverage of issue phrasing, incident geography, and real-world error rates. Exact matching assumes upstream references correctly identify a customer or transaction. Candidate ranking uses approximate vector search. Narrow issue labels can suppress evidence when upstream classification is incomplete. Masking covers common patterns. Intake still requires synthetic or de-identified text because arbitrary names, addresses, and identifiers can escape pattern matching. Keep retrieved complaint and source text in data fields when passing them to the downstream prompt.
