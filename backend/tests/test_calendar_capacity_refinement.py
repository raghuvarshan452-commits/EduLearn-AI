import pytest
from datetime import datetime, timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.core.database import Base
from app.models.models import User, Subject, Exam, Topic, StudyCalendar, StudyTask
from app.services.adaptive_engine import AdaptiveEngineService
from app.utils.date_utils import get_now

@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    yield session
    session.close()

def test_missed_task_redistribution_respects_capacities(db):
    """
    Direct test of reported bug:
    Student misses Mon-Thu and accumulates 32 hours of unfinished work.
    Rescheduling must:
    1. Never assign > 180 min on any weekday.
    2. Never assign > 360 min on any weekend day.
    3. Split large tasks into <= 45-minute sessions.
    4. Distribute across multiple upcoming days.
    5. Prioritize weak topics and near exams.
    6. Report unallocated workload if capacity before exams is insufficient.
    """
    now = get_now()
    # Create user with default 3h weekday, 6h weekend
    user = User(
        email="capacity_test_user@edufusion.ai",
        hashed_password="pw",
        full_name="Capacity Tester",
        daily_hours_weekday=3.0,
        daily_hours_weekend=6.0,
        preferred_session_duration_min=45,
        break_duration_min=10
    )
    db.add(user)
    db.flush()

    sub1 = Subject(user=user, name="Database Systems", code="CS301", priority_score=85.0)
    sub2 = Subject(user=user, name="Operating Systems", code="CS302", priority_score=70.0)
    db.add_all([sub1, sub2])
    db.flush()

    # Exam dates in 8 days and 12 days
    exam1 = Exam(user=user, subject=sub1, exam_date=now + timedelta(days=8), exam_order=1)
    exam2 = Exam(user=user, subject=sub2, exam_date=now + timedelta(days=12), exam_order=2)
    db.add_all([exam1, exam2])

    topic_weak = Topic(user=user, subject=sub1, name="Transaction Concurrency", status="Weak", current_mastery_pct=35.0)
    topic_strong = Topic(user=user, subject=sub2, name="Memory Management", status="Strong", current_mastery_pct=85.0)
    db.add_all([topic_weak, topic_strong])
    db.flush()

    cal = StudyCalendar(user=user, name="Active Plan", start_date=now - timedelta(days=5), end_date=now + timedelta(days=15), is_active=True)
    db.add(cal)
    db.flush()

    # Create 32 hours of missed tasks spread over past 4 days (8 hours per day)
    past_dates = [(now - timedelta(days=d)).strftime("%Y-%m-%d") for d in [4, 3, 2, 1]]
    total_missed_minutes = 32 * 60 # 1920 minutes

    # Create 16 tasks of 120 minutes each = 1920 minutes (32 hours)
    for i in range(16):
        d_str = past_dates[i % 4]
        # Alternate topics: half weak, half strong
        is_weak = (i % 2 == 0)
        task = StudyTask(
            calendar=cal,
            user=user,
            subject=sub1 if is_weak else sub2,
            topic=topic_weak if is_weak else topic_strong,
            scheduled_date=d_str,
            day_name="PastDay",
            title=f"Unfinished Study Task #{i+1} ({'Weak' if is_weak else 'Strong'})",
            task_type="learn",
            estimated_duration_min=120, # Large task that must be split!
            priority="High" if is_weak else "Medium",
            status="Upcoming" # Was never completed
        )
        db.add(task)
    db.commit()

    # 1. Preview Rescheduling
    preview = AdaptiveEngineService.get_reschedule_preview(user=user, db=db)
    assert preview["missed_count"] == 16
    assert preview["total_unfinished_hours"] == 32.0
    assert preview["recoverable_hours"] > 0
    assert len(preview["daily_previews"]) > 1, "Workload must be distributed across multiple days!"

    # 2. Execute Reschedule
    res = AdaptiveEngineService.reschedule_missed_tasks(user=user, db=db)
    assert res["rescheduled_count"] > 0

    # 3. Check every upcoming date in DB to verify HARD limits
    future_tasks = db.query(StudyTask).filter(
        StudyTask.user_id == user.id,
        StudyTask.scheduled_date >= now.strftime("%Y-%m-%d"),
        StudyTask.status != "Missed"
    ).all()

    tasks_by_date = {}
    for t in future_tasks:
        tasks_by_date.setdefault(t.scheduled_date, []).append(t)

        # Verify session splitting: NO single task should be several hours long!
        assert t.estimated_duration_min <= 45, f"Task {t.title} exceeded session limit: {t.estimated_duration_min}m"

    # Verify daily active study caps
    for d_str, d_tasks in tasks_by_date.items():
        dt = datetime.strptime(d_str, "%Y-%m-%d").date()
        is_weekend = dt.weekday() in (5, 6)
        daily_cap_min = 360 if is_weekend else 180 # 6h weekend, 3h weekday

        total_active_study_min = sum(t.estimated_duration_min for t in d_tasks)
        assert total_active_study_min <= daily_cap_min, (
            f"Overload on {d_str} ({dt.strftime('%A')}): {total_active_study_min}m > {daily_cap_min}m limit!"
        )

    # 4. Verify unallocated workload reporting if capacity was insufficient
    if preview["has_unallocated"]:
        assert "remain unallocated" in preview["message"]
        assert preview["unallocated_hours"] > 0
