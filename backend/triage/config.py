"""Backend settings. Thresholds live in common/policy.py (shared with evaluation); tuned linking
thresholds are read from modelling/artifacts/linking_thresholds.json when present."""
from __future__ import annotations

import os

from common import policy
from common.io import read_json
from common.paths import ARTIFACTS, KB, ROOT


def _load_dotenv() -> None:
    """Read ROOT/.env into the environment (python-dotenv if installed, else a minimal parser).
    Real environment variables win over the file."""
    path = ROOT / ".env"
    if not path.exists():
        return
    try:
        from dotenv import load_dotenv
        load_dotenv(path, override=False)
        return
    except ImportError:
        pass
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split(" #")[0].strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_dotenv()

DB_PATH = os.getenv("TRIAGE_DB", str(ROOT / "backend" / "triage.db"))
KB_DIR = KB
CLASSIFIER_PATH = ARTIFACTS / "classifier.joblib"

RETRIEVAL_BACKEND = os.getenv("RETRIEVAL_BACKEND", "auto")   # auto | rag | builtin (see triage/rag_adapter.py)
EMBEDDER = os.getenv("EMBEDDER", "tfidf")                 # tfidf | e5  (built-in retrieval only)
EMBEDDER_PATH = ARTIFACTS / f"embedder_{EMBEDDER}.joblib"

USE_ZEROSHOT = os.getenv("USE_ZEROSHOT", "0") == "1"      # needs transformers + model download
ZEROSHOT_MODEL_EN = "MoritzLaurer/deberta-v3-base-zeroshot-v1.1-all-33"
ZEROSHOT_MODEL_MULTI = "joeddav/xlm-roberta-large-xnli"

# LLM: "nvidia" (NVIDIA API, OpenAI-compatible: the LLM_answering branch), "openai_compatible",
# "ollama" (local), or "none" (templates only). Default: nvidia if NVIDIA_API_KEY is set, else ollama.
NVIDIA_BASE = "https://integrate.api.nvidia.com/v1"
NVIDIA_MODEL = "mistralai/mistral-large-4-1t-a52b"         # from the LLM_answering branch
LLM_BACKEND = os.getenv("LLM_BACKEND") or ("nvidia" if os.getenv("NVIDIA_API_KEY") else "ollama")
LLM_MODEL = os.getenv("LLM_MODEL") or (NVIDIA_MODEL if LLM_BACKEND == "nvidia" else "qwen2.5:3b-instruct")
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
LLM_API_BASE = os.getenv("LLM_API_BASE") or (NVIDIA_BASE if LLM_BACKEND == "nvidia" else "")
LLM_API_KEY = os.getenv("LLM_API_KEY") or os.getenv("NVIDIA_API_KEY", "")
LLM_TIMEOUT_S = float(os.getenv("LLM_TIMEOUT_S", "20" if LLM_BACKEND == "nvidia" else "10"))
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
