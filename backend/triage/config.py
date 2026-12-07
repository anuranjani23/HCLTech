"""Backend settings. Thresholds live in common/policy.py (shared with evaluation); tuned linking
thresholds are read from modelling/artifacts/linking_thresholds.json when present."""
from __future__ import annotations

import os

from common import policy
from common.io import read_json
from common.paths import ARTIFACTS, KB, ROOT

DB_PATH = os.getenv("TRIAGE_DB", str(ROOT / "backend" / "triage.db"))
KB_DIR = KB
CLASSIFIER_PATH = ARTIFACTS / "classifier.joblib"

EMBEDDER = os.getenv("EMBEDDER", "tfidf")                 # tfidf | e5
EMBEDDER_PATH = ARTIFACTS / f"embedder_{EMBEDDER}.joblib"

USE_ZEROSHOT = os.getenv("USE_ZEROSHOT", "0") == "1"      # needs transformers + model download
ZEROSHOT_MODEL_EN = "MoritzLaurer/deberta-v3-base-zeroshot-v1.1-all-33"
ZEROSHOT_MODEL_MULTI = "joeddav/xlm-roberta-large-xnli"

# LLM: "none" (templates only), "ollama", or "openai_compatible"
LLM_BACKEND = os.getenv("LLM_BACKEND", "ollama")
LLM_MODEL = os.getenv("LLM_MODEL", "qwen2.5:3b-instruct")
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
LLM_API_BASE = os.getenv("LLM_API_BASE", "")
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_TIMEOUT_S = float(os.getenv("LLM_TIMEOUT_S", "10"))
PROMPT_VERSION = "v1"

LOW_CONFIDENCE = policy.LOW_CONFIDENCE
AMBIGUITY_GAP = policy.AMBIGUITY_GAP
DISAGREEMENT_CAP = policy.DISAGREEMENT_CAP
TOP_K = policy.TOP_K
LINK_WINDOW_HOURS = policy.LINK_WINDOW_HOURS
EVIDENCE_TOP_K = policy.EVIDENCE_TOP_K
MANUAL_TRIAGE_SECONDS = 120


def thresholds() -> dict:
    path = ARTIFACTS / "linking_thresholds.json"
    tuned = read_json(path).get(EMBEDDER, {}) if path.exists() else {}
    return {**policy.DEFAULT_THRESHOLDS[EMBEDDER], **tuned}
