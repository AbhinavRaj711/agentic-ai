from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta, timezone
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Ensure backend package is importable
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.database import Base, get_db
from app.main import app
from app.seed import seed_demo_data
from app.services.claim_extractor import extract_claims_deterministic
from app.services.ingestion import detect_publication_date
from app.services.intent_analyzer import analyze_intent_deterministic


@pytest.fixture()
def client(tmp_path):
    db_file = tmp_path / "test_datapulse.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    db = TestingSessionLocal()
    seed_demo_data(db)
    db.close()

    def override_get_db():
        s = TestingSessionLocal()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def test_publication_date_not_faked():
    text_without_date = "The AI/ML workshop will take place on December 5 in Seminar Hall 1."
    assert detect_publication_date(text_without_date) is None

    text_with_date = "Published on November 10, 2026.\nWorkshop date: December 5, 2026"
    pub = detect_publication_date(text_with_date)
    assert pub is not None
    assert pub.year == 2026 and pub.month == 11 and pub.day == 10


def test_deterministic_claim_extraction():
    text = "The AI/ML workshop will take place on December 5 in Seminar Hall 1. Registration closes on November 28."
    claims = extract_claims_deterministic(text, "AI/ML Workshop", "DOC_001", reference_year=2026)
    attrs = {c.attribute: c.normalized_value for c in claims}
    assert attrs.get("date") == "2026-12-05"
    assert attrs.get("venue", "").lower() == "seminar hall 1"
    assert attrs.get("deadline") == "2026-11-28"


def test_uncertainty_reduces_confidence():
    text = "The Career Fair is tentatively expected on December 20, 2026 in Main Auditorium."
    claims = extract_claims_deterministic(text, "Career Fair", "DOC_002", reference_year=2026)
    assert len(claims) >= 1
    assert any(c.uncertainty_reason is not None and c.confidence < 0.75 for c in claims)


def test_intent_classification():
    i1 = analyze_intent_deterministic("When and where is the AI/ML workshop?", ["AI/ML workshop"])
    assert i1.intent == "CURRENT"
    assert "date" in i1.required_attributes
    assert "venue" in i1.required_attributes

    i2 = analyze_intent_deterministic("What was the original AI/ML workshop date?", ["AI/ML workshop"])
    assert i2.intent == "HISTORICAL"
    assert i2.requires_current_evidence is False

    i3 = analyze_intent_deterministic("What changed between the old and new announcements?", ["AI/ML workshop"])
    assert i3.intent == "COMPARATIVE"


def test_overview_and_seeded_ledger(client: TestClient):
    res = client.get("/api/overview")
    assert res.status_code == 200
    data = res.json()
    assert data["counts"]["total_documents"] >= 6
    assert data["counts"]["superseded_claims"] >= 3
    assert data["counts"]["current_claims"] >= 4


def test_query_datapulse_current_and_historical(client: TestClient):
    # Current query should return Dec 7 & Main Auditorium, NOT Dec 5 & Seminar Hall 1 as current
    r_curr = client.post(
        "/api/query",
        json={"query": "When and where is the AI/ML workshop?", "institution": "School of Computing", "mode": "datapulse"},
    )
    assert r_curr.status_code == 200
    body = r_curr.json()
    assert body["abstained"] is False
    assert "2026-12-07" in body["answer"]
    assert "Main Auditorium" in body["answer"]

    # Historical query should return original Dec 5 & Seminar Hall 1
    r_hist = client.post(
        "/api/query",
        json={"query": "What was the original AI/ML workshop date?", "institution": "School of Computing", "mode": "datapulse"},
    )
    assert r_hist.status_code == 200
    h_body = r_hist.json()
    assert "2026-12-05" in h_body["answer"]


def test_authority_conflict_not_silently_overridden(client: TestClient):
    # Upload an unverified (level 4) post trying to change the official AI/ML workshop date
    res = client.post(
        "/api/documents/text",
        json={
            "title": "Rumor: AI/ML Workshop Postponed",
            "institution": "School of Computing",
            "category": "Event announcements",
            "source_name": "Anonymous Blog",
            "source_type": "unverified",
            "authority_level": 4,
            "text": "Published on November 29, 2026.\nWorkshop date: December 29, 2026",
        },
    )
    assert res.status_code == 200
    claims_res = client.get("/api/claims", params={"status": "CONFLICTED"})
    assert claims_res.status_code == 200
    conflicted = claims_res.json()
    assert any("2026-12-29" in c["value"] or "2026-12-07" in c["value"] for c in conflicted)


def test_abstention_when_no_evidence(client: TestClient):
    res = client.post(
        "/api/query",
        json={"query": "What is the quantum cryptography lab budget for 2029?", "mode": "datapulse"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["abstained"] is True
    assert "couldn't establish" in data["answer"].lower()


def test_three_way_benchmark(client: TestClient):
    res = client.post("/api/benchmark/run", json={})
    assert res.status_code == 200
    report = res.json()
    assert report["total_cases"] == 5
    modes = {m["mode"]: m for m in report["summary"]}
    assert set(modes.keys()) == {"ordinary_rag", "full_verification", "datapulse"}
    assert modes["datapulse"]["answer_accuracy"] >= modes["ordinary_rag"]["answer_accuracy"]
    assert modes["datapulse"]["claims_verified"] <= modes["full_verification"]["claims_verified"]


def test_expired_claim_and_safe_delete(client: TestClient):
    past = (datetime.now(timezone.utc) - timedelta(days=5)).isoformat()
    r1 = client.post(
        "/api/documents/text",
        json={
            "title": "Expired Lab Notice",
            "institution": "School of Computing",
            "category": "Event announcements",
            "source_type": "official",
            "authority_level": 1,
            "valid_until": past,
            "text": "Published on November 1, 2026.\nLab orientation date: November 10, 2026",
        },
    )
    assert r1.status_code == 200
    doc_id = r1.json()["document_id"]

    r_claims = client.get("/api/claims", params={"status": "EXPIRED"})
    assert r_claims.status_code == 200
    assert any(c["source_document_id"] == doc_id for c in r_claims.json())

    # Create child superseding doc and delete parent safely
    r2 = client.post(
        "/api/documents/text",
        json={
            "title": "Updated Lab Notice",
            "institution": "School of Computing",
            "category": "Event announcements",
            "source_type": "official",
            "authority_level": 1,
            "supersedes_document_id": doc_id,
            "text": "Published on November 28, 2026.\nLab orientation date: December 12, 2026",
        },
    )
    assert r2.status_code == 200
    del_res = client.delete(f"/api/documents/{doc_id}")
    assert del_res.status_code == 200


def test_vercel_entrypoint_import():
    sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))
    from api.index import app as vercel_app
    assert vercel_app is not None
