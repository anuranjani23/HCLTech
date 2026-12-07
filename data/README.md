# Data (owner: P1)

All data is synthetic or de-identified. Raw text may contain PII; everything under `processed/` is masked.

| Folder | Written by | Contents |
|---|---|---|
| `raw/` | you | `synthetic_complaints_B01.jsonl` (40 seeds), `telecom_corpus_supplimental.csv` (call transcripts, not committed: 22 MB), optional `Comcast_telecom_complaints_data.csv` from Kaggle |
| `seeds/` | `generation.mine_corpus`, `generation.import_comcast` | weakly labelled extra text |
| `generated/` | `generation.generate_synthetic` | synthetic batches in the B01 schema, raw text in `text` |
| `kb/` | `generation.build_kb` | approved FAQ / bulletins / resolved cases with source IDs and validity dates |
| `processed/` | `preprocessing.build_dataset` | `complaints.jsonl`, `train.csv`, `test.csv`, `seed_test.csv`, `dup_pairs.csv`, `data_report.json` |

## Schema (one complaint)

`complaint_id, text_masked, category (Network|Billing|Recharge|Activation|Other), intent, urgency (High|Normal|Needs review),
is_ambiguous, language (English|Hinglish|Hindi), operator, service (Mobile|Fiber|Broadband), location, timestamp, channel,
incident_group (same id = same incident), source, origin (b01|generated|weak), split (train|test|seed_test)`

## Rules

- B01 is the human-curated held-out set (`seed_test`). Do not copy its sentences into templates.
- Incident groups never cross the train/test boundary.
- The split is frozen once metrics are reported: change `--seed` only before that.
