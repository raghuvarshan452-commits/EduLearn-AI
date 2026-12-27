import pytest
from datetime import datetime, timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.core.database import Base
from app.models.models import (
    User, Subject, Exam, Topic, StudyCalendar, StudyTask, Quiz, QuizQuestion, QuizAttempt
)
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

def test_unassessed_topic_priority_uses_neutral_baseline(db):
    """Verifies that unassessed topics (<3 questions) receive a neutral 50.0 weakness score instead of fake 100.0."""
    user = User(email="neutral@test.com", hashed_password="pw", full_name="Student")
    sub = Subject(user=user, name="Data Structures", syllabus_workload_estimate=12.0)
    db.add_all([user, sub])
    db.flush()

    exam = Exam(user=user, subject=sub, exam_date=get_now() + timedelta(days=10))
    db.add(exam)
    db.flush()

    # Topic with 0 questions attempted (unassessed)
    t1 = Topic(
        user=user,
        subject=sub,
        name="Graphs",
        status="Not Assessed",
        current_mastery_pct=None,
        total_questions_attempted=0
    )
    db.add(t1)
    db.commit()

    priority = AdaptiveEngineService.calculate_subject_priority(sub, exam, [t1], db)
    # Weakness score must be neutral baseline (50.0), NOT 100.0!
    assert priority["weakness_score"] == 50.0
    assert "Neutral baseline" in priority["rationale"]

def test_calendar_capacity_enforcement(db):
    """Verifies that calendar tasks never exceed daily capacity on any single day."""
    user = User(
        email="cap_cal@test.com",
        hashed_password="pw",
        full_name="Cap Student",
        daily_hours_weekday=2.0,  # 120 minutes max
        daily_hours_weekend=3.0,  # 180 minutes max
        preferred_session_duration_min=45
    )
    s1 = Subject(user=user, name="OS", syllabus_workload_estimate=15.0)
    s2 = Subject(user=user, name="CN", syllabus_workload_estimate=15.0)
    db.add_all([user, s1, s2])
    db.flush()

    e1 = Exam(user=user, subject=s1, exam_date=get_now() + timedelta(days=5))
    e2 = Exam(user=user, subject=s2, exam_date=get_now() + timedelta(days=8))
    db.add_all([e1, e2])
    db.flush()

    topics_map = {
        s1.id: [Topic(user=user, subject=s1, name="Processes", status="Not Assessed")],
        s2.id: [Topic(user=user, subject=s2, name="TCP/IP", status="Not Assessed")]
    }

    cal = AdaptiveEngineService.generate_initial_calendar(
        user=user,
        subjects=[s1, s2],
        exams=[e1, e2],
        topics_map=topics_map,
        start_date=get_now(),
        db=db
    )

    assert cal.is_active is True
    # Group tasks by scheduled_date and assert total minutes <= daily limit
    day_minutes = {}
    for t in cal.tasks:
        day_minutes[t.scheduled_date] = day_minutes.get(t.scheduled_date, 0) + t.estimated_duration_min

    for d_str, mins in day_minutes.items():
        dt = datetime.strptime(d_str, "%Y-%m-%d")
        limit = 180 if dt.weekday() in (5, 6) else 120
        assert mins <= limit, f"Day {d_str} exceeded limit: {mins}m > {limit}m"

def test_ai_coach_calibrated_confidence_levels(db):
    """Verifies AI Coach outputs High/Medium/Low confidence with evidence status."""
    user = User(email="coach@test.com", hashed_password="pw", full_name="Coach Student")
    sub = Subject(user=user, name="DBMS")
    db.add_all([user, sub])
    db.flush()

    exam = Exam(user=user, subject=sub, exam_date=get_now() + timedelta(days=6))
    db.add(exam)
    db.flush()

    # Case 1: Unassessed topic -> Low confidence, recommends diagnostic quiz
    t1 = Topic(user=user, subject=sub, name="Transactions", status="Not Assessed", current_mastery_pct=None, total_questions_attempted=0)
    db.add(t1)
    db.commit()

    coach_res = AdaptiveEngineService.get_what_to_study_next(user, db)
    assert coach_res["confidence_level"] == "Low"
    assert "Take Diagnostic Quiz" in coach_res["headline"]
    assert coach_res["recommended_task_type"] == "quiz"

    # Case 2: Assessed weak topic with recent quiz -> High confidence
    t1.status = "Weak"
    t1.current_mastery_pct = 40.0
    t1.total_questions_attempted = 5
    t1.total_correct = 2

    # Add 2 more assessed topics and recent quiz attempts
    t2 = Topic(user=user, subject=sub, name="Indexing", status="Strong", current_mastery_pct=85.0, total_questions_attempted=5, total_correct=4)
    t3 = Topic(user=user, subject=sub, name="SQL", status="Developing", current_mastery_pct=65.0, total_questions_attempted=5, total_correct=3)
    db.add_all([t2, t3])
    db.flush()

    quiz = Quiz(user=user, subject=sub, topic=t1, title="Transactions Quiz", total_questions=5)
    db.add(quiz)
    db.flush()

    attempt1 = QuizAttempt(user=user, quiz=quiz, score_pct=40.0, total_questions=5, correct_count=2, completed_at=get_now())
    attempt2 = QuizAttempt(user=user, quiz=quiz, score_pct=42.0, total_questions=5, correct_count=2, completed_at=get_now())
    db.add_all([attempt1, attempt2])
    db.commit()

    coach_res2 = AdaptiveEngineService.get_what_to_study_next(user, db)
    assert coach_res2["confidence_level"] == "High"
    assert "Targeted Revision" in coach_res2["headline"]

def test_quiz_mastery_adaptive_thresholds(db):
    """Verifies that topic mastery updates follow: <3 -> Not Assessed, >=3 -> Weak/Developing/Strong."""
    user = User(email="thresh@test.com", hashed_password="pw", full_name="Student")
    sub = Subject(user=user, name="AI")
    topic = Topic(user=user, subject=sub, name="Search", status="Not Assessed", current_mastery_pct=None, total_questions_attempted=0)
    db.add_all([user, sub, topic])
    db.flush()

    cal = StudyCalendar(user=user, name="Plan", start_date=get_now(), end_date=get_now() + timedelta(days=7), is_active=True)
    db.add(cal)
    db.flush()

    quiz = Quiz(user=user, subject=sub, topic=topic, title="Search Quiz", total_questions=5)
    db.add(quiz)
    db.flush()

    # Attempt 1: 1 correct out of 5 (20%) -> total questions = 5 (>= 3) -> Weak (< 50%)
    attempt = QuizAttempt(user=user, quiz=quiz, score_pct=20.0, total_questions=5, correct_count=1)
    db.add(attempt)
    db.flush()

    res = AdaptiveEngineService.adapt_calendar_on_quiz_performance(user, attempt, db)
    assert res["new_classification"] == "Weak"
    assert topic.status == "Weak"
    assert topic.current_mastery_pct == 20.0

    # Retake: scores 80% (4/5) -> total = 5/10 (50%) -> Developing (50 - 74%)
    attempt2 = QuizAttempt(user=user, quiz=quiz, score_pct=80.0, total_questions=5, correct_count=4)
    db.add(attempt2)
    db.flush()

    res2 = AdaptiveEngineService.adapt_calendar_on_quiz_performance(user, attempt2, db)
    assert res2["new_classification"] == "Developing"
    assert topic.status == "Developing"
    assert topic.current_mastery_pct == 50.0

