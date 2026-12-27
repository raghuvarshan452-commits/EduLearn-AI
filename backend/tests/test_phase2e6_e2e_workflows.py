"""
Phase 2E.6 End-to-End Learning Workflow & Security Integration Suite.

Validates Workflows A–G and cross-user IDOR enforcement across all 13 College Mode
modules using isolated temporary SQLite databases and mocked AI responses
(zero live Gemini API calls). Never modifies backend/edufusion.db or the
Class 10 corpus database.
"""
import asyncio
from datetime import timedelta
import os
import tempfile
from unittest.mock import patch

import httpx
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.core.database import Base, configure_sqlite_connection, get_db
from app.core.security import create_access_token, get_password_hash
from app.core.time_utils import utc_now_naive
from app.main import app
from app.models.models import (
    Flashcard,
    FlashcardReview,
    QuestionBankItem,
    Quiz,
    QuizAttempt,
    QuizQuestion,
    StudyTask,
    Subject,
    Topic,
    User,
    YouTubeStudyRecord,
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

    def get(self, url: str, **kw): return self.request("GET", url, **kw)
    def post(self, url: str, **kw): return self.request("POST", url, **kw)
    def put(self, url: str, **kw): return self.request("PUT", url, **kw)
    def delete(self, url: str, **kw): return self.request("DELETE", url, **kw)


def _build_env():
    fd, db_path = tempfile.mkstemp(prefix="phase2e6_", suffix=".db")
    os.close(fd)
    eng = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})

    @event.listens_for(eng, "connect")
    def _cfg(conn, _rec):
        configure_sqlite_connection(conn, enable_wal=True)

    Base.metadata.create_all(bind=eng)
    Sess = sessionmaker(autocommit=False, autoflush=False, bind=eng)

    def override_get_db():
        db = Sess()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    return db_path, eng, Sess, _SyncClient(app)


def _cleanup_env(db_path, eng):
    app.dependency_overrides.clear()
    eng.dispose()
    try:
        os.remove(db_path)
    except OSError:
        pass


def _mock_summary_output():
    structured = {
        "subject": "Computer Architecture",
        "topic": "Pipelining",
        "unit_name": "Unit 1: Core Concepts",
        "overview": "Instruction pipelining overlaps fetch, decode, execute, memory, and write-back stages.",
        "has_source_material": True,
        "has_ai_enrichment": True,
        "important_definitions": [
            {
                "term": "Pipeline Hazard",
                "definition": "A condition that prevents the next instruction from executing in the next clock cycle.",
                "source_status": "SOURCE_VERIFIED",
            }
        ],
        "two_mark_questions": [
            {
                "question": "Define structural hazard in a CPU pipeline.",
                "answer": "A structural hazard occurs when two instructions require the same hardware resource simultaneously.",
                "source_status": "SOURCE_VERIFIED",
                "source_based_points": ["Hardware resource conflict between instructions."],
                "ai_enriched_points": [],
                "source_references": [{"file_name": "arch_notes.txt", "page": 1}],
            }
        ],
        "short_answers": [
            {
                "question": "Explain data hazards and forwarding in pipelined processors.",
                "answer": "Data hazards arise from Read-After-Write dependencies and are mitigated by operand forwarding.",
                "marks": "3-5 Marks",
                "source_status": "SOURCE_VERIFIED",
                "source_based_points": ["RAW dependency"],
                "ai_enriched_points": ["Forwarding path diagram explanation"],
                "source_references": [{"file_name": "arch_notes.txt", "page": 1}],
            }
        ],
        "long_answers": [
            {
                "question": "Analyze pipeline speedup and stall penalties with examples.",
                "full_answer_markdown": "Ideal speedup equals the number of pipeline stages, reduced by branch and data stalls.",
                "marks": "10+ Marks",
                "source_status": "AI_ENRICHED",
                "source_based_points": [],
                "ai_enriched_points": ["Worked CPI calculation"],
                "source_references": [{"file_name": "arch_notes.txt", "page": 1}],
            }
        ],
    }
    tier = {
        "title": "Computer Architecture — Pipelining",
        "content_markdown": "## Pipelining\nOverlaps instruction execution stages.",
        "key_definitions": structured["important_definitions"],
        "formulas": [],
        "source_references": [{"file_name": "arch_notes.txt", "section": "Pipelining", "page": 1}],
    }
    return {
        **tier,
        "mode": "exam_notes",
        "structured_data": structured,
        "all_tiers": {"detailed": tier, "exam_notes": tier, "quick": tier},
    }


def test_e2e_workflows_a_b_c_d_e_f_g():
    """
    Full connected student journey:
      Workflow G (Register -> Exam/Subject -> Study Calendar -> Tasks)
      -> Workflow A (Upload Material -> Extract Topics -> Smart Summary)
      -> Workflow B (Summary -> Independent Question Bank)
      -> Workflow C (Question Bank -> Flashcards + SM-2 + Safe Delete)
      -> Workflow D (Question Bank -> Quiz + Submit + Mastery + Safe Delete)
      -> Workflow E (YouTube Studio -> Topic Association -> Knowledge Map)
      -> Workflow F (Dashboard <-> Analytics Consistency)
    """
    db_path, eng, Sess, client = _build_env()
    try:
        # 1. Student registration & auth
        reg = client.post(
            "/api/v1/auth/register",
            json={
                "email": "e2e_student@example.com",
                "password": "StrongPassword123!",
                "full_name": "E2E Student",
                "daily_hours_weekday": 3.0,
                "daily_hours_weekend": 5.0,
                "education_level": "college",
            },
        )
        assert reg.status_code == 200, reg.text
        token = reg.json()["access_token"]
        user_id = reg.json()["user"]["id"]
        headers = {"Authorization": f"Bearer {token}"}

        # 2. Workflow G: Confirm Exam Timetable -> Subject + Exam + Study Calendar
        exam_date_str = (utc_now_naive().date() + timedelta(days=10)).isoformat()
        conf = client.post(
            "/api/v1/exams/confirm-timetable",
            json=[
                {
                    "subject_name": "Computer Architecture",
                    "subject_code": "CS401",
                    "exam_date": exam_date_str,
                    "syllabus_workload": 12.0,
                }
            ],
            headers=headers,
        )
        assert conf.status_code == 200, conf.text
        subjects = client.get("/api/v1/exams/subjects", headers=headers).json()
        assert len(subjects) == 1
        sub_id = subjects[0]["id"]

        cal_res = client.get("/api/v1/calendar/active", headers=headers)
        assert cal_res.status_code == 200, cal_res.text
        cal = cal_res.json()
        assert len(cal["tasks"]) > 0
        # Verify daily task capacity respected (<= max(weekday, weekend) * 60 min per date)
        mins_by_date = {}
        for t in cal["tasks"]:
            mins_by_date[t["scheduled_date"]] = mins_by_date.get(t["scheduled_date"], 0) + (t["estimated_duration_min"] or 0)
        assert all(m <= 5 * 60 + 45 for m in mins_by_date.values())

        # Complete first task -> verify completed_at set, then revert -> verify completed_at cleared
        first_task = cal["tasks"][0]
        r_comp = client.put(f"/api/v1/calendar/tasks/{first_task['id']}", json={"status": "Completed"}, headers=headers)
        assert r_comp.status_code == 200
        assert r_comp.json()["completed_at"] is not None

        r_rev_task = client.put(f"/api/v1/calendar/tasks/{first_task['id']}", json={"status": "Upcoming"}, headers=headers)
        assert r_rev_task.status_code == 200
        assert r_rev_task.json()["completed_at"] is None

        # Mark completed again for Workflow F activity
        client.put(f"/api/v1/calendar/tasks/{first_task['id']}", json={"status": "Completed"}, headers=headers)

        # 3. Workflow A: Upload Study Material -> Extract Topics -> Generate Smart Summary
        note_bytes = (
            b"UNIT 1: PIPELINING\n\n"
            b"1.1 Instruction Pipelining\n"
            b"Instruction pipelining overlaps fetch, decode, execute, memory, and write-back stages to improve throughput.\n\n"
            b"1.2 Pipeline Hazards\n"
            b"Structural hazards occur when hardware resources are contested. Data hazards arise from RAW dependencies. "
            b"Control hazards arise from branch instructions.\n"
        )
        up = client.post(
            "/api/v1/materials/upload",
            data={"subject_id": str(sub_id), "unit_name": "Unit 1: Pipelining"},
            files={"file": ("arch_notes.txt", note_bytes, "text/plain")},
            headers=headers,
        )
        assert up.status_code == 200, up.text
        mat_id = up.json()["id"]

        topics = client.get(f"/api/v1/materials/topics?subject_id={sub_id}", headers=headers).json()
        assert len(topics) >= 1
        topic_id = topics[0]["id"]

        with patch("app.api.summaries.AIService.generate_summary", return_value=_mock_summary_output()) as mock_sum:
            s1 = client.post(
                "/api/v1/summaries/generate",
                json={"subject_id": sub_id, "topic_id": topic_id, "mode": "exam_notes", "regenerate": False},
                headers=headers,
            )
            assert s1.status_code == 200, s1.text
            sum_obj = s1.json()
            assert sum_obj["source_material_id"] == mat_id
            assert sum_obj["source_classification"] == "AI_ENRICHED"
            assert mock_sum.call_count == 1

            # Cached retrieval does not call Gemini again
            s2 = client.post(
                "/api/v1/summaries/generate",
                json={"subject_id": sub_id, "topic_id": topic_id, "mode": "exam_notes", "regenerate": False},
                headers=headers,
            )
            assert s2.status_code == 200
            assert s2.json()["id"] == sum_obj["id"]
            assert mock_sum.call_count == 1

            # Independent read-only retrieval
            s_get = client.get(f"/api/v1/summaries/{sum_obj['id']}", headers=headers)
            assert s_get.status_code == 200
            assert mock_sum.call_count == 1

        # 4. Workflow B: Summary -> Independent Question Bank
        qb_all = client.get(f"/api/v1/question-bank?subject_id={sub_id}&topic_id={topic_id}", headers=headers).json()
        assert len(qb_all) == 3
        qb_2m = client.get(f"/api/v1/question-bank?subject_id={sub_id}&mark_allocation=2 Marks", headers=headers).json()
        assert len(qb_2m) == 1
        q_two_mark = qb_2m[0]
        assert q_two_mark["question_source_classification"] == "SOURCE_VERIFIED"
        assert q_two_mark["answer_source_classification"] == "AI_ENRICHED"
        assert q_two_mark["source_classification"] == "AI_ENRICHED"

        # 5. Workflow C: Question Bank -> Flashcards + SM-2 Review
        fc_res = client.post(f"/api/v1/question-bank/{q_two_mark['id']}/to-flashcard", headers=headers)
        assert fc_res.status_code == 200, fc_res.text
        fc = fc_res.json()
        assert fc["topic_id"] == topic_id
        assert fc["source_question_id"] == q_two_mark["id"]

        fc_rev = client.put(f"/api/v1/flashcards/{fc['id']}", json={"rating": "good", "duration_seconds": 20}, headers=headers)
        assert fc_rev.status_code == 200
        assert fc_rev.json()["repetitions"] == 1
        assert fc_rev.json()["next_review_at"] is not None

        # 6. Workflow D: Question Bank -> Quiz -> Submit -> Mastery
        # Add 3 objective MCQs to Question Bank for clean quiz attempt & mastery update (>=3 questions)
        mcq_ids = []
        for idx, (qtxt, corr) in enumerate([
            ("Which pipeline hazard is caused by hardware resource contention?", "Structural hazard"),
            ("Which technique resolves RAW data hazards without stalling?", "Operand forwarding"),
            ("Which hazard is caused by conditional branch instructions?", "Control hazard"),
        ], 1):
            r = client.post(
                "/api/v1/question-bank",
                json={
                    "subject_id": sub_id,
                    "topic_id": topic_id,
                    "question_text": qtxt,
                    "question_type": "mcq",
                    "mark_allocation": "2 Marks",
                    "options": ["Structural hazard", "Operand forwarding", "Control hazard", "Cache miss"],
                    "correct_answer": corr,
                    "explanation": f"Grounded explanation {idx}",
                    "question_source_classification": "SOURCE_VERIFIED",
                    "answer_source_classification": "SOURCE_VERIFIED",
                },
                headers=headers,
            )
            assert r.status_code == 201
            mcq_ids.append(r.json()["id"])

        qz_res = client.post(
            "/api/v1/question-bank/to-quiz",
            json={"subject_id": sub_id, "topic_id": topic_id, "question_ids": mcq_ids, "num_questions": 5},
            headers=headers,
        )
        assert qz_res.status_code == 200, qz_res.text
        qz = qz_res.json()
        assert len(qz["questions"]) == 3
        assert len({q["question_text"] for q in qz["questions"]}) == 3

        ans_lookup = {
            "Which pipeline hazard is caused by hardware resource contention?": "Structural hazard",
            "Which technique resolves RAW data hazards without stalling?": "Operand forwarding",
            "Which hazard is caused by conditional branch instructions?": "Control hazard",
        }
        sub_res = client.post(
            "/api/v1/quizzes/submit",
            json={
                "quiz_id": qz["id"],
                "duration_seconds": 60,
                "responses": [
                    {"question_id": qq["id"], "selected_answer": ans_lookup[qq["question_text"]], "time_spent_seconds": 20}
                    for qq in qz["questions"]
                ],
            },
            headers=headers,
        )
        assert sub_res.status_code == 200, sub_res.text
        assert sub_res.json()["score_pct"] == 100.0

        # Delete source Question Bank items (for both Workflow C and D) -> history MUST remain preserved
        assert client.delete(f"/api/v1/question-bank/{q_two_mark['id']}", headers=headers).status_code == 204
        assert client.delete(f"/api/v1/question-bank/{mcq_ids[0]}", headers=headers).status_code == 204

        db = Sess()
        try:
            fc_after = db.query(Flashcard).filter(Flashcard.id == fc["id"]).first()
            assert fc_after is not None and fc_after.source_question_id is None
            assert db.query(FlashcardReview).filter(FlashcardReview.user_id == user_id).count() == 1
            assert db.query(QuizAttempt).filter(QuizAttempt.quiz_id == qz["id"]).count() == 1
            assert db.query(QuizQuestion).filter(QuizQuestion.quiz_id == qz["id"]).count() == 3
        finally:
            db.close()

        # 7. Workflow E: YouTube -> Topic Association -> Knowledge Map
        db = Sess()
        yt = YouTubeStudyRecord(
            user_id=user_id,
            video_id="dQw4w9WgXcQ",
            video_url="https://youtube.com/watch?v=dQw4w9WgXcQ",
            title="CPU Pipelining Lecture",
            transcript_text="Pipelining overlaps instruction stages.",
            knowledge_map={"topics": [{"title": "Instruction Level Parallelism"}]},
        )
        db.add(yt)
        db.commit()
        yt_id = yt.id
        db.close()

        r_assoc = client.put(
            f"/api/v1/youtube/{yt_id}/association",
            json={"subject_id": sub_id, "topic_id": topic_id},
            headers=headers,
        )
        assert r_assoc.status_code == 200
        assert r_assoc.json()["topic_id"] == topic_id

        km = client.get(f"/api/v1/knowledge-map?subject_id={sub_id}", headers=headers).json()
        assert all(e["is_prerequisite"] is False for e in km["edges"])
        edge_sources = {e["relationship_source"] for e in km["edges"]}
        assert "STRUCTURAL_VERIFIED" in edge_sources
        assert "EXPLICIT_ASSOCIATION" in edge_sources
        assert "AI_SUGGESTED" in edge_sources

        km_detail = client.get(f"/api/v1/knowledge-map/topics/{topic_id}", headers=headers).json()
        assert km_detail["topic"]["quiz_mastery_pct"] == 100.0
        assert km_detail["topic"]["flashcard_stats"]["review_accuracy_pct"] == 100.0
        assert len(km_detail["structural_relationships"]) >= 1
        assert len(km_detail["explicit_associations"]) == 1
        assert len(km_detail["ai_suggested_relationships"]) == 1

        # 8. Workflow F: Dashboard <-> Analytics Consistency
        dash = client.get("/api/v1/dashboard/summary", headers=headers).json()
        anal = client.get("/api/v1/analytics/overview", headers=headers).json()
        assert dash["overall_quiz_mastery_pct"] == anal["overall_quiz_mastery_pct"] == 100.0
        assert dash["study_streak_days"] == anal["study_streak_days"] >= 1
        assert dash["quizzes_completed"] == anal["quizzes_completed"] == 1
        assert dash["flashcard_review_accuracy_pct"] == anal["flashcard_stats"]["flashcard_review_accuracy_pct"] == 100.0
        assert dash["study_time_breakdown"] == anal["study_time_breakdown"]
        assert anal["question_bank_stats"]["total_questions"] == 4  # 6 created - 2 deleted
        assert anal["question_bank_stats"]["question_bank_quiz_attempts"] == 1

        # Clean up uploaded test file via API
        del_mat = client.delete(f"/api/v1/materials/{mat_id}", headers=headers)
        assert del_mat.status_code == 200
    finally:
        _cleanup_env(db_path, eng)


def test_security_and_cross_user_idor_enforcement_all_modules():
    """
    Verify strict authentication and cross-user isolation (401/404) across
    all College Mode modules, including topic_id ownership on flashcard & quiz generation.
    """
    db_path, eng, Sess, client = _build_env()
    try:
        db = Sess()
        user_a = User(email="sec_a@example.com", hashed_password=get_password_hash("StrongPass123!"), full_name="Sec A")
        user_b = User(email="sec_b@example.com", hashed_password=get_password_hash("StrongPass123!"), full_name="Sec B")
        db.add_all([user_a, user_b])
        db.flush()

        sub_a = Subject(user_id=user_a.id, name="Algorithms", code="CS501")
        sub_b = Subject(user_id=user_b.id, name="Compilers", code="CS502")
        db.add_all([sub_a, sub_b])
        db.flush()

        top_a = Topic(user_id=user_a.id, subject_id=sub_a.id, name="Dynamic Programming")
        db.add(top_a)
        db.flush()

        qb_a = QuestionBankItem(
            user_id=user_a.id,
            subject_id=sub_a.id,
            topic_id=top_a.id,
            question_text="What is optimal substructure?",
            normalized_hash="hash_opt_sub",
            question_type="two_mark",
            mark_allocation="2 Marks",
            correct_answer="Optimal solution can be constructed from optimal subproblem solutions.",
        )
        fc_a = Flashcard(user_id=user_a.id, subject_id=sub_a.id, topic_id=top_a.id, question="Q?", answer="A")
        qz_a = Quiz(user_id=user_a.id, subject_id=sub_a.id, topic_id=top_a.id, title="DP Quiz")
        yt_a = YouTubeStudyRecord(
            user_id=user_a.id, video_id="abc12345678", video_url="https://youtube.com/watch?v=abc12345678",
            title="DP Lecture", transcript_text="Dynamic programming memoization.",
            subject_id=sub_a.id, topic_id=top_a.id,
        )
        db.add_all([qb_a, fc_a, qz_a, yt_a])
        db.commit()

        ha = {"Authorization": f"Bearer {create_access_token(user_a.id)}"}
        hb = {"Authorization": f"Bearer {create_access_token(user_b.id)}"}
        sub_a_id, sub_b_id, top_a_id = sub_a.id, sub_b.id, top_a.id
        qb_a_id, fc_a_id, qz_a_id, yt_a_id = qb_a.id, fc_a.id, qz_a.id, yt_a.id
        db.close()

        # Unauthenticated requests rejected with 401
        for url in [
            "/api/v1/dashboard/summary",
            "/api/v1/analytics/overview",
            "/api/v1/question-bank",
            "/api/v1/knowledge-map",
            "/api/v1/summaries/list",
        ]:
            assert client.get(url).status_code == 401

        # Cross-user IDOR attempts by User B against User A's records -> 404
        assert client.get(f"/api/v1/question-bank/{qb_a_id}", headers=hb).status_code == 404
        assert client.put(f"/api/v1/question-bank/{qb_a_id}", json={"difficulty": "hard"}, headers=hb).status_code == 404
        assert client.delete(f"/api/v1/question-bank/{qb_a_id}", headers=hb).status_code == 404
        assert client.put(f"/api/v1/flashcards/{fc_a_id}", json={"rating": "good"}, headers=hb).status_code == 404
        assert client.delete(f"/api/v1/flashcards/{fc_a_id}", headers=hb).status_code == 404
        assert client.get(f"/api/v1/quizzes/{qz_a_id}", headers=hb).status_code == 404
        assert client.get(f"/api/v1/youtube/{yt_a_id}", headers=hb).status_code == 404
        assert client.get(f"/api/v1/knowledge-map?subject_id={sub_a_id}", headers=hb).status_code == 404
        assert client.get(f"/api/v1/knowledge-map/topics/{top_a_id}", headers=hb).status_code == 404

        # Cross-user topic_id on generation endpoints MUST return 404 (not silently fall back to topic=None)
        assert client.post(
            "/api/v1/summaries/generate",
            json={"subject_id": sub_b_id, "topic_id": top_a_id, "mode": "exam_notes"},
            headers=hb,
        ).status_code == 404
        assert client.post(
            "/api/v1/flashcards/generate",
            json={"subject_id": sub_b_id, "topic_id": top_a_id, "count": 3},
            headers=hb,
        ).status_code == 404
        assert client.post(
            "/api/v1/quizzes/generate",
            json={"subject_id": sub_b_id, "topic_id": top_a_id, "num_questions": 3},
            headers=hb,
        ).status_code == 404

        # Sanity check: User A can still access their own records
        assert client.get(f"/api/v1/question-bank/{qb_a_id}", headers=ha).status_code == 200
    finally:
        _cleanup_env(db_path, eng)
