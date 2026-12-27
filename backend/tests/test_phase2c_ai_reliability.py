"""
Phase 2C Regression Tests: AI Service Reliability and Grounding.

All Gemini interactions are strictly mocked (ZERO real Gemini API calls).
All database tests run on isolated temporary SQLite databases.
"""
import asyncio
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import httpx
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.core.database import Base, configure_sqlite_connection, get_db
from app.core.security import create_access_token, get_password_hash
from app.core.time_utils import utc_now_naive
from app.main import app
from app.models import (
    Quiz,
    QuizAttempt,
    QuizQuestion,
    StudyCalendar,
    StudyMaterial,
    StudyTask,
    Subject,
    Topic,
    User,
    ProcessedDocument,
)
from app.services.adaptive_engine import AdaptiveEngineService
from app.services.ai_output_validator import (
    classify_source_status,
    validate_and_deduplicate_questions,
)
from app.services.exam_note_generator import ExamNoteGeneratorService
from app.services.gemini_service import GeminiAIService
from app.services.quiz_engine import QuizEngine
from app.services.summary_cache_service import SummaryCacheService
from app.youtube_learning.router import _generate_exam_and_knowledge_map_safely
from app.youtube_learning.schemas import VideoMetadata
from app.youtube_learning.summary_service import generate_lecture_smart_notes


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

    def get(self, url: str, **kw): return self.request("GET", url, **kw)
    def post(self, url: str, **kw): return self.request("POST", url, **kw)


@pytest.fixture()
def isolated_env(tmp_path):
    db_file = tmp_path / "phase2c_test.db"
    eng = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})

    @event.listens_for(eng, "connect")
    def _cfg(conn, _rec):
        configure_sqlite_connection(conn, enable_wal=True)

    Base.metadata.create_all(bind=eng)
    Sess = sessionmaker(autocommit=False, autoflush=False, bind=eng)

    def _override_db():
        db = Sess()
        try:
            yield db
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    try:
        yield _SyncClient(app), Sess, tmp_path
    finally:
        app.dependency_overrides.pop(get_db, None)
        eng.dispose()


# =============================================================================
# 1. CENTRALIZED GEMINI CLIENT RELIABILITY (MOCKED — ZERO REAL CALLS)
# =============================================================================

def test_gemini_retry_on_timeout_and_429_respects_retry_after():
    """Transient TimeoutError and HTTP 429 retry with backoff; succeeds on 3rd attempt."""
    fake_client = MagicMock()
    err_429 = RuntimeError("429 RESOURCE_EXHAUSTED: rate limit exceeded; Retry-After: 0.01")
    fake_client.models.generate_content.side_effect = [
        TimeoutError("Connection timed out"),
        err_429,
        SimpleNamespace(text="Valid model response"),
    ]
    sleep_calls = []

    with patch.object(GeminiAIService, "get_client", return_value=fake_client), \
         patch.object(GeminiAIService, "_sleep_backoff", side_effect=lambda a, retry_after=None: sleep_calls.append((a, retry_after))):
        out = GeminiAIService._call_gemini_raw("test prompt", max_retries=3)

    assert out == "Valid model response"
    assert fake_client.models.generate_content.call_count == 3
    assert len(sleep_calls) == 2
    assert sleep_calls[1][1] == pytest.approx(0.01)


def test_gemini_no_retry_on_auth_or_quota_and_redacts_secrets():
    """Permanent 401 auth errors and billing quota exhaustion must NOT be retried or leak keys."""
    # Auth error
    auth_client = MagicMock()
    auth_client.models.generate_content.side_effect = RuntimeError(
        "401 UNAUTHENTICATED: API key not valid AIzaSyDUMMYSECRETKEY1234567890"
    )
    with patch.object(GeminiAIService, "get_client", return_value=auth_client):
        out = GeminiAIService._call_gemini_raw("test", max_retries=3)

    assert out is None
    assert auth_client.models.generate_content.call_count == 1
    assert GeminiAIService.last_error_info["category"] == "auth_error"
    assert "AIzaSyDUMMYSECRETKEY1234567890" not in GeminiAIService.last_error_info["message"]

    # Quota exhaustion
    quota_client = MagicMock()
    quota_client.models.generate_content.side_effect = RuntimeError(
        "429 You have exceeded your current quota, please check your billing details."
    )
    with patch.object(GeminiAIService, "get_client", return_value=quota_client):
        out2 = GeminiAIService._call_gemini_raw("test", max_retries=3)

    assert out2 is None
    assert quota_client.models.generate_content.call_count == 1
    assert GeminiAIService.last_error_info["category"] == "quota_exhausted"


def test_gemini_empty_and_malformed_json_responses_handled_safely():
    """Empty outputs and malformed JSON return None with structured error category."""
    empty_client = MagicMock()
    empty_client.models.generate_content.return_value = SimpleNamespace(text="   ")
    with patch.object(GeminiAIService, "get_client", return_value=empty_client):
        assert GeminiAIService._call_gemini_raw("prompt", max_retries=0) is None
        assert GeminiAIService.last_error_info["category"] == "empty_response"

    bad_json_client = MagicMock()
    bad_json_client.models.generate_content.return_value = SimpleNamespace(text="not valid json {{{")
    with patch.object(GeminiAIService, "get_client", return_value=bad_json_client):
        assert GeminiAIService._call_gemini_json("prompt", "sys", max_retries=0) is None
        assert GeminiAIService.last_error_info["category"] == "malformed_json"


# =============================================================================
# 2. SMART SUMMARY: CONTENT-HASH CACHE & ZERO FALLBACK CONTAMINATION
# =============================================================================

def test_summary_cache_uses_content_hash_and_invalidates_on_change():
    """Cache key must change when extracted text changes, and separate modes and users."""
    m1 = SimpleNamespace(
        id=1,
        file_name="biology.pdf",
        file_size=1200,
        upload_date=datetime(2026, 1, 1),
        processed_doc=SimpleNamespace(extracted_text="Photosynthesis converts light energy into chemical energy."),
    )
    m1_same_len_diff_content = SimpleNamespace(
        id=1,
        file_name="biology.pdf",
        file_size=1200,
        upload_date=datetime(2026, 1, 1),
        processed_doc=SimpleNamespace(extracted_text="Cellular respiration converts glucose into ATP molecules."),
    )

    k1 = SummaryCacheService.compute_cache_key(10, 5, "Unit 1", [m1], mode="detailed", user_id=1)
    k1_repeat = SummaryCacheService.compute_cache_key(10, 5, "Unit 1", [m1], mode="detailed", user_id=1)
    k1_changed = SummaryCacheService.compute_cache_key(10, 5, "Unit 1", [m1_same_len_diff_content], mode="detailed", user_id=1)
    k1_other_mode = SummaryCacheService.compute_cache_key(10, 5, "Unit 1", [m1], mode="quick", user_id=1)
    k1_other_user = SummaryCacheService.compute_cache_key(10, 5, "Unit 1", [m1], mode="detailed", user_id=2)

    assert k1 == k1_repeat
    assert k1 != k1_changed, "Same-length modified source text MUST invalidate cache key"
    assert k1 != k1_other_mode, "Different summary modes MUST not share cache key"
    assert k1 != k1_other_user, "Different users MUST not share cache key"


def test_smart_summary_fallback_has_zero_unrelated_domain_contamination():
    """History and Biology topics must NEVER receive AI/CS/DFS/BIOS boilerplate on fallback."""
    history_chunks = [
        {
            "file_name": "world_history.pdf",
            "page": 14,
            "text": (
                "French Revolution: A period of radical political and societal transformation in France from 1789 to 1799.\n"
                "Estates-General: A legislative assembly representing the clergy, nobility, and commoners.\n"
                "- Storming of the Bastille on 14 July 1789 marked the symbolic start of the revolution.\n"
                "- The Declaration of the Rights of Man and of the Citizen established civil equality."
            ),
        }
    ]

    model = ExamNoteGeneratorService._generate_deterministic_academic_model(
        subject_name="World History",
        norm_topic="French Revolution",
        raw_topic="French Revolution",
        unit_name="Unit II",
        retrieved_chunks=history_chunks,
    )

    dumped = model.model_dump_json().lower()
    for forbidden in ("rational agent", "layered modularity", "deterministic execution", "autonomous systems", "bios", "depth-first"):
        assert forbidden not in dumped, f"Contaminated boilerplate '{forbidden}' leaked into History summary!"

    assert model.has_source_material is True
    assert model.has_ai_enrichment is False
    assert any("french revolution" in d.term.lower() for d in model.definitions)
    assert all(d.source_status == "SOURCE_VERIFIED" for d in model.definitions)


# =============================================================================
# 3. QUESTION GENERATION, VALIDATION & PROVENANCE
# =============================================================================

def test_ai_output_validator_dedup_marks_and_provenance():
    """Validator deduplicates near-duplicates, rejects invalid marks, and enforces SOURCE_VERIFIED."""
    source = "Photosynthesis occurs in chloroplasts using sunlight, water, and carbon dioxide to synthesize glucose."
    qs = [
        {"question": "Where does photosynthesis occur in plant cells?", "answer": "In chloroplasts using sunlight.", "marks": 2, "source_status": "SOURCE_VERIFIED"},
        {"question": "Where does photosynthesis occur in plant cells", "answer": "In chloroplasts.", "marks": 2, "source_status": "SOURCE_VERIFIED"},
        {"question": "Explain quantum chromodynamics quark confinement.", "answer": "Gluons mediate the strong force.", "marks": 5, "source_status": "SOURCE_VERIFIED"},
        {"question": "Invalid marks question?", "answer": "Some answer.", "marks": 99, "source_status": "AI_ENRICHED"},
    ]

    valid, warnings = validate_and_deduplicate_questions(qs, source_corpus=source, require_marks=True)
    assert len(valid) == 2
    assert valid[0]["source_status"] == "SOURCE_VERIFIED"
    assert valid[1]["source_status"] == "AI_ENRICHED", "Ungrounded claim must not remain SOURCE_VERIFIED"
    assert any("Duplicate" in w for w in warnings)
    assert any("Invalid mark" in w for w in warnings)

    assert classify_source_status("SOURCE_VERIFIED", "Unrelated astronomy facts", source) == "AI_ENRICHED"


def test_quiz_engine_zero_bios_distractors_and_shuffled_option_integrity():
    """Biology quizzes must never contain BIOS/networking distractors, and shuffling preserves correct_answer."""
    bio_chunks = [
        {
            "file_name": "biology_ch1.pdf",
            "page": 3,
            "text": (
                "Chloroplast: An organelle in plant cells that conducts photosynthesis using chlorophyll pigments.\n"
                "Mitochondria: Double-membrane organelles responsible for aerobic respiration and ATP synthesis.\n"
                "Ribosome: A molecular machine that synthesizes proteins from messenger RNA templates.\n"
                "Nucleus: A membrane-bound organelle storing genomic DNA and coordinating transcription.\n"
                "Photosynthesis converts solar energy into chemical bonds within glucose molecules during daylight."
            ),
        }
    ]
    with patch.object(QuizEngine, "generate_quiz", wraps=QuizEngine.generate_quiz):
        with patch("app.core.config.settings.GEMINI_API_KEY", ""):
            qs = QuizEngine.generate_quiz(
                subject_name="Biology",
                topic_name="Cell Organelles",
                chunks=bio_chunks,
                num_questions=4,
                difficulty="medium",
                question_format="mcq",
            )

    assert len(qs) >= 2
    for q in qs:
        joined_opts = " ".join(q["options"]).lower()
        assert "bios" not in joined_opts
        assert "network routing" not in joined_opts
        assert "hardware jumper" not in joined_opts
        assert q["correct_answer"] in q["options"]


# =============================================================================
# 4. QUIZ CORRECTNESS: MULTI-TOPIC MASTERY, DUPLICATE GUARD & DAILY CAPACITY
# =============================================================================

def test_multi_topic_mastery_attribution_duplicate_guard_and_daily_capacity(isolated_env):
    """
    Verify:
      - Multi-topic quiz updates Topic A (3/3 -> Strong) and Topic B (0/3 -> Weak) independently.
      - Rapid duplicate submission within 10s returns the same attempt ID (no double row).
      - Adaptive revision task respects daily capacity (shifts when tomorrow is full).
    """
    client, Sess, _ = isolated_env
    db = Sess()
    try:
        user = User(
            email="quiz2c@example.com",
            hashed_password=get_password_hash("StrongPass123!"),
            full_name="Quiz Student",
            daily_hours_weekday=3.0,  # 180 min
            daily_hours_weekend=3.0,  # 180 min
        )
        db.add(user)
        db.flush()

        subj = Subject(user_id=user.id, name="Biology")
        db.add(subj)
        db.flush()

        topic_a = Topic(user_id=user.id, subject_id=subj.id, name="Photosynthesis")
        topic_b = Topic(user_id=user.id, subject_id=subj.id, name="Mitosis")
        db.add_all([topic_a, topic_b])
        db.flush()

        now = utc_now_naive()
        cal = StudyCalendar(user_id=user.id, name="Main", start_date=now, end_date=now + timedelta(days=14), is_active=True)
        db.add(cal)
        db.flush()

        # Fill tomorrow to full 180-minute daily capacity so adaptive revision MUST shift
        tomorrow_str = (now + timedelta(days=1)).strftime("%Y-%m-%d")
        db.add(StudyTask(
            calendar_id=cal.id,
            user_id=user.id,
            subject_id=subj.id,
            scheduled_date=tomorrow_str,
            day_name=(now + timedelta(days=1)).strftime("%A"),
            title="Existing Full Block",
            task_type="learn",
            estimated_duration_min=180,
            status="Upcoming",
        ))

        # Multi-topic quiz (topic_id=None): 3 questions for Photosynthesis, 3 for Mitosis
        quiz = Quiz(
            user_id=user.id,
            subject_id=subj.id,
            topic_id=None,
            title="Biology: Unit Review",
            difficulty="medium",
            total_questions=6,
            time_limit_minutes=10,
        )
        db.add(quiz)
        db.flush()

        qs = []
        for i in range(3):
            q = QuizQuestion(
                quiz_id=quiz.id,
                question_text=f"Photosynthesis question {i+1}?",
                question_type="mcq",
                options=["Wrong 1", "Correct A", "Wrong 2", "Wrong 3"],
                correct_answer="Correct A",
                explanation="Grounded in Photosynthesis notes.",
                topic_name="Photosynthesis",
            )
            db.add(q)
            qs.append(q)
        for i in range(3):
            q = QuizQuestion(
                quiz_id=quiz.id,
                question_text=f"Mitosis question {i+1}?",
                question_type="mcq",
                options=["Wrong 1", "Wrong 2", "Correct B", "Wrong 3"],
                correct_answer="Correct B",
                explanation="Grounded in Mitosis notes.",
                topic_name="Mitosis",
            )
            db.add(q)
            qs.append(q)
        db.commit()

        token = create_access_token(user.id)
        hdr = {"Authorization": f"Bearer {token}"}
        payload = {
            "quiz_id": quiz.id,
            "duration_seconds": 600,  # Timer expiry submission
            "responses": [
                {"question_id": qs[0].id, "selected_answer": "Correct A", "time_spent_seconds": 20},
                {"question_id": qs[1].id, "selected_answer": "Correct A", "time_spent_seconds": 20},
                {"question_id": qs[2].id, "selected_answer": "Correct A", "time_spent_seconds": 20},
                {"question_id": qs[3].id, "selected_answer": "Wrong 1", "time_spent_seconds": 20},
                {"question_id": qs[4].id, "selected_answer": "Wrong 2", "time_spent_seconds": 20},
                {"question_id": qs[5].id, "selected_answer": "Wrong 3", "time_spent_seconds": 20},
            ],
        }
        quiz_id = quiz.id
        ta_id, tb_id = topic_a.id, topic_b.id
        cal_id = cal.id
    finally:
        db.close()

    r1 = client.post("/api/v1/quizzes/submit", headers=hdr, json=payload)
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["score_pct"] == 50.0
    assert d1["correct_count"] == 3

    # Duplicate submission guard (within 10s, duration differs by 1s due to timer race)
    dup_payload = dict(payload, duration_seconds=601)
    r2 = client.post("/api/v1/quizzes/submit", headers=hdr, json=dup_payload)
    assert r2.status_code == 200
    assert r2.json()["id"] == d1["id"], "Duplicate submission must return original attempt ID"

    # Verify per-topic mastery attribution & daily capacity enforcement
    check_db = Sess()
    try:
        ta = check_db.query(Topic).filter(Topic.id == ta_id).first()
        tb = check_db.query(Topic).filter(Topic.id == tb_id).first()
        assert ta.total_questions_attempted == 3 and ta.total_correct == 3 and ta.status == "Strong"
        assert tb.total_questions_attempted == 3 and tb.total_correct == 0 and tb.status == "Weak"

        # Tomorrow already had 180m; no new task may push tomorrow over 180m
        tomorrow_tasks = check_db.query(StudyTask).filter(
            StudyTask.calendar_id == cal_id,
            StudyTask.scheduled_date == tomorrow_str,
        ).all()
        assert sum(t.estimated_duration_min for t in tomorrow_tasks) <= 180

        # Targeted revision for Mitosis was scheduled on a later day with capacity
        rev_tasks = check_db.query(StudyTask).filter(
            StudyTask.calendar_id == cal_id,
            StudyTask.task_type == "review_mistakes",
        ).all()
        assert len(rev_tasks) == 1
        assert rev_tasks[0].topic_id == tb_id
        assert rev_tasks[0].scheduled_date != tomorrow_str
    finally:
        check_db.close()


# =============================================================================
# 5. YOUTUBE STUDIO ORCHESTRATION & PARTIAL FAILURE ISOLATION
# =============================================================================

def test_youtube_studio_reduces_gemini_calls_and_isolates_partial_failures():
    """
    Verify:
      - Multi-chunk lecture (<14k cleaned chars) uses 1 Gemini call for Smart Notes
        instead of 6 sequential chunk-digest calls + 1 synthesis call.
      - Partial failure in exam_questions or knowledge_map falls back cleanly without crashing.
    """
    metadata = VideoMetadata(
        video_id="abc12345678",
        video_url="https://www.youtube.com/watch?v=abc12345678",
        title="Introduction to Graph Algorithms",
        channel_name="CS Lectures",
        duration_seconds=900,
    )
    segments = [
        {"start": i * 30, "duration": 25, "timestamp": f"{i // 2:02d}:{(i % 2) * 30:02d}", "text": f"Graph traversal algorithm step {i} visits each vertex and edge systematically in O(V+E) time."}
        for i in range(6)
    ]
    chunks = [{"start_timestamp": s["timestamp"], "end_timestamp": s["timestamp"], "text": s["text"]} for s in segments]

    mock_notes = {
        "overview": "Overview of graph traversal algorithms.",
        "subject_area": "Data Structures",
        "learning_objectives": ["Understand BFS and DFS"],
        "core_concepts": [{"title": "Graph Traversal", "explanation": "Visits vertices in O(V+E).", "points": ["Uses adjacency list"], "timestamp": "00:00", "start_seconds": 0, "grounding": "Transcript Grounded"}],
        "detailed_notes_markdown": "## Graph Traversal\nVisits vertices systematically.",
        "important_definitions": [
            {"term": "Graph", "definition": "A set of vertices and edges.", "grounding": "Transcript Grounded"},
            {"term": "Traversal", "definition": "Systematic visiting of vertices.", "grounding": "Transcript Grounded"},
        ],
        "examples_and_applications": [],
        "formulas_and_procedures": ["O(V + E)"],
        "key_takeaways": ["O(V+E) complexity"],
        "quick_revision": {"keywords": ["BFS", "DFS"], "confused_concepts": [], "exam_points": ["Complexity is O(V+E)"]},
        "video_references": [{"topic": "Graph Traversal", "timestamp": "00:00", "start_seconds": 0}],
        "grounding_summary": "Transcript Grounded",
    }

    with patch("app.core.config.settings.GEMINI_API_KEY", "fake-key"), \
         patch.object(GeminiAIService, "get_client", return_value=MagicMock()), \
         patch.object(GeminiAIService, "_call_gemini_raw") as mock_raw, \
         patch.object(GeminiAIService, "_call_gemini_json", return_value=mock_notes) as mock_json:
        notes = generate_lecture_smart_notes(metadata, chunks, segments)

    assert notes["overview"] == mock_notes["overview"]
    assert mock_raw.call_count == 0, "Should not invoke 6 sequential raw chunk-digest calls for <14k transcript"
    assert mock_json.call_count == 1

    # Partial failure isolation: exam_questions raises, knowledge_map raises -> both recover gracefully
    plain_text = " ".join(s["text"] for s in segments)
    with patch("app.youtube_learning.router.generate_exam_questions", side_effect=RuntimeError("transient error")), \
         patch("app.youtube_learning.router.generate_lecture_knowledge_map", side_effect=RuntimeError("timeout")):
        eq, km = _generate_exam_and_knowledge_map_safely(metadata, notes, plain_text, segments)

    assert isinstance(eq, dict) and "two_marks" in eq
    assert isinstance(km, dict) and km["root"] == "Data Structures"
    assert len(km["topics"]) == 1
