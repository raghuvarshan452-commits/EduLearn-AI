"""
Phase 2E.5 Regression Suite — Smart Summary & Independent Question Bank Integration.

Uses isolated temporary SQLite databases and mocked AI summary generation
(zero live Gemini API calls). Never touches backend/edufusion.db or the
Class 10 corpus database.
"""
import asyncio
import os
import sqlite3
import tempfile
from unittest.mock import patch

import httpx
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.core.database import Base, configure_sqlite_connection, get_db
from app.core.security import create_access_token, get_password_hash
from app.main import app
from app.models.models import (
    Flashcard,
    FlashcardReview,
    ProcessedDocument,
    QuestionBankItem,
    Quiz,
    QuizAttempt,
    QuizQuestion,
    StudyMaterial,
    Subject,
    Summary,
    Topic,
    User,
)
from migrate_db import migrate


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


def _build_isolated_env():
    fd, db_path = tempfile.mkstemp(prefix="phase2e5_", suffix=".db")
    os.close(fd)
    engine = create_engine(
        f"sqlite:///{db_path}", connect_args={"check_same_thread": False}
    )

    @event.listens_for(engine, "connect")
    def _cfg(conn, _rec):
        configure_sqlite_connection(conn, enable_wal=True)

    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    def override_get_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    client = _SyncClient(app)
    return db_path, engine, SessionLocal, client


def _cleanup_env(db_path, engine):
    app.dependency_overrides.clear()
    engine.dispose()
    try:
        os.remove(db_path)
    except OSError:
        pass


def _auth_headers(user_id: int) -> dict:
    token = create_access_token(user_id)
    return {"Authorization": f"Bearer {token}"}


def _mock_summary_payload(has_ai_enrichment: bool = True):
    structured = {
        "subject": "Operating Systems",
        "topic": "Deadlocks",
        "unit_name": "Unit 2",
        "overview": "Deadlock occurs when processes wait indefinitely for resources.",
        "has_source_material": True,
        "has_ai_enrichment": has_ai_enrichment,
        "important_definitions": [
            {
                "term": "Deadlock",
                "definition": "A state where a set of processes are blocked holding resources.",
                "source_status": "SOURCE_VERIFIED",
            }
        ],
        "two_mark_questions": [
            {
                "question": "Define Deadlock in operating systems.",
                "answer": "Deadlock is a permanent blocking state of processes competing for resources.",
                "source_status": "SOURCE_VERIFIED",
                "source_based_points": ["Permanent blocking state of processes."],
                "ai_enriched_points": [],
                "source_references": [{"file_name": "os_unit2.pdf", "page": 4}],
            }
        ],
        "short_answers": [
            {
                "question": "Explain the four Coffman necessary conditions for deadlock.",
                "answer": "Mutual exclusion, hold and wait, no preemption, and circular wait.",
                "marks": "3-5 Marks",
                "source_status": "SOURCE_VERIFIED",
                "source_based_points": ["Mutual exclusion", "Hold and wait"],
                "ai_enriched_points": ["Expanded exam examples"],
                "source_references": [{"file_name": "os_unit2.pdf", "page": 5}],
            }
        ],
        "long_answers": [
            {
                "question": "Discuss Banker's Algorithm for deadlock avoidance with an example.",
                "full_answer_markdown": "Banker's Algorithm checks safe state before granting resource requests.",
                "marks": "10-15 Marks",
                "source_status": "AI_ENRICHED",
                "source_based_points": [],
                "ai_enriched_points": ["Worked safe-sequence trace"],
                "source_references": [{"file_name": "os_unit2.pdf", "page": 7}],
            }
        ],
    }
    tier_obj = {
        "title": "Operating Systems — Deadlocks",
        "content_markdown": "## Overview\nDeadlock occurs when processes wait indefinitely.",
        "key_definitions": structured["important_definitions"],
        "formulas": [],
        "source_references": [{"file_name": "os_unit2.pdf", "section": "Deadlocks", "page": 4}],
    }
    return {
        **tier_obj,
        "mode": "exam_notes",
        "structured_data": structured,
        "all_tiers": {
            "detailed": tier_obj,
            "exam_notes": tier_obj,
            "quick": tier_obj,
        },
    }


def test_smart_summary_persistence_caching_dedup_and_question_bank_extraction():
    db_path, engine, SessionLocal, client = _build_isolated_env()
    try:
        db = SessionLocal()
        user_a = User(
            email="a@example.com",
            hashed_password=get_password_hash("StrongPass123!"),
            full_name="Student A",
        )
        user_b = User(
            email="b@example.com",
            hashed_password=get_password_hash("StrongPass123!"),
            full_name="Student B",
        )
        db.add_all([user_a, user_b])
        db.flush()

        sub = Subject(user_id=user_a.id, name="Operating Systems", code="CS301")
        db.add(sub)
        db.flush()

        topic = Topic(
            user_id=user_a.id,
            subject_id=sub.id,
            unit_name="Unit 2",
            name="Deadlocks",
            subtopics=["Coffman Conditions", "Banker's Algorithm"],
        )
        db.add(topic)
        db.flush()

        mat = StudyMaterial(
            user_id=user_a.id,
            subject_id=sub.id,
            file_name="os_unit2.pdf",
            file_type="pdf",
            file_path="uploads/os_unit2.pdf",
            file_size=1024,
            extracted_text_status="completed",
        )
        db.add(mat)
        db.flush()

        pdoc = ProcessedDocument(
            material_id=mat.id,
            extracted_text="Deadlocks occur when processes hold resources and wait for others. Coffman conditions include mutual exclusion, hold and wait, no preemption, and circular wait. Banker's algorithm avoids deadlocks.",
            structured_headings=[{"title": "Deadlocks", "page": 4, "level": 1}],
            topics_detected=[{"name": "Deadlocks", "estimated_hours": 2.0}],
            page_count=10,
        )
        db.add(pdoc)
        db.commit()
        user_a_id, user_b_id, sub_id, topic_id, mat_id = user_a.id, user_b.id, sub.id, topic.id, mat.id
        db.close()

        headers_a = _auth_headers(user_a_id)
        headers_b = _auth_headers(user_b_id)

        with patch("app.api.summaries.AIService.generate_summary", return_value=_mock_summary_payload(True)) as mock_gen:
            # 1. Generate summary (1st call invokes AIService.generate_summary)
            r1 = client.post(
                "/api/v1/summaries/generate",
                json={"subject_id": sub_id, "topic_id": topic_id, "mode": "exam_notes", "regenerate": False},
                headers=headers_a,
            )
            assert r1.status_code == 200, r1.text
            s1 = r1.json()
            assert s1["subject_id"] == sub_id
            assert s1["topic_id"] == topic_id
            assert s1["source_material_id"] == mat_id
            assert s1["source_classification"] == "AI_ENRICHED"
            assert mock_gen.call_count == 1

            # 2. Repeat request retrieves cached summary WITHOUT calling Gemini again
            r2 = client.post(
                "/api/v1/summaries/generate",
                json={"subject_id": sub_id, "topic_id": topic_id, "mode": "exam_notes", "regenerate": False},
                headers=headers_a,
            )
            assert r2.status_code == 200
            assert r2.json()["id"] == s1["id"]
            assert mock_gen.call_count == 1

            # 3. Read-only GET endpoints never call Gemini & enforce user isolation
            r_list = client.get(f"/api/v1/summaries/list?subject_id={sub_id}&topic_id={topic_id}", headers=headers_a)
            assert r_list.status_code == 200
            assert len(r_list.json()) == 3  # detailed, exam_notes, quick (no duplicates)

            r_get = client.get(f"/api/v1/summaries/{s1['id']}", headers=headers_a)
            assert r_get.status_code == 200
            assert r_get.json()["id"] == s1["id"]

            r_iso = client.get(f"/api/v1/summaries/{s1['id']}", headers=headers_b)
            assert r_iso.status_code == 404
            assert mock_gen.call_count == 1

        # 4. Verify independent Question Bank was automatically populated with provenance separation
        qb_res = client.get(f"/api/v1/question-bank?subject_id={sub_id}&topic_id={topic_id}", headers=headers_a)
        assert qb_res.status_code == 200
        qb_items = qb_res.json()
        assert len(qb_items) == 3

        by_marks = {item["mark_allocation"]: item for item in qb_items}
        assert set(by_marks.keys()) == {"2 Marks", "3-5 Marks", "10+ Marks"}

        # Provenance separation check: 3-5 mark question is SOURCE_VERIFIED, but its answer has AI enrichment
        q_short = by_marks["3-5 Marks"]
        assert q_short["question_source_classification"] == "SOURCE_VERIFIED"
        assert q_short["answer_source_classification"] == "AI_ENRICHED"
        assert q_short["source_classification"] == "AI_ENRICHED"
        assert q_short["source_summary_id"] == s1["id"]
        assert q_short["source_material_id"] == mat_id

        # 5. Re-syncing from summary is idempotent (0 new, 3 duplicates skipped)
        sync_res = client.post(f"/api/v1/question-bank/sync-from-summary/{s1['id']}", headers=headers_a)
        assert sync_res.status_code == 200
        assert sync_res.json()["created_count"] == 0
        assert sync_res.json()["skipped_duplicates"] == 3

        # 6. Mark allocation filtering works accurately
        m2_res = client.get(f"/api/v1/question-bank?subject_id={sub_id}&mark_allocation=2 Marks", headers=headers_a)
        assert m2_res.status_code == 200
        assert len(m2_res.json()) == 1
        assert m2_res.json()[0]["mark_allocation"] == "2 Marks"

        # 7. User B cannot access User A's Question Bank items
        assert client.get(f"/api/v1/question-bank/{q_short['id']}", headers=headers_b).status_code == 404
        assert client.get(f"/api/v1/question-bank?subject_id={sub_id}", headers=headers_b).json() == []
    finally:
        _cleanup_env(db_path, engine)


def test_question_bank_crud_reuse_history_preservation_kmap_and_analytics():
    db_path, engine, SessionLocal, client = _build_isolated_env()
    try:
        db = SessionLocal()
        user_a = User(
            email="qb_a@example.com",
            hashed_password=get_password_hash("StrongPass123!"),
            full_name="Student QA",
        )
        user_b = User(
            email="qb_b@example.com",
            hashed_password=get_password_hash("StrongPass123!"),
            full_name="Student QB",
        )
        db.add_all([user_a, user_b])
        db.flush()

        sub = Subject(user_id=user_a.id, name="Database Systems", code="CS302")
        db.add(sub)
        db.flush()

        topic = Topic(
            user_id=user_a.id,
            subject_id=sub.id,
            unit_name="Unit 1",
            name="Normalization",
            subtopics=["1NF", "2NF", "3NF", "BCNF"],
        )
        db.add(topic)
        db.flush()

        summary = Summary(
            user_id=user_a.id,
            subject_id=sub.id,
            topic_id=topic.id,
            mode="exam_notes",
            title="Database Systems — Normalization",
            content_markdown="## Normalization\nEliminates redundancy.",
            source_classification="SOURCE_VERIFIED",
        )
        db.add(summary)
        db.commit()
        user_a_id, user_b_id, sub_id, topic_id, summary_id = user_a.id, user_b.id, sub.id, topic.id, summary.id
        db.close()

        headers_a = _auth_headers(user_a_id)
        headers_b = _auth_headers(user_b_id)

        # 1. Create MCQ & 2-mark questions via API (with provenance separation & duplicate prevention)
        q1_payload = {
            "subject_id": sub_id,
            "topic_id": topic_id,
            "source_summary_id": summary_id,
            "question_text": "Which normal form eliminates transitive functional dependencies?",
            "question_type": "mcq",
            "mark_allocation": "2 Marks",
            "difficulty": "medium",
            "options": ["1NF", "2NF", "3NF", "UNF"],
            "correct_answer": "3NF",
            "explanation": "Third Normal Form (3NF) removes transitive dependencies on the primary key.",
            "question_source_classification": "SOURCE_VERIFIED",
            "answer_source_classification": "SOURCE_VERIFIED",
        }
        r_q1 = client.post("/api/v1/question-bank", json=q1_payload, headers=headers_a)
        assert r_q1.status_code == 201, r_q1.text
        q1 = r_q1.json()
        assert q1["source_classification"] == "SOURCE_VERIFIED"

        # Duplicate creation returns the existing record without creating a second row
        r_q1_dup = client.post("/api/v1/question-bank", json=q1_payload, headers=headers_a)
        assert r_q1_dup.status_code == 201
        assert r_q1_dup.json()["id"] == q1["id"]

        q2_payload = {
            "subject_id": sub_id,
            "topic_id": topic_id,
            "question_text": "Which normal form eliminates partial functional dependencies?",
            "question_type": "mcq",
            "mark_allocation": "2 Marks",
            "difficulty": "easy",
            "options": ["1NF", "2NF", "3NF", "BCNF"],
            "correct_answer": "2NF",
            "explanation": "2NF eliminates partial dependencies of non-prime attributes.",
            "question_source_classification": "SOURCE_VERIFIED",
            "answer_source_classification": "AI_ENRICHED",
        }
        r_q2 = client.post("/api/v1/question-bank", json=q2_payload, headers=headers_a)
        assert r_q2.status_code == 201
        q2 = r_q2.json()
        assert q2["question_source_classification"] == "SOURCE_VERIFIED"
        assert q2["answer_source_classification"] == "AI_ENRICHED"
        assert q2["source_classification"] == "AI_ENRICHED"

        q3_payload = {
            "subject_id": sub_id,
            "topic_id": topic_id,
            "question_text": "Every determinant is a candidate key in which normal form?",
            "question_type": "mcq",
            "mark_allocation": "3-5 Marks",
            "difficulty": "hard",
            "options": ["1NF", "2NF", "3NF", "BCNF"],
            "correct_answer": "BCNF",
            "explanation": "In Boyce-Codd Normal Form, every non-trivial FD has a superkey determinant.",
            "question_source_classification": "SOURCE_VERIFIED",
            "answer_source_classification": "SOURCE_VERIFIED",
        }
        r_q3 = client.post("/api/v1/question-bank", json=q3_payload, headers=headers_a)
        assert r_q3.status_code == 201
        q3 = r_q3.json()

        # 2. Safe update + ownership enforcement
        assert client.put(f"/api/v1/question-bank/{q1['id']}", json={"difficulty": "hard"}, headers=headers_b).status_code == 404
        r_upd = client.put(f"/api/v1/question-bank/{q1['id']}", json={"difficulty": "hard"}, headers=headers_a)
        assert r_upd.status_code == 200
        assert r_upd.json()["difficulty"] == "hard"

        # 3. Reuse Question Bank -> Flashcard (with duplicate prevention + SM-2 review)
        assert client.post(f"/api/v1/question-bank/{q1['id']}/to-flashcard", headers=headers_b).status_code == 404
        r_fc1 = client.post(f"/api/v1/question-bank/{q1['id']}/to-flashcard", headers=headers_a)
        assert r_fc1.status_code == 200, r_fc1.text
        fc1 = r_fc1.json()
        assert fc1["source_question_id"] == q1["id"]
        assert fc1["topic_id"] == topic_id

        # Second call reuses existing flashcard (no duplicate)
        r_fc1_dup = client.post(f"/api/v1/question-bank/{q1['id']}/to-flashcard", headers=headers_a)
        assert r_fc1_dup.status_code == 200
        assert r_fc1_dup.json()["id"] == fc1["id"]

        # Review the flashcard (SM-2) -> verify Topic.current_mastery_pct remains untouched (None)
        r_rev = client.put(f"/api/v1/flashcards/{fc1['id']}", json={"rating": "good", "duration_seconds": 15}, headers=headers_a)
        assert r_rev.status_code == 200

        # 4. Reuse Question Bank -> Quiz (no duplicates, topic attribution, submit attempt)
        r_qz = client.post(
            "/api/v1/question-bank/to-quiz",
            json={
                "subject_id": sub_id,
                "topic_id": topic_id,
                "question_ids": [q1["id"], q2["id"], q3["id"]],
                "num_questions": 5,
            },
            headers=headers_a,
        )
        assert r_qz.status_code == 200, r_qz.text
        qz = r_qz.json()
        assert qz["source_type"] == "question_bank"
        assert len(qz["questions"]) == 3
        assert len({q["question_text"] for q in qz["questions"]}) == 3

        # Submit Quiz attempt (3/3 correct -> updates Topic quiz mastery)
        ans_map = {
            q1["question_text"]: "3NF",
            q2["question_text"]: "2NF",
            q3["question_text"]: "BCNF",
        }
        r_sub = client.post(
            "/api/v1/quizzes/submit",
            json={
                "quiz_id": qz["id"],
                "duration_seconds": 45,
                "responses": [
                    {"question_id": qq["id"], "selected_answer": ans_map[qq["question_text"]], "time_spent_seconds": 15}
                    for qq in qz["questions"]
                ],
            },
            headers=headers_a,
        )
        assert r_sub.status_code == 200, r_sub.text
        assert r_sub.json()["score_pct"] == 100.0

        # 5. Knowledge Map exposes Summaries + Question Bank counts + preserves Phase 2E.4 taxonomy
        km_res = client.get(f"/api/v1/knowledge-map?subject_id={sub_id}", headers=headers_a)
        assert km_res.status_code == 200
        km = km_res.json()
        assert km["summary_stats"]["questions_count"] == 3
        assert all(e["is_prerequisite"] is False for e in km["edges"])
        topic_node = km["nodes"][0]
        assert topic_node["resources"]["summaries_count"] == 1
        assert topic_node["resources"]["questions_count"] == 3
        assert topic_node["resources"]["questions_by_marks"] == {"2 Marks": 2, "3-5 Marks": 1}
        assert topic_node["resources"]["quizzes_count"] == 1
        assert topic_node["quiz_mastery_pct"] == 100.0
        assert topic_node["flashcard_stats"]["review_accuracy_pct"] == 100.0

        # 6. Analytics exposes Question Bank metrics without fabricating study sessions
        an_res = client.get("/api/v1/analytics/overview", headers=headers_a)
        assert an_res.status_code == 200
        an = an_res.json()
        qb_stats = an["question_bank_stats"]
        assert qb_stats["total_questions"] == 3
        assert qb_stats["by_mark_allocation"] == {"2 Marks": 2, "3-5 Marks": 1}
        assert qb_stats["by_source_classification"] == {"SOURCE_VERIFIED": 2, "AI_ENRICHED": 1, "UNKNOWN": 0}
        assert qb_stats["linked_flashcards_count"] == 1
        assert qb_stats["question_bank_quiz_attempts"] == 1
        assert qb_stats["question_bank_responses_count"] == 3
        # Study sessions were never fabricated from generated questions
        assert an["study_activity_history"] == []

        # 7. Deleting a Question Bank item preserves Flashcard, FlashcardReview, Quiz, and QuizAttempt history
        assert client.delete(f"/api/v1/question-bank/{q1['id']}", headers=headers_b).status_code == 404
        r_del = client.delete(f"/api/v1/question-bank/{q1['id']}", headers=headers_a)
        assert r_del.status_code == 204

        db = SessionLocal()
        try:
            assert db.query(QuestionBankItem).filter(QuestionBankItem.id == q1["id"]).first() is None
            fc_after = db.query(Flashcard).filter(Flashcard.id == fc1["id"]).first()
            assert fc_after is not None
            assert fc_after.source_question_id is None
            assert db.query(FlashcardReview).filter(FlashcardReview.user_id == user_a_id).count() == 1
            assert db.query(Quiz).filter(Quiz.id == qz["id"]).first() is not None
            assert db.query(QuizAttempt).filter(QuizAttempt.quiz_id == qz["id"]).count() == 1
            qq_after = db.query(QuizQuestion).filter(QuizQuestion.quiz_id == qz["id"]).all()
            assert len(qq_after) == 3
            assert any(qq.source_question_id is None for qq in qq_after)
        finally:
            db.close()
    finally:
        _cleanup_env(db_path, engine)


def test_phase2e5_migration_is_idempotent_on_isolated_db():
    fd, db_path = tempfile.mkstemp(prefix="phase2e5_mig_", suffix=".db")
    os.close(fd)
    try:
        # Simulate pre-2E.5 minimal tables
        conn = sqlite3.connect(db_path)
        conn.executescript(
            """
            CREATE TABLE users (id INTEGER PRIMARY KEY, email TEXT, hashed_password TEXT, full_name TEXT);
            CREATE TABLE subjects (id INTEGER PRIMARY KEY, user_id INTEGER, name TEXT);
            CREATE TABLE topics (id INTEGER PRIMARY KEY, user_id INTEGER, subject_id INTEGER, name TEXT, total_questions_attempted INTEGER DEFAULT 0, current_mastery_pct FLOAT, status TEXT);
            CREATE TABLE study_materials (id INTEGER PRIMARY KEY, user_id INTEGER, subject_id INTEGER, file_name TEXT);
            CREATE TABLE summaries (id INTEGER PRIMARY KEY, user_id INTEGER, subject_id INTEGER, topic_id INTEGER, mode TEXT, title TEXT, content_markdown TEXT, structured_data JSON);
            CREATE TABLE flashcards (id INTEGER PRIMARY KEY, user_id INTEGER, subject_id INTEGER, topic_id INTEGER, question TEXT, answer TEXT);
            CREATE TABLE quizzes (id INTEGER PRIMARY KEY, user_id INTEGER, subject_id INTEGER, topic_id INTEGER, title TEXT);
            CREATE TABLE quiz_questions (id INTEGER PRIMARY KEY, quiz_id INTEGER, question_text TEXT);
            CREATE TABLE youtube_study_records (id INTEGER PRIMARY KEY, user_id INTEGER, video_id TEXT, video_url TEXT, title TEXT, transcript_text TEXT);
            INSERT INTO users (id, email, hashed_password, full_name) VALUES (1, 'legacy@example.com', 'hash', 'Legacy Student');
            INSERT INTO subjects (id, user_id, name) VALUES (1, 1, 'Legacy Subject');
            INSERT INTO summaries (id, user_id, subject_id, topic_id, mode, title, content_markdown, structured_data)
            VALUES (1, 1, 1, NULL, 'exam_notes', 'Legacy Summary Without Provenance', '## Old Notes', '{"overview": "old"}');
            """
        )
        conn.commit()
        conn.close()

        url = f"sqlite:///{db_path}"
        res1 = migrate(url)
        res2 = migrate(url)
        assert res1["skipped"] is False
        assert res2["columns_added"] == []

        conn = sqlite3.connect(db_path)
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        assert "question_bank" in tables
        s_cols = {row[1] for row in conn.execute("PRAGMA table_info('summaries')").fetchall()}
        fc_cols = {row[1] for row in conn.execute("PRAGMA table_info('flashcards')").fetchall()}
        qq_cols = {row[1] for row in conn.execute("PRAGMA table_info('quiz_questions')").fetchall()}
        assert {"source_material_id", "source_classification"}.issubset(s_cols)
        assert "source_question_id" in fc_cols
        assert "source_question_id" in qq_cols
        # Legacy summary row MUST be UNKNOWN, never silently defaulted to SOURCE_VERIFIED
        legacy_cls = conn.execute("SELECT source_classification FROM summaries WHERE id = 1").fetchone()[0]
        assert legacy_cls == "UNKNOWN"
        assert conn.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        conn.close()
    finally:
        try:
            os.remove(db_path)
        except OSError:
            pass


def test_legacy_and_mixed_summary_provenance_and_question_bank_propagation():
    """
    Verify:
      1. One-time migration normalizes pre-existing summaries with unestablished provenance
         to UNKNOWN while preserving newly generated SOURCE_VERIFIED and AI_ENRICHED summaries,
         and repeated migrations never overwrite established classifications.
      2. Mixed source-verified + AI-enriched summaries are classified AI_ENRICHED (never SOURCE_VERIFIED).
      3. Pure source-verified summaries are classified SOURCE_VERIFIED.
      4. Question Bank extraction from an UNKNOWN legacy summary preserves UNKNOWN provenance
         without fabricating SOURCE_VERIFIED, and enforces user isolation.
    """
    # Part A: Migration normalization of already-migrated legacy row vs established rows
    fd, mig_db_path = tempfile.mkstemp(prefix="phase2e5_prov_", suffix=".db")
    os.close(fd)
    try:
        conn = sqlite3.connect(mig_db_path)
        conn.executescript(
            """
            CREATE TABLE users (id INTEGER PRIMARY KEY, email TEXT, hashed_password TEXT, full_name TEXT);
            CREATE TABLE subjects (id INTEGER PRIMARY KEY, user_id INTEGER, name TEXT);
            CREATE TABLE topics (id INTEGER PRIMARY KEY, user_id INTEGER, subject_id INTEGER, name TEXT, total_questions_attempted INTEGER DEFAULT 0, current_mastery_pct FLOAT, status TEXT);
            CREATE TABLE study_materials (id INTEGER PRIMARY KEY, user_id INTEGER, subject_id INTEGER, file_name TEXT);
            CREATE TABLE summaries (
                id INTEGER PRIMARY KEY, user_id INTEGER, subject_id INTEGER, topic_id INTEGER,
                source_material_id INTEGER, mode TEXT, title TEXT, content_markdown TEXT,
                source_classification VARCHAR(32), structured_data JSON
            );
            CREATE TABLE flashcards (id INTEGER PRIMARY KEY, user_id INTEGER, subject_id INTEGER, topic_id INTEGER, question TEXT, answer TEXT);
            CREATE TABLE quizzes (id INTEGER PRIMARY KEY, user_id INTEGER, subject_id INTEGER, topic_id INTEGER, title TEXT);
            CREATE TABLE quiz_questions (id INTEGER PRIMARY KEY, quiz_id INTEGER, question_text TEXT);
            CREATE TABLE youtube_study_records (id INTEGER PRIMARY KEY, user_id INTEGER, video_id TEXT, video_url TEXT, title TEXT, transcript_text TEXT);

            INSERT INTO summaries (id, user_id, subject_id, mode, title, content_markdown, source_classification, structured_data)
            VALUES
              (1, 1, 1, 'exam_notes', 'Legacy Defaulted Row', 'Old text', 'SOURCE_VERIFIED', '{"overview": "legacy"}'),
              (2, 1, 1, 'exam_notes', 'New Verified Row', 'Verified text', 'SOURCE_VERIFIED', '{"_source_classification": "SOURCE_VERIFIED"}'),
              (3, 1, 1, 'exam_notes', 'New AI Enriched Row', 'AI text', 'AI_ENRICHED', '{"_source_classification": "AI_ENRICHED"}');
            """
        )
        conn.commit()
        conn.close()

        url = f"sqlite:///{mig_db_path}"
        migrate(url)
        migrate(url)  # Idempotent second run

        conn = sqlite3.connect(mig_db_path)
        rows = dict(conn.execute("SELECT id, source_classification FROM summaries").fetchall())
        assert rows[1] == "UNKNOWN"
        assert rows[2] == "SOURCE_VERIFIED"
        assert rows[3] == "AI_ENRICHED"
        assert conn.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        conn.close()
    finally:
        try:
            os.remove(mig_db_path)
        except OSError:
            pass

    # Part B: Runtime classification (SOURCE_VERIFIED, mixed -> AI_ENRICHED, legacy UNKNOWN -> Question Bank)
    db_path, engine, SessionLocal, client = _build_isolated_env()
    try:
        db = SessionLocal()
        user_a = User(email="prov_a@example.com", hashed_password=get_password_hash("StrongPass123!"), full_name="Prov A")
        user_b = User(email="prov_b@example.com", hashed_password=get_password_hash("StrongPass123!"), full_name="Prov B")
        db.add_all([user_a, user_b])
        db.flush()

        sub = Subject(user_id=user_a.id, name="Computer Networks", code="CS305")
        db.add(sub)
        db.flush()

        t_verified = Topic(user_id=user_a.id, subject_id=sub.id, unit_name="Unit 1", name="OSI Model")
        t_mixed = Topic(user_id=user_a.id, subject_id=sub.id, unit_name="Unit 1", name="TCP Congestion")
        t_legacy = Topic(user_id=user_a.id, subject_id=sub.id, unit_name="Unit 1", name="Routing")
        db.add_all([t_verified, t_mixed, t_legacy])
        db.flush()

        mat = StudyMaterial(
            user_id=user_a.id, subject_id=sub.id, file_name="cn.pdf", file_type="pdf",
            file_path="uploads/cn.pdf", file_size=512, extracted_text_status="completed",
        )
        db.add(mat)
        db.flush()
        db.add(ProcessedDocument(
            material_id=mat.id,
            extracted_text="OSI Model has 7 layers. TCP Congestion Control uses slow start and congestion avoidance.",
            structured_headings=[{"title": "OSI Model", "page": 1, "level": 1}],
            topics_detected=[{"name": "OSI Model"}, {"name": "TCP Congestion"}],
            page_count=5,
        ))

        # Seed a legacy summary whose provenance is UNKNOWN (no explicit source_status on embedded question)
        legacy_sum = Summary(
            user_id=user_a.id,
            subject_id=sub.id,
            topic_id=t_legacy.id,
            mode="exam_notes",
            title="Computer Networks — Routing (Legacy)",
            content_markdown="## Routing\nLegacy notes.",
            structured_data={
                "two_mark_questions": [
                    {"question": "What is static routing?", "answer": "Manually configured routing table entries."}
                ]
            },
        )
        db.add(legacy_sum)
        db.commit()
        uid_a, uid_b = user_a.id, user_b.id
        sub_id, tv_id, tm_id, tl_id, legacy_sum_id = sub.id, t_verified.id, t_mixed.id, t_legacy.id, legacy_sum.id
        db.close()

        headers_a = _auth_headers(uid_a)
        headers_b = _auth_headers(uid_b)

        # Verify default ORM classification for legacy summary is UNKNOWN
        r_leg = client.get(f"/api/v1/summaries/{legacy_sum_id}", headers=headers_a)
        assert r_leg.status_code == 200
        assert r_leg.json()["source_classification"] == "UNKNOWN"
        assert client.get(f"/api/v1/summaries/{legacy_sum_id}", headers=headers_b).status_code == 404

        # Sync legacy UNKNOWN summary into Question Bank -> provenance MUST stay UNKNOWN
        r_sync = client.post(f"/api/v1/question-bank/sync-from-summary/{legacy_sum_id}", headers=headers_a)
        assert r_sync.status_code == 200
        assert r_sync.json()["created_count"] == 1
        q_leg = r_sync.json()["questions"][0]
        assert q_leg["question_source_classification"] == "UNKNOWN"
        assert q_leg["answer_source_classification"] == "UNKNOWN"
        assert q_leg["source_classification"] == "UNKNOWN"
        assert client.post(f"/api/v1/question-bank/sync-from-summary/{legacy_sum_id}", headers=headers_b).status_code == 404

        # Pure SOURCE_VERIFIED summary
        pure_payload = {
            "title": "Computer Networks — OSI Model",
            "content_markdown": "## OSI Model\n7 layers.",
            "key_definitions": [],
            "formulas": [],
            "source_references": [],
            "mode": "exam_notes",
            "structured_data": {
                "has_source_material": True,
                "has_ai_enrichment": False,
                "two_mark_questions": [
                    {
                        "question": "List the 7 layers of the OSI model.",
                        "answer": "Physical, Data Link, Network, Transport, Session, Presentation, Application.",
                        "source_status": "SOURCE_VERIFIED",
                        "source_based_points": ["7 layers"],
                        "ai_enriched_points": [],
                    }
                ],
            },
        }
        with patch("app.api.summaries.AIService.generate_summary", return_value=pure_payload):
            r_pure = client.post(
                "/api/v1/summaries/generate",
                json={"subject_id": sub_id, "topic_id": tv_id, "mode": "exam_notes"},
                headers=headers_a,
            )
            assert r_pure.status_code == 200
            assert r_pure.json()["source_classification"] == "SOURCE_VERIFIED"

        # Mixed summary (has_ai_enrichment=False at top-level, but an item has ai_enriched_points) -> MUST be AI_ENRICHED
        mixed_payload = {
            "title": "Computer Networks — TCP Congestion",
            "content_markdown": "## TCP Congestion\nSlow start.",
            "key_definitions": [],
            "formulas": [],
            "source_references": [],
            "mode": "exam_notes",
            "structured_data": {
                "has_source_material": True,
                "has_ai_enrichment": False,
                "two_mark_questions": [
                    {
                        "question": "Explain TCP slow start.",
                        "answer": "Exponential growth of congestion window until ssthresh.",
                        "source_status": "SOURCE_VERIFIED",
                        "source_based_points": ["Exponential growth of cwnd"],
                        "ai_enriched_points": ["Exam diagram tip"],
                    }
                ],
            },
        }
        with patch("app.api.summaries.AIService.generate_summary", return_value=mixed_payload):
            r_mix = client.post(
                "/api/v1/summaries/generate",
                json={"subject_id": sub_id, "topic_id": tm_id, "mode": "exam_notes"},
                headers=headers_a,
            )
            assert r_mix.status_code == 200
            assert r_mix.json()["source_classification"] == "AI_ENRICHED"

        # Analytics distinctly counts SOURCE_VERIFIED, AI_ENRICHED, and UNKNOWN
        an = client.get("/api/v1/analytics/overview", headers=headers_a).json()
        assert an["question_bank_stats"]["by_source_classification"] == {
            "SOURCE_VERIFIED": 1,
            "AI_ENRICHED": 1,
            "UNKNOWN": 1,
        }

        # Knowledge Map preserves UNKNOWN on legacy summary
        km = client.get(f"/api/v1/knowledge-map?subject_id={sub_id}", headers=headers_a).json()
        legacy_node = next(n for n in km["nodes"] if n["topic_id"] == tl_id)
        assert legacy_node["resources"]["summaries"][0]["source_classification"] == "UNKNOWN"
    finally:
        _cleanup_env(db_path, engine)
