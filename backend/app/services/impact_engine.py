from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict, Optional

from ..config import DEFAULT_FRESHNESS_HOURS, DEFAULT_WEIGHTS
from ..models import Claim, Document
from ..schemas import ImpactAssessment, PolicyAction, QueryIntent

CATEGORY_VOLATILITY = {
    "Registration notices": 0.85,
    "Event announcements": 0.70,
    "Examination schedules": 0.65,
    "Placement notices": 0.70,
    "Assignment deadlines": 0.75,
    "College policies": 0.25,
    "General announcements": 0.40,
}


def _to_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def compute_claim_impact(
    claim: Claim,
    document: Document,
    intent: QueryIntent,
    weights: Optional[Dict[str, float]] = None,
    freshness_hours: Optional[Dict[str, float]] = None,
    now: Optional[datetime] = None,
) -> ImpactAssessment:
    """
    Compute decision-aware impact score:
      R = wV * V + wI * I + wA * A + wU * U
    and return policy decision (REUSE | VERIFY | ESCALATE | ABSTAIN)
    independently of any LLM.
    """
    w = weights or DEFAULT_WEIGHTS
    fresh_map = freshness_hours or DEFAULT_FRESHNESS_HOURS
    current_time = now or datetime.now(timezone.utc)

    # 1. Volatility (V) in [0, 1]
    volatility = CATEGORY_VOLATILITY.get(document.category, 0.50)

    # 2. Decision Impact (I) in [0, 1]
    attr_lower = claim.attribute.lower()
    if intent.required_attributes:
        if attr_lower in [a.lower() for a in intent.required_attributes]:
            decision_impact = 0.95
        elif any(a.lower() in attr_lower or attr_lower in a.lower() for a in intent.required_attributes):
            decision_impact = 0.80
        else:
            decision_impact = 0.15
    else:
        decision_impact = 0.60

    # 3. Age relative to freshness target (A) in [0, 1]
    freshness_target = float(fresh_map.get(document.category, 24.0))
    ref_time = _to_utc(claim.last_verified_at) or _to_utc(claim.published_at) or _to_utc(claim.observed_at) or current_time
    age_hours = max(0.0, (current_time - ref_time).total_seconds() / 3600.0)
    age_risk = min(1.0, age_hours / max(1.0, freshness_target))
    is_stale = age_hours > freshness_target

    # 4. Evidence uncertainty (U) in [0, 1]
    uncertainty = max(0.0, min(1.0, 1.0 - claim.extraction_confidence))
    if claim.uncertainty_reason:
        uncertainty = min(1.0, uncertainty + 0.25)
    if not document.published_at_known:
        uncertainty = min(1.0, uncertainty + 0.15)
    if claim.source_authority >= 3:
        uncertainty = min(1.0, uncertainty + 0.20)

    score = (
        w.get("volatility", 0.20) * volatility
        + w.get("decision_impact", 0.35) * decision_impact
        + w.get("age_risk", 0.25) * age_risk
        + w.get("uncertainty", 0.20) * uncertainty
    )
    score = round(max(0.0, min(1.0, score)), 4)

    # Policy Engine (strictly deterministic, separate from LLM)
    policy_decision: PolicyAction
    reason: str

    if claim.status == "CONFLICTED" or claim.verification_status == "CONFLICTED":
        policy_decision = "ESCALATE"
        reason = "Conflicting authoritative or chronological evidence requires escalation."
    elif intent.intent == "HISTORICAL":
        policy_decision = "REUSE"
        reason = "Historical query can safely reuse stored historical/superseded claim."
    elif claim.status == "EXPIRED" and intent.requires_current_evidence:
        policy_decision = "VERIFY"
        reason = "Claim validity period has expired; verification required to check for updated evidence."
    elif decision_impact < 0.30 and claim.status in ("CURRENT", "SUPERSEDED", "HISTORICAL"):
        policy_decision = "REUSE"
        reason = "Claim is low-impact for the current question; verification skipped to save tokens."
    elif claim.source_authority >= 4 and not document.published_at_known:
        policy_decision = "ABSTAIN"
        reason = "Source is unverified with unknown publication date; insufficient reliability."
    elif is_stale or claim.verification_status == "UNVERIFIED" or uncertainty >= 0.40:
        if decision_impact >= 0.50 or score >= 0.50:
            policy_decision = "VERIFY"
            reason = (
                f"Claim selected for verification (impact={score:.2f}, "
                f"{'exceeds freshness target' if is_stale else 'unverified/uncertain evidence'})."
            )
        else:
            policy_decision = "REUSE"
            reason = "Claim impact below verification threshold; reusing stored evidence."
    else:
        policy_decision = "REUSE"
        reason = "Claim is within freshness target and verified; reusing cached evidence."

    return ImpactAssessment(
        claim_id=claim.claim_id,
        subject=claim.normalized_subject,
        attribute=claim.attribute,
        value=claim.value,
        volatility=round(volatility, 3),
        decision_impact=round(decision_impact, 3),
        age_risk=round(age_risk, 3),
        uncertainty=round(uncertainty, 3),
        impact_score=score,
        freshness_target_hours=freshness_target,
        age_hours=round(age_hours, 2),
        is_stale=is_stale,
        policy_decision=policy_decision,
        reason=reason,
    )
