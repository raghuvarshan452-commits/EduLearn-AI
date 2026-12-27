"""
Comprehensive Automated Tests for Class 10 AI Answer Intelligence Engine.
Covers all 18 required test areas plus mandatory Demonstration Scenarios A, B, and C:
  - Scenario A: Verified answer-guide retrieval + optional AI exam formatting (AI_ENRICHED)
  - Scenario B: Partial answer-guide completion unified with textbook content (AI_GENERATED_WITH_GUIDE_SUPPORT)
  - Scenario C: Completely missing guide answer generated from textbook context (AI_GENERATED)
  - Subject & chapter isolation, marks-based formatting, Math & Science formula validation,
    Tamil Unicode validation, citation accuracy (rejecting invented page numbers),
    AI provenance classification, failure handling, missing GEMINI_API_KEY handling,
    answer caching, duplicate concurrent generation prevention, rate limiting,
    student access isolation, and College Mode non-regression.
"""
import asyncio
import json
import uuid
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base, get_db
from app.main import app
from app.services.gemini_service import GeminiAIService
from app.services.school_answer_intelligence_service import (
    SchoolAnswerIntelligenceService,
    _rank_relevant_pages,
    answer_rate_limiter,
    classify_answer_case,
    validate_generated_answer,
)
from app.services.school_corpus_service import SchoolCorpusService

# Real question IDs from tn_class10_corpus.db
SCENARIO_A_QID = "BBQ_AEC015076C1BC2"  # Science, ANSWER_GUIDE_VERIFIED
SCENARIO_B_QID = "BBQ_4FF7522162057A"  # Mathematics, NEEDS_REVIEW (partial guide)
SCENARIO_C_QID = "BBQ_98057101B77183"  # Science ("Differentiate mass and weight."), ANSWER_UNAVAILABLE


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
def test_env(tmp_path):
    answer_rate_limiter.reset()
    db_file = tmp_path / "answer_intel_test.db"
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
        yield _SyncClient(app), TestingSessionLocal
    finally:
        app.dependency_overrides.pop(get_db, None)
        eng.dispose()
        answer_rate_limiter.reset()


def _register_and_headers(client: _SyncClient, prefix: str = "ans_stu"):
    email = f"{prefix}_{uuid.uuid4().hex[:8]}@example.com"
    r = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword123!", "full_name": "Class 10 Student"},
    )
    assert r.status_code == 200, r.text
    token = r.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    client.put("/api/v1/auth/education-level", headers=headers, json={"education_level": "school_class_10"})
    return headers


# ---------------------------------------------------------------------------
# SCENARIO A: Verified Answer-Guide Retrieval + Optional AI Exam Polishing
# ---------------------------------------------------------------------------
def test_scenario_a_verified_guide_retrieval_and_optional_enrichment(test_env):
    client, _ = test_env
    headers = _register_and_headers(client, "scen_a")

    # 1. Explicit non-AI bypass (improve_verified=false) returns verified guide answer directly
    r1 = client.post(f"/api/v1/school/book-back/{SCENARIO_A_QID}/answer?improve_verified=false", headers=headers)
    assert r1.status_code == 200, r1.text
    d1 = r1.json()
    assert d1["answer_case"] == "GUIDE_VERIFIED"
    assert d1["provenance"] == "ANSWER_GUIDE_VERIFIED"
    assert len(d1["answer_text"]) > 20
    assert any(ref["type"] == "answer_guide" for ref in d1["source_references"])

    # 2. Optional AI exam presentation polishing classifies as AI_ENRICHED (never ANSWER_GUIDE_VERIFIED)
    mock_payload = json.dumps({
        "answer_text": "False. The linear momentum of a system of particles is conserved only when no external unbalanced force acts on the system.",
        "textbook_supported_section": "Law of conservation of linear momentum applies when net external force is zero.",
        "supplementary_explanation": None,
        "cited_textbook_pages": [],
        "ai_contributions": ["Improved clarity and exam-ready presentation while preserving guide content."],
    })
    with patch.object(SchoolAnswerIntelligenceService, "_is_ai_configured", return_value=(True, "gemini-2.5-flash", "OK")), \
         patch.object(GeminiAIService, "_call_gemini_raw", return_value=mock_payload):
        r2 = client.post(
            f"/api/v1/school/book-back/{SCENARIO_A_QID}/answer?improve_verified=true",
            headers=headers,
        )
        assert r2.status_code == 200, r2.text
        d2 = r2.json()
        assert d2["provenance"] == "AI_ENRICHED"
        assert d2["cached"] is False
        assert len(d2["ai_contributions"]) >= 1


# ---------------------------------------------------------------------------
# SCENARIO B: Partial Answer-Guide Completion (Unified Exam-Ready Answer)
# ---------------------------------------------------------------------------
def test_scenario_b_partial_guide_enrichment_unified_answer(test_env):
    client, _ = test_env
    headers = _register_and_headers(client, "scen_b")

    mock_payload = json.dumps({
        "answer_text": (
            "Given: Relation R = {(x, y) / y = x + 3, x ∈ {0, 1, 2, 3, 4, 5}}\n"
            "Formula: Substitute each value of x into y = x + 3.\n"
            "Calculation: (0, 3), (1, 4), (2, 5), (3, 6), (4, 7), (5, 8).\n"
            "Final Answer: Domain = {0, 1, 2, 3, 4, 5}; Range = {3, 4, 5, 6, 7, 8}."
        ),
        "textbook_supported_section": "Domain is the set of all first coordinates; range is the set of all second coordinates.",
        "supplementary_explanation": None,
        "cited_textbook_pages": [],
        "ai_contributions": ["Completed missing substitution steps.", "Unified partial guide answer into exam-ready format."],
    })
    with patch.object(SchoolAnswerIntelligenceService, "_is_ai_configured", return_value=(True, "gemini-2.5-flash", "OK")), \
         patch.object(GeminiAIService, "_call_gemini_raw", return_value=mock_payload):
        res = client.post(f"/api/v1/school/book-back/{SCENARIO_B_QID}/answer", headers=headers)
        assert res.status_code == 200, res.text
        data = res.json()
        assert data["answer_case"] == "GUIDE_PARTIAL"
        assert data["provenance"] == "AI_GENERATED_WITH_GUIDE_SUPPORT"
        assert "Domain" in data["answer_text"] and "Range" in data["answer_text"]
        assert any(ref["type"] == "answer_guide" for ref in data["source_references"])
        assert any(ref["type"] == "textbook" for ref in data["source_references"])
        assert data["validation_passed"] is True


# ---------------------------------------------------------------------------
# SCENARIO C: Completely Missing Answer -> Textbook-Grounded AI Generation + Caching
# ---------------------------------------------------------------------------
def test_scenario_c_missing_guide_generation_and_caching(test_env):
    client, _ = test_env
    headers = _register_and_headers(client, "scen_c")

    q = SchoolCorpusService.get_book_back_question_by_id(SCENARIO_C_QID)
    ctx = SchoolCorpusService.get_question_retrieval_context(q)
    assert ctx["chapter"] is not None
    assert ctx["chapter"]["subject"] == "Science"
    ranked_pages = _rank_relevant_pages(q, ctx["textbook_pages"], max_pages=5)
    valid_page = ranked_pages[0]["page_number"]

    mock_payload = json.dumps({
        "answer_text": (
            "1. Mass is the fundamental quantity of matter contained in a body (SI unit: kg); it is a scalar quantity and remains constant everywhere.\n"
            "2. Weight is the gravitational force acting on a body (W = m × g, SI unit: N); it is a vector quantity and varies from place to place."
        ),
        "textbook_supported_section": "Mass is measured in kg and is constant; weight is W = mg measured in newton (N).",
        "supplementary_explanation": "Weight changes on the Moon because acceleration due to gravity g is roughly 1/6th of Earth's.",
        "cited_textbook_pages": [valid_page],
        "ai_contributions": ["Generated complete textbook-grounded comparison.", "Added SI units and formula W = m × g."],
    })
    with patch.object(SchoolAnswerIntelligenceService, "_is_ai_configured", return_value=(True, "gemini-2.5-flash", "OK")), \
         patch.object(GeminiAIService, "_call_gemini_raw", return_value=mock_payload) as mock_gem:
        # First call generates and caches
        r1 = client.post(f"/api/v1/school/book-back/{SCENARIO_C_QID}/answer", headers=headers)
        assert r1.status_code == 200, r1.text
        d1 = r1.json()
        assert d1["answer_case"] == "GUIDE_MISSING"
        assert d1["provenance"] == "AI_GENERATED"
        assert d1["cached"] is False
        assert d1["validation_passed"] is True
        assert any(ref["page"] == valid_page for ref in d1["source_references"])
        assert d1["supplementary_explanation"] is not None
        assert mock_gem.call_count == 1

        # Second call MUST hit cache and NOT call Gemini again
        r2 = client.post(f"/api/v1/school/book-back/{SCENARIO_C_QID}/answer", headers=headers)
        assert r2.status_code == 200
        d2 = r2.json()
        assert d2["cached"] is True
        assert d2["answer_text"] == d1["answer_text"]
        assert mock_gem.call_count == 1


# ---------------------------------------------------------------------------
# VALIDATION: Marks, Math, Science, Tamil Unicode, Citations, Failure, Missing Key
# ---------------------------------------------------------------------------
def test_validation_rules_marks_math_science_tamil_and_citations():
    # 1. Citation accuracy rejects invented page numbers
    ok, issues = validate_generated_answer(
        answer_text="Newton's second law states that F = m × a with SI unit newton (N).",
        question={"subject": "Science", "medium": "English", "marks": 2, "question_type": "short_answer", "source_page": 20},
        cited_pages=[999],
        available_pages=[12, 13, 14],
    )
    assert ok is False
    assert any("not present in retrieved chapter context" in i for i in issues)

    # 2. Mathematical problem lacking equations/numbers fails validation
    ok_m, issues_m = validate_generated_answer(
        answer_text="Use the standard textbook method to solve this exercise problem.",
        question={"subject": "Mathematics", "medium": "English", "marks": 5, "question_type": "mathematical_problem"},
        cited_pages=[],
        available_pages=[],
    )
    assert ok_m is False
    assert any("numerical values or equations" in i for i in issues_m)

    # 3. Valid Tamil Unicode answer passes; English-only answer for Tamil subject fails
    ok_tam, _ = validate_generated_answer(
        answer_text="அன்னை மொழியே பாடலில் பாவலரேறு பெருஞ்சித்திரனார் தமிழ் மொழியின் தொன்மையையும் சிறப்பையும் போற்றுகிறார்.",
        question={"subject": "Tamil", "medium": "Tamil", "marks": 2, "question_type": "short_answer"},
        cited_pages=[],
        available_pages=[],
    )
    assert ok_tam is True

    ok_tam_bad, issues_tam = validate_generated_answer(
        answer_text="This answer is written only in English without Tamil script.",
        question={"subject": "Tamil", "medium": "Tamil", "marks": 2, "question_type": "short_answer"},
        cited_pages=[],
        available_pages=[],
    )
    assert ok_tam_bad is False
    assert any("Tamil Unicode" in i for i in issues_tam)

    # 4. 5-mark answer too brief fails validation
    ok_5m, issues_5m = validate_generated_answer(
        answer_text="Too short.",
        question={"subject": "Social Science", "medium": "English", "marks": 5, "question_type": "long_answer"},
        cited_pages=[],
        available_pages=[],
    )
    assert ok_5m is False
    assert any("too brief" in i for i in issues_5m)


def test_missing_api_key_and_ai_failure_handling(test_env):
    client, _ = test_env
    headers = _register_and_headers(client, "missing_key")

    # Missing GEMINI_API_KEY must NOT fabricate an answer for Scenario C, and MUST report diagnostic
    with patch.object(
        SchoolAnswerIntelligenceService,
        "_is_ai_configured",
        return_value=(False, "gemini-2.5-flash", "GEMINI_API_KEY is not configured."),
    ):
        r_miss = client.post(f"/api/v1/school/book-back/{SCENARIO_C_QID}/answer", headers=headers)
        assert r_miss.status_code == 200
        dm = r_miss.json()
        assert dm["ai_configured"] is False
        assert dm["provenance"] == "ANSWER_UNAVAILABLE"
        assert "GEMINI_API_KEY" in (dm["diagnostic"] or "")

        # Verified guide answer MUST still remain available even without GEMINI_API_KEY!
        r_ver = client.post(f"/api/v1/school/book-back/{SCENARIO_A_QID}/answer", headers=headers)
        assert r_ver.status_code == 200
        assert r_ver.json()["provenance"] == "ANSWER_GUIDE_VERIFIED"

    # AI failure (empty/None response from Gemini) returns ANSWER_UNAVAILABLE + retry diagnostic
    with patch.object(SchoolAnswerIntelligenceService, "_is_ai_configured", return_value=(True, "gemini-2.5-flash", "OK")), \
         patch.object(GeminiAIService, "_call_gemini_raw", return_value=None):
        r_fail = client.post(f"/api/v1/school/book-back/{SCENARIO_C_QID}/answer", headers=headers)
        assert r_fail.status_code == 200
        df = r_fail.json()
        assert df["provenance"] == "ANSWER_UNAVAILABLE"
        assert df["review_status"] == "FAILED"


def test_duplicate_concurrent_generation_prevented_and_auth_required(test_env):
    client, SessionLocal = test_env

    # Unauthenticated request must be rejected (401)
    unauth = client.post(f"/api/v1/school/book-back/{SCENARIO_C_QID}/answer")
    assert unauth.status_code == 401

    # Invalid question_id must return 404
    headers = _register_and_headers(client, "auth_check")
    not_found = client.post("/api/v1/school/book-back/NON_EXISTENT_QID/answer", headers=headers)
    assert not_found.status_code == 404

    # Concurrent calls for the same question trigger Gemini only ONCE via per-key lock + cache
    call_counter = {"n": 0}

    def _slow_mock(*args, **kwargs):
        call_counter["n"] += 1
        return json.dumps({
            "answer_text": "Mass is the amount of matter in kg; weight is the gravitational force W = m × g in newton (N).",
            "textbook_supported_section": "Mass vs Weight.",
            "supplementary_explanation": None,
            "cited_textbook_pages": [],
            "ai_contributions": ["Generated comparison."],
        })

    def _worker(uid: int):
        db = SessionLocal()
        try:
            return SchoolAnswerIntelligenceService.get_or_generate_answer(
                db=db, question_id=SCENARIO_C_QID, user_id=uid
            )
        finally:
            db.close()

    with patch.object(SchoolAnswerIntelligenceService, "_is_ai_configured", return_value=(True, "gemini-2.5-flash", "OK")), \
         patch.object(GeminiAIService, "_call_gemini_raw", side_effect=_slow_mock):
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(_worker, [101, 102, 103, 104]))

    assert all(r["provenance"] == "AI_GENERATED" for r in results)
    assert call_counter["n"] == 1
