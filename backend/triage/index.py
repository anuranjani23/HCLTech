"""In-memory index of past complaints for duplicate linking. A small dataset needs no FAISS:
vectors are normalized, so cosine similarity is one matrix product."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

import numpy as np


@dataclass
class Entry:
    complaint_id: str
    text: str
    exact_key: str
    vector: np.ndarray | None
    category: str
    intent: str | None
    service: str | None
    operator: str | None
    location: str | None
    timestamp: datetime
    cluster_id: str | None = None


@dataclass
class ComplaintIndex:
    entries: list[Entry] = field(default_factory=list)

    def add(self, e: Entry) -> None:
        self.entries = [x for x in self.entries if x.complaint_id != e.complaint_id] + [e]   # idempotent (T-08)

    def get(self, complaint_id: str) -> Entry | None:
        return next((e for e in self.entries if e.complaint_id == complaint_id), None)

    def __len__(self) -> int:
        return len(self.entries)
