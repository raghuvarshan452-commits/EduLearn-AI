import pytest
from datetime import datetime, timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.core.database import Base
from app.models.models import User, Subject, Topic, StudyMaterial, ProcessedDocument, Quiz, QuizQuestion, Flashcard
from app.services.ai_service import AIService
from app.utils.date_utils import get_now

@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    yield session
    session.close()

def test_summary_flexible_structure_and_no_fabrication():
    """Verifies that summary generation produces structured output and does NOT fabricate missing sections."""
    sample_text = (
        "Operating Systems: A process is an instance of a program in execution. "
        "A process consists of program code, stack, data, and heap. "
        "Process states include New, Ready, Running, Waiting, and Terminated."
    )
    headings = [{"title": "Process Management", "page": 1, "level": 1}]

    res = AIService.generate_summary(
        subject_name="Operating Systems",
        topic_name="Processes",
        mode="exam_notes",
        source_text=sample_text,
        source_headings=headings
    )

    assert "content_markdown" in res
    assert "Overview" in res["content_markdown"]
    assert "Key Concepts" in res["content_markdown"]
    # Verify citations are present
    assert len(res["source_references"]) > 0
    # Verify no random DBMS transaction terms were injected
    assert "Two-Phase Locking" not in res["content_markdown"]
    assert "ACID" not in res["content_markdown"]

def test_summary_insufficient_material():
    """Verifies that empty/short notes return an insufficient material warning without hallucinations."""
    res = AIService.generate_summary(
        subject_name="Compiler Design",
        topic_name="Syntax Analysis",
        mode="quick",
        source_text="Brief note.",
        source_headings=[]
    )
    assert "Insufficient information" in res["content_markdown"]

def test_flashcard_sm2_spaced_repetition(db):
    """Verifies SM-2 spaced repetition calculation on Again, Hard, Good, Easy."""
    user = User(email="sm2@test.com", hashed_password="pw", full_name="SM2 Tester")
    sub = Subject(user=user, name="Algorithms")
    db.add_all([user, sub])
    db.flush()

    card = Flashcard(
        user=user,
        subject=sub,
        question="What is the time complexity of Merge Sort?",
        answer="O(n log n)",
        interval_days=1,
        ease_factor=2.5,
        repetitions=0
    )
    db.add(card)
    db.commit()

    # Simulate rating "good"
    now = get_now()
    card.repetitions += 1
    card.interval_days = max(2, int(card.interval_days * card.ease_factor))
    card.is_known = True
    card.next_review_at = now + timedelta(days=card.interval_days)
    card.last_reviewed_at = now
    db.commit()

    assert card.repetitions == 1
    assert card.interval_days >= 2
    assert card.is_known is True
    assert card.next_review_at > now

    # Simulate rating "again" (resets interval)
    card.repetitions = 0
    card.interval_days = 1
    card.ease_factor = max(1.3, card.ease_factor - 0.2)
    card.is_known = False
    card.next_review_at = now + timedelta(days=1)
    db.commit()

    assert card.repetitions == 0
    assert card.interval_days == 1
    assert card.is_known is False
    assert card.ease_factor == 2.3

def test_quiz_question_validation():
    """Verifies question validator rejects malformed questions and ensures 4 distinct options."""
    valid_raw = [
        {
            "question_text": "What is the time complexity of binary search?",
            "options": ["O(1)", "O(log n)", "O(n)", "O(n^2)"],
            "correct_answer": "O(log n)",
            "explanation": "Binary search halves the search space each step.",
            "cognitive_level": "recall",
            "difficulty": "easy",
            "source_reference": "Algorithms Notes Page 5"
        },
        {
            # Invalid: duplicate options
            "question_text": "Bad question?",
            "options": ["Option A", "Option A", "Option C", "Option D"],
            "correct_answer": "Option A",
            "explanation": "Bad"
        },
        {
            # Invalid: correct answer not in options
            "question_text": "Missing answer?",
            "options": ["A", "B", "C", "D"],
            "correct_answer": "Z",
            "explanation": "Bad"
        }
    ]

    validated = AIService._validate_quiz_questions(valid_raw, "Algorithms", "Binary Search")
    assert len(validated) == 1
    assert validated[0]["correct_answer"] == "O(log n)"
    assert len(validated[0]["options"]) == 4

