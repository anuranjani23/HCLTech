"""Shared contract between the engine, the API and the frontend (design doc section 10)."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class ComplaintIn(BaseModel):
    text: str = Field(min_length=3, max_length=2000)
    channel: str | None = None
    service: str | None = None
    operator: str | None = None
    location: str | None = None
    timestamp: datetime | None = None
    customer_ref: str | None = None
    complaint_id: str | None = None


class RelatedLink(BaseModel):
    complaint_id: str
    similarity: float
    link_type: Literal["exact", "likely", "related", "possible"]
    verifier_verdict: Literal["yes", "no", "unsure"] | None = None
    verifier_reason: str | None = None


class Evidence(BaseModel):
    source_id: str
    type: Literal["faq", "bulletin", "resolved"]
    score: float
    snippet: str
    title: str = ""
    customer_steps: str = ""     # customer-facing wording, used by template drafts


class TriageResult(BaseModel):
    complaint_id: str
    text_masked: str
    missing_fields: list[str] = []
    language: str = "English"
    operator: str | None = None
    service: str | None = None
    location: str | None = None
    channel: str | None = None
    created_at: str = ""

    category: str
    category_probs: dict[str, float] = {}
    intent: str | None = None
    urgency: str
    urgency_reasons: list[str] = []
    confidence: float
    zs_category: str | None = None
    zs_score: float | None = None
    agreement: bool | None = None
    ambiguous: bool = False
    top_terms: list[str] = []

    needs_human: bool
    needs_human_reason: str | None = None
    clarifying_question: str | None = None
    suggested_action: str
    action_key: str = ""
    action_reason: str = ""

    related: list[RelatedLink] = []
    cluster_id: str | None = None
    evidence: list[Evidence] = []

    draft_text: str
    draft_generator: Literal["llm", "template"]
    cited_ids: list[str] = []
    draft_safety_passed: bool
    safety_reasons: list[str] = []

    status: Literal["needs", "review", "auto", "done"] = "review"
    model_version: str = ""
    retrieval_backend: str = "builtin"   # "rag" (retrieval/ package) or "builtin"
    stage_ms: dict[str, float] = {}
    triage_ms: float = 0.0
    fallbacks: list[str] = []        # stages that used their fallback


class ReviewIn(BaseModel):
    complaint_id: str
    disposition: Literal["approved", "edited", "rejected", "auto_sent", "checked", "flagged"]
    edited_text: str | None = None
    agent_id: str = "agent-1"


def new_complaint_id() -> str:
    return f"C-{uuid.uuid4().hex[:8].upper()}"
