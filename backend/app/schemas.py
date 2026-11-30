from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


ClaimStatus = Literal[
    "CURRENT",
    "HISTORICAL",
    "SUPERSEDED",
    "UNVERIFIED",
    "CONFLICTED",
    "EXPIRED",
]

VerificationStatus = Literal[
    "VERIFIED_CURRENT",
    "VERIFIED_HISTORICAL",
    "CONFLICTED",
    "UNVERIFIED",
    "SOURCE_UNAVAILABLE",
]

PolicyAction = Literal["REUSE", "VERIFY", "ESCALATE", "ABSTAIN"]
QueryIntentType = Literal["CURRENT", "HISTORICAL", "COMPARATIVE", "PREDICTIVE", "GENERAL"]
AnswerMode = Literal["datapulse", "ordinary_rag", "full_verification"]


class ExtractedClaimSchema(BaseModel):
    claim_type: str
    subject: str
    attribute: str
    value: str
    normalized_value: Optional[str] = None
    unit: Optional[str] = None
    original_text: str = ""
    page_number: Optional[int] = 1
    source_document_id: Optional[str] = None
    confidence: float = Field(ge=0.0, le=1.0, default=0.75)
    uncertainty_reason: Optional[str] = None


class DocumentCreateText(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    institution: str = Field(..., min_length=1, max_length=128)
    category: str = Field(..., min_length=1, max_length=64)
    source_name: str = Field(default="Manual Submission", max_length=255)
    source_type: Literal["official", "trusted", "unverified"] = "official"
    authority_level: int = Field(default=1, ge=1, le=4)
    source_url: Optional[str] = None
    published_at: Optional[datetime] = None
    valid_from: Optional[datetime] = None
    valid_until: Optional[datetime] = None
    supersedes_document_id: Optional[str] = None
    text: str = Field(..., min_length=1)


class DocumentOut(BaseModel):
    document_id: str
    title: str
    institution: str
    category: str
    source_name: str
    source_type: str
    authority_level: int
    source_url: Optional[str] = None
    uploaded_at: datetime
    discovered_at: datetime
    published_at: Optional[datetime] = None
    published_at_known: bool
    valid_from: Optional[datetime] = None
    valid_until: Optional[datetime] = None
    document_version: int
    content_hash: str
    extracted_text: str
    page_count: int
    processing_status: str
    supersedes_document_id: Optional[str] = None
    claim_count: int = 0

    model_config = {"from_attributes": True}


class ClaimOut(BaseModel):
    claim_id: str
    claim_type: str
    normalized_subject: str
    attribute: str
    value: str
    normalized_value: str
    unit: Optional[str] = None
    original_text: str
    source_document_id: str
    source_title: Optional[str] = None
    institution: Optional[str] = None
    category: Optional[str] = None
    page_number: Optional[int] = None
    source_authority: int
    extraction_confidence: float
    observed_at: datetime
    published_at: Optional[datetime] = None
    valid_from: Optional[datetime] = None
    valid_until: Optional[datetime] = None
    last_verified_at: Optional[datetime] = None
    status: str
    supersedes_claim_id: Optional[str] = None
    verification_status: str
    uncertainty_reason: Optional[str] = None

    model_config = {"from_attributes": True}


class ClaimHistoryOut(BaseModel):
    history_id: str
    claim_id: str
    previous_claim_id: Optional[str] = None
    subject: str
    attribute: str
    old_value: Optional[str] = None
    new_value: Optional[str] = None
    previous_source_id: Optional[str] = None
    new_source_id: Optional[str] = None
    changed_at: datetime
    reason: str
    verification_status: str

    model_config = {"from_attributes": True}


class QueryIntent(BaseModel):
    intent: QueryIntentType
    entities: List[str] = Field(default_factory=list)
    required_attributes: List[str] = Field(default_factory=list)
    decision_context: str = "general inquiry"
    requires_current_evidence: bool = True


class ImpactAssessment(BaseModel):
    claim_id: str
    subject: str
    attribute: str
    value: str
    volatility: float
    decision_impact: float
    age_risk: float
    uncertainty: float
    impact_score: float
    freshness_target_hours: float
    age_hours: float
    is_stale: bool
    policy_decision: PolicyAction
    reason: str


class ClaimEvidenceItem(BaseModel):
    claim_id: str
    subject: str
    attribute: str
    value: str
    status: str
    verification_status: str
    policy_decision: PolicyAction
    impact_score: float
    source_document_id: str
    source_title: str
    source_authority: int
    published_at: Optional[datetime] = None
    last_verified_at: Optional[datetime] = None
    confidence: float
    cache_hit: bool = False
    reason: str


class QueryRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=1000)
    institution: Optional[str] = None
    mode: AnswerMode = "datapulse"
    verify_external_url: Optional[str] = None


class QueryResponse(BaseModel):
    query_id: str
    query: str
    mode: AnswerMode
    intent: QueryIntent
    answer: str
    abstained: bool
    evidence: List[ClaimEvidenceItem] = Field(default_factory=list)
    historical_changes: List[ClaimHistoryOut] = Field(default_factory=list)
    reasoning_trace: List[str] = Field(default_factory=list)
    metrics: Dict[str, Any] = Field(default_factory=dict)


class DocumentDiffOut(BaseModel):
    diff_id: str
    old_document_id: str
    new_document_id: str
    old_title: Optional[str] = None
    new_title: Optional[str] = None
    created_at: datetime
    exact_diff_lines: List[str]
    normalized_similarity: float
    changed_claims: List[Dict[str, Any]]
    added_claims: List[Dict[str, Any]]
    removed_claims: List[Dict[str, Any]]
    conflicts: List[Dict[str, Any]]
    summary: str


class CompareDocumentsRequest(BaseModel):
    old_document_id: str
    new_document_id: str


class BenchmarkCase(BaseModel):
    case_id: str
    query: str
    institution: Optional[str] = None
    expected_keywords: List[str]
    forbidden_stale_keywords: List[str] = Field(default_factory=list)


class BenchmarkRunRequest(BaseModel):
    cases: Optional[List[BenchmarkCase]] = None


class ModeMetrics(BaseModel):
    mode: AnswerMode
    answer_accuracy: float
    stale_answer_rate: float
    claims_verified: int
    input_tokens: int
    output_tokens: int
    api_calls: int
    latency_ms: float


class BenchmarkReport(BaseModel):
    run_at: datetime
    total_cases: int
    summary: List[ModeMetrics]
    case_results: List[Dict[str, Any]]


class SettingsPayload(BaseModel):
    llm_provider: Literal["deterministic", "gemini", "openai"] = "deterministic"
    weights: Dict[str, float]
    freshness_hours: Dict[str, float]
    budgets: Dict[str, int]
    authority_labels: Dict[str, str]
