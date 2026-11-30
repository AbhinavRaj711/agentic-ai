from __future__ import annotations

import difflib
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List
from sqlalchemy.orm import Session

from ..models import Claim, Document, DocumentDiff


def _normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def compare_documents(
    db: Session,
    old_doc: Document,
    new_doc: Document,
) -> DocumentDiff:
    """
    Compare two documents at exact text, normalized text, and claim/attribute levels.
    Detects changed values, added claims, removed claims, and potential contradictions.
    """
    old_lines = old_doc.extracted_text.splitlines()
    new_lines = new_doc.extracted_text.splitlines()
    diff_lines = list(
        difflib.unified_diff(
            old_lines,
            new_lines,
            fromfile=f"{old_doc.document_id} ({old_doc.title})",
            tofile=f"{new_doc.document_id} ({new_doc.title})",
            lineterm="",
        )
    )

    norm_old = _normalize_text(old_doc.extracted_text)
    norm_new = _normalize_text(new_doc.extracted_text)
    similarity = round(difflib.SequenceMatcher(None, norm_old, norm_new).ratio(), 4)

    old_claims = db.query(Claim).filter(Claim.source_document_id == old_doc.document_id).all()
    new_claims = db.query(Claim).filter(Claim.source_document_id == new_doc.document_id).all()

    old_map: Dict[tuple, Claim] = {
        (c.normalized_subject.lower(), c.attribute.lower()): c for c in old_claims
    }
    new_map: Dict[tuple, Claim] = {
        (c.normalized_subject.lower(), c.attribute.lower()): c for c in new_claims
    }

    changed_claims: List[Dict[str, Any]] = []
    added_claims: List[Dict[str, Any]] = []
    removed_claims: List[Dict[str, Any]] = []
    conflicts: List[Dict[str, Any]] = []

    for key, new_c in new_map.items():
        if key in old_map:
            old_c = old_map[key]
            if old_c.normalized_value != new_c.normalized_value:
                entry = {
                    "subject": new_c.normalized_subject,
                    "attribute": new_c.attribute,
                    "old_value": old_c.value,
                    "new_value": new_c.value,
                    "old_claim_id": old_c.claim_id,
                    "new_claim_id": new_c.claim_id,
                    "resolution": "CONFLICTED" if new_c.status == "CONFLICTED" else "SUPERSEDED",
                }
                changed_claims.append(entry)
                if new_c.status == "CONFLICTED" or new_doc.authority_level > old_doc.authority_level:
                    conflicts.append(
                        {
                            "subject": new_c.normalized_subject,
                            "attribute": new_c.attribute,
                            "old_value": old_c.value,
                            "new_value": new_c.value,
                            "reason": (
                                f"Authority or chronology conflict: {new_doc.document_id} "
                                f"(authority {new_doc.authority_level}) vs {old_doc.document_id} "
                                f"(authority {old_doc.authority_level})"
                            ),
                        }
                    )
        else:
            added_claims.append(
                {
                    "subject": new_c.normalized_subject,
                    "attribute": new_c.attribute,
                    "value": new_c.value,
                    "claim_id": new_c.claim_id,
                }
            )

    for key, old_c in old_map.items():
        if key not in new_map:
            removed_claims.append(
                {
                    "subject": old_c.normalized_subject,
                    "attribute": old_c.attribute,
                    "value": old_c.value,
                    "claim_id": old_c.claim_id,
                }
            )

    summary = (
        f"Compared {old_doc.document_id} -> {new_doc.document_id}: "
        f"{len(changed_claims)} changed, {len(added_claims)} added, "
        f"{len(removed_claims)} removed, {len(conflicts)} conflicts "
        f"(normalized similarity {similarity:.0%})."
    )

    diff_record = DocumentDiff(
        diff_id=f"DIF_{uuid.uuid4().hex[:10].upper()}",
        old_document_id=old_doc.document_id,
        new_document_id=new_doc.document_id,
        created_at=datetime.now(timezone.utc),
        exact_diff_lines=diff_lines,
        normalized_similarity=similarity,
        changed_claims=changed_claims,
        added_claims=added_claims,
        removed_claims=removed_claims,
        conflicts=conflicts,
        summary=summary,
    )
    db.add(diff_record)
    db.commit()
    db.refresh(diff_record)
    return diff_record
