"""
Phase 2E.3 Regression Tests: Calendar & Module CRUD + Read-Only GET Guarantee.

Uses isolated temporary SQLite databases (never modifies backend/edufusion.db or
corpus_engine/data/database/tn_class10_corpus.db) and makes ZERO real Gemini calls.
"""
import asyncio
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.core.database import Base, configure_sqlite_connection, get_db
from app.core.security import create_access_token, get_password_hash
from app.core.time_utils import utc_now_naive
from app.main import app
from app.models import (
    Exam,
    Flashcard,
    FlashcardReview,
    ProcessedDocument,
    Quiz,
    StudyCalendar,
    StudyMaterial,
    StudyTask,
    Subject,
    Summary,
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


@pytest.fixture()
def isolated_env(tmp_path):
    db_file = tmp_path / "phase2e3_test.db"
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


def _seed_user(db, email: str, name: str, weekday_h: float = 2.0, weekend_h: float = 2.0):
    u = User(
        email=email,
        hashed_password=get_password_hash("StrongPass123!"),
        full_name=name,
        daily_hours_weekday=weekday_h,
        daily_hours_weekend=weekend_h,
    )
    db.add(u)
    db.flush()
    return u, {"Authorization": f"Bearer {create_access_token(u.id)}"}


def test_calendar_task_create_delete_capacity_and_cross_user_isolation(isolated_env):
    client, Sess, _ = isolated_env
    db = Sess()
    try:
        u1, h1 = _seed_user(db, "cal1@example.com", "User 1", weekday_h=1.5, weekend_h=1.5)  # 90 min
        u2, h2 = _seed_user(db, "cal2@example.com", "User 2")
        sub1 = Subject(user_id=u1.id, name="Physics")
        sub2 = Subject(user_id=u2.id, name="Other Sub")
        db.add_all([sub1, sub2])
        db.commit()
        sub1_id, sub2_id = sub1.id, sub2.id
    finally:
        db.close()

    today_str = utc_now_naive().strftime("%Y-%m-%d")

    # 1. Valid task creation (60 min <= 90 min limit)
    r1 = client.post("/api/v1/calendar/tasks", headers=h1, json={
        "subject_id": sub1_id,
        "scheduled_date": today_str,
        "title": "Physics: Kinematics Drill",
        "estimated_duration_min": 60,
        "priority": "High",
    })
    assert r1.status_code == 201
    task_id = r1.json()["id"]

    # 2. Exceeding daily capacity (60 + 45 > 90) rejected with 400
    r_over = client.post("/api/v1/calendar/tasks", headers=h1, json={
        "subject_id": sub1_id,
        "scheduled_date": today_str,
        "title": "Physics: Overflow Task",
        "estimated_duration_min": 45,
        "priority": "Medium",
    })
    assert r_over.status_code == 400
    assert "daily study capacity" in r_over.json()["detail"].lower()

    # 3. Cross-user subject ownership rejected (404)
    assert client.post("/api/v1/calendar/tasks", headers=h1, json={
        "subject_id": sub2_id,
        "scheduled_date": today_str,
        "title": "IDOR attempt",
        "estimated_duration_min": 30,
        "priority": "Low",
    }).status_code == 404

    # 4. Cross-user delete rejected (404)
    assert client.delete(f"/api/v1/calendar/tasks/{task_id}", headers=h2).status_code == 404

    # 5. Owner delete succeeds (204) and second delete returns 404
    assert client.delete(f"/api/v1/calendar/tasks/{task_id}", headers=h1).status_code == 204
    assert client.delete(f"/api/v1/calendar/tasks/{task_id}", headers=h1).status_code == 404


def test_flashcard_create_delete_preserves_review_history_and_analytics(isolated_env):
    client, Sess, _ = isolated_env
    db = Sess()
    try:
        u1, h1 = _seed_user(db, "fc_crud1@example.com", "FC User 1")
        u2, h2 = _seed_user(db, "fc_crud2@example.com", "FC User 2")
        sub = Subject(user_id=u1.id, name="Biology")
        db.add(sub)
        db.flush()
        topic = Topic(user_id=u1.id, subject_id=sub.id, name="Cell Division")
        db.add(topic)
        db.commit()
        sub_id, topic_id = sub.id, topic.id
    finally:
        db.close()

    # 1. Create individual flashcard
    r_create = client.post("/api/v1/flashcards", headers=h1, json={
        "subject_id": sub_id,
        "topic_id": topic_id,
        "question": "What are the phases of mitosis?",
        "answer": "Prophase, Metaphase, Anaphase, Telophase.",
        "difficulty": "medium",
    })
    assert r_create.status_code == 201
    card = r_create.json()
    card_id = card["id"]
    assert card["ease_factor"] == 2.5 and card["interval_days"] == 1 and card["repetitions"] == 0

    # 2. Review the card so a FlashcardReview record is persisted
    r_rev = client.put(f"/api/v1/flashcards/{card_id}", headers=h1, json={"rating": "good", "duration_seconds": 25})
    assert r_rev.status_code == 200

    # 3. Cross-user delete rejected (404)
    assert client.delete(f"/api/v1/flashcards/{card_id}", headers=h2).status_code == 404

    # 4. Owner deletes the card -> 204, AND FlashcardReview history MUST be preserved!
    assert client.delete(f"/api/v1/flashcards/{card_id}", headers=h1).status_code == 204

    check_db = Sess()
    try:
        assert check_db.query(Flashcard).filter(Flashcard.id == card_id).first() is None
        revs = check_db.query(FlashcardReview).filter(FlashcardReview.topic_id == topic_id).all()
        assert len(revs) == 1, "Deleting a flashcard must NOT erase historical FlashcardReview records"
        assert revs[0].flashcard_id is None
        assert revs[0].is_correct is True
    finally:
        check_db.close()

    # Analytics still sees the historical flashcard review accuracy & streak!
    ana = client.get("/api/v1/analytics/overview", headers=h1).json()
    assert ana["flashcard_stats"]["total_reviews"] == 1
    assert ana["flashcard_stats"]["flashcard_review_accuracy_pct"] == 100.0
    assert ana["study_streak_days"] >= 1


def test_material_exam_and_youtube_deletion_preserve_learning_history(isolated_env):
    client, Sess, tmp_path = isolated_env
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    uploaded_file = upload_dir / "user_1_notes.txt"
    uploaded_file.write_text("Sample biology notes", encoding="utf-8")

    db = Sess()
    try:
        u1, h1 = _seed_user(db, "safe_del1@example.com", "Safe Del 1")
        u2, h2 = _seed_user(db, "safe_del2@example.com", "Safe Del 2")
        now = utc_now_naive()

        sub = Subject(user_id=u1.id, name="Biology")
        db.add(sub)
        db.flush()
        topic = Topic(user_id=u1.id, subject_id=sub.id, name="Genetics")
        db.add(topic)
        db.flush()

        mat = StudyMaterial(
            user_id=u1.id, subject_id=sub.id, file_name="notes.txt",
            file_type="txt", file_path=str(uploaded_file), file_size=20,
        )
        db.add(mat)
        db.flush()
        db.add(ProcessedDocument(material_id=mat.id, extracted_text="Sample biology notes"))

        summ = Summary(user_id=u1.id, subject_id=sub.id, topic_id=topic.id, title="Genetics Summary", content_markdown="Notes")
        ex = Exam(user_id=u1.id, subject_id=sub.id, exam_date=now + timedelta(days=10), prep_days=10)
        cal = StudyCalendar(user_id=u1.id, name="Plan", start_date=now, end_date=now + timedelta(days=10), is_active=True)
        db.add_all([summ, ex, cal])
        db.flush()

        task = StudyTask(
            calendar_id=cal.id, user_id=u1.id, subject_id=sub.id, topic_id=topic.id,
            scheduled_date=now.strftime("%Y-%m-%d"), title="Genetics Study",
        )
        yt = YouTubeStudyRecord(
            user_id=u1.id, video_id="vid12345678", video_url="https://youtu.be/vid12345678",
            title="Genetics Lecture", transcript_text="DNA replication", subject_id=sub.id,
        )
        yt_fc = Flashcard(
            user_id=u1.id, subject_id=sub.id, question="YT Q?", answer="YT A",
            source_type="youtube", source_video_id="vid12345678",
        )
        yt_qz = Quiz(
            user_id=u1.id, subject_id=sub.id, title="YT Quiz",
            source_type="youtube", source_video_id="vid12345678",
        )
        db.add_all([task, yt, yt_fc, yt_qz])
        db.commit()
        ids = (mat.id, topic.id, summ.id, ex.id, task.id, yt.id, yt_fc.id, yt_qz.id)
    finally:
        db.close()

    mat_id, topic_id, summ_id, ex_id, task_id, yt_id, yt_fc_id, yt_qz_id = ids

    # 1. Material delete (cross-user rejected; owner deletes file & material, preserves Topic & Summary)
    with patch.object(settings, "UPLOAD_DIR", str(upload_dir)):
        assert client.delete(f"/api/v1/materials/{mat_id}", headers=h2).status_code == 404
        r_mat = client.delete(f"/api/v1/materials/{mat_id}", headers=h1)
        assert r_mat.status_code == 200
        assert r_mat.json()["file_removed"] is True
        assert not uploaded_file.exists()

    # 2. Exam update & delete (cross-user rejected; owner updates & deletes without deleting StudyTask)
    assert client.put(f"/api/v1/exams/{ex_id}", headers=h2, json={"notes": "hack"}).status_code == 404
    r_ex_upd = client.put(f"/api/v1/exams/{ex_id}", headers=h1, json={"status": "completed", "notes": "Done"})
    assert r_ex_upd.status_code == 200 and r_ex_upd.json()["status"] == "completed"
    assert client.delete(f"/api/v1/exams/{ex_id}", headers=h2).status_code == 404
    assert client.delete(f"/api/v1/exams/{ex_id}", headers=h1).status_code == 204

    # 3. YouTube GET is read-only & DELETE preserves generated Flashcards and Quizzes
    r_yt_get = client.get(f"/api/v1/youtube/{yt_id}", headers=h1)
    assert r_yt_get.status_code == 200
    assert client.delete(f"/api/v1/youtube/{yt_id}", headers=h2).status_code == 404
    assert client.delete(f"/api/v1/youtube/{yt_id}", headers=h1).status_code == 204

    check_db = Sess()
    try:
        assert check_db.query(StudyMaterial).filter(StudyMaterial.id == mat_id).first() is None
        assert check_db.query(Topic).filter(Topic.id == topic_id).first() is not None
        assert check_db.query(Summary).filter(Summary.id == summ_id).first() is not None
        assert check_db.query(Exam).filter(Exam.id == ex_id).first() is None
        assert check_db.query(StudyTask).filter(StudyTask.id == task_id).first() is not None
        assert check_db.query(YouTubeStudyRecord).filter(YouTubeStudyRecord.id == yt_id).first() is None
        assert check_db.query(Flashcard).filter(Flashcard.id == yt_fc_id).first() is not None
        assert check_db.query(Quiz).filter(Quiz.id == yt_qz_id).first() is not None
    finally:
        check_db.close()
