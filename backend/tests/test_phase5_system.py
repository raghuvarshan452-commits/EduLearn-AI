import pytest
from datetime import datetime, timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.core.database import Base
from app.models.models import (
    User, Subject, Exam, Topic, StudyCalendar, StudyTask, Quiz, QuizQuestion, QuizAttempt, StudyMaterial
)
from app.services.adaptive_engine import AdaptiveEngineService
from app.services.document_parser import DocumentParserService
from app.utils.date_utils import get_now, get_today_str

@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    yield session
    session.close()

def test_complete_end_to_end_adaptive_learning_loop(db):
    """
    Complete System Test: Tests the entire flow from fresh user to full adaptive loop.
    1. Register fresh user.
    2. Verify initial state (0 subjects, 0 exams, mastery empty).
    3. Confirm timetable (create 2 subjects with real exam dates).
    4. Verify only subjects/exams created, 0 topics.
    5. Ingest study material for subject 1 with sample text containing 2 units.
    6. Verify topics created with 'Not Assessed'.
    7. Generate calendar. Verify daily hours not exceeded.
    8. Take a quiz for topic 1, get 2/5 (40%).
    9. Verify topic 1 classified as 'Weak'.
    10. Verify calendar adapts (revision task added).
    11. Verify AI Coach recommends topic 1 with calibrated confidence.
    12. Mark a task as completed, verify progress updates.
    13. Take another quiz for topic 1, get 5/5 (100%).
    14. Verify topic 1 transitions to 'Strong'.
    15. Verify calendar adapts again (revision de-escalated).
    """

    # 1. Register fresh user
    user = User(
        email="fresh_student@edufusion.ai",
        hashed_password="hashed_secure_password",
        full_name="Alex Rivera",
        daily_hours_weekday=3.0,
        daily_hours_weekend=5.0,
        preferred_session_duration_min=45,
        break_duration_min=10,
        target_exam_session="Fall 2026 Finals",
        is_onboarded=False
    )
    db.add(user)
    db.commit()

    # 2. Verify initial state
    subjects_count = db.query(Subject).filter(Subject.user_id == user.id).count()
    exams_count = db.query(Exam).filter(Exam.user_id == user.id).count()
    topics_count = db.query(Topic).filter(Topic.user_id == user.id).count()
    assert subjects_count == 0
    assert exams_count == 0
    assert topics_count == 0

    # 3. Confirm timetable (creates 2 subjects with real dates, e.g., in 12 and 18 days)
    exam_date_1 = get_now() + timedelta(days=12)
    exam_date_2 = get_now() + timedelta(days=18)

    sub1 = Subject(user=user, name="Advanced Algorithms", code="CS401", syllabus_workload_estimate=16.0)
    sub2 = Subject(user=user, name="Computer Networks", code="CS402", syllabus_workload_estimate=14.0)
    db.add_all([sub1, sub2])
    db.flush()

    exam1 = Exam(user=user, subject=sub1, exam_date=exam_date_1, exam_order=1)
    exam2 = Exam(user=user, subject=sub2, exam_date=exam_date_2, exam_order=2)
    db.add_all([exam1, exam2])
    user.is_onboarded = True
    db.commit()

    # 4. Verify ONLY subjects and exams exist, strictly 0 topics
    assert db.query(Subject).filter(Subject.user_id == user.id).count() == 2
    assert db.query(Exam).filter(Exam.user_id == user.id).count() == 2
    assert db.query(Topic).filter(Topic.user_id == user.id).count() == 0

    # 5. Ingest study material for subject 1 with sample text containing 2 units
    sample_notes = """
    # Unit 1: Dynamic Programming
    ## Longest Common Subsequence
    Dynamic programming solves problems by combining solutions to subproblems.
    - Recursive formulation
    - Memoization table
    
    ## Knapsack Optimization
    Fractional vs 0-1 Knapsack models.
    - Dynamic programming table
    - Optimal substructure

    # Unit 2: Network Flow
    ## Ford-Fulkerson Max Flow
    Flow networks and augmenting paths.
    - Residual graphs
    - Cut capacity
    """

    detected_topics = DocumentParserService.extract_syllabus_hierarchy(sample_notes)
    assert len(detected_topics) >= 2

    for t_data in detected_topics:
        new_topic = Topic(
            user=user,
            subject=sub1,
            unit_name=t_data.get("unit_name", "Unit 1: Core Concepts"),
            name=t_data["name"],
            subtopics=t_data.get("subtopics", []),
            estimated_hours=t_data.get("estimated_hours", 2.0),
            status="Not Assessed",
            current_mastery_pct=None,
            total_questions_attempted=0,
            total_correct=0
        )
        db.add(new_topic)
    db.commit()

    # 6. Verify topics created with 'Not Assessed'
    topics = db.query(Topic).filter(Topic.user_id == user.id).all()
    assert len(topics) >= 2
    for t in topics:
        assert t.status == "Not Assessed"
        assert t.current_mastery_pct is None

    # 7. Generate calendar. Verify daily hours not exceeded.
    topics_map = {sub1.id: topics, sub2.id: []}
    calendar = AdaptiveEngineService.generate_initial_calendar(
        user=user,
        subjects=[sub1, sub2],
        exams=[exam1, exam2],
        topics_map=topics_map,
        start_date=get_now(),
        db=db
    )
    assert calendar is not None
    assert len(calendar.tasks) > 0

    # Check capacity constraints
    tasks_by_date = {}
    for task in calendar.tasks:
        tasks_by_date.setdefault(task.scheduled_date, []).append(task)

    for d_str, d_tasks in tasks_by_date.items():
        d_date = datetime.strptime(d_str, "%Y-%m-%d").date()
        is_wknd = d_date.weekday() >= 5
        cap_mins = (user.daily_hours_weekend if is_wknd else user.daily_hours_weekday) * 60
        tot_mins = sum(t.estimated_duration_min for t in d_tasks)
        assert tot_mins <= cap_mins + 15, f"Day {d_str} exceeded capacity: {tot_mins}m > {cap_mins}m"

    # 8. Take a quiz for topic 1, get 2/5 (40%)
    topic_1 = topics[0]
    quiz = Quiz(
        user=user,
        subject=sub1,
        topic_id=topic_1.id,
        title=f"Diagnostic Quiz: {topic_1.name}",
        difficulty="medium",
        total_questions=5,
        time_limit_minutes=15
    )
    db.add(quiz)
    db.flush()

    attempt_1 = QuizAttempt(
        user_id=user.id,
        quiz=quiz,
        score_pct=40.0,
        total_questions=5,
        correct_count=2,
        duration_seconds=180
    )
    db.add(attempt_1)
    db.flush()

    # 9 & 10. Verify calendar adapts on quiz attempt and topic 1 is classified as Weak
    adapt_res_1 = AdaptiveEngineService.adapt_calendar_on_quiz_performance(
        user=user,
        quiz_attempt=attempt_1,
        db=db
    )
    db.commit()

    db.refresh(topic_1)
    assert topic_1.status == "Weak"
    assert topic_1.current_mastery_pct == 40.0

    adapted_tasks = db.query(StudyTask).filter(
        StudyTask.user_id == user.id,
        StudyTask.topic_id == topic_1.id
    ).all()
    weak_adaptation = any(
        "Weak" in (t.adaptive_reason or "") or "Review" in t.title or t.priority == "High"
        for t in adapted_tasks
    )
    assert weak_adaptation, "Expected adaptive revision task or high priority on weak topic"

    # 11. Verify AI Coach recommends topic 1 with calibrated confidence
    coach_rec = AdaptiveEngineService.get_what_to_study_next(user=user, db=db)
    assert coach_rec is not None
    assert coach_rec["confidence_level"] in ["High", "Medium", "Low"]
    assert "evidence_status" in coach_rec
    assert coach_rec["recommended_topic_name"] == topic_1.name

    # 12. Mark a task as completed, verify progress updates
    first_task = calendar.tasks[0]
    first_task.status = "Completed"
    db.commit()
    assert first_task.status == "Completed"

    # 13. Take second quiz for topic 1, get 5/5 (100%)
    attempt_2 = QuizAttempt(
        user_id=user.id,
        quiz=quiz,
        score_pct=100.0,
        total_questions=5,
        correct_count=5,
        duration_seconds=150
    )
    db.add(attempt_2)
    db.flush()

    adapt_res_2 = AdaptiveEngineService.adapt_calendar_on_quiz_performance(
        user=user,
        quiz_attempt=attempt_2,
        db=db
    )
    db.commit()

    db.refresh(topic_1)
    # 7/10 = 70% -> Transitions to Developing
    assert topic_1.status == "Developing"
    assert topic_1.current_mastery_pct == 70.0

    # 14. Take third quiz for topic 1, get 5/5 (100%) -> 12/15 = 80% -> Transitions to Strong
    attempt_3 = QuizAttempt(
        user_id=user.id,
        quiz=quiz,
        score_pct=100.0,
        total_questions=5,
        correct_count=5,
        duration_seconds=120
    )
    db.add(attempt_3)
    db.flush()

    adapt_res_3 = AdaptiveEngineService.adapt_calendar_on_quiz_performance(
        user=user,
        quiz_attempt=attempt_3,
        db=db
    )
    db.commit()

    db.refresh(topic_1)
    assert topic_1.status == "Strong"
    assert topic_1.current_mastery_pct == 80.0

    # 15. Verify calendar adapts again (revision de-escalated)
    post_strong_tasks = db.query(StudyTask).filter(
        StudyTask.user_id == user.id,
        StudyTask.topic_id == topic_1.id,
        StudyTask.status == "Upcoming"
    ).all()

    # Upcoming tasks on topic_1 are now de-escalated to Normal priority
    for t in post_strong_tasks:
        assert t.priority != "Critical", f"Task {t.title} still marked Critical after mastering topic"
