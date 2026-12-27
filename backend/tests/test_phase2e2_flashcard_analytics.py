"""
Phase 2E.2 Regression Tests: Flashcard, Mastery, Calendar, Streak & Analytics Integration.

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
from app.models import (
    Flashcard,
    FlashcardReview,
    Quiz,
    QuizAttempt,
    StudyCalendar,
    StudyTask,
    Subject,
    Topic,
    User,
)
from app.services.learning_metrics_service import compute_study_streak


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


@pytest.fixture()
def isolated_env(tmp_path):
    db_file = tmp_path / "phase2e2_test.db"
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


def _seed_user(db, email: str, name: str, weekday_h: float = 3.0, weekend_h: float = 3.0):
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


def test_flashcard_review_persistence_sm2_dedup_and_quiz_mastery_isolation(isolated_env):
    """
    Verify:
      - Flashcard reviews persist in flashcard_reviews with prev/new SM-2 intervals & outcomes.
      - Correct ('good'/'easy') and incorrect ('again'/'hard') outcomes recorded accurately.
      - Rapid duplicate click within 5s does NOT create a duplicate review record.
      - Flashcard reviews NEVER overwrite Topic.current_mastery_pct (quiz mastery stays independent).
      - Student isolation prevents User B from reviewing User A's card.
    """
    client, Sess = isolated_env
    db = Sess()
    try:
        user_a, hdr_a = _seed_user(db, "fc_a@example.com", "Student A")
        user_b, hdr_b = _seed_user(db, "fc_b@example.com", "Student B")

        sub = Subject(user_id=user_a.id, name="Biology")
        db.add(sub)
        db.flush()
        topic = Topic(
            user_id=user_a.id,
            subject_id=sub.id,
            name="Photosynthesis",
            current_mastery_pct=60.0,  # Quiz-based mastery
            status="Developing",
            total_questions_attempted=5,
            total_correct=3,
        )
        db.add(topic)
        db.flush()

        c1 = Flashcard(user_id=user_a.id, subject_id=sub.id, topic_id=topic.id, question="Q1?", answer="A1")
        c2 = Flashcard(user_id=user_a.id, subject_id=sub.id, topic_id=topic.id, question="Q2?", answer="A2")
        db.add_all([c1, c2])
        db.commit()
        c1_id, c2_id, topic_id = c1.id, c2.id, topic.id
    finally:
        db.close()

    # Correct review with explicit duration
    r1 = client.put(f"/api/v1/flashcards/{c1_id}", headers=hdr_a, json={"rating": "good", "duration_seconds": 30})
    assert r1.status_code == 200
    assert r1.json()["is_known"] is True
    assert r1.json()["interval_days"] >= 2
    assert r1.json()["next_review_at"] is not None

    # Rapid duplicate click (same rating within 5s) must NOT duplicate review row
    r1_dup = client.put(f"/api/v1/flashcards/{c1_id}", headers=hdr_a, json={"rating": "good", "duration_seconds": 30})
    assert r1_dup.status_code == 200

    # Incorrect review without duration (must NOT fabricate duration)
    r2 = client.put(f"/api/v1/flashcards/{c2_id}", headers=hdr_a, json={"rating": "again"})
    assert r2.status_code == 200
    assert r2.json()["is_known"] is False
    assert r2.json()["interval_days"] == 1

    # Unauthorized user B cannot review user A's card
    assert client.put(f"/api/v1/flashcards/{c1_id}", headers=hdr_b, json={"rating": "easy"}).status_code == 404

    check_db = Sess()
    try:
        revs = check_db.query(FlashcardReview).order_by(FlashcardReview.id.asc()).all()
        assert len(revs) == 2, f"Expected 2 non-duplicated reviews, got {len(revs)}"
        assert revs[0].is_correct is True and revs[0].duration_seconds == 30
        assert revs[0].previous_interval_days == 1 and revs[0].new_interval_days >= 2
        assert revs[1].is_correct is False and revs[1].duration_seconds is None

        # Quiz mastery MUST remain untouched at 60.0%
        t = check_db.query(Topic).filter(Topic.id == topic_id).first()
        assert t.current_mastery_pct == 60.0
        assert t.status == "Developing"
    finally:
        check_db.close()


def test_due_flashcard_aggregation_calendar_sync_dedup_and_capacity(isolated_env):
    """
    Verify:
      - 5 due SM-2 flashcards in 1 topic create strictly ONE aggregated calendar task (not 5).
      - Calling GET /calendar/active again does NOT duplicate the flashcard task.
      - When all 3 upcoming days are at full daily capacity, NO task is added past capacity
        and pending_unscheduled_due_flashcards reports the due count.
    """
    client, Sess = isolated_env
    db = Sess()
    try:
        user, hdr = _seed_user(db, "fc_cal@example.com", "Cal Student", weekday_h=3.0, weekend_h=3.0)
        now = utc_now_naive()
        sub = Subject(user_id=user.id, name="Chemistry")
        db.add(sub)
        db.flush()
        topic = Topic(user_id=user.id, subject_id=sub.id, name="Organic Reactions")
        db.add(topic)
        db.flush()

        cal = StudyCalendar(user_id=user.id, name="Main", start_date=now, end_date=now + timedelta(days=10), is_active=True)
        db.add(cal)
        db.flush()
        # Add 1 completed task that must never be modified
        completed_task = StudyTask(
            calendar_id=cal.id, user_id=user.id, subject_id=sub.id,
            scheduled_date=now.strftime("%Y-%m-%d"), title="Completed Baseline",
            task_type="learn", estimated_duration_min=30, status="Completed", completed_at=now,
        )
        db.add(completed_task)

        # 5 overdue SM-2 cards in the same topic
        past_due = now - timedelta(days=1)
        for i in range(5):
            db.add(Flashcard(
                user_id=user.id, subject_id=sub.id, topic_id=topic.id,
                question=f"Reaction Q{i}?", answer=f"Answer {i}",
                last_reviewed_at=now - timedelta(days=2),
                next_review_at=past_due,
            ))
        db.commit()
    finally:
        db.close()

    # GET /calendar/active is strictly read-only (0 flashcard tasks created on GET)
    r_get_pre = client.get("/api/v1/calendar/active", headers=hdr)
    assert r_get_pre.status_code == 200
    assert [t for t in r_get_pre.json()["tasks"] if t["task_type"] == "flashcards"] == []
    assert r_get_pre.json()["due_flashcards_count"] == 5

    # Explicit POST /calendar/sync-flashcard-reviews creates strictly 1 aggregated task
    r_sync1 = client.post("/api/v1/calendar/sync-flashcard-reviews", headers=hdr)
    assert r_sync1.status_code == 200
    assert r_sync1.json()["scheduled_count"] == 1

    r1 = client.get("/api/v1/calendar/active", headers=hdr)
    assert r1.status_code == 200
    d1 = r1.json()
    fc_tasks_1 = [t for t in d1["tasks"] if t["task_type"] == "flashcards"]
    assert len(fc_tasks_1) == 1, "5 due cards in 1 topic must aggregate into 1 task"
    assert d1["due_flashcards_count"] == 5

    # Second sync call must be idempotent (0 new tasks)
    r_sync2 = client.post("/api/v1/calendar/sync-flashcard-reviews", headers=hdr)
    assert r_sync2.status_code == 200
    assert r_sync2.json()["scheduled_count"] == 0
    r2 = client.get("/api/v1/calendar/active", headers=hdr)
    assert len([t for t in r2.json()["tasks"] if t["task_type"] == "flashcards"]) == 1

    # Capacity overflow test: a second user with 0 remaining capacity over next 3 days
    db2 = Sess()
    try:
        u_full, hdr_full = _seed_user(db2, "fc_full@example.com", "Full Student", weekday_h=1.0, weekend_h=1.0)
        now2 = utc_now_naive()
        s2 = Subject(user_id=u_full.id, name="Math")
        db2.add(s2)
        db2.flush()
        cal2 = StudyCalendar(user_id=u_full.id, name="Full", start_date=now2, end_date=now2 + timedelta(days=5), is_active=True)
        db2.add(cal2)
        db2.flush()
        for off in range(3):
            dt = now2 + timedelta(days=off)
            db2.add(StudyTask(
                calendar_id=cal2.id, user_id=u_full.id, subject_id=s2.id,
                scheduled_date=dt.strftime("%Y-%m-%d"), title=f"Full {off}",
                task_type="learn", estimated_duration_min=60, status="Upcoming",
            ))
        for i in range(3):
            db2.add(Flashcard(
                user_id=u_full.id, subject_id=s2.id, topic_id=None,
                question=f"Math Q{i}?", answer=f"Ans {i}",
                last_reviewed_at=now2 - timedelta(days=2),
                next_review_at=now2 - timedelta(hours=2),
            ))
        db2.commit()
    finally:
        db2.close()

    r_sync_full = client.post("/api/v1/calendar/sync-flashcard-reviews", headers=hdr_full)
    assert r_sync_full.status_code == 200
    assert r_sync_full.json()["scheduled_count"] == 0
    assert r_sync_full.json()["pending_unscheduled_due_flashcards"] == 3

    r_full = client.get("/api/v1/calendar/active", headers=hdr_full)
    assert r_full.status_code == 200
    df = r_full.json()
    assert [t for t in df["tasks"] if t["task_type"] == "flashcards"] == []
    assert df["pending_unscheduled_due_flashcards"] == 3


def test_streak_study_time_and_dashboard_analytics_consistency(isolated_env):
    """
    Verify:
      - Flashcard reviews contribute to study_streak_days.
      - Multiple reviews on the same day count as 1 streak day; future dates are ignored.
      - Study time separates actual recorded quiz/flashcard duration from estimated task duration.
      - Dashboard and Analytics return identical values for shared metrics.
    """
    client, Sess = isolated_env
    db = Sess()
    try:
        user, hdr = _seed_user(db, "consistent@example.com", "Consistent Student")
        now = utc_now_naive()
        yesterday = now - timedelta(days=1)
        tomorrow = now + timedelta(days=1)

        sub = Subject(user_id=user.id, name="Physics")
        db.add(sub)
        db.flush()
        t_strong = Topic(
            user_id=user.id, subject_id=sub.id, name="Mechanics",
            current_mastery_pct=85.0, status="Strong", total_questions_attempted=4, total_correct=3,
        )
        t_weak = Topic(
            user_id=user.id, subject_id=sub.id, name="Waves",
            current_mastery_pct=40.0, status="Weak", total_questions_attempted=5, total_correct=2,
        )
        db.add_all([t_strong, t_weak])
        db.flush()

        # Quiz attempt today (duration = 120s = 2.0 actual recorded min)
        qz = Quiz(user_id=user.id, subject_id=sub.id, topic_id=t_strong.id, title="Mechanics Quiz", total_questions=4)
        db.add(qz)
        db.flush()
        db.add(QuizAttempt(
            user_id=user.id, quiz_id=qz.id, score_pct=75.0, total_questions=4,
            correct_count=3, duration_seconds=120, completed_at=now,
        ))

        # 2 flashcard reviews yesterday (same day -> counts as 1 day!) + 1 future-dated review (ignored!)
        fc = Flashcard(user_id=user.id, subject_id=sub.id, topic_id=t_strong.id, question="F=ma?", answer="Newton 2nd")
        db.add(fc)
        db.flush()
        db.add_all([
            FlashcardReview(
                user_id=user.id, flashcard_id=fc.id, subject_id=sub.id, topic_id=t_strong.id,
                rating="good", is_correct=True, duration_seconds=60, reviewed_at=yesterday,
            ),
            FlashcardReview(
                user_id=user.id, flashcard_id=fc.id, subject_id=sub.id, topic_id=t_strong.id,
                rating="again", is_correct=False, duration_seconds=None, reviewed_at=yesterday,
            ),
            FlashcardReview(
                user_id=user.id, flashcard_id=fc.id, subject_id=sub.id, topic_id=t_strong.id,
                rating="easy", is_correct=True, duration_seconds=None, reviewed_at=tomorrow,
            ),
        ])

        # Completed study task today (45m estimated)
        cal = StudyCalendar(user_id=user.id, name="Main", start_date=now, end_date=now + timedelta(days=5), is_active=True)
        db.add(cal)
        db.flush()
        db.add(StudyTask(
            calendar_id=cal.id, user_id=user.id, subject_id=sub.id, topic_id=t_strong.id,
            scheduled_date=now.strftime("%Y-%m-%d"), title="Mechanics Study",
            estimated_duration_min=45, status="Completed", completed_at=now,
        ))
        db.commit()
    finally:
        db.close()

    dash = client.get("/api/v1/dashboard/summary", headers=hdr).json()
    ana = client.get("/api/v1/analytics/overview", headers=hdr).json()

    # Streak = 2 days (yesterday flashcard + today quiz/task; future review ignored; 2 yesterday reviews = 1 day)
    assert dash["study_streak_days"] == 2
    assert ana["study_streak_days"] == 2

    # Mastery metrics agree identically between Dashboard and Analytics
    assert dash["overall_quiz_mastery_pct"] == ana["overall_quiz_mastery_pct"] == 62.5
    assert dash["topics_mastered_pct"] == ana["topics_strong_pct"] == 50.0
    assert dash["topics_mastered_count"] == ana["topics_strong_count"] == 1
    assert dash["topics_assessed_count"] == ana["assessed_topics_count"] == 2

    # Flashcard accuracy is separate from quiz mastery (2 correct / 3 reviews = 66.7%)
    assert dash["flashcard_review_accuracy_pct"] == ana["flashcard_stats"]["flashcard_review_accuracy_pct"] == 66.7

    # Study time separates actual recorded (2m quiz + 1m flashcard = 3.0m) from estimated task (45m)
    assert dash["study_time_breakdown"] == ana["study_time_breakdown"]
    assert ana["study_time_breakdown"]["estimated_task_minutes"] == 45
    assert ana["study_time_breakdown"]["recorded_quiz_minutes"] == 2.0
    assert ana["study_time_breakdown"]["recorded_flashcard_minutes"] == 1.0
    assert ana["study_time_breakdown"]["actual_recorded_minutes"] == 3.0
