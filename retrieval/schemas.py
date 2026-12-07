import math
from datetime import datetime
from typing import Literal

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from .preprocessing import clean, mask, normalize

MatchType = Literal[
    "EXACT_DUPLICATE",
    "SEMANTIC_DUPLICATE",
    "RELATED_INCIDENT",
    "POSSIBLE_DUPLICATE",
    "NO_MATCH",
]


class Complaint(BaseModel):
    model_config = ConfigDict(hide_input_in_errors=True, extra="ignore")

    complaint_id: str | None = Field(
        default=None, pattern=r"^[A-Za-z][A-Za-z0-9_-]{0,95}$"
    )
    text_masked: str = Field(min_length=1)
    category: str | None = None
    intent: str | None = None
    urgency: str | None = None
    confidence: float | None = None
    operator: str | None = None
    service: str | None = None
    location: str | None = None
    locality: str | None = None
    timestamp: AwareDatetime | None = None
    as_of: AwareDatetime | None = None
    customer_ref: str | None = Field(default=None, max_length=256)
    transaction_ref: str | None = Field(default=None, max_length=256)
    channel: str | None = None

    @field_validator("timestamp", "as_of", mode="before")
    @classmethod
    def require_datetime(cls, value):
        if value is not None and not isinstance(value, (str, datetime)):
            raise ValueError("supply a timezone-aware ISO 8601 timestamp")
        if isinstance(value, str):
            # Pydantic also accepts numeric strings as Unix timestamps.
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        return value

    @field_validator("text_masked", mode="before")
    @classmethod
    def normalize_query(cls, value):
        return clean(mask(clean(value))) if isinstance(value, str) else value

    @field_validator(
        "category",
        "intent",
        "urgency",
        "operator",
        "service",
        "location",
        "locality",
        "channel",
    )
    @classmethod
    def normalize_fields(cls, value, info):
        return normalize(value, info.field_name) or None if value else None

    @field_validator("confidence")
    @classmethod
    def finite_confidence(cls, value):
        if value is not None and not math.isfinite(value):
            raise ValueError("confidence must be finite")
        return value


class KnowledgeDocument(BaseModel):
    model_config = ConfigDict(hide_input_in_errors=True, extra="allow")

    source_id: str = Field(min_length=1)
    source_file: str
    type: Literal["faq", "bulletin", "resolved"]
    status: str = Field(min_length=1)
    title: str = Field(min_length=1)
    body: str = Field(min_length=1)
    category: str | None = None
    intent: str | None = None
    operator: str | None = None
    service: str | None = None
    location: str | None = None
    locality: str | None = None
    valid_from: AwareDatetime | None = None
    valid_to: AwareDatetime | None = None
    customer_steps: str | list[str] | None = None
    linked_incident: str | None = None

    @field_validator(
        "status", "category", "intent", "operator", "service", "location", "locality"
    )
    @classmethod
    def normalize_fields(cls, value, info):
        if not value:
            return value
        return (
            normalize(value, info.field_name).casefold()
            if info.field_name == "status"
            else normalize(value, info.field_name)
        )

    @model_validator(mode="after")
    def ordered_validity(self):
        if self.valid_from and self.valid_to and self.valid_to < self.valid_from:
            raise ValueError("valid_to precedes valid_from")
        return self


class Candidate(BaseModel):
    complaint_id: str
    text_masked: str
    source_file: str
    match_type: MatchType
    semantic_similarity: float
    composite_score: float
    candidate_incident_id: str | None = None
    matching_fields: list[str]
    conflicting_fields: list[str]
    missing_fields: list[str]
    issue_characteristics: dict[str, str]
    reason: str


class Evidence(KnowledgeDocument):
    semantic_similarity: float
    hybrid_score: float
    validation_status: Literal["passed"] = "passed"
    evidence_role: Literal[
        "approved_procedure", "incident_information", "historical_guidance"
    ]
    incident_status: str | None = None
    bulletin_assessment: dict | None = None


class DuplicateResult(BaseModel):
    match_found: bool = False
    related_incident_found: bool = False
    match_type: MatchType = "NO_MATCH"
    candidates: list[Candidate] = Field(default_factory=list)
    ambiguous_candidates: list[Candidate] = Field(default_factory=list)


class KnowledgeResult(BaseModel):
    evidence_available: bool = False
    retrieval_method: Literal["hybrid"] = "hybrid"
    collections_searched: list[str] = Field(default_factory=list)
    evidence: list[Evidence] = Field(default_factory=list)
    evidence_by_type: dict[str, list[str]] = Field(
        default_factory=lambda: {"faq": [], "bulletin": [], "resolved": []}
    )


class Validation(BaseModel):
    input_valid: bool = False
    evidence_valid: bool = False
    pii_safe: bool = True
    warnings: list[str] = Field(default_factory=list)
    review_required: bool = True


class Metrics(BaseModel):
    historical_search_ms: float = 0
    faq_search_ms: float = 0
    bulletin_search_ms: float = 0
    resolved_search_ms: float = 0
    knowledge_search_ms: float = 0
    validation_ms: float = 0
    total_latency_ms: float = 0
    historical_candidates_examined: int = 0
    valid_evidence_count: int = 0
    expired_bulletins_rejected: int = 0


class Context(BaseModel):
    schema_version: Literal["1.0"] = "1.0"
    complaint_id: str | None = None
    status: Literal["success", "insufficient_evidence", "invalid_input", "error"]
    original_query: str | None = None
    classification: dict = Field(default_factory=dict)
    metadata: dict = Field(default_factory=dict)
    retrieval_path: str | None = None
    duplicate_detection: DuplicateResult = Field(default_factory=DuplicateResult)
    knowledge_retrieval: KnowledgeResult = Field(default_factory=KnowledgeResult)
    augmented_context: dict = Field(default_factory=dict)
    validation: Validation = Field(default_factory=Validation)
    metrics: Metrics = Field(default_factory=Metrics)
