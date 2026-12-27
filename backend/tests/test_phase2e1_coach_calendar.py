"""
Phase 2E.1 Regression Tests: AI Study Coach and Calendar Correctness.

Uses isolated temporary SQLite databases (never modifies backend/edufusion.db or
corpus_engine/data/database/tn_class10_corpus.db) and makes ZERO real Gemini calls.
"""
import asyncio
from datetime import timedelta

import httpx
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.core.database import Base, configure_sqlite_connection, get_db
from app.core.security import create_access_token, get_password_hash
from app.core.time_utils import utc_now_naive
from app.main import app
from app.models import Exam, StudyCalendar, StudyTask, Subject, Topic, User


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
    def put(self, url: str, **kw): return self.request("PUT", url, **kw)


@pytest.fixture()
def isolated_env(tmp_path):
    db_file = tmp_path / "phase2e1_test.db"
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
        yield _SyncClient(app), Sess
    finally:
        app.dependency_overrides.pop(get_db, None)
        eng.dispose()


def _seed_user(db, email: str, name: str):
    u = User(
        email=email,
        hashed_password=get_password_hash("StrongPass123!"),
        full_name=name,
    )
    db.add(u)
    db.flush()
    return u, {"Authorization": f"Bearer {create_access_token(u.id)}"}


def test_ai_coach_explain_task_handles_unassessed_assessed_missing_and_auth(isolated_env):
    client, Sess = isolated_env
    db = Sess()
    try:
        user_a, hdr_a = _seed_user(db, "coach_a@example.com", "Student A")
        user_b, hdr_b = _seed_user(db, "coach_b@example.com", "Student B")

        now = utc_now_naive()
        cal = StudyCalendar(
            user_id=user_a.id,
            name="Plan A",
            start_date=now,
            end_date=now + timedelta(days=14),
            is_active=True,
        )
        db.add(cal)
        db.flush()

        # Subject WITH exam
        sub_exam = Subject(user_id=user_a.id, name="Physics")
        # Subject WITHOUT exam
        sub_no_exam = Subject(user_id=user_a.id, name="History")
        db.add_all([sub_exam, sub_no_exam])
        db.flush()

        db.add(Exam(
            user_id=user_a.id,
            subject_id=sub_exam.id,
            exam_date=now + timedelta(days=7),
            prep_days=7,
        ))

        t_assessed = Topic(
            user_id=user_a.id,
            subject_id=sub_exam.id,
            name="Optics",
            current_mastery_pct=82.5,
            status="Strong",
            total_questions_attempted=4,
            total_correct=3,
        )
        t_unassessed = Topic(
            user_id=user_a.id,
            subject_id=sub_no_exam.id,
            name="Modern Europe",
            current_mastery_pct=None,
            status="Not Assessed",
            total_questions_attempted=0,
        )
        db.add_all([t_assessed, t_unassessed])
        db.flush()

        today_str = now.strftime("%Y-%m-%d")
        task_assessed = StudyTask(
            calendar_id=cal.id, user_id=user_a.id, subject_id=sub_exam.id,
            topic_id=t_assessed.id, scheduled_date=today_str, title="Physics: Optics",
        )
        task_unassessed = StudyTask(
            calendar_id=cal.id, user_id=user_a.id, subject_id=sub_no_exam.id,
            topic_id=t_unassessed.id, scheduled_date=today_str, title="History: Modern Europe",
        )
        task_no_topic = StudyTask(
            calendar_id=cal.id, user_id=user_a.id, subject_id=sub_no_exam.id,
            topic_id=None, scheduled_date=today_str, title="History: General Review",
        )
        db.add_all([task_assessed, task_unassessed, task_no_topic])
        db.commit()
        ids = (task_assessed.id, task_unassessed.id, task_no_topic.id)
    finally:
        db.close()

    # 1. Assessed topic with exam
    r1 = client.get(f"/api/v1/coach/explain-task/{ids[0]}", headers=hdr_a)
    assert r1.status_code == 200
    f1 = {f["factor"]: f["detail"] for f in r1.json()["factors"]}
    assert "7 day(s)" in f1["Exam Proximity"]
    assert "82.5%" in f1["Current Mastery Level"]
    assert "Strong" in f1["Current Mastery Level"]

    # 2. Unassessed topic (current_mastery_pct=None) without exam -> NO HTTP 500, NO invented 50% or 10 days
    r2 = client.get(f"/api/v1/coach/explain-task/{ids[1]}", headers=hdr_a)
    assert r2.status_code == 200
    f2 = {f["factor"]: f["detail"] for f in r2.json()["factors"]}
    assert "Not yet assessed" in f2["Current Mastery Level"]
    assert "50.0%" not in f2["Current Mastery Level"]
    assert "No examination scheduled yet" in f2["Exam Proximity"]
    assert "10 day(s)" not in f2["Exam Proximity"]

    # 3. Missing topic (topic_id=None) -> "Not yet assessed"
    r3 = client.get(f"/api/v1/coach/explain-task/{ids[2]}", headers=hdr_a)
    assert r3.status_code == 200
    f3 = {f["factor"]: f["detail"] for f in r3.json()["factors"]}
    assert "Not yet assessed" in f3["Current Mastery Level"]

    # 4. Missing study task -> 404
    assert client.get("/api/v1/coach/explain-task/999999", headers=hdr_a).status_code == 404

    # 5. Unauthorized access by User B -> 404
    assert client.get(f"/api/v1/coach/explain-task/{ids[0]}", headers=hdr_b).status_code == 404


def test_calendar_task_completion_timestamp_transitions(isolated_env):
    client, Sess = isolated_env
    db = Sess()
    try:
        user, hdr = _seed_user(db, "cal_ts@example.com", "Cal Student")
        now = utc_now_naive()
        cal = StudyCalendar(user_id=user.id, name="Cal", start_date=now, end_date=now + timedelta(days=7), is_active=True)
        sub = Subject(user_id=user.id, name="Math")
        db.add_all([cal, sub])
        db.flush()
        task = StudyTask(
            calendar_id=cal.id,
            user_id=user.id,
            subject_id=sub.id,
            scheduled_date=now.strftime("%Y-%m-%d"),
            title="Math: Algebra",
            status="Upcoming",
            completed_at=None,
        )
        db.add(task)
        db.commit()
        task_id = task.id
    finally:
        db.close()

    # 1. Upcoming -> Completed sets completed_at
    r_comp = client.put(f"/api/v1/calendar/tasks/{task_id}", headers=hdr, json={"status": "Completed"})
    assert r_comp.status_code == 200
    comp_ts = r_comp.json()["completed_at"]
    assert comp_ts is not None

    # 2. Updating unrelated field (title/priority) preserves completed_at
    r_edit = client.put(f"/api/v1/calendar/tasks/{task_id}", headers=hdr, json={"title": "Math: Linear Algebra", "priority": "High"})
    assert r_edit.status_code == 200
    assert r_edit.json()["status"] == "Completed"
    assert r_edit.json()["completed_at"] == comp_ts

    # 3. Completed -> Upcoming clears completed_at
    r_up = client.put(f"/api/v1/calendar/tasks/{task_id}", headers=hdr, json={"status": "Upcoming"})
    assert r_up.status_code == 200
    assert r_up.json()["status"] == "Upcoming"
    assert r_up.json()["completed_at"] is None

    # 4. Upcoming -> Completed -> Postponed clears completed_at
    r_comp2 = client.put(f"/api/v1/calendar/tasks/{task_id}", headers=hdr, json={"status": "Completed"})
    assert r_comp2.json()["completed_at"] is not None
    r_post = client.put(f"/api/v1/calendar/tasks/{task_id}", headers=hdr, json={"status": "Postponed"})
    assert r_post.status_code == 200
    assert r_post.json()["status"] == "Postponed"
    assert r_post.json()["completed_at"] is None


def test_analytics_missing_exam_returns_null_not_arbitrary_30_days(isolated_env):
    client, Sess = isolated_env
    db = Sess()
    try:
        user, hdr = _seed_user(db, "analytics_noexam@example.com", "Analytics Student")
        now = utc_now_naive()
        sub_no_exam = Subject(user_id=user.id, name="Philosophy")
        sub_with_exam = Subject(user_id=user.id, name="Chemistry")
        db.add_all([sub_no_exam, sub_with_exam])
        db.flush()

        db.add(Exam(
            user_id=user.id,
            subject_id=sub_with_exam.id,
            exam_date=now + timedelta(days=12),
            prep_days=12,
        ))
        db.commit()
    finally:
        db.close()

    resp = client.get("/api/v1/analytics/overview", headers=hdr)
    assert resp.status_code == 200
    by_name = {sp["subject_name"]: sp for sp in resp.json()["subject_progress"]}

    phil = by_name["Philosophy"]
    assert phil["has_exam"] is False
    assert phil["exam_date"] is None
    assert phil["days_remaining"] is None

    chem = by_name["Chemistry"]
    assert chem["has_exam"] is True
    assert chem["exam_date"] is not None
    assert isinstance(chem["days_remaining"], int) and chem["days_remaining"] >= 11
