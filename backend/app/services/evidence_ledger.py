from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import List, Optional, Tuple
from sqlalchemy.orm import Session

from ..models import Claim, ClaimHistory, Document
from ..schemas import ExtractedClaimSchema


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10].upper()}"


def _is_expired(valid_until: Optional[datetime], now: datetime) -> bool:
    if not valid_until:
        return False
    vu = valid_until if valid_until.tzinfo else valid_until.replace(tzinfo=timezone.utc)
    return vu < now


def _subjects_match(s1: str, s2: str) -> bool:
    a = s1.strip().lower()
    b = s2.strip().lower()
    if a == b or a in b or b in a:
        return True
    stop = {"the", "a", "an", "for", "of", "in", "on", "notice", "revised", "rumor", "postponed", "updated"}
    ta = {t for t in a.replace("/", " ").replace("-", " ").split() if len(t) > 1 and t not in stop}
    tb = {t for t in b.replace("/", " ").replace("-", " ").split() if len(t) > 1 and t not in stop}
    if not ta or not tb:
        return False
    overlap = len(ta & tb) / max(1, min(len(ta), len(tb)))
    return overlap >= 0.5


def record_claims_in_ledger(
    db: Session,
    document: Document,
    extracted: List[ExtractedClaimSchema],
) -> Tuple[List[Claim], List[ClaimHistory]]:
    """
    Persist extracted claims into the Temporal Evidence Ledger while enforcing:
    - Newer upload != newer fact
    - Authority hierarchy (lower numeric level = higher authority; 1 > 2 > 3 > 4)
    - Explicit supersession vs conflict flagging
    - Complete ClaimHistory audit trail
    """
    now = datetime.now(timezone.utc)
    created_claims: List[Claim] = []
    history_entries: List[ClaimHistory] = []

    for item in extracted:
        subj_key = item.subject.strip()
        attr_key = item.attribute.strip().lower()
        norm_val = (item.normalized_value or item.value).strip().lower()

        # Find existing active/current/conflicted claims in the same institution for same subject & attribute
        same_attr_claims = (
            db.query(Claim)
            .join(Document, Claim.source_document_id == Document.document_id)
            .filter(
                Document.institution == document.institution,
                Claim.attribute == attr_key,
                Claim.status.in_(["CURRENT", "UNVERIFIED", "CONFLICTED"]),
            )
            .all()
        )
        existing_candidates = [c for c in same_attr_claims if _subjects_match(c.normalized_subject, subj_key)]

        new_claim_id = _new_id("CLM")
        initial_status = "CURRENT" if document.authority_level <= 2 and not item.uncertainty_reason else "UNVERIFIED"
        if _is_expired(document.valid_until, now):
            initial_status = "EXPIRED"

        initial_verif = (
            "VERIFIED_CURRENT"
            if (document.authority_level == 1 and document.published_at_known and not item.uncertainty_reason)
            else "UNVERIFIED"
        )
        supersedes_id: Optional[str] = None

        for old in existing_candidates:
            if old.normalized_value.lower() == norm_val:
                # Same value restated in a newer/equal document; keep old if higher authority, else mark current
                if document.supersedes_document_id == old.source_document_id:
                    old.status = "SUPERSEDED"
                    old.verification_status = "VERIFIED_HISTORICAL"
                    supersedes_id = old.claim_id
                    hist = ClaimHistory(
                        history_id=_new_id("HST"),
                        claim_id=new_claim_id,
                        previous_claim_id=old.claim_id,
                        subject=subj_key,
                        attribute=attr_key,
                        old_value=old.value,
                        new_value=item.value,
                        previous_source_id=old.source_document_id,
                        new_source_id=document.document_id,
                        changed_at=now,
                        reason="Restated in revised document version",
                        verification_status=initial_verif,
                    )
                    db.add(hist)
                    history_entries.append(hist)
                continue

            # Value differs! Evaluate temporal and authority rules
            explicit_supersedes = document.supersedes_document_id == old.source_document_id
            higher_or_equal_auth = document.authority_level <= old.source_authority

            newer_pub = False
            if document.published_at_known and old.published_at is not None:
                doc_pub = (
                    document.published_at
                    if document.published_at.tzinfo
                    else document.published_at.replace(tzinfo=timezone.utc)
                )
                old_pub = (
                    old.published_at
                    if old.published_at.tzinfo
                    else old.published_at.replace(tzinfo=timezone.utc)
                )
                newer_pub = doc_pub > old_pub

            if (explicit_supersedes or newer_pub) and higher_or_equal_auth:
                old.status = "SUPERSEDED"
                old.verification_status = "VERIFIED_HISTORICAL"
                supersedes_id = old.claim_id
                reason = (
                    f"Superseded by explicit revision {document.document_id}"
                    if explicit_supersedes
                    else f"Superseded by newer {document.source_type} notice ({document.document_id})"
                )
                hist = ClaimHistory(
                    history_id=_new_id("HST"),
                    claim_id=new_claim_id,
                    previous_claim_id=old.claim_id,
                    subject=subj_key,
                    attribute=attr_key,
                    old_value=old.value,
                    new_value=item.value,
                    previous_source_id=old.source_document_id,
                    new_source_id=document.document_id,
                    changed_at=now,
                    reason=reason,
                    verification_status=initial_verif,
                )
                db.add(hist)
                history_entries.append(hist)
            else:
                # Rule 1, 5, 6: Cannot silently override higher authority or unknown chronology -> CONFLICTED
                old.status = "CONFLICTED"
                old.verification_status = "CONFLICTED"
                initial_status = "CONFLICTED"
                initial_verif = "CONFLICTED"
                if not higher_or_equal_auth:
                    reason = (
                        f"Authority conflict: {document.document_id} (level {document.authority_level}) "
                        f"cannot override {old.source_document_id} (level {old.source_authority})"
                    )
                else:
                    reason = (
                        f"Uncertain chronology between {old.source_document_id} and {document.document_id} "
                        f"(publication date unknown or not strictly newer)"
                    )
                hist = ClaimHistory(
                    history_id=_new_id("HST"),
                    claim_id=new_claim_id,
                    previous_claim_id=old.claim_id,
                    subject=subj_key,
                    attribute=attr_key,
                    old_value=old.value,
                    new_value=item.value,
                    previous_source_id=old.source_document_id,
                    new_source_id=document.document_id,
                    changed_at=now,
                    reason=reason,
                    verification_status="CONFLICTED",
                )
                db.add(hist)
                history_entries.append(hist)

        new_claim = Claim(
            claim_id=new_claim_id,
            claim_type=item.claim_type,
            normalized_subject=subj_key,
            attribute=attr_key,
            value=item.value,
            normalized_value=norm_val,
            unit=item.unit,
            original_text=item.original_text,
            source_document_id=document.document_id,
            page_number=item.page_number or 1,
            source_authority=document.authority_level,
            extraction_confidence=item.confidence,
            observed_at=now,
            published_at=document.published_at,
            valid_from=document.valid_from or document.published_at,
            valid_until=document.valid_until,
            last_verified_at=now if initial_verif == "VERIFIED_CURRENT" else None,
            status=initial_status,
            supersedes_claim_id=supersedes_id,
            verification_status=initial_verif,
            uncertainty_reason=item.uncertainty_reason,
        )
        db.add(new_claim)
        created_claims.append(new_claim)

    db.commit()
    for c in created_claims:
        db.refresh(c)
    return created_claims, history_entries
