import pytest
from datetime import datetime, timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.core.database import Base
from app.models.models import User, Subject, Exam, Topic, StudyCalendar, StudyTask, Quiz, QuizQuestion, QuizAttempt
from app.services.adaptive_engine import AdaptiveEngineService

@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    yield session
    session.close()

def test_subject_priority_calculation(db_session):
    user = User(email="test@edu.ai", hashed_password="pw", full_name="Tester", daily_hours_weekday=3.0, daily_hours_weekend=5.0)
    db_session.add(user)
    db_session.flush()

    sub = Subject(user_id=user.id, name="DBMS", syllabus_workload_estimate=12.0)
    db_session.add(sub)
    db_session.flush()

    # Exam in 2 days (Urgent)
    exam = Exam(user_id=user.id, subject_id=sub.id, exam_date=datetime.utcnow() + timedelta(days=2))
    db_session.add(exam)
    db_session.flush()

    t1 = Topic(user_id=user.id, subject_id=sub.id, name="Transactions", current_mastery_pct=40.0, status="Weak", total_questions_attempted=5)
    t2 = Topic(user_id=user.id, subject_id=sub.id, name="SQL", current_mastery_pct=80.0, status="Strong", total_questions_attempted=5)
    db_session.add_all([t1, t2])
    db_session.flush()

    priority = AdaptiveEngineService.calculate_subject_priority(sub, exam, [t1, t2], db_session)
    assert priority["total_priority_score"] >= 70.0
    assert priority["days_remaining"] == 2
    assert "Urgency" in priority["rationale"]

def test_initial_calendar_generation(db_session):
    user = User(email="cal@edu.ai", hashed_password="pw", full_name="Student", daily_hours_weekday=2.0, daily_hours_weekend=3.0)
    db_session.add(user)
    db_session.flush()

    s1 = Subject(user_id=user.id, name="DBMS", syllabus_workload_estimate=10.0)
    s2 = Subject(user_id=user.id, name="AI", syllabus_workload_estimate=10.0)
    db_session.add_all([s1, s2])
    db_session.flush()

    e1 = Exam(user_id=user.id, subject_id=s1.id, exam_date=datetime.utcnow() + timedelta(days=5))
    e2 = Exam(user_id=user.id, subject_id=s2.id, exam_date=datetime.utcnow() + timedelta(days=8))
    db_session.add_all([e1, e2])
    db_session.flush()

    topics_map = {
        s1.id: [Topic(user_id=user.id, subject_id=s1.id, name="Normalization", status="Weak")],
        s2.id: [Topic(user_id=user.id, subject_id=s2.id, name="Search Trees", status="Weak")]
    }

    cal = AdaptiveEngineService.generate_initial_calendar(
        user=user,
        subjects=[s1, s2],
        exams=[e1, e2],
        topics_map=topics_map,
        start_date=datetime.utcnow(),
        db=db_session
    )

    assert cal.is_active is True
    assert len(cal.tasks) > 0
    assert cal.total_allocated_hours > 0

def test_adaptive_calendar_on_low_quiz_score(db_session):
    user = User(email="adapt@edu.ai", hashed_password="pw", full_name="Adapt Student", daily_hours_weekday=3.0, daily_hours_weekend=4.0)
    db_session.add(user)
    db_session.flush()

    sub = Subject(user_id=user.id, name="DBMS", syllabus_workload_estimate=10.0)
    db_session.add(sub)
    db_session.flush()

    topic = Topic(user_id=user.id, subject_id=sub.id, name="Transactions", current_mastery_pct=60.0, status="Moderate")
    db_session.add(topic)
    db_session.flush()

    # Active calendar
    cal = StudyCalendar(user_id=user.id, name="Active Plan", start_date=datetime.utcnow(), end_date=datetime.utcnow() + timedelta(days=10), is_active=True)
    db_session.add(cal)
    db_session.flush()

    quiz = Quiz(user_id=user.id, subject_id=sub.id, topic_id=topic.id, title="DBMS Quiz", total_questions=5)
    db_session.add(quiz)
    db_session.flush()

    # Student scores 42% on quiz
    attempt = QuizAttempt(user_id=user.id, quiz_id=quiz.id, score_pct=42.0, total_questions=5, correct_count=2)
    db_session.add(attempt)
    db_session.flush()

    res = AdaptiveEngineService.adapt_calendar_on_quiz_performance(user=user, quiz_attempt=attempt, db=db_session)
    assert res["new_classification"] == "Weak"
    assert topic.status == "Weak"
    assert topic.current_mastery_pct == 40.0
    
    # Check that emergency revision task was injected for tomorrow
    tasks = db_session.query(StudyTask).filter(StudyTask.user_id == user.id).all()
    assert any("Revision" in t.title or "Error" in t.title for t in tasks)

def test_missed_task_rescheduling(db_session):
    user = User(email="missed@edu.ai", hashed_password="pw", full_name="Missed Student", daily_hours_weekday=3.0, daily_hours_weekend=4.0)
    db_session.add(user)
    db_session.flush()

    sub = Subject(user_id=user.id, name="DBMS")
    db_session.add(sub)
    db_session.flush()

    cal = StudyCalendar(user_id=user.id, name="Plan", start_date=datetime.utcnow() - timedelta(days=5), end_date=datetime.utcnow() + timedelta(days=5), is_active=True)
    db_session.add(cal)
    db_session.flush()

    past_date_str = (datetime.utcnow() - timedelta(days=2)).strftime("%Y-%m-%d")
    old_task = StudyTask(
        calendar_id=cal.id,
        user_id=user.id,
        subject_id=sub.id,
        scheduled_date=past_date_str,
        title="DBMS: Normalization",
        status="Upcoming",
        estimated_duration_min=45
    )
    db_session.add(old_task)
    db_session.flush()

    res = AdaptiveEngineService.reschedule_missed_tasks(user=user, db=db_session)
    assert res["rescheduled_count"] == 1
    assert old_task.status == "Missed"
    
    new_tasks = db_session.query(StudyTask).filter(StudyTask.title.contains("[Catch-up]")).all()
    assert len(new_tasks) == 1
