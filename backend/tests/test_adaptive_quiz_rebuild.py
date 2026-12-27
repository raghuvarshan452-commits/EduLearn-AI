"""
Tests for Rebuilt Adaptive Quizzes & Mastery Module.
"""
from app.services.quiz_engine import QuizEngine, is_legacy_broken_quiz_question
from app.api.quizzes import _is_answer_correct
from app.schemas.quiz import QuizQuestionPublicSchema


def test_rejects_legacy_broken_quiz_questions():
    assert is_legacy_broken_quiz_question(
        "Fill in the blank according to the AI material: '______ are the applications of AI'",
        ["What", "Non-What", "Pre-What", "Sub-What"],
    ) is True

    assert QuizEngine.validate_question({
        "question_text": "Fill in the blank according to the AI material: 'Sensors ______ actuators'",
        "question_type": "mcq",
        "options": ["and", "Non-and", "Pre-and", "Sub-and"],
        "correct_answer": "and",
        "explanation": "From notes.",
    }, "Intelligent Agents") is None


def test_quiz_engine_goals_and_difficulty_variation():
    chunks = [{
        "page": 2,
        "file_name": "AI_Unit_1.docx",
        "text": (
            "Goals of Artificial Intelligence\n"
            "Following are the main goals of Artificial Intelligence:\n"
            "Replicate human intelligence\n"
            "Solve Knowledge-intensive tasks\n"
            "An intelligent connection of perception and action\n"
            "Intelligent Agent: An autonomous entity that perceives its environment through sensors and acts through actuators."
        ),
    }]

    easy_qs = QuizEngine.generate_quiz("Artificial Intelligence", "Goals of Artificial Intelligence", chunks, num_questions=4, difficulty="easy", question_format="mixed")
    hard_qs = QuizEngine.generate_quiz("Artificial Intelligence", "Goals of Artificial Intelligence", chunks, num_questions=4, difficulty="hard", question_format="mixed")

    assert len(easy_qs) >= 2
    assert len(hard_qs) >= 2
    assert easy_qs[0]["question_text"] != hard_qs[0]["question_text"]

    for q in easy_qs + hard_qs:
        assert not is_legacy_broken_quiz_question(q["question_text"], q["options"])
        assert "p. 2" in q["source_reference"]
        assert q["explanation"]


def test_multiple_correct_and_public_schema_hides_answers():
    assert _is_answer_correct("mcq", "Replicate human intelligence", "Replicate human intelligence") is True
    assert _is_answer_correct("mcq", "Wrong option", "Replicate human intelligence") is False
    assert _is_answer_correct("multiple_correct", "Goal B || Goal A", "Goal A || Goal B") is True
    assert _is_answer_correct("multiple_correct", "Goal A", "Goal A || Goal B") is False

    pub = QuizQuestionPublicSchema(
        id=1,
        question_text="What is an intelligent agent?",
        question_type="mcq",
        options=["A", "B", "C", "D"],
    )
    dumped = pub.model_dump()
    assert "correct_answer" not in dumped
    assert "explanation" not in dumped


def test_submit_quiz_attempt_partial_and_duplicate_guard():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool
    from app.core.database import Base
    from app.models.models import User, Subject, Topic, Quiz, QuizQuestion, QuizAttempt
    from app.api.quizzes import submit_quiz_attempt
    from app.schemas.quiz import QuizAttemptSubmit, QuestionAnswerSubmission

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = TestingSession()

    try:
        user = User(email="quiz_test@example.com", full_name="Quiz Tester", hashed_password="x")
        db.add(user)
        db.flush()

        subject = Subject(user_id=user.id, name="Artificial Intelligence")
        db.add(subject)
        db.flush()

        topic = Topic(user_id=user.id, subject_id=subject.id, name="Intelligent Agents", status="Not Assessed")
        db.add(topic)
        db.flush()

        quiz = Quiz(
            user_id=user.id,
            subject_id=subject.id,
            topic_id=topic.id,
            title="AI Unit 1 Quiz",
            difficulty="medium",
            total_questions=3,
            time_limit_minutes=10,
        )
        db.add(quiz)
        db.flush()

        q1 = QuizQuestion(
            quiz_id=quiz.id,
            question_text="What perceives its environment through sensors?",
            question_type="mcq",
            options=["Agent", "Compiler", "Router", "Database"],
            correct_answer="Agent",
            explanation="An intelligent agent perceives through sensors.",
            topic_name="Intelligent Agents",
        )
        q2 = QuizQuestion(
            quiz_id=quiz.id,
            question_text="Select all components of an agent.",
            question_type="multiple_correct",
            options=["Sensors", "Actuators", "Printers", "Disks"],
            correct_answer="Sensors || Actuators",
            explanation="Agents use sensors and actuators.",
            topic_name="Intelligent Agents",
        )
        q3 = QuizQuestion(
            quiz_id=quiz.id,
            question_text="True or False: An agent acts through actuators.",
            question_type="true_false",
            options=["True", "False"],
            correct_answer="True",
            explanation="True.",
            topic_name="Intelligent Agents",
        )
        db.add_all([q1, q2, q3])
        db.commit()

        # Partial submission: 2 answered (both correct), 1 unanswered
        payload = QuizAttemptSubmit(
            quiz_id=quiz.id,
            duration_seconds=32,
            responses=[
                QuestionAnswerSubmission(question_id=q1.id, selected_answer="Agent", time_spent_seconds=10),
                QuestionAnswerSubmission(question_id=q2.id, selected_answer="Actuators || Sensors", time_spent_seconds=12),
                QuestionAnswerSubmission(question_id=q3.id, selected_answer="", time_spent_seconds=10),
            ],
        )

        res1 = submit_quiz_attempt(attempt_in=payload, current_user=user, db=db)
        assert res1.correct_count == 2
        assert res1.total_questions == 3
        assert res1.score_pct == 66.7
        assert res1.learning_insights["answered_count"] == 2
        assert res1.learning_insights["unanswered_count"] == 1
        assert len(res1.question_results) == 3

        # Duplicate submission with identical payload within 10s must return existing attempt
        res2 = submit_quiz_attempt(attempt_in=payload, current_user=user, db=db)
        assert res2.id == res1.id
        assert db.query(QuizAttempt).filter(QuizAttempt.quiz_id == quiz.id).count() == 1
    finally:
        db.close()
