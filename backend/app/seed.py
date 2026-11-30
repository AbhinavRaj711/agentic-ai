from __future__ import annotations

from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session

from .models import AppSettings, Document
from .config import AUTHORITY_LABELS, DEFAULT_BUDGETS, DEFAULT_FRESHNESS_HOURS, DEFAULT_WEIGHTS
from .services.claim_extractor import extract_claims_deterministic
from .services.evidence_ledger import record_claims_in_ledger
from .services.ingestion import compute_content_hash
from .services.version_comparison import compare_documents


def seed_demo_data(db: Session) -> None:
    """Populate realistic institutional documents and claims if the database is empty."""
    # Ensure default AppSettings exist
    defaults = {
        "weights": DEFAULT_WEIGHTS,
        "freshness_hours": DEFAULT_FRESHNESS_HOURS,
        "budgets": DEFAULT_BUDGETS,
        "authority_labels": {str(k): v for k, v in AUTHORITY_LABELS.items()},
        "llm_provider": {"provider": "deterministic"},
    }
    for k, v in defaults.items():
        if not db.query(AppSettings).filter(AppSettings.key == k).first():
            db.add(AppSettings(key=k, value=v))
    db.commit()

    if db.query(Document).count() > 0:
        return

    now = datetime.now(timezone.utc)

    docs_spec = [
        {
            "document_id": "DOC_WORKSHOP_V1",
            "title": "AI/ML Workshop Announcement (Original)",
            "institution": "School of Computing",
            "category": "Event announcements",
            "source_name": "Dean of Computing Circular",
            "source_type": "official",
            "authority_level": 1,
            "published_at": datetime(2026, 11, 10, 9, 0, tzinfo=timezone.utc),
            "published_at_known": True,
            "document_version": 1,
            "supersedes_document_id": None,
            "text": (
                "Published on November 10, 2026.\n"
                "The AI/ML workshop will take place on December 5, 2026 in Seminar Hall 1. "
                "Registration closes on November 28, 2026.\n"
                "Workshop fee: Free for enrolled students."
            ),
        },
        {
            "document_id": "DOC_WORKSHOP_V2",
            "title": "Revised AI/ML Workshop Notice",
            "institution": "School of Computing",
            "category": "Event announcements",
            "source_name": "Dean of Computing Circular",
            "source_type": "official",
            "authority_level": 1,
            "published_at": datetime(2026, 11, 25, 10, 30, tzinfo=timezone.utc),
            "published_at_known": True,
            "document_version": 2,
            "supersedes_document_id": "DOC_WORKSHOP_V1",
            "text": (
                "Published on November 25, 2026.\n"
                "Revised Notice: Due to high demand, the AI/ML workshop has been rescheduled.\n"
                "Workshop date: December 7, 2026\n"
                "Venue: Main Auditorium\n"
                "Registration deadline: December 2, 2026\n"
                "Registration status: Open"
            ),
        },
        {
            "document_id": "DOC_EXAM_V1",
            "title": "End-Semester Machine Learning Exam Schedule",
            "institution": "School of Computing",
            "category": "Examination schedules",
            "source_name": "Controller of Examinations",
            "source_type": "official",
            "authority_level": 1,
            "published_at": datetime(2026, 11, 12, 11, 0, tzinfo=timezone.utc),
            "published_at_known": True,
            "document_version": 1,
            "supersedes_document_id": None,
            "text": (
                "Published on November 12, 2026.\n"
                "End-Semester Machine Learning Exam date: December 14, 2026\n"
                "Venue: Examination Hall B"
            ),
        },
        {
            "document_id": "DOC_EXAM_V2",
            "title": "Revised Machine Learning Exam Schedule",
            "institution": "School of Computing",
            "category": "Examination schedules",
            "source_name": "Controller of Examinations",
            "source_type": "official",
            "authority_level": 1,
            "published_at": datetime(2026, 11, 27, 14, 0, tzinfo=timezone.utc),
            "published_at_known": True,
            "document_version": 2,
            "supersedes_document_id": "DOC_EXAM_V1",
            "text": (
                "Published on November 27, 2026.\n"
                "End-Semester Machine Learning Exam date: December 18, 2026\n"
                "Venue: Examination Hall A"
            ),
        },
        {
            "document_id": "DOC_POLICY_ATTENDANCE",
            "title": "Academic Attendance Policy 2026",
            "institution": "Academic Affairs",
            "category": "College policies",
            "source_name": "Academic Senate Handbook",
            "source_type": "official",
            "authority_level": 1,
            "published_at": datetime(2026, 8, 1, 9, 0, tzinfo=timezone.utc),
            "published_at_known": True,
            "document_version": 1,
            "supersedes_document_id": None,
            "text": (
                "Published on August 1, 2026.\n"
                "For Academic Attendance Policy 2026, the minimum attendance requirement is 75%."
            ),
        },
        {
            "document_id": "DOC_PLACEMENT_RUMOR",
            "title": "Unverified Student Forum Placement Post",
            "institution": "Career Services",
            "category": "Placement notices",
            "source_name": "Student Forum Thread",
            "source_type": "unverified",
            "authority_level": 4,
            "published_at": None,
            "published_at_known": False,
            "document_version": 1,
            "supersedes_document_id": None,
            "text": (
                "Campus Placement Drive is tentatively expected on December 20, 2026 in Main Auditorium. "
                "Registration closes on December 10, 2026."
            ),
        },
    ]

    created_docs = {}
    for spec in docs_spec:
        doc = Document(
            document_id=spec["document_id"],
            title=spec["title"],
            institution=spec["institution"],
            category=spec["category"],
            source_name=spec["source_name"],
            source_type=spec["source_type"],
            authority_level=spec["authority_level"],
            uploaded_at=now - timedelta(hours=2),
            discovered_at=now - timedelta(hours=2),
            published_at=spec["published_at"],
            published_at_known=spec["published_at_known"],
            document_version=spec["document_version"],
            content_hash=compute_content_hash(spec["text"]),
            extracted_text=spec["text"],
            page_count=1,
            processing_status="PROCESSED",
            supersedes_document_id=spec["supersedes_document_id"],
        )
        db.add(doc)
        db.commit()
        db.refresh(doc)
        created_docs[doc.document_id] = doc

        extracted = extract_claims_deterministic(
            text=doc.extracted_text,
            doc_title=doc.title,
            document_id=doc.document_id,
            reference_year=2026,
        )
        record_claims_in_ledger(db, doc, extracted)

    # Generate initial version diffs for revised documents
    compare_documents(db, created_docs["DOC_WORKSHOP_V1"], created_docs["DOC_WORKSHOP_V2"])
    compare_documents(db, created_docs["DOC_EXAM_V1"], created_docs["DOC_EXAM_V2"])
