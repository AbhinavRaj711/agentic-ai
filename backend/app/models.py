from __future__ import annotations

from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from .database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Document(Base):
    __tablename__ = "documents"

    document_id = Column(String(64), primary_key=True, index=True)
    title = Column(String(255), nullable=False)
    institution = Column(String(128), nullable=False, index=True)
    category = Column(String(64), nullable=False, index=True)
    source_name = Column(String(255), nullable=False)
    source_type = Column(String(64), nullable=False)  # official | trusted | unverified
    authority_level = Column(Integer, nullable=False, default=2)  # 1..4
    source_url = Column(String(512), nullable=True)

    uploaded_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    discovered_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    published_at = Column(DateTime(timezone=True), nullable=True)  # Unknown if None
    published_at_known = Column(Boolean, nullable=False, default=False)
    valid_from = Column(DateTime(timezone=True), nullable=True)
    valid_until = Column(DateTime(timezone=True), nullable=True)

    document_version = Column(Integer, nullable=False, default=1)
    content_hash = Column(String(64), nullable=False, index=True)
    extracted_text = Column(Text, nullable=False)
    page_count = Column(Integer, nullable=False, default=1)
    processing_status = Column(String(32), nullable=False, default="PROCESSED")
    supersedes_document_id = Column(String(64), ForeignKey("documents.document_id"), nullable=True)

    claims = relationship("Claim", back_populates="document", cascade="all, delete-orphan")


class Claim(Base):
    __tablename__ = "claims"

    claim_id = Column(String(64), primary_key=True, index=True)
    claim_type = Column(String(64), nullable=False, index=True)
    normalized_subject = Column(String(255), nullable=False, index=True)
    attribute = Column(String(128), nullable=False, index=True)
    value = Column(String(512), nullable=False)
    normalized_value = Column(String(512), nullable=False)
    unit = Column(String(64), nullable=True)
    original_text = Column(Text, nullable=False)

    source_document_id = Column(
        String(64), ForeignKey("documents.document_id", ondelete="CASCADE"), nullable=False, index=True
    )
    page_number = Column(Integer, nullable=True, default=1)
    source_authority = Column(Integer, nullable=False, default=2)
    extraction_confidence = Column(Float, nullable=False, default=0.75)

    observed_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    published_at = Column(DateTime(timezone=True), nullable=True)
    valid_from = Column(DateTime(timezone=True), nullable=True)
    valid_until = Column(DateTime(timezone=True), nullable=True)
    last_verified_at = Column(DateTime(timezone=True), nullable=True)

    # CURRENT | HISTORICAL | SUPERSEDED | UNVERIFIED | CONFLICTED | EXPIRED
    status = Column(String(32), nullable=False, default="UNVERIFIED", index=True)
    supersedes_claim_id = Column(String(64), nullable=True)
    # VERIFIED_CURRENT | VERIFIED_HISTORICAL | CONFLICTED | UNVERIFIED | SOURCE_UNAVAILABLE
    verification_status = Column(String(32), nullable=False, default="UNVERIFIED", index=True)
    uncertainty_reason = Column(String(255), nullable=True)

    document = relationship("Document", back_populates="claims")


class ClaimHistory(Base):
    __tablename__ = "claim_history"

    history_id = Column(String(64), primary_key=True, index=True)
    claim_id = Column(String(64), nullable=False, index=True)
    previous_claim_id = Column(String(64), nullable=True)
    subject = Column(String(255), nullable=False)
    attribute = Column(String(128), nullable=False)
    old_value = Column(String(512), nullable=True)
    new_value = Column(String(512), nullable=True)
    previous_source_id = Column(String(64), nullable=True)
    new_source_id = Column(String(64), nullable=True)
    changed_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    reason = Column(String(512), nullable=False)
    verification_status = Column(String(32), nullable=False, default="UNVERIFIED")


class DocumentDiff(Base):
    __tablename__ = "document_diffs"

    diff_id = Column(String(64), primary_key=True, index=True)
    old_document_id = Column(String(64), nullable=False, index=True)
    new_document_id = Column(String(64), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    exact_diff_lines = Column(JSON, nullable=False, default=list)
    normalized_similarity = Column(Float, nullable=False, default=0.0)
    changed_claims = Column(JSON, nullable=False, default=list)
    added_claims = Column(JSON, nullable=False, default=list)
    removed_claims = Column(JSON, nullable=False, default=list)
    conflicts = Column(JSON, nullable=False, default=list)
    summary = Column(Text, nullable=False, default="")


class VerificationLog(Base):
    __tablename__ = "verification_logs"

    log_id = Column(String(64), primary_key=True, index=True)
    claim_id = Column(String(64), nullable=False, index=True)
    query_text = Column(String(512), nullable=True)
    policy_decision = Column(String(32), nullable=False)  # REUSE | VERIFY | ESCALATE | ABSTAIN
    verification_status = Column(String(32), nullable=False)
    source_inspected = Column(String(255), nullable=True)
    source_authority = Column(Integer, nullable=True)
    cache_hit = Column(Boolean, nullable=False, default=False)
    tokens_used = Column(Integer, nullable=False, default=0)
    latency_ms = Column(Float, nullable=False, default=0.0)
    notes = Column(Text, nullable=False, default="")
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)


class VerificationCache(Base):
    __tablename__ = "verification_cache"

    cache_key = Column(String(128), primary_key=True)
    claim_id = Column(String(64), nullable=False, index=True)
    verification_status = Column(String(32), nullable=False)
    verified_value = Column(String(512), nullable=False)
    evidence_source_id = Column(String(64), nullable=True)
    cached_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    expires_at = Column(DateTime(timezone=True), nullable=False)


class QueryLog(Base):
    __tablename__ = "query_logs"

    query_id = Column(String(64), primary_key=True, index=True)
    query_text = Column(Text, nullable=False)
    institution = Column(String(128), nullable=True)
    mode = Column(String(32), nullable=False)  # datapulse | ordinary_rag | full_verification
    intent = Column(String(32), nullable=False)
    answer = Column(Text, nullable=False)
    abstained = Column(Boolean, nullable=False, default=False)
    claims_reused = Column(Integer, nullable=False, default=0)
    claims_verified = Column(Integer, nullable=False, default=0)
    claims_escalated = Column(Integer, nullable=False, default=0)
    input_tokens = Column(Integer, nullable=False, default=0)
    output_tokens = Column(Integer, nullable=False, default=0)
    api_calls = Column(Integer, nullable=False, default=0)
    latency_ms = Column(Float, nullable=False, default=0.0)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)


class AppSettings(Base):
    __tablename__ = "app_settings"

    key = Column(String(64), primary_key=True)
    value = Column(JSON, nullable=False)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
