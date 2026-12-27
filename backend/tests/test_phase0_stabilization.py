import asyncio
import io
import os
import tempfile
from datetime import datetime, timedelta
from unittest.mock import patch

import httpx
import pytest
from sqlalchemy import create_engine, event, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.core.config import DEFAULT_AI_MODEL, settings, validate_ai_model
from app.core.database import Base, get_db
from app.core.security import create_access_token, get_password_hash
from app.main import app
from app.models.models import (
    Exam,
    Flashcard,
    ProcessedDocument,
    Quiz,
    QuizAttempt,
    QuizQuestion,
    StudyCalendar,
    StudyMaterial,
    StudyTask,
    Subject,
    Summary,
    Topic,
    User,
    YouTubeStudyRecord,
)
from app.services.ai_service import AIService
from app.services.document_parser import DocumentParserService
from app.services.gemini_service import GeminiAIService
from app.services.material_verification_service import MaterialVerificationService
from app.services.topic_boundary_service import TopicBoundaryService
from app.utils.file_security import build_safe_upload_path, sanitize_display_filename


class _SyncASGIClient:
    """Thin sync wrapper around httpx.AsyncClient + ASGITransport (compatible with httpx>=0.28)."""

    def __init__(self, asgi_app):
        self._app = asgi_app

    def request(self, method: str, url: str, **kwargs) -> httpx.Response:
        async def _run():
            transport = httpx.ASGITransport(app=self._app)
            async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
                return await ac.request(method, url, **kwargs)

        return asyncio.run(_run())

    def get(self, url: str, **kwargs) -> httpx.Response:
        return self.request("GET", url, **kwargs)

    def post(self, url: str, **kwargs) -> httpx.Response:
        return self.request("POST", url, **kwargs)

    def put(self, url: str, **kwargs) -> httpx.Response:
        return self.request("PUT", url, **kwargs)

    def delete(self, url: str, **kwargs) -> httpx.Response:
        return self.request("DELETE", url, **kwargs)

    def options(self, url: str, **kwargs) -> httpx.Response:
        return self.request("OPTIONS", url, **kwargs)


@pytest.fixture()
def test_env(tmp_path):
    """Isolated temporary SQLite DB with PRAGMA foreign_keys=ON and temp upload dir."""
    db_file = tmp_path / "test_phase0.db"
    test_engine = create_engine(
        f"sqlite:///{db_file}", connect_args={"check_same_thread": False}
    )

    @event.listens_for(test_engine, "connect")
    def _fk_on(dbapi_conn, _rec):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(bind=test_engine)
    TestSession = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

    def _override_get_db():
        db = TestSession()
        try:
            yield db
        finally:
            db.close()

    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    orig_upload_dir = settings.UPLOAD_DIR
    settings.UPLOAD_DIR = str(upload_dir)
    app.dependency_overrides[get_db] = _override_get_db

    client = _SyncASGIClient(app)
    try:
        yield client, TestSession, test_engine, str(upload_dir)
    finally:
        app.dependency_overrides.clear()
        settings.UPLOAD_DIR = orig_upload_dir
        test_engine.dispose()


def _create_user_and_headers(SessionFactory, email: str, full_name: str):
    db = SessionFactory()
    try:
        u = User(
            email=email,
            hashed_password=get_password_hash("password123"),
            full_name=full_name,
            daily_hours_weekday=3.0,
            daily_hours_weekend=6.0,
        )
        db.add(u)
        db.commit()
        db.refresh(u)
        token = create_access_token(u.id)
        return u.id, {"Authorization": f"Bearer {token}"}
    finally:
        db.close()


# =============================================================================
# FIX 1: Dashboard API
# =============================================================================
def test_fix1_dashboard_unauthenticated_empty_populated_and_isolated(test_env):
    client, SessionFactory, _, _ = test_env

    # 1. Unauthenticated -> 401
    r_unauth = client.get("/api/v1/dashboard/summary")
    assert r_unauth.status_code == 401

    # 2. Newly registered empty user -> 200 with clean empty states
    uid_a, hdr_a = _create_user_and_headers(SessionFactory, "a@test.edu", "Alice Student")
    r_empty = client.get("/api/v1/dashboard/summary", headers=hdr_a)
    assert r_empty.status_code == 200
    d_empty = r_empty.json()
    assert d_empty["user_name"] == "Alice Student"
    assert d_empty["topics_mastered_pct"] is None
    assert d_empty["quizzes_completed"] == 0
    assert d_empty["total_materials"] == 0
    assert d_empty["total_summaries"] == 0
    assert d_empty["total_flashcards"] == 0
    assert d_empty["upcoming_exams"] == []
    assert len(d_empty["hours_activity_days"]) == 7

    # 3. Populate real records for User A
    db = SessionFactory()
    now = datetime.utcnow()
    today_str = now.strftime("%Y-%m-%d")
    sub = Subject(user_id=uid_a, name="Physics", code="PH101")
    db.add(sub)
    db.flush()
    ex = Exam(user_id=uid_a, subject_id=sub.id, exam_date=now + timedelta(days=5), exam_order=1, prep_days=5)
    top = Topic(
        user_id=uid_a, subject_id=sub.id, name="Optics",
        current_mastery_pct=85.0, status="Strong", total_questions_attempted=5, total_correct=4
    )
    mat = StudyMaterial(
        user_id=uid_a, subject_id=sub.id, file_name="optics.txt", file_type="txt",
        file_path="optics.txt", file_size=100, extracted_text_status="completed"
    )
    summ = Summary(user_id=uid_a, subject_id=sub.id, mode="exam_notes", title="Optics Notes", content_markdown="Notes")
    fc = Flashcard(user_id=uid_a, subject_id=sub.id, question="Q?", answer="A")
    qz = Quiz(user_id=uid_a, subject_id=sub.id, title="Optics Quiz", total_questions=5)
    cal = StudyCalendar(user_id=uid_a, name="Plan", start_date=now, end_date=now + timedelta(days=7), is_active=True)
    db.add_all([ex, top, mat, summ, fc, qz, cal])
    db.flush()
    att = QuizAttempt(user_id=uid_a, quiz_id=qz.id, score_pct=80.0, total_questions=5, correct_count=4, completed_at=now)
    task = StudyTask(
        calendar_id=cal.id, user_id=uid_a, subject_id=sub.id, topic_id=top.id,
        scheduled_date=today_str, title="Study Optics", task_type="learn",
        estimated_duration_min=60, status="Completed", completed_at=now
    )
    db.add_all([att, task])
    db.commit()
    db.close()

    r_pop = client.get("/api/v1/dashboard/summary", headers=hdr_a)
    assert r_pop.status_code == 200
    d_pop = r_pop.json()
    assert d_pop["total_materials"] == 1
    assert d_pop["total_summaries"] == 1
    assert d_pop["total_flashcards"] == 1
    assert d_pop["quizzes_completed"] == 1
    assert d_pop["average_quiz_score"] == 80.0
    assert d_pop["topics_mastered_pct"] == 100.0
    assert d_pop["topics_mastered_count"] == 1
    assert d_pop["topics_assessed_count"] == 1
    assert d_pop["study_streak_days"] >= 1
    assert d_pop["total_hours_this_week"] == 1.0
    assert len(d_pop["upcoming_exams"]) == 1
    assert len(d_pop["recent_activities"]) == 2

    # 4. User B must see 0 records (strict isolation)
    _, hdr_b = _create_user_and_headers(SessionFactory, "b@test.edu", "Bob Student")
    r_b = client.get("/api/v1/dashboard/summary", headers=hdr_b)
    assert r_b.status_code == 200
    d_b = r_b.json()
    assert d_b["total_materials"] == 0
    assert d_b["quizzes_completed"] == 0
    assert d_b["upcoming_exams"] == []


# =============================================================================
# FIX 2: AI Model Configuration
# =============================================================================
def test_fix2_ai_model_validation_and_default():
    assert settings.AI_MODEL == DEFAULT_AI_MODEL
    assert settings.AI_MODEL != "gemini-3.8-flash"
    assert validate_ai_model("gemini-2.5-flash") == "gemini-2.5-flash"
    assert validate_ai_model("gemini-2.0-flash") == "gemini-2.0-flash"

    with pytest.raises(ValueError, match="Unsupported or invalid AI_MODEL"):
        validate_ai_model("gemini-3.8-flash")
    with pytest.raises(ValueError, match="cannot be empty"):
        validate_ai_model("")


# =============================================================================
# FIX 3: Smart Summary Provider Routing & Labeling
# =============================================================================
def test_fix3_smart_summary_routing_and_fallback_metadata():
    # Empty input
    empty_res = AIService.generate_summary(subject_name="Science", topic_name="Light", mode="exam_notes", source_text="")
    assert "Insufficient" in empty_res["title"]

    # Deterministic fallback when GEMINI_API_KEY is unset
    sample_chunks = [{
        "file_name": "notes.txt",
        "page": 1,
        "section": "Photosynthesis",
        "relevance_score": 20.0,
        "text": (
            "Photosynthesis is the biological process by which green plants convert sunlight, water, "
            "and carbon dioxide into glucose and oxygen inside chloroplasts using chlorophyll pigments. "
            "The light-dependent reactions occur in thylakoid membranes and produce ATP and NADPH."
        ),
        "excerpt": "Photosynthesis is the biological process..."
    }]
    with patch.object(settings, "GEMINI_API_KEY", ""):
        res_fb = AIService.generate_summary(
            subject_name="Biology", topic_name="Photosynthesis", mode="exam_notes", retrieved_chunks=sample_chunks
        )
        meta = (res_fb.get("structured_data") or {}).get("_generation_meta")
        assert meta is not None
        assert meta["provider"] == "deterministic_fallback"
        assert meta["is_fallback"] is True

    # Gemini failure triggers clean fallback with accurate fallback metadata
    with patch.object(settings, "GEMINI_API_KEY", "fake-key-for-test"), \
         patch.object(GeminiAIService, "generate_all_tiers", side_effect=RuntimeError("API down")):
        res_err = AIService.generate_summary(
            subject_name="Biology", topic_name="Photosynthesis", mode="exam_notes", retrieved_chunks=sample_chunks
        )
        meta = (res_err.get("structured_data") or {}).get("_generation_meta")
        assert meta["provider"] == "deterministic_fallback"
        assert meta["is_fallback"] is True

    # Mocked Gemini success reports google_gemini accurately
    fake_gemini_tiers = {
        "structured_data": {"_generation_meta": {"provider": "google_gemini", "model": "gemini-2.5-flash", "is_fallback": False}},
        "generation_meta": {"provider": "google_gemini", "model": "gemini-2.5-flash", "is_fallback": False},
        "detailed": {"title": "Detailed", "content_markdown": "Detailed MD", "key_definitions": [], "formulas": [], "source_references": []},
        "exam_notes": {"title": "Exam Notes", "content_markdown": "Exam MD", "key_definitions": [], "formulas": [], "source_references": []},
        "quick": {"title": "Quick", "content_markdown": "Quick MD", "key_definitions": [], "formulas": [], "source_references": []},
    }
    with patch.object(settings, "GEMINI_API_KEY", "fake-key-for-test"), \
         patch.object(GeminiAIService, "generate_all_tiers", return_value=fake_gemini_tiers):
        res_gem = AIService.generate_summary(
            subject_name="Biology", topic_name="Photosynthesis", mode="exam_notes", retrieved_chunks=sample_chunks
        )
        meta = res_gem["structured_data"]["_generation_meta"]
        assert meta["provider"] == "google_gemini"
        assert meta["model"] == "gemini-2.5-flash"
        assert meta["is_fallback"] is False


# =============================================================================
# FIX 4: HTTP 204 Delete Endpoints
# =============================================================================
def test_fix4_http_204_deletes(test_env):
    client, SessionFactory, _, _ = test_env
    uid, hdr = _create_user_and_headers(SessionFactory, "del@test.edu", "Del User")

    db = SessionFactory()
    sub = Subject(user_id=uid, name="Chemistry")
    db.add(sub)
    db.flush()
    fc = Flashcard(user_id=uid, subject_id=sub.id, question="H2O?", answer="Water")
    yt = YouTubeStudyRecord(
        user_id=uid, video_id="abc12345678", video_url="https://youtu.be/abc12345678",
        title="Chem Lecture", source_type="youtube_transcript", transcript_segments=[],
        transcript_text="sample", smart_notes={}, exam_questions={}, status="completed"
    )
    db.add_all([fc, yt])
    db.commit()
    yt_id, sub_id = yt.id, sub.id
    db.close()

    r_fc = client.delete(f"/api/v1/flashcards/deck?subject_id={sub_id}", headers=hdr)
    assert r_fc.status_code == 204
    assert r_fc.text == ""

    r_yt = client.delete(f"/api/v1/youtube/{yt_id}", headers=hdr)
    assert r_yt.status_code == 204
    assert r_yt.text == ""


# =============================================================================
# FIX 5: AI Coach IDOR Protection
# =============================================================================
def test_fix5_ai_coach_idor_blocked(test_env):
    client, SessionFactory, _, _ = test_env
    uid_a, hdr_a = _create_user_and_headers(SessionFactory, "owner@test.edu", "Owner")
    _, hdr_b = _create_user_and_headers(SessionFactory, "attacker@test.edu", "Attacker")

    db = SessionFactory()
    now = datetime.utcnow()
    sub = Subject(user_id=uid_a, name="Math")
    db.add(sub)
    db.flush()
    qz = Quiz(user_id=uid_a, subject_id=sub.id, title="Private Quiz", total_questions=1)
    cal = StudyCalendar(user_id=uid_a, name="Cal", start_date=now, end_date=now + timedelta(days=5))
    db.add_all([qz, cal])
    db.flush()
    qq = QuizQuestion(
        quiz_id=qz.id, question_text="Private secret question?", question_type="mcq",
        options=["A", "B", "C", "D"], correct_answer="A", explanation="Exp",
        topic_name="Algebra", source_reference="Secret Notes p.1"
    )
    task = StudyTask(
        calendar_id=cal.id, user_id=uid_a, subject_id=sub.id,
        scheduled_date=now.strftime("%Y-%m-%d"), title="Private Task", task_type="learn", estimated_duration_min=30
    )
    db.add_all([qq, task])
    db.commit()
    qid, tid = qq.id, task.id
    db.close()

    # Question IDOR check
    assert client.get(f"/api/v1/coach/explain-question/{qid}", headers=hdr_a).status_code == 200
    assert client.get(f"/api/v1/coach/explain-question/{qid}", headers=hdr_b).status_code == 404
    assert client.get(f"/api/v1/coach/explain-question/{qid}").status_code == 401

    # Task IDOR check
    assert client.get(f"/api/v1/coach/explain-task/{tid}", headers=hdr_a).status_code == 200
    assert client.get(f"/api/v1/coach/explain-task/{tid}", headers=hdr_b).status_code == 404
    assert client.get(f"/api/v1/coach/explain-task/{tid}").status_code == 401


# =============================================================================
# FIX 6: Secure File Upload Path Traversal
# =============================================================================
def test_fix6_secure_file_uploads(test_env):
    client, SessionFactory, _, upload_dir = test_env
    uid, hdr = _create_user_and_headers(SessionFactory, "up@test.edu", "Uploader")

    db = SessionFactory()
    sub = Subject(user_id=uid, name="Tamil")
    db.add(sub)
    db.commit()
    sub_id = sub.id
    db.close()

    malicious_and_valid_names = [
        "../../test.pdf",
        "..\\..\\test.pdf",
        "C:\\Windows\\System32\\evil.pdf",
        "/etc/passwd.txt",
        "normal notes with spaces.txt",
        "தமிழ்நாடு_பாடத்திட்டம்.txt",
    ]
    real_root = os.path.realpath(upload_dir)
    for fname in malicious_and_valid_names:
        safe_path, disp, ext = build_safe_upload_path(upload_dir, "test", fname, {"pdf", "txt"})
        assert os.path.commonpath([real_root, os.path.realpath(safe_path)]) == real_root
        assert ".." not in os.path.basename(safe_path)
        assert "/" not in disp and "\\" not in disp

    # Verify Tamil filename upload end-to-end via API
    tamil_content = "தமிழ்நாடு மாநில பாடத்திட்டம் வகுப்பு 10 இயல் 1 இலக்கணம் மற்றும் செய்யுள் குறிப்புகள்".encode("utf-8")
    r_up = client.post(
        "/api/v1/materials/upload",
        headers=hdr,
        data={"subject_id": str(sub_id)},
        files={"file": ("../../தமிழ்நாடு பாடத்திட்டம்.txt", io.BytesIO(tamil_content), "text/plain")},
    )
    assert r_up.status_code == 200
    body = r_up.json()
    assert body["file_name"] == "தமிழ்நாடு பாடத்திட்டம்.txt"
    assert ".." not in body["file_name"]


# =============================================================================
# FIX 7: Demo Seed Endpoint Authorization
# =============================================================================
def test_fix7_demo_seed_protection(test_env):
    client, SessionFactory, _, _ = test_env
    _, student_hdr = _create_user_and_headers(SessionFactory, "norm@test.edu", "Normal Student")

    # Default (ENABLE_DEMO_SEED=False): unauthenticated & normal student rejected
    with patch.object(settings, "ENVIRONMENT", "development"), \
         patch.object(settings, "ENABLE_DEMO_SEED", False):
        assert client.post("/api/v1/demo/seed").status_code == 403
        assert client.post("/api/v1/demo/seed", headers=student_hdr).status_code == 403

    # Production: ALWAYS rejected even if ENABLE_DEMO_SEED=True and secret matches
    with patch.object(settings, "ENVIRONMENT", "production"), \
         patch.object(settings, "ENABLE_DEMO_SEED", True), \
         patch.object(settings, "DEMO_SEED_SECRET", "top-secret"):
        r_prod = client.post("/api/v1/demo/seed", headers={"X-Demo-Seed-Key": "top-secret"})
        assert r_prod.status_code == 403

    # Enabled in development: missing header -> 401, wrong header -> 403, valid header -> 200
    with patch.object(settings, "ENVIRONMENT", "development"), \
         patch.object(settings, "ENABLE_DEMO_SEED", True), \
         patch.object(settings, "DEMO_SEED_SECRET", "dev-secret-123"):
        assert client.post("/api/v1/demo/seed").status_code == 401
        assert client.post("/api/v1/demo/seed", headers={"X-Demo-Seed-Key": "wrong"}).status_code == 403
        r_ok = client.post("/api/v1/demo/seed", headers={"X-Demo-Seed-Key": "dev-secret-123"})
        assert r_ok.status_code == 200
        assert "access_token" in r_ok.json()


# =============================================================================
# FIX 8: CORS Configuration
# =============================================================================
def test_fix8_cors_origins(test_env):
    client, _, _, _ = test_env
    assert "*" not in settings.cors_origins_list
    assert "http://localhost:5173" in settings.cors_origins_list

    # Authorized local dev origin
    r_ok = client.options(
        "/api/v1/auth/login",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert r_ok.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert r_ok.headers.get("access-control-allow-credentials") == "true"

    # Unauthorized origin
    r_bad = client.options(
        "/api/v1/auth/login",
        headers={
            "Origin": "https://malicious.example.com",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert r_bad.headers.get("access-control-allow-origin") is None


# =============================================================================
# FIX 9: SQLite Foreign Key Enforcement
# =============================================================================
def test_fix9_sqlite_foreign_keys_enabled(test_env):
    _, SessionFactory, test_engine, _ = test_env

    # Verify live app engine also enables PRAGMA foreign_keys=ON
    from app.core.database import engine as app_engine
    with app_engine.connect() as conn:
        fk_val = conn.execute(text("PRAGMA foreign_keys")).scalar()
        assert fk_val == 1

    # Verify invalid FK insert is rejected on test engine
    db = SessionFactory()
    try:
        bad_subject = Subject(user_id=999999, name="Orphan Subject")
        db.add(bad_subject)
        with pytest.raises(IntegrityError):
            db.commit()
    finally:
        db.rollback()
        db.close()


# =============================================================================
# FIX 10: Tamil Unicode Compatibility
# =============================================================================
def test_fix10_tamil_unicode_preservation():
    tamil_text = "தமிழ்நாடு மாநில பாடத்திட்டம்"
    english_text = "Mathematics - Chapter 1"
    mixed_text = "கணிதம் Mathematics Chapter 1"
    math_text = "2x + 5 = 15"

    # TopicBoundaryService token extraction
    tam_tokens = TopicBoundaryService.extract_distinctive_tokens(tamil_text)
    assert "தமிழ்நாடு" in tam_tokens
    assert "மாநில" in tam_tokens
    assert "பாடத்திட்டம்" in tam_tokens

    eng_tokens = TopicBoundaryService.extract_distinctive_tokens(english_text)
    assert "mathematics" in eng_tokens

    mix_tokens = TopicBoundaryService.extract_distinctive_tokens(mixed_text)
    assert "கணிதம்" in mix_tokens
    assert "mathematics" in mix_tokens

    math_tokens = TopicBoundaryService.extract_distinctive_tokens(math_text)
    assert "2x" in math_tokens and "15" in math_tokens

    # MaterialVerificationService word counting & subject matching
    long_tamil = (tamil_text + " ") * 20
    sig_tam = MaterialVerificationService.analyze_content(long_tamil, [], "தமிழ்நாடு", None)
    assert sig_tam.word_count >= 60
    assert sig_tam.subject_mentioned is True

    fn_sig = MaterialVerificationService.analyze_filename("தமிழ்நாடு_பாடத்திட்டம்_Unit1.pdf", "தமிழ்நாடு")
    assert fn_sig.subject_hint is True
    assert 1 in fn_sig.units

    # extract_document on a real Tamil UTF-8 text file must NOT mark empty_document
    with tempfile.NamedTemporaryFile("w", suffix=".txt", encoding="utf-8", delete=False) as tf:
        tf.write(long_tamil)
        tf_path = tf.name
    try:
        extracted, _, _, issue = MaterialVerificationService.extract_document(tf_path, "txt")
        assert tamil_text in extracted
        assert issue is None
    finally:
        os.remove(tf_path)

    # DocumentParserService.retrieve_topic_chunks with Tamil topic
    class _FakeDoc:
        extracted_text = f"--- Page 1 ---\n{tamil_text}\nகணிதம் மற்றும் அறிவியல் பாடத்திட்டம் 2x + 5 = 15."

    class _FakeMat:
        file_name = "tamil.txt"
        processed_doc = _FakeDoc()

    chunks = DocumentParserService.retrieve_topic_chunks(
        materials=[_FakeMat()], topic_name="தமிழ்நாடு மாநில பாடத்திட்டம்"
    )
    assert len(chunks) >= 1
    assert "தமிழ்நாடு" in chunks[0]["text"]


# =============================================================================
# REGRESSION: End-to-End API Smoke Test Across All 10 Functional Modules
# =============================================================================
def test_regression_all_10_modules(test_env):
    client, SessionFactory, _, _ = test_env

    # 1. Authentication (Register + Login + /me)
    r_reg = client.post(
        "/api/v1/auth/register",
        json={"email": "reg10@test.edu", "password": "password123", "full_name": "Regression Student"},
    )
    assert r_reg.status_code == 200
    token = r_reg.json()["access_token"]
    hdr = {"Authorization": f"Bearer {token}"}
    assert client.get("/api/v1/auth/me", headers=hdr).status_code == 200

    # 2. Exam Schedule (Confirm Timetable + List Exams/Subjects/Priorities)
    exam_date = (datetime.utcnow() + timedelta(days=10)).strftime("%Y-%m-%d")
    r_confirm = client.post(
        "/api/v1/exams/confirm-timetable",
        headers=hdr,
        json=[{"subject_name": "Computer Science", "subject_code": "CS101", "exam_date": exam_date, "syllabus_workload": 10.0}],
    )
    assert r_confirm.status_code == 200
    subs = client.get("/api/v1/exams/subjects", headers=hdr).json()
    assert len(subs) == 1
    sub_id = subs[0]["id"]
    assert len(client.get("/api/v1/exams/list", headers=hdr).json()) == 1
    assert client.get("/api/v1/exams/priorities", headers=hdr).status_code == 200

    # 3. Study Materials (Upload + List + Topics)
    notes_bytes = (
        "UNIT 1: ALGORITHMS AND DATA STRUCTURES\n\n"
        "1.1 Binary Search Trees\n"
        "A Binary Search Tree (BST) is defined as a rooted binary tree data structure in which every node stores a comparable key "
        "that is strictly greater than all keys in its left subtree and strictly less than all keys in its right subtree.\n"
        "Searching, insertion, and deletion operations in a balanced Binary Search Tree run in O(log n) average time complexity, "
        "whereas an unbalanced skewed tree degrades to O(n) worst-case time complexity.\n"
        "In-order traversal of a Binary Search Tree visits all stored keys in sorted ascending order.\n\n"
        "1.2 Hash Tables and Collision Resolution\n"
        "A Hash Table is defined as an associative data structure that maps keys to array buckets using a deterministic hash function.\n"
        "Separate chaining resolves collisions by storing a linked list of colliding entries at each bucket index, while open addressing "
        "probes alternative slots within the table array using linear probing or quadratic probing.\n"
        "Hash tables provide O(1) expected lookup time compared to O(log n) for balanced binary search trees, though hash tables do not "
        "maintain elements in sorted order.\n"
    ).encode("utf-8")
    r_mat = client.post(
        "/api/v1/materials/upload",
        headers=hdr,
        data={"subject_id": str(sub_id)},
        files={"file": ("unit1_notes.txt", io.BytesIO(notes_bytes), "text/plain")},
    )
    assert r_mat.status_code == 200
    assert len(client.get(f"/api/v1/materials/list?subject_id={sub_id}", headers=hdr).json()) == 1
    topics = client.get(f"/api/v1/materials/topics?subject_id={sub_id}", headers=hdr).json()
    topic_id = topics[0]["id"] if topics else None

    # 4. Smart Summaries (Generate + List)
    r_sum = client.post(
        "/api/v1/summaries/generate",
        headers=hdr,
        json={"subject_id": sub_id, "topic_id": topic_id, "mode": "exam_notes"},
    )
    assert r_sum.status_code == 200
    assert len(client.get(f"/api/v1/summaries/list?subject_id={sub_id}", headers=hdr).json()) >= 1

    # 5. Flashcards (Generate + List + Delete Deck 204)
    r_fc = client.post(
        "/api/v1/flashcards/generate",
        headers=hdr,
        json={"subject_id": sub_id, "topic_id": topic_id, "count": 3},
    )
    assert r_fc.status_code == 200
    assert client.get(f"/api/v1/flashcards/list?subject_id={sub_id}", headers=hdr).status_code == 200

    # 6. Adaptive Quizzes (Generate + List + Submit)
    r_qz = client.post(
        "/api/v1/quizzes/generate",
        headers=hdr,
        json={"subject_id": sub_id, "topic_id": topic_id, "num_questions": 2, "difficulty": "medium"},
    )
    assert r_qz.status_code == 200
    qz = r_qz.json()
    assert len(client.get(f"/api/v1/quizzes/list?subject_id={sub_id}", headers=hdr).json()) >= 1
    if qz.get("questions"):
        responses = [
            {"question_id": q["id"], "selected_answer": q["options"][0], "time_spent_seconds": 10}
            for q in qz["questions"]
        ]
        r_sub = client.post(
            "/api/v1/quizzes/submit",
            headers=hdr,
            json={"quiz_id": qz["id"], "responses": responses, "duration_seconds": 25},
        )
        assert r_sub.status_code == 200

    # 7. Study Calendar (Active Calendar + Audits)
    r_cal = client.get("/api/v1/calendar/active", headers=hdr)
    assert r_cal.status_code == 200
    assert client.get("/api/v1/calendar/audits", headers=hdr).status_code == 200

    # 8. Learning Analytics
    r_ana = client.get("/api/v1/analytics/overview", headers=hdr)
    assert r_ana.status_code == 200

    # 9. YouTube Studio (Validate + List)
    r_yt_val = client.post(
        "/api/v1/youtube/validate",
        headers=hdr,
        json={"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"},
    )
    assert r_yt_val.status_code == 200
    assert r_yt_val.json()["valid"] is True
    assert client.get("/api/v1/youtube/list", headers=hdr).status_code == 200

    # 10. Dashboard Summary (Real aggregated records)
    r_dash = client.get("/api/v1/dashboard/summary", headers=hdr)
    assert r_dash.status_code == 200
    dash = r_dash.json()
    assert dash["total_materials"] == 1
    assert dash["total_summaries"] >= 1
    assert len(dash["upcoming_exams"]) == 1
