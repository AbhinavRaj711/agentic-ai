from __future__ import annotations

import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from .config import (
    AUTHORITY_LABELS,
    DEFAULT_BUDGETS,
    DEFAULT_FRESHNESS_HOURS,
    DEFAULT_WEIGHTS,
    DocumentCategory,
    settings,
)
from .database import SessionLocal, get_db, init_db
from .models import (
    AppSettings,
    Claim,
    ClaimHistory,
    Document,
    DocumentDiff,
    QueryLog,
    VerificationLog,
)
from .schemas import (
    BenchmarkReport,
    BenchmarkRunRequest,
    ClaimHistoryOut,
    ClaimOut,
    CompareDocumentsRequest,
    DocumentCreateText,
    DocumentDiffOut,
    DocumentOut,
    QueryRequest,
    QueryResponse,
    SettingsPayload,
)
from .seed import seed_demo_data
from .services.answer_generator import run_query_pipeline
from .services.claim_extractor import extract_claims
from .services.comparison_lab import run_three_way_benchmark
from .services.evidence_ledger import record_claims_in_ledger
from .services.ingestion import (
    compute_content_hash,
    detect_publication_date,
    extract_text_from_file,
    parse_date_string,
)
from .services.llm_client import LLMClient
from .services.verification_engine import verify_claim
from .services.version_comparison import compare_documents


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    db = SessionLocal()
    try:
        seed_demo_data(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title="DataPulse 2.0 API",
    description="Decision-Aware Evidence & Freshness Middleware for LLM Applications",
    version="2.0.0",
    lifespan=lifespan,
)

origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins or ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "DataPulse 2.0", "llm_provider": settings.datapulse_llm_provider}


def _refresh_expired_claims(db: Session) -> None:
    now = datetime.now(timezone.utc)
    active = db.query(Claim).filter(Claim.valid_until.isnot(None), Claim.status.in_(["CURRENT", "UNVERIFIED"])).all()
    changed = False
    for c in active:
        vu = c.valid_until if c.valid_until.tzinfo else c.valid_until.replace(tzinfo=timezone.utc)
        if vu < now:
            c.status = "EXPIRED"
            changed = True
    if changed:
        db.commit()


@app.get("/api/overview")
def get_overview(db: Session = Depends(get_db)):
    _refresh_expired_claims(db)
    total_docs = db.query(Document).count()
    claims = db.query(Claim).all()
    total_claims = len(claims)
    current_claims = sum(1 for c in claims if c.status == "CURRENT")
    superseded_claims = sum(1 for c in claims if c.status == "SUPERSEDED")
    conflicted_claims = sum(1 for c in claims if c.status == "CONFLICTED")
    unverified_claims = sum(1 for c in claims if c.status == "UNVERIFIED")
    expired_claims = sum(1 for c in claims if c.status == "EXPIRED")

    recent_changes = (
        db.query(ClaimHistory).order_by(ClaimHistory.changed_at.desc()).limit(6).all()
    )
    recent_verifs = (
        db.query(VerificationLog).order_by(VerificationLog.created_at.desc()).limit(6).all()
    )
    query_logs = db.query(QueryLog).order_by(QueryLog.created_at.desc()).limit(25).all()

    total_input_tokens = sum(q.input_tokens for q in query_logs)
    total_output_tokens = sum(q.output_tokens for q in query_logs)
    total_api_calls = sum(q.api_calls for q in query_logs)
    # Estimated cost at $0.15 / 1M input + $0.60 / 1M output when external LLM used, $0 in deterministic mode
    estimated_cost_usd = round((total_input_tokens * 0.15 + total_output_tokens * 0.60) / 1_000_000, 6)

    institutions = sorted({d.institution for d in db.query(Document).all()})

    return {
        "counts": {
            "total_documents": total_docs,
            "total_claims": total_claims,
            "current_claims": current_claims,
            "superseded_claims": superseded_claims,
            "conflicted_claims": conflicted_claims,
            "unverified_claims": unverified_claims,
            "expired_claims": expired_claims,
        },
        "telemetry": {
            "total_queries": len(query_logs),
            "total_input_tokens": total_input_tokens,
            "total_output_tokens": total_output_tokens,
            "total_api_calls": total_api_calls,
            "estimated_cost_usd": estimated_cost_usd,
        },
        "institutions": institutions,
        "recent_changes": [ClaimHistoryOut.model_validate(c) for c in recent_changes],
        "recent_verifications": [
            {
                "log_id": v.log_id,
                "claim_id": v.claim_id,
                "policy_decision": v.policy_decision,
                "verification_status": v.verification_status,
                "cache_hit": v.cache_hit,
                "tokens_used": v.tokens_used,
                "latency_ms": v.latency_ms,
                "notes": v.notes,
                "created_at": v.created_at,
            }
            for v in recent_verifs
        ],
    }


def _ingest_document_record(
    db: Session,
    title: str,
    institution: str,
    category: str,
    source_name: str,
    source_type: str,
    authority_level: int,
    text: str,
    page_count: int = 1,
    pages: Optional[List[tuple]] = None,
    source_url: Optional[str] = None,
    published_at: Optional[datetime] = None,
    valid_from: Optional[datetime] = None,
    valid_until: Optional[datetime] = None,
    supersedes_document_id: Optional[str] = None,
) -> Document:
    now = datetime.now(timezone.utc)
    doc_id = f"DOC_{uuid.uuid4().hex[:8].upper()}"

    inferred_pub = published_at or detect_publication_date(text)
    pub_known = inferred_pub is not None

    version = 1
    if supersedes_document_id:
        prev = db.query(Document).filter(Document.document_id == supersedes_document_id).first()
        if prev:
            version = prev.document_version + 1

    doc = Document(
        document_id=doc_id,
        title=title,
        institution=institution,
        category=category,
        source_name=source_name,
        source_type=source_type,
        authority_level=authority_level,
        source_url=source_url,
        uploaded_at=now,
        discovered_at=now,
        published_at=inferred_pub,
        published_at_known=pub_known,
        valid_from=valid_from or inferred_pub,
        valid_until=valid_until,
        document_version=version,
        content_hash=compute_content_hash(text),
        extracted_text=text,
        page_count=page_count,
        processing_status="PROCESSED",
        supersedes_document_id=supersedes_document_id,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    # Extract claims (with delta optimization when superseding an existing document)
    provider_row = db.query(AppSettings).filter(AppSettings.key == "llm_provider").first()
    provider = provider_row.value.get("provider") if provider_row and isinstance(provider_row.value, dict) else None
    llm_client = LLMClient(provider=provider)
    ref_year = inferred_pub.year if inferred_pub else None

    prev_doc = (
        db.query(Document).filter(Document.document_id == supersedes_document_id).first()
        if supersedes_document_id
        else None
    )

    if prev_doc and prev_doc.content_hash == doc.content_hash:
        # Identical content hash: delta processing avoids re-extraction
        extracted = []
    elif prev_doc and llm_client.is_external_enabled():
        # Delta processing: only send changed/added lines to the external LLM
        prev_lines = set(l.strip() for l in prev_doc.extracted_text.splitlines() if l.strip())
        delta_lines = [l for l in text.splitlines() if l.strip() and l.strip() not in prev_lines]
        delta_text = "\n".join(delta_lines) if delta_lines else text
        extracted, _, _, _ = extract_claims(
            text=delta_text,
            doc_title=title,
            document_id=doc.document_id,
            pages=pages,
            llm_client=llm_client,
            reference_year=ref_year,
        )
    else:
        extracted, _, _, _ = extract_claims(
            text=text,
            doc_title=title,
            document_id=doc.document_id,
            pages=pages,
            llm_client=llm_client,
            reference_year=ref_year,
        )
    record_claims_in_ledger(db, doc, extracted)

    if prev_doc:
        compare_documents(db, prev_doc, doc)

    return doc


@app.get("/api/documents", response_model=List[DocumentOut])
def list_documents(institution: Optional[str] = None, db: Session = Depends(get_db)):
    q = db.query(Document)
    if institution:
        q = q.filter(Document.institution == institution)
    docs = q.order_by(Document.uploaded_at.desc()).all()
    out: List[DocumentOut] = []
    for d in docs:
        item = DocumentOut.model_validate(d)
        item.claim_count = len(d.claims)
        out.append(item)
    return out


@app.post("/api/documents/text", response_model=DocumentOut)
def create_text_document(payload: DocumentCreateText, db: Session = Depends(get_db)):
    doc = _ingest_document_record(
        db=db,
        title=payload.title,
        institution=payload.institution,
        category=payload.category,
        source_name=payload.source_name,
        source_type=payload.source_type,
        authority_level=payload.authority_level,
        text=payload.text,
        source_url=payload.source_url,
        published_at=payload.published_at,
        valid_from=payload.valid_from,
        valid_until=payload.valid_until,
        supersedes_document_id=payload.supersedes_document_id,
    )
    out = DocumentOut.model_validate(doc)
    out.claim_count = len(doc.claims)
    return out


@app.post("/api/documents/upload", response_model=DocumentOut)
async def upload_document_file(
    file: UploadFile = File(...),
    title: str = Form(...),
    institution: str = Form(...),
    category: str = Form(DocumentCategory.GENERAL_ANNOUNCEMENTS.value),
    source_name: str = Form("Uploaded File"),
    source_type: str = Form("official"),
    authority_level: int = Form(1),
    source_url: Optional[str] = Form(None),
    published_at: Optional[str] = Form(None),
    valid_from: Optional[str] = Form(None),
    valid_until: Optional[str] = Form(None),
    supersedes_document_id: Optional[str] = Form(None),
    db: Session = Depends(get_db),
):
    raw_bytes = await file.read()
    text, page_count, pages = extract_text_from_file(file.filename or "document.txt", raw_bytes)
    if not text.strip():
        raise HTTPException(status_code=400, detail="Could not extract text from uploaded file.")

    parsed_pub = parse_date_string(published_at) if published_at else None
    parsed_vf = parse_date_string(valid_from) if valid_from else None
    parsed_vu = parse_date_string(valid_until) if valid_until else None
    doc = _ingest_document_record(
        db=db,
        title=title,
        institution=institution,
        category=category,
        source_name=source_name,
        source_type=source_type,
        authority_level=authority_level,
        text=text,
        page_count=page_count,
        pages=pages,
        source_url=source_url or None,
        published_at=parsed_pub,
        valid_from=parsed_vf,
        valid_until=parsed_vu,
        supersedes_document_id=supersedes_document_id or None,
    )
    out = DocumentOut.model_validate(doc)
    out.claim_count = len(doc.claims)
    return out


@app.delete("/api/documents/{document_id}")
def delete_document(document_id: str, db: Session = Depends(get_db)):
    doc = db.query(Document).filter(Document.document_id == document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    # Clear child references to avoid foreign key constraint issues
    children = db.query(Document).filter(Document.supersedes_document_id == document_id).all()
    for ch in children:
        ch.supersedes_document_id = None
    db.delete(doc)
    db.commit()
    return {"deleted": document_id}


@app.get("/api/claims", response_model=List[ClaimOut])
def list_claims(
    status: Optional[str] = None,
    institution: Optional[str] = None,
    search: Optional[str] = None,
    db: Session = Depends(get_db),
):
    _refresh_expired_claims(db)
    q = db.query(Claim, Document).join(Document, Claim.source_document_id == Document.document_id)
    if status:
        q = q.filter(Claim.status == status)
    if institution:
        q = q.filter(Document.institution == institution)
    rows = q.order_by(Claim.observed_at.desc()).all()

    results: List[ClaimOut] = []
    for c, d in rows:
        if search:
            sl = search.lower()
            if sl not in f"{c.normalized_subject} {c.attribute} {c.value} {d.title}".lower():
                continue
        item = ClaimOut.model_validate(c)
        item.source_title = d.title
        item.institution = d.institution
        item.category = d.category
        results.append(item)
    return results


@app.get("/api/claims/{claim_id}/history", response_model=List[ClaimHistoryOut])
def get_claim_history(claim_id: str, db: Session = Depends(get_db)):
    rows = (
        db.query(ClaimHistory)
        .filter((ClaimHistory.claim_id == claim_id) | (ClaimHistory.previous_claim_id == claim_id))
        .order_by(ClaimHistory.changed_at.desc())
        .all()
    )
    return [ClaimHistoryOut.model_validate(r) for r in rows]


@app.post("/api/claims/{claim_id}/verify")
def trigger_claim_verification(claim_id: str, db: Session = Depends(get_db)):
    claim = db.query(Claim).filter(Claim.claim_id == claim_id).first()
    if not claim:
        raise HTTPException(status_code=404, detail="Claim not found")
    doc = db.query(Document).filter(Document.document_id == claim.source_document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Source document not found")

    status, cache_hit, tokens_used, latency_ms, notes = verify_claim(
        db=db,
        claim=claim,
        document=doc,
        query_text="Manual verification from Verification Center",
        policy_decision="VERIFY",
    )
    return {
        "claim_id": claim_id,
        "verification_status": status,
        "cache_hit": cache_hit,
        "tokens_used": tokens_used,
        "latency_ms": latency_ms,
        "notes": notes,
    }


@app.post("/api/claims/{claim_id}/resolve")
def resolve_conflicted_claim(claim_id: str, resolution: str = "ACCEPT_CURRENT", db: Session = Depends(get_db)):
    claim = db.query(Claim).filter(Claim.claim_id == claim_id).first()
    if not claim:
        raise HTTPException(status_code=404, detail="Claim not found")
    if resolution == "ACCEPT_CURRENT":
        claim.status = "CURRENT"
        claim.verification_status = "VERIFIED_CURRENT"
    else:
        claim.status = "SUPERSEDED"
        claim.verification_status = "VERIFIED_HISTORICAL"
    claim.last_verified_at = datetime.now(timezone.utc)
    db.commit()
    return {"claim_id": claim_id, "status": claim.status, "verification_status": claim.verification_status}


@app.get("/api/diffs", response_model=List[DocumentDiffOut])
def list_diffs(db: Session = Depends(get_db)):
    diffs = db.query(DocumentDiff).order_by(DocumentDiff.created_at.desc()).all()
    docs_map = {d.document_id: d.title for d in db.query(Document).all()}
    out: List[DocumentDiffOut] = []
    for df in diffs:
        out.append(
            DocumentDiffOut(
                diff_id=df.diff_id,
                old_document_id=df.old_document_id,
                new_document_id=df.new_document_id,
                old_title=docs_map.get(df.old_document_id),
                new_title=docs_map.get(df.new_document_id),
                created_at=df.created_at,
                exact_diff_lines=df.exact_diff_lines,
                normalized_similarity=df.normalized_similarity,
                changed_claims=df.changed_claims,
                added_claims=df.added_claims,
                removed_claims=df.removed_claims,
                conflicts=df.conflicts,
                summary=df.summary,
            )
        )
    return out


@app.post("/api/diffs/compare", response_model=DocumentDiffOut)
def compare_two_documents(payload: CompareDocumentsRequest, db: Session = Depends(get_db)):
    old_doc = db.query(Document).filter(Document.document_id == payload.old_document_id).first()
    new_doc = db.query(Document).filter(Document.document_id == payload.new_document_id).first()
    if not old_doc or not new_doc:
        raise HTTPException(status_code=404, detail="One or both documents not found")
    df = compare_documents(db, old_doc, new_doc)
    return DocumentDiffOut(
        diff_id=df.diff_id,
        old_document_id=df.old_document_id,
        new_document_id=df.new_document_id,
        old_title=old_doc.title,
        new_title=new_doc.title,
        created_at=df.created_at,
        exact_diff_lines=df.exact_diff_lines,
        normalized_similarity=df.normalized_similarity,
        changed_claims=df.changed_claims,
        added_claims=df.added_claims,
        removed_claims=df.removed_claims,
        conflicts=df.conflicts,
        summary=df.summary,
    )


@app.post("/api/query", response_model=QueryResponse)
def query_datapulse(payload: QueryRequest, db: Session = Depends(get_db)):
    return run_query_pipeline(
        db=db,
        query=payload.query,
        institution=payload.institution or None,
        mode=payload.mode,
        verify_external_url=payload.verify_external_url,
    )


@app.get("/api/verifications/logs")
def list_verification_logs(limit: int = 50, db: Session = Depends(get_db)):
    logs = db.query(VerificationLog).order_by(VerificationLog.created_at.desc()).limit(limit).all()
    return [
        {
            "log_id": l.log_id,
            "claim_id": l.claim_id,
            "query_text": l.query_text,
            "policy_decision": l.policy_decision,
            "verification_status": l.verification_status,
            "source_inspected": l.source_inspected,
            "source_authority": l.source_authority,
            "cache_hit": l.cache_hit,
            "tokens_used": l.tokens_used,
            "latency_ms": l.latency_ms,
            "notes": l.notes,
            "created_at": l.created_at,
        }
        for l in logs
    ]


@app.post("/api/benchmark/run", response_model=BenchmarkReport)
def run_benchmark(payload: BenchmarkRunRequest, db: Session = Depends(get_db)):
    return run_three_way_benchmark(db, cases=payload.cases)


@app.get("/api/settings")
def get_settings(db: Session = Depends(get_db)):
    rows = {r.key: r.value for r in db.query(AppSettings).all()}
    return {
        "llm_provider": rows.get("llm_provider", {"provider": settings.datapulse_llm_provider}).get("provider", "deterministic"),
        "weights": rows.get("weights", DEFAULT_WEIGHTS),
        "freshness_hours": rows.get("freshness_hours", DEFAULT_FRESHNESS_HOURS),
        "budgets": rows.get("budgets", DEFAULT_BUDGETS),
        "authority_labels": rows.get("authority_labels", {str(k): v for k, v in AUTHORITY_LABELS.items()}),
        "external_keys_configured": {
            "gemini": bool(settings.gemini_api_key),
            "openai": bool(settings.openai_api_key),
            "search": settings.search_provider != "none" and bool(settings.search_api_key),
        },
    }


@app.put("/api/settings")
def update_settings(payload: SettingsPayload, db: Session = Depends(get_db)):
    updates: Dict[str, Any] = {
        "llm_provider": {"provider": payload.llm_provider},
        "weights": payload.weights,
        "freshness_hours": payload.freshness_hours,
        "budgets": payload.budgets,
        "authority_labels": payload.authority_labels,
    }
    now = datetime.now(timezone.utc)
    for k, v in updates.items():
        row = db.query(AppSettings).filter(AppSettings.key == k).first()
        if row:
            row.value = v
            row.updated_at = now
        else:
            db.add(AppSettings(key=k, value=v, updated_at=now))
    db.commit()
    return {"status": "updated"}
