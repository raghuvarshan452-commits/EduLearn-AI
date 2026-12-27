"""
Automated verification tests for:
1. Education-level configuration, persistence across login, and non-destructive switching.
2. Academic content quality safeguards (Tamil Unicode, math symbols, U+FFFD, 'A»x' OCR artefacts,
   provenance downgrade on corrupted answers, and priority score preservation).
3. School Mode endpoints returning enriched quality metadata without modifying read-only corpus.
Uses isolated temporary SQLite DB so production backend/edufusion.db is never polluted.
"""
import asyncio
import uuid

import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base, get_db
from app.main import app
from app.services.content_quality import (
    enrich_book_back_item,
    enrich_important_question_item,
    inspect_academic_text,
    safe_clean_display_text,
)


class _SyncClient:
    def __init__(self, asgi_app):
        self._app = asgi_app

    def request(self, method: str, url: str, **kwargs) -> httpx.Response:
        async def _run():
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=self._app),
                base_url="http://testserver",
            ) as ac:
                return await ac.request(method, url, **kwargs)

        return asyncio.run(_run())

    def get(self, url: str, **kw):
        return self.request("GET", url, **kw)

    def post(self, url: str, **kw):
        return self.request("POST", url, **kw)

    def put(self, url: str, **kw):
        return self.request("PUT", url, **kw)


@pytest.fixture()
def api_client(tmp_path):
    db_file = tmp_path / "edu_level_test.db"
    eng = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=eng)
    Base.metadata.create_all(bind=eng)

    def _override_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    try:
        yield _SyncClient(app)
    finally:
        app.dependency_overrides.pop(get_db, None)
        eng.dispose()


def _register_user(client: _SyncClient, prefix: str = "edulevel"):
    email = f"{prefix}_{uuid.uuid4().hex[:10]}@example.com"
    res = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": "Test Student",
        },
    )
    assert res.status_code == 200, res.text
    return email, res.json()


def test_education_level_first_time_persistence_and_switch_preserves_progress(api_client):
    email, reg = _register_user(api_client, "school_student")
    token = reg["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Brand-new user has education_level = None (triggers first-time setup)
    assert reg["user"]["education_level"] is None
    assert reg["user"]["education_level_configured_at"] is None

    # 2. Invalid education level rejected
    bad = api_client.put(
        "/api/v1/auth/education-level",
        headers=headers,
        json={"education_level": "invalid"},
    )
    assert bad.status_code == 422

    # 3. Configure as School Student (TN Class 10 SSLC)
    r_set = api_client.put(
        "/api/v1/auth/education-level",
        headers=headers,
        json={"education_level": "school_class_10"},
    )
    assert r_set.status_code == 200
    assert r_set.json()["education_level"] == "school_class_10"
    assert r_set.json()["education_level_configured_at"] is not None

    # 4. Create a School profile
    p_res = api_client.put(
        "/api/v1/school/profile",
        headers=headers,
        json={
            "board": "Tamil Nadu State Board",
            "class_level": "10",
            "medium": "English",
            "academic_year": "2025-2026",
            "student_name": "Test Student",
            "preferred_study_days": ["Mon", "Tue", "Wed", "Thu", "Fri"],
            "preferred_subjects": ["Science", "Mathematics"],
            "daily_study_minutes": 120,
        },
    )
    assert p_res.status_code == 200

    # 5. Re-login verifies education_level persists (user is not asked again)
    login_res = api_client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword123!"},
    )
    assert login_res.status_code == 200
    assert login_res.json()["user"]["education_level"] == "school_class_10"

    # 6. Switch to College Mode and verify School profile is NOT deleted
    sw_college = api_client.put(
        "/api/v1/auth/education-level",
        headers=headers,
        json={"education_level": "college"},
    )
    assert sw_college.status_code == 200
    assert sw_college.json()["education_level"] == "college"

    # Switch back to School Mode: profile must still exist intact
    sw_school = api_client.put(
        "/api/v1/auth/education-level",
        headers=headers,
        json={"education_level": "school_class_10"},
    )
    assert sw_school.status_code == 200
    prof_after = api_client.get("/api/v1/school/profile", headers=headers)
    assert prof_after.status_code == 200
    assert prof_after.json()["exists"] is True
    assert prof_after.json()["profile"]["academic_year"] == "2025-2026"


def test_content_quality_preserves_tamil_and_math_and_flags_corruption():
    # Clean Tamil + Math must stay CLEAN and intact
    clean_text = "இயல் 1: நியூட்டனின் இரண்டாம் விதி F = m × a; Δv / Δt ≥ 0 (x² + y² = r²)"
    status, flags = inspect_academic_text(clean_text)
    assert status == "CLEAN"
    assert flags == []
    assert safe_clean_display_text(clean_text) == clean_text

    # U+FFFD replacement char -> NEEDS_REVIEW
    st_fffd, fl_fffd = inspect_academic_text("Find the value of \ufffd in the equation.")
    assert st_fffd == "NEEDS_REVIEW"
    assert "replacement_char_ufffd" in fl_fffd

    # OCR artefact 'A»x' -> NEEDS_REVIEW
    st_art, fl_art = inspect_academic_text("If A»x = 12, find the value of x.")
    assert st_art == "NEEDS_REVIEW"
    assert "ocr_symbol_artefact" in fl_art

    # Corrupted answer must NEVER be presented as ANSWER_GUIDE_VERIFIED
    enriched_bb = enrich_book_back_item({
        "question_id": "Q_TEST_1",
        "question_text": "Define inertia.",
        "correct_answer": "Inertia is the property of \ufffd matter.",
        "options": [],
        "answer_provenance": "ANSWER_GUIDE_VERIFIED",
    })
    assert enriched_bb["content_quality_status"] == "NEEDS_REVIEW"
    assert enriched_bb["answer_provenance"] == "NEEDS_REVIEW"
    assert enriched_bb["raw_answer_provenance"] == "ANSWER_GUIDE_VERIFIED"

    # Important Question enrichment must preserve priority_score and priority_category untouched
    enriched_imp = enrich_important_question_item({
        "question_id": "IMP_1",
        "question_text": "Evaluate A»x + 5 = 0.",
        "priority_score": 88.5,
        "priority_category": "HIGH PRIORITY",
    })
    assert enriched_imp["content_quality_status"] == "NEEDS_REVIEW"
    assert enriched_imp["priority_score"] == 88.5
    assert enriched_imp["priority_category"] == "HIGH PRIORITY"


def test_school_endpoints_return_quality_metadata(api_client):
    _, reg = _register_user(api_client, "school_api")
    headers = {"Authorization": f"Bearer {reg['access_token']}"}
    api_client.put(
        "/api/v1/auth/education-level",
        headers=headers,
        json={"education_level": "school_class_10"},
    )

    bb = api_client.get("/api/v1/school/book-back?subject=Science&limit=5", headers=headers)
    assert bb.status_code == 200
    bb_data = bb.json()
    if bb_data["items"]:
        first = bb_data["items"][0]
        assert "content_quality_status" in first
        assert "content_quality_flags" in first

    imp = api_client.get("/api/v1/school/important-questions?subject=Mathematics&limit=5", headers=headers)
    assert imp.status_code == 200
    imp_data = imp.json()
    if imp_data["items"]:
        first_imp = imp_data["items"][0]
        assert "content_quality_status" in first_imp
        assert "priority_score" in first_imp
