from __future__ import annotations

import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple
import httpx
from sqlalchemy.orm import Session

from ..config import DEFAULT_BUDGETS, DEFAULT_FRESHNESS_HOURS, settings
from ..models import Claim, Document, VerificationCache, VerificationLog
from ..schemas import VerificationStatus
from .claim_extractor import extract_claims_deterministic
from .llm_client import estimate_tokens


def _to_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def verify_claim(
    db: Session,
    claim: Claim,
    document: Document,
    query_text: str,
    policy_decision: str,
    freshness_hours: Optional[Dict[str, float]] = None,
    external_url: Optional[str] = None,
    budget_state: Optional[Dict[str, int]] = None,
    budgets: Optional[Dict[str, int]] = None,
) -> Tuple[VerificationStatus, bool, int, float, str]:
    """
    Selective verification engine for a single claim.
    Returns (verification_status, cache_hit, tokens_used, latency_ms, notes).
    """
    t0 = time.perf_counter()
    now = datetime.now(timezone.utc)
    fresh_map = freshness_hours or DEFAULT_FRESHNESS_HOURS
    ttl_hours = float(fresh_map.get(document.category, 24.0))
    b_limits = budgets or DEFAULT_BUDGETS
    b_state = budget_state if budget_state is not None else {"claims_verified": 0, "tokens": 0, "external_calls": 0}

    # Check budgets (claim count and token limit)
    if b_state["claims_verified"] >= b_limits.get("max_claims_to_verify", 5):
        latency = (time.perf_counter() - t0) * 1000.0
        note = "Verification skipped: claim verification budget exhausted."
        _log_verification(db, claim, query_text, policy_decision, claim.verification_status, document.document_id, document.authority_level, False, 0, latency, note)
        return claim.verification_status, False, 0, latency, note

    if b_state["tokens"] >= b_limits.get("max_tokens", 8000):
        latency = (time.perf_counter() - t0) * 1000.0
        note = "Verification skipped: token budget exhausted."
        _log_verification(db, claim, query_text, policy_decision, claim.verification_status, document.document_id, document.authority_level, False, 0, latency, note)
        return claim.verification_status, False, 0, latency, note

    # 1. Check VerificationCache (strictly respecting expiration)
    cache_key = f"{claim.claim_id}:{claim.normalized_value}"
    cached = db.query(VerificationCache).filter(VerificationCache.cache_key == cache_key).first()
    if cached:
        exp = _to_utc(cached.expires_at)
        if exp and exp > now:
            latency = (time.perf_counter() - t0) * 1000.0
            note = f"Freshness-valid cache hit (expires {exp.isoformat()})."
            _log_verification(db, claim, query_text, policy_decision, cached.verification_status, cached.evidence_source_id or document.document_id, document.authority_level, True, 0, latency, note)
            return cached.verification_status, True, 0, latency, note

    b_state["claims_verified"] += 1
    tokens_used = 0

    # 2. Local DB cross-document inspection (same institution, subject, attribute)
    peer_claims = (
        db.query(Claim)
        .join(Document, Claim.source_document_id == Document.document_id)
        .filter(
            Document.institution == document.institution,
            Claim.normalized_subject.ilike(claim.normalized_subject),
            Claim.attribute == claim.attribute,
            Claim.claim_id != claim.claim_id,
        )
        .all()
    )

    contradictions: List[Claim] = []
    corroborations: List[Claim] = []
    for peer in peer_claims:
        tokens_used += estimate_tokens(peer.original_text)
        if peer.normalized_value != claim.normalized_value:
            # Check if peer is superseded by this claim
            if claim.supersedes_claim_id == peer.claim_id or peer.status == "SUPERSEDED":
                continue
            contradictions.append(peer)
        else:
            corroborations.append(peer)

    # 3. Optional user-supplied official URL verification
    url_note = ""
    if external_url and b_state["external_calls"] < b_limits.get("max_external_calls", 2):
        b_state["external_calls"] += 1
        try:
            with httpx.Client(timeout=8.0, follow_redirects=True) as client:
                resp = client.get(external_url)
                if resp.status_code == 200:
                    extracted = extract_claims_deterministic(
                        resp.text[:8000], document.title, external_url
                    )
                    tokens_used += estimate_tokens(resp.text[:2000])
                    matched = [
                        e for e in extracted
                        if e.attribute == claim.attribute and e.subject.lower() == claim.normalized_subject.lower()
                    ]
                    if matched:
                        if any((m.normalized_value or m.value).lower() != claim.normalized_value for m in matched):
                            url_note = f" Official URL ({external_url}) reports differing value."
                            claim.status = "CONFLICTED"
                            claim.verification_status = "CONFLICTED"
                        else:
                            url_note = f" Corroborated by official URL ({external_url})."
        except Exception:
            url_note = f" Official URL ({external_url}) unreachable."
    elif settings.search_provider == "none" and external_url is None:
        url_note = " Verified against local institutional evidence ledger."

    # 4. Determine final verification status
    new_status: VerificationStatus
    if claim.status == "CONFLICTED" or contradictions:
        new_status = "CONFLICTED"
        claim.status = "CONFLICTED"
        note = f"Found {len(contradictions)} conflicting claim(s) in local ledger.{url_note}"
    elif claim.status in ("SUPERSEDED", "HISTORICAL"):
        new_status = "VERIFIED_HISTORICAL"
        note = f"Verified historical/superseded record from {document.document_id}.{url_note}"
    elif document.authority_level <= 2 and (document.published_at_known or corroborations):
        new_status = "VERIFIED_CURRENT"
        claim.status = "CURRENT"
        note = (
            f"Verified against authoritative source {document.document_id} "
            f"(Level {document.authority_level}) with {len(corroborations)} corroborating record(s).{url_note}"
        )
    elif document.authority_level >= 4:
        new_status = "UNVERIFIED"
        note = f"Source {document.document_id} is unverified (Level 4); cannot promote to VERIFIED_CURRENT.{url_note}"
    else:
        new_status = "UNVERIFIED"
        note = f"Publication date unknown or insufficient authority for {document.document_id}.{url_note}"

    claim.verification_status = new_status
    claim.last_verified_at = now
    b_state["tokens"] += tokens_used

    # 5. Update VerificationCache with freshness TTL
    expires_at = now + timedelta(hours=ttl_hours)
    if cached:
        cached.verification_status = new_status
        cached.verified_value = claim.value
        cached.evidence_source_id = document.document_id
        cached.cached_at = now
        cached.expires_at = expires_at
    else:
        db.add(
            VerificationCache(
                cache_key=cache_key,
                claim_id=claim.claim_id,
                verification_status=new_status,
                verified_value=claim.value,
                evidence_source_id=document.document_id,
                cached_at=now,
                expires_at=expires_at,
            )
        )

    latency = (time.perf_counter() - t0) * 1000.0
    _log_verification(
        db,
        claim,
        query_text,
        policy_decision,
        new_status,
        document.document_id,
        document.authority_level,
        False,
        tokens_used,
        latency,
        note,
    )
    db.commit()
    return new_status, False, tokens_used, latency, note


def _log_verification(
    db: Session,
    claim: Claim,
    query_text: str,
    policy_decision: str,
    verification_status: str,
    source_inspected: str,
    source_authority: int,
    cache_hit: bool,
    tokens_used: int,
    latency_ms: float,
    notes: str,
):
    log = VerificationLog(
        log_id=f"VRF_{uuid.uuid4().hex[:10].upper()}",
        claim_id=claim.claim_id,
        query_text=query_text[:500],
        policy_decision=policy_decision,
        verification_status=verification_status,
        source_inspected=source_inspected,
        source_authority=source_authority,
        cache_hit=cache_hit,
        tokens_used=tokens_used,
        latency_ms=round(latency_ms, 2),
        notes=notes,
        created_at=datetime.now(timezone.utc),
    )
    db.add(log)
