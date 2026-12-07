from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HISTORY = "historical_complaints"
KNOWLEDGE = {"kb_faq": "faq", "kb_bulletins": "bulletin", "kb_resolved": "resolved"}


@dataclass(frozen=True)
class Config:
    data_dir: Path = ROOT / "data"
    # Integration: the approved KB has one home (data/kb, written by generation/build_kb.py) and the
    # 5,000-row retrieval history lives in data/history so preprocessing never trains on it.
    kb_dir: Path = ROOT / "data" / "kb"
    history_dir: Path = ROOT / "data" / "history"
    db_dir: Path = ROOT / "storage" / "chroma"
    model_cache: Path = ROOT / "storage" / "models"
    model_name: str = "intfloat/multilingual-e5-small"
    batch_size: int = 64
    historical_limit: int = 25
    knowledge_limit: int = 20
    evidence_limit: int = 5
    semantic_min: float = 0.65
    strong_match: float = 0.85
    ambiguous_match: float = 0.65
    text_only_min: float = 0.84
    evidence_min: float = 0.74
    unclassified_evidence_min: float = 0.84
    related_hours: float = 48
    duplicate_hours: float = 168
    semantic_weight: float = 0.55
    location_weight: float = 0.20
    temporal_weight: float = 0.15
    service_weight: float = 0.10
    rrf_constant: int = 60
