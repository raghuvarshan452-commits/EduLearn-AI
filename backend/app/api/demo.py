import hmac
import os
from datetime import datetime, timedelta
from app.core.time_utils import utc_now_naive
from typing import Optional
from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.database import get_db
from app.core.security import get_password_hash, create_access_token
from app.models.models import (
    User, Subject, Exam, Topic, TopicPerformance, StudyMaterial, ProcessedDocument,
    Summary, Flashcard, Quiz, QuizQuestion, QuizAttempt, QuizResponse, StudyCalendar, StudyTask,
    AIRecommendation, CalendarAudit
)
from app.schemas.auth import Token, UserResponse
from app.services.ai_service import AIService
from app.services.adaptive_engine import AdaptiveEngineService

router = APIRouter(prefix="/demo", tags=["Demo Scenario Simulation"])

def _authorize_demo_seed(x_demo_seed_key: Optional[str] = Header(default=None, alias="X-Demo-Seed-Key")) -> None:
    """
    Restricts demo seeding strictly to explicitly enabled non-production environments
    with a valid authorization secret.
    """
    if (settings.ENVIRONMENT or "").strip().lower() == "production":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Demo seeding is disabled in production environments.",
        )
    if not settings.ENABLE_DEMO_SEED:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Demo seeding is disabled. Set ENABLE_DEMO_SEED=true and configure DEMO_SEED_SECRET in development.",
        )
    if not settings.DEMO_SEED_SECRET:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="DEMO_SEED_SECRET is not configured. Demo seeding requires an explicit development secret.",
        )
    if not x_demo_seed_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing X-Demo-Seed-Key authorization header.",
        )
    if not hmac.compare_digest(x_demo_seed_key, settings.DEMO_SEED_SECRET):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid X-Demo-Seed-Key authorization header.",
        )


@router.post("/seed", response_model=Token)
def seed_demo_data(
    db: Session = Depends(get_db),
    _: None = Depends(_authorize_demo_seed),
):
    """
    Seeds the complete demo dataset representing the exact master prompt scenario:
    - Student account (student@edufusion.ai)
    - 4 Upcoming Exams: DBMS (in 3 days), AI (in 6 days), OS (in 10 days), CN (in 13 days)
    - DBMS uploaded materials and extracted topics: Transactions, Normalization, SQL, Indexing
    - Summaries in 4 modes (Quick, Exam Notes, Detailed, Topic)
    - Bloom's Taxonomy Flashcard deck
    - Adaptive Quizzes
    - Initial Study Calendar generated
    """
    email = "student@edufusion.ai"
    user = db.query(User).filter(User.email == email).first()
    if not user:
        user = User(
            email=email,
            hashed_password=get_password_hash("password123"),
            full_name="Alex Mercer (Engineering Student)",
            daily_hours_weekday=3.0,
            daily_hours_weekend=5.0,
            target_exam_session="Fall Semester Finals 2026",
            is_onboarded=True,
            education_level="college",
            education_level_configured_at=utc_now_naive(),
        )
        db.add(user)
        db.flush()
    else:
        # Clear existing user data to reset demo cleanly
        db.query(CalendarAudit).filter(CalendarAudit.user_id == user.id).delete()
        db.query(AIRecommendation).filter(AIRecommendation.user_id == user.id).delete()
        db.query(StudyTask).filter(StudyTask.user_id == user.id).delete()
        db.query(StudyCalendar).filter(StudyCalendar.user_id == user.id).delete()
        db.query(QuizResponse).filter(QuizResponse.attempt.has(user_id=user.id)).delete()
        db.query(QuizAttempt).filter(QuizAttempt.user_id == user.id).delete()
        db.query(QuizQuestion).filter(QuizQuestion.quiz.has(user_id=user.id)).delete()
        db.query(Quiz).filter(Quiz.user_id == user.id).delete()
        db.query(Flashcard).filter(Flashcard.user_id == user.id).delete()
        db.query(Summary).filter(Summary.user_id == user.id).delete()
        db.query(TopicPerformance).filter(TopicPerformance.user_id == user.id).delete()
        db.query(Topic).filter(Topic.user_id == user.id).delete()
        db.query(ProcessedDocument).filter(ProcessedDocument.material.has(user_id=user.id)).delete()
        db.query(StudyMaterial).filter(StudyMaterial.user_id == user.id).delete()
        db.query(Exam).filter(Exam.user_id == user.id).delete()
        db.query(Subject).filter(Subject.user_id == user.id).delete()
        user.is_onboarded = True
        db.flush()

    now = utc_now_naive()

    # 1. Create 4 Subjects & Exams
    subjects_spec = [
        ("Database Management Systems", "CS301", "#3b82f6", "database", 3, 14.0),
        ("Artificial Intelligence", "CS302", "#8b5cf6", "cpu", 6, 12.0),
        ("Operating Systems", "CS303", "#ec4899", "server", 10, 16.0),
        ("Computer Networks", "CS304", "#10b981", "network", 13, 15.0),
    ]

    subject_entities = []
    exam_entities = []
    for name, code, color, icon, days_offset, workload in subjects_spec:
        s = Subject(
            user_id=user.id,
            name=name,
            code=code,
            color=color,
            icon=icon,
            syllabus_workload_estimate=workload,
            target_grade="A"
        )
        db.add(s)
        db.flush()
        subject_entities.append(s)

        exam_dt = now + timedelta(days=days_offset)
        ex = Exam(
            user_id=user.id,
            subject_id=s.id,
            exam_date=exam_dt,
            exam_order=days_offset,
            prep_days=days_offset,
            priority_score=90.0 if days_offset <= 3 else (75.0 if days_offset <= 6 else 50.0),
            status="scheduled",
            notes=f"Main semester examination for {name}"
        )
        db.add(ex)
        exam_entities.append(ex)

    db.flush()

    # 2. Add Topics for DBMS
    dbms_sub = subject_entities[0]
    dbms_topics_data = [
        ("Transactions & Concurrency Control", 3.5, 4, 42.0, "Weak"),
        ("Normalization & Normal Forms", 3.0, 3, 78.0, "Strong"),
        ("SQL & Relational Algebra", 2.5, 2, 86.0, "Strong"),
        ("Indexing & B+ Trees", 3.0, 4, 55.0, "Moderate"),
    ]
    created_topics = []
    for t_name, est_h, diff, mastery, stat in dbms_topics_data:
        top = Topic(
            user_id=user.id,
            subject_id=dbms_sub.id,
            name=t_name,
            estimated_hours=est_h,
            difficulty_rating=diff,
            current_mastery_pct=mastery,
            status=stat,
            total_questions_attempted=10 if stat != "Weak" else 5,
            total_correct=8 if stat == "Strong" else (5 if stat == "Moderate" else 2),
            last_assessed_at=now - timedelta(hours=2)
        )
        db.add(top)
        db.flush()
        created_topics.append(top)

        # Add TopicPerformance
        tp = TopicPerformance(
            user_id=user.id,
            subject_id=dbms_sub.id,
            topic_id=top.id,
            accuracy_pct=mastery,
            total_attempts=2,
            classification=stat,
            last_attempt_at=now - timedelta(hours=2)
        )
        db.add(tp)

    # 3. Add AI, OS, CN Topics
    for sub in subject_entities[1:]:
        t1 = Topic(user_id=user.id, subject_id=sub.id, name=f"{sub.name} Core Architecture", estimated_hours=3.0, current_mastery_pct=70.0, status="Moderate")
        t2 = Topic(user_id=user.id, subject_id=sub.id, name=f"{sub.name} Advanced Protocols", estimated_hours=4.0, current_mastery_pct=60.0, status="Moderate")
        db.add_all([t1, t2])

    db.flush()

    # 4. Upload Demo DBMS Material
    doc_text = """
    DATABASE MANAGEMENT SYSTEMS: TRANSACTIONS AND CONCURRENCY CONTROL
    Chapter 3: ACID Properties and Concurrency Control
    Section 3.1: Transaction Processing
    A transaction is a logical unit of work that contains one or more SQL operations.
    ACID Properties:
    - Atomicity: All or nothing execution. If any operation fails, the transaction is rolled back.
    - Consistency: Preserves all database integrity constraints from state S1 to S2.
    - Isolation: Concurrent transactions do not expose intermediate states.
    - Durability: Committed updates survive power and hardware crashes using Write-Ahead Logging (WAL).
    Section 3.3: Concurrency Anomalies
    - Dirty Read: Reading uncommitted data modified by another transaction.
    - Non-Repeatable Read: Re-reading data yields different values.
    - Phantom Read: Re-running queries yields new inserted tuples.
    Section 3.5: Two-Phase Locking (2PL)
    Strict 2PL prevents Cascading Aborts by holding all exclusive locks until commit or abort.
    Conflict serializability is verified using an Acyclic Precedence Graph.
    """
    mat = StudyMaterial(
        user_id=user.id,
        subject_id=dbms_sub.id,
        file_name="DBMS_Unit3_Transactions_and_Indexing.pdf",
        file_type="pdf",
        file_path="uploads/demo_dbms.pdf",
        file_size=1024 * 512,
        extracted_text_status="completed"
    )
    db.add(mat)
    db.flush()

    proc_doc = ProcessedDocument(
        material_id=mat.id,
        extracted_text=doc_text,
        structured_headings=[
            {"title": "Chapter 3: ACID Properties and Concurrency Control", "page": 1, "level": 1},
            {"title": "Section 3.1: Transaction Processing", "page": 12, "level": 2},
            {"title": "Section 3.3: Concurrency Anomalies", "page": 16, "level": 2},
            {"title": "Section 3.5: Two-Phase Locking (2PL)", "page": 20, "level": 2}
        ],
        topics_detected=[{"name": "Transactions", "estimated_hours": 3.0}],
        page_count=24,
        metadata_json={"source": "University Syllabus", "semester": 5}
    )
    db.add(proc_doc)

    # 5. Add Summaries in all 4 modes
    for mode in ["quick", "exam_notes", "detailed", "topic"]:
        sum_data = AIService.generate_summary(
            subject_name=dbms_sub.name,
            topic_name="Transactions & Concurrency Control",
            mode=mode,
            source_text=doc_text,
            source_headings=proc_doc.structured_headings
        )
        s_obj = Summary(
            user_id=user.id,
            subject_id=dbms_sub.id,
            topic_id=created_topics[0].id,
            mode=mode,
            title=sum_data["title"],
            content_markdown=sum_data["content_markdown"],
            key_definitions=sum_data["key_definitions"],
            formulas=sum_data["formulas"],
            source_references=sum_data["source_references"]
        )
        db.add(s_obj)

    # 6. Add Flashcards
    fc_items = AIService.generate_flashcards(
        subject_name=dbms_sub.name,
        topic_name="Transactions & Concurrency Control",
        count=6,
        source_text=doc_text
    )
    for c in fc_items:
        fc = Flashcard(
            user_id=user.id,
            subject_id=dbms_sub.id,
            topic_id=created_topics[0].id,
            question=c["question"],
            answer=c["answer"],
            card_type=c["card_type"],
            cognitive_level=c["cognitive_level"],
            difficulty=c["difficulty"],
            source_reference=c["source_reference"]
        )
        db.add(fc)

    # 7. Add Grounded Quiz and Attempt with 42% Score
    q_items = AIService.generate_quiz_questions(
        subject_name=dbms_sub.name,
        topic_name="Transactions",
        num_questions=5,
        difficulty="medium",
        source_text=doc_text
    )
    quiz = Quiz(
        user_id=user.id,
        subject_id=dbms_sub.id,
        topic_id=created_topics[0].id,
        title="DBMS: Transactions Mastery Quiz",
        description="Grounded exam simulation quiz on ACID and Concurrency.",
        difficulty="medium",
        total_questions=5,
        time_limit_minutes=10
    )
    db.add(quiz)
    db.flush()

    for qi in q_items:
        q_quest = QuizQuestion(
            quiz_id=quiz.id,
            question_text=qi["question_text"],
            question_type="mcq",
            options=qi["options"],
            correct_answer=qi["correct_answer"],
            explanation=qi["explanation"],
            cognitive_level=qi["cognitive_level"],
            difficulty=qi["difficulty"],
            topic_name="Transactions",
            source_reference=qi["source_reference"]
        )
        db.add(q_quest)

    # Add initial quiz attempt showing 42% on Transactions
    attempt = QuizAttempt(
        user_id=user.id,
        quiz_id=quiz.id,
        score_pct=42.0,
        total_questions=5,
        correct_count=2,
        duration_seconds=210,
        completed_at=now - timedelta(hours=3)
    )
    db.add(attempt)

    # 8. Generate Calendar and AI Recommendation
    topics_map = {s.id: db.query(Topic).filter(Topic.subject_id == s.id).all() for s in subject_entities}
    AdaptiveEngineService.generate_initial_calendar(
        user=user,
        subjects=subject_entities,
        exams=exam_entities,
        topics_map=topics_map,
        start_date=now,
        db=db
    )

    # Trigger adaptive reschedule to reflect the 42% score on Transactions
    AdaptiveEngineService.adapt_calendar_on_quiz_performance(
        user=user,
        quiz_attempt=attempt,
        db=db
    )

    db.commit()
    token = create_access_token(user.id)
    return Token(access_token=token, token_type="bearer", user=UserResponse.from_orm(user))
