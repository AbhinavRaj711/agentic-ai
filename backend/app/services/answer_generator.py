from __future__ import annotations

import math
import re
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy.orm import Session

from ..config import DEFAULT_BUDGETS, DEFAULT_FRESHNESS_HOURS, DEFAULT_WEIGHTS
from ..models import AppSettings, Claim, ClaimHistory, Document, QueryLog
from ..schemas import (
    AnswerMode,
    ClaimEvidenceItem,
    ClaimHistoryOut,
    QueryIntent,
    QueryResponse,
)
from .impact_engine import compute_claim_impact
from .intent_analyzer import analyze_intent
from .llm_client import LLMClient, estimate_tokens
from .verification_engine import verify_claim

ABSTAIN_MESSAGE = "I couldn't establish a sufficiently reliable current answer from the available evidence."


STOP_WORDS = {
    "the", "and", "for", "with", "what", "when", "where", "who", "how", "why",
    "is", "are", "was", "were", "can", "will", "from", "this", "that", "into",
    "about", "still", "been", "have", "has", "does", "did", "not", "all",
}


def _tokenize(text: str) -> List[str]:
    return [t for t in re.findall(r"[a-z0-9]+", text.lower()) if len(t) > 1 and t not in STOP_WORDS]


def _bm25_score(query_tokens: List[str], doc_tokens: List[str], avg_len: float = 40.0) -> float:
    if not query_tokens or not doc_tokens:
        return 0.0
    k1, b = 1.5, 0.75
    tf_map: Dict[str, int] = {}
    for t in doc_tokens:
        tf_map[t] = tf_map.get(t, 0) + 1
    doc_len = len(doc_tokens)
    score = 0.0
    for qt in set(query_tokens):
        tf = tf_map.get(qt, 0)
        if tf == 0:
            continue
        denom = tf + k1 * (1 - b + b * (doc_len / max(1.0, avg_len)))
        score += (tf * (k1 + 1)) / denom
    return score


def _load_runtime_config(db: Session) -> Tuple[Dict[str, float], Dict[str, float], Dict[str, int], Optional[str]]:
    rows = {r.key: r.value for r in db.query(AppSettings).all()}
    weights = rows.get("weights", DEFAULT_WEIGHTS)
    freshness = rows.get("freshness_hours", DEFAULT_FRESHNESS_HOURS)
    budgets = rows.get("budgets", DEFAULT_BUDGETS)
    provider = rows.get("llm_provider", {}).get("provider") if isinstance(rows.get("llm_provider"), dict) else None
    return weights, freshness, budgets, provider


def _retrieve_candidate_claims(
    db: Session,
    query: str,
    intent: QueryIntent,
    institution: Optional[str] = None,
    limit: int = 10,
) -> List[Tuple[Claim, Document, float]]:
    q = db.query(Claim, Document).join(Document, Claim.source_document_id == Document.document_id)
    if institution:
        q = q.filter(Document.institution == institution)

    rows = q.all()
    if not rows:
        return []

    q_tokens = _tokenize(query)
    scored: List[Tuple[Claim, Document, float]] = []
    for claim, doc in rows:
        claim_text = f"{claim.normalized_subject} {claim.attribute} {claim.value} {claim.original_text} {doc.title} {doc.category}"
        c_tokens = _tokenize(claim_text)
        score = _bm25_score(q_tokens, c_tokens, avg_len=30.0)

        # Boost exact entity match
        for ent in intent.entities:
            if ent.lower() in claim.normalized_subject.lower() or claim.normalized_subject.lower() in ent.lower():
                score += 3.0

        # Boost required attributes
        if claim.attribute.lower() in [a.lower() for a in intent.required_attributes]:
            score += 1.5

        if score >= 1.5:
            scored.append((claim, doc, score))

    scored.sort(key=lambda x: x[2], reverse=True)
    return scored[:limit]


def _format_date_human(dt: Optional[datetime]) -> str:
    if not dt:
        return "unknown date"
    return dt.strftime("%B %d, %Y").replace(" 0", " ")


def _synthesize_deterministic_answer(
    query: str,
    intent: QueryIntent,
    approved_evidence: List[ClaimEvidenceItem],
    historical_changes: List[ClaimHistoryOut],
    has_conflicts: bool,
) -> Tuple[str, bool]:
    if not approved_evidence:
        if has_conflicts:
            return (
                "Conflicting authoritative or chronological evidence was found for this query, "
                "so DataPulse has escalated the claims for review rather than asserting an unverified answer.",
                True,
            )
        return ABSTAIN_MESSAGE, True

    if intent.intent == "PREDICTIVE":
        base = ", ".join(f"{e.subject} {e.attribute}: {e.value}" for e in approved_evidence[:3])
        return (
            f"DataPulse does not treat future predictions as verified facts. "
            f"Based on currently verified records: {base}.",
            False,
        )

    if intent.intent == "HISTORICAL":
        hist_items = [e for e in approved_evidence if e.status in ("SUPERSEDED", "HISTORICAL")]
        target = hist_items or approved_evidence
        parts = [
            f"Originally, {e.subject} {e.attribute} was listed as {e.value} "
            f"(source: {e.source_title}, published {_format_date_human(e.published_at)})."
            for e in target[:4]
        ]
        return " ".join(parts), False

    if intent.intent == "COMPARATIVE":
        if historical_changes:
            lines = [
                f"- {h.subject} ({h.attribute}): {h.old_value} -> {h.new_value} ({h.reason})"
                for h in historical_changes[:5]
            ]
            return "Detected changes between document versions:\n" + "\n".join(lines), False
        parts = [f"{e.subject} {e.attribute}: {e.value} ({e.status})" for e in approved_evidence[:4]]
        return "No superseded revisions detected for the matched claims. Current records: " + "; ".join(parts), False

    # CURRENT or GENERAL
    current_items = [e for e in approved_evidence if e.status == "CURRENT"]
    if not current_items:
        current_items = [e for e in approved_evidence if e.status != "EXPIRED"]
    if not current_items:
        return ABSTAIN_MESSAGE, True

    facts = [f"{e.subject} {e.attribute} is {e.value}" for e in current_items[:4]]
    answer = ". ".join(facts) + "."

    if historical_changes:
        prev_desc = "; ".join(
            f"previously {h.attribute} was {h.old_value} (changed to {h.new_value})"
            for h in historical_changes[:3]
        )
        answer += f"\n\nRevision note: {prev_desc}."

    src_titles = sorted(set(e.source_title for e in current_items[:4]))
    answer += f"\n\nSupported by: {', '.join(src_titles)}."
    if has_conflicts:
        answer += "\n\nWarning: One or more related claims have unresolved conflicts and were excluded."

    return answer, False


def run_query_pipeline(
    db: Session,
    query: str,
    institution: Optional[str] = None,
    mode: AnswerMode = "datapulse",
    verify_external_url: Optional[str] = None,
) -> QueryResponse:
    t0 = time.perf_counter()
    weights, freshness_hours, budgets, provider = _load_runtime_config(db)
    llm_client = LLMClient(provider=provider)

    # Known subjects for intent matching
    subj_rows = db.query(Claim.normalized_subject).distinct().all()
    known_subjects = [r[0] for r in subj_rows]

    intent, in_tok, out_tok, api_calls = analyze_intent(query, known_subjects, llm_client)
    reasoning_trace: List[str] = [
        f"Intent classified as {intent.intent} (entities={intent.entities or ['general']}, attributes={intent.required_attributes or ['any']})."
    ]

    # MODE 1: ORDINARY RAG (Document-level BM25 retrieval, no temporal/policy verification)
    if mode == "ordinary_rag":
        doc_q = db.query(Document)
        if institution:
            doc_q = doc_q.filter(Document.institution == institution)
        docs = doc_q.all()
        q_tokens = _tokenize(query)
        scored_docs = sorted(
            ((d, _bm25_score(q_tokens, _tokenize(d.title + " " + d.extracted_text), 80.0)) for d in docs),
            key=lambda x: x[1],
            reverse=True,
        )
        top_docs = [d for d, s in scored_docs[:3] if s > 0.2]
        context = "\n\n---\n\n".join(f"[{d.document_id} - {d.title}]\n{d.extracted_text}" for d in top_docs)
        in_tok += estimate_tokens(query + "\n" + context)

        if not top_docs:
            answer = ABSTAIN_MESSAGE
            abstained = True
        else:
            llm_ans = None
            if llm_client.is_external_enabled():
                llm_ans, l_in, l_out, l_calls = llm_client.generate_text(
                    "Answer the user question using only the provided document excerpts.",
                    f"Context:\n{context}\n\nQuestion: {query}",
                )
                in_tok += l_in
                out_tok += l_out
                api_calls += l_calls
            if llm_ans:
                answer = llm_ans
            else:
                # Deterministic RAG baseline: concatenates retrieved document snippets without temporal filtering
                snippets = [f"From {d.title}: {d.extracted_text.strip()[:280]}" for d in top_docs]
                answer = "\n\n".join(snippets)
            out_tok += estimate_tokens(answer)
            abstained = False

        reasoning_trace.append(
            f"Ordinary RAG retrieved {len(top_docs)} full document(s) without claim-level temporal filtering or freshness checks."
        )
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        qid = f"QRY_{uuid.uuid4().hex[:10].upper()}"
        db.add(
            QueryLog(
                query_id=qid,
                query_text=query,
                institution=institution,
                mode=mode,
                intent=intent.intent,
                answer=answer,
                abstained=abstained,
                claims_reused=0,
                claims_verified=0,
                claims_escalated=0,
                input_tokens=in_tok,
                output_tokens=out_tok,
                api_calls=api_calls,
                latency_ms=latency_ms,
            )
        )
        db.commit()
        return QueryResponse(
            query_id=qid,
            query=query,
            mode=mode,
            intent=intent,
            answer=answer,
            abstained=abstained,
            evidence=[],
            historical_changes=[],
            reasoning_trace=reasoning_trace,
            metrics={
                "claims_reused": 0,
                "claims_verified": 0,
                "claims_escalated": 0,
                "input_tokens": in_tok,
                "output_tokens": out_tok,
                "api_calls": api_calls,
                "latency_ms": latency_ms,
            },
        )

    # MODE 2 (full_verification) & MODE 3 (datapulse)
    candidates = _retrieve_candidate_claims(db, query, intent, institution=institution, limit=8)
    reasoning_trace.append(f"Retrieved {len(candidates)} candidate claim(s) from Temporal Evidence Ledger.")

    # Filter status by intent
    filtered: List[Tuple[Claim, Document, float]] = []
    for c, d, s in candidates:
        if intent.intent == "HISTORICAL":
            filtered.append((c, d, s))
        elif intent.intent == "COMPARATIVE":
            filtered.append((c, d, s))
        else:
            # For CURRENT/GENERAL/PREDICTIVE, exclude superseded unless needed for history note
            if c.status not in ("SUPERSEDED", "HISTORICAL"):
                filtered.append((c, d, s))

    evidence_items: List[ClaimEvidenceItem] = []
    approved_evidence: List[ClaimEvidenceItem] = []
    has_conflicts = False
    claims_reused = 0
    claims_verified = 0
    claims_escalated = 0
    claims_abstained = 0
    budget_state = {"claims_verified": 0, "tokens": 0, "external_calls": 0}
    now = datetime.now(timezone.utc)

    for claim, doc, _ in filtered:
        impact = compute_claim_impact(
            claim=claim,
            document=doc,
            intent=intent,
            weights=weights,
            freshness_hours=freshness_hours,
            now=now,
        )

        # In full_verification mode, force VERIFY on every candidate claim (unless conflicted)
        policy_action = impact.policy_decision
        reason = impact.reason
        if mode == "full_verification" and policy_action == "REUSE":
            policy_action = "VERIFY"
            reason = "Full verification mode: verifying every retrieved claim regardless of impact."

        cache_hit = False
        verif_status = claim.verification_status

        if policy_action == "VERIFY":
            verif_status, cache_hit, v_tok, _, v_note = verify_claim(
                db=db,
                claim=claim,
                document=doc,
                query_text=query,
                policy_decision=policy_action,
                freshness_hours=freshness_hours,
                external_url=verify_external_url,
                budget_state=budget_state,
                budgets=budgets if mode == "datapulse" else {"max_claims_to_verify": 50, "max_external_calls": 10},
            )
            in_tok += v_tok
            claims_verified += 1
            reason = f"{reason} -> {v_note}"
        elif policy_action == "REUSE":
            claims_reused += 1
        elif policy_action == "ESCALATE":
            claims_escalated += 1
            has_conflicts = True
        elif policy_action == "ABSTAIN":
            claims_abstained += 1

        item = ClaimEvidenceItem(
            claim_id=claim.claim_id,
            subject=claim.normalized_subject,
            attribute=claim.attribute,
            value=claim.value,
            status=claim.status,
            verification_status=verif_status,
            policy_decision=policy_action,
            impact_score=impact.impact_score,
            source_document_id=doc.document_id,
            source_title=doc.title,
            source_authority=doc.authority_level,
            published_at=doc.published_at,
            last_verified_at=claim.last_verified_at,
            confidence=claim.extraction_confidence,
            cache_hit=cache_hit,
            reason=reason,
        )
        evidence_items.append(item)
        reasoning_trace.append(f"[{policy_action}] {claim.normalized_subject}.{claim.attribute} ({claim.claim_id}): {reason}")

        if policy_action in ("REUSE", "VERIFY") and verif_status not in ("CONFLICTED", "SOURCE_UNAVAILABLE"):
            if policy_action == "VERIFY" and verif_status == "UNVERIFIED" and doc.authority_level >= 4:
                continue
            approved_evidence.append(item)

    # Fetch historical changes for matched subjects
    matched_subjects = list({c.normalized_subject for c, _, _ in candidates})
    hist_rows = (
        db.query(ClaimHistory)
        .filter(ClaimHistory.subject.in_(matched_subjects))
        .order_by(ClaimHistory.changed_at.desc())
        .limit(10)
        .all()
        if matched_subjects
        else []
    )
    historical_changes = [ClaimHistoryOut.model_validate(h) for h in hist_rows]

    # Generate final answer strictly from approved evidence
    answer, abstained = _synthesize_deterministic_answer(
        query=query,
        intent=intent,
        approved_evidence=approved_evidence,
        historical_changes=historical_changes,
        has_conflicts=has_conflicts,
    )

    if not abstained and llm_client.is_external_enabled() and approved_evidence:
        ev_text = "\n".join(
            f"- {e.subject} | {e.attribute}: {e.value} (status={e.status}, verif={e.verification_status}, source={e.source_title}, published={_format_date_human(e.published_at)})"
            for e in approved_evidence
        )
        hist_text = "\n".join(
            f"- {h.subject} {h.attribute}: {h.old_value} -> {h.new_value} ({h.reason})"
            for h in historical_changes[:5]
        )
        llm_ans, l_in, l_out, l_calls = llm_client.generate_text(
            "You are DataPulse 2.0. Answer ONLY using the verified evidence provided. Never invent dates, venues, or sources. Mention revisions clearly if present.",
            f"Question: {query}\n\nVerified Evidence:\n{ev_text}\n\nHistorical Changes:\n{hist_text or 'None'}",
        )
        in_tok += l_in
        out_tok += l_out
        api_calls += l_calls
        if llm_ans:
            answer = llm_ans

    in_tok += sum(estimate_tokens(e.subject + e.attribute + e.value) for e in approved_evidence)
    out_tok += estimate_tokens(answer)
    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    qid = f"QRY_{uuid.uuid4().hex[:10].upper()}"
    db.add(
        QueryLog(
            query_id=qid,
            query_text=query,
            institution=institution,
            mode=mode,
            intent=intent.intent,
            answer=answer,
            abstained=abstained,
            claims_reused=claims_reused,
            claims_verified=claims_verified,
            claims_escalated=claims_escalated,
            input_tokens=in_tok,
            output_tokens=out_tok,
            api_calls=api_calls,
            latency_ms=latency_ms,
        )
    )
    db.commit()

    return QueryResponse(
        query_id=qid,
        query=query,
        mode=mode,
        intent=intent,
        answer=answer,
        abstained=abstained,
        evidence=evidence_items,
        historical_changes=historical_changes,
        reasoning_trace=reasoning_trace,
        metrics={
            "claims_reused": claims_reused,
            "claims_verified": claims_verified,
            "claims_escalated": claims_escalated,
            "claims_abstained": claims_abstained,
            "input_tokens": in_tok,
            "output_tokens": out_tok,
            "api_calls": api_calls,
            "latency_ms": latency_ms,
        },
    )
