import pytest
from datetime import datetime, timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.core.database import Base
from app.models.models import User, Subject, Exam, Topic, Flashcard
from app.utils.date_utils import calculate_days_remaining, get_today_str, get_now, parse_date
from app.services.document_parser import DocumentParserService
from app.services.ai_service import AIService

@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    yield session
    session.close()

def test_user_study_capacity_persistence(db):
    """Verifies that persistent study capacity fields exist and are stored."""
    user = User(
        email="capacity@test.com",
        hashed_password="hash",
        full_name="Capacity Tester",
        daily_hours_weekday=2.5,
        daily_hours_weekend=4.0,
        preferred_session_duration_min=45,
        break_duration_min=10
    )
    db.add(user)
    db.commit()

    loaded = db.query(User).filter(User.email == "capacity@test.com").first()
    assert loaded.daily_hours_weekday == 2.5
    assert loaded.daily_hours_weekend == 4.0
    assert loaded.preferred_session_duration_min == 45
    assert loaded.break_duration_min == 10

def test_topic_hierarchy_and_unassessed_defaults(db):
    """Verifies Topic model supports unit_name, subtopics, and defaults to Not Assessed without 0% fake mastery."""
    user = User(email="topic@test.com", hashed_password="pw", full_name="Student")
    sub = Subject(user=user, name="Data Structures")
    db.add_all([user, sub])
    db.flush()

    topic = Topic(
        user=user,
        subject=sub,
        unit_name="Unit 1: Linear Structures",
        name="Linked Lists",
        subtopics=["Singly Linked Lists", "Doubly Linked Lists"],
        status="Not Assessed",
        current_mastery_pct=None
    )
    db.add(topic)
    db.commit()

    loaded = db.query(Topic).filter(Topic.name == "Linked Lists").first()
    assert loaded.unit_name == "Unit 1: Linear Structures"
    assert loaded.subtopics == ["Singly Linked Lists", "Doubly Linked Lists"]
    assert loaded.status == "Not Assessed"
    assert loaded.current_mastery_pct is None

def test_flashcard_review_dates(db):
    """Verifies Flashcard model includes last_reviewed_at and next_review_at."""
    user = User(email="fc@test.com", hashed_password="pw", full_name="Student")
    sub = Subject(user=user, name="Physics")
    db.add_all([user, sub])
    db.flush()

    now = get_now()
    next_rev = now + timedelta(days=3)
    card = Flashcard(
        user=user,
        subject=sub,
        question="What is Newton's second law?",
        answer="F = ma",
        last_reviewed_at=now,
        next_review_at=next_rev
    )
    db.add(card)
    db.commit()

    loaded = db.query(Flashcard).first()
    assert loaded.last_reviewed_at is not None
    assert loaded.next_review_at is not None

def test_date_utils_dynamic_countdown():
    """Verifies centralized dynamic date calculations."""
    today = get_now()
    in_5_days = today + timedelta(days=5)
    in_past = today - timedelta(days=2)

    assert calculate_days_remaining(in_5_days) == 5
    assert calculate_days_remaining(in_past) == 0
    assert len(get_today_str()) == 10  # YYYY-MM-DD

def test_no_hardcoded_educational_fallbacks():
    """Verifies AIService.parse_timetable does NOT return fake DBMS/AI fallbacks on empty or unrelated text."""
    result = AIService.parse_timetable("")
    assert result == []

    result2 = AIService.parse_timetable("Random grocery list:\nMilk\nBread\nEggs")
    # Must not contain DBMS or AI
    sub_names = [item["subject_name"].lower() for item in result2]
    assert "dbms" not in sub_names
    assert "artificial intelligence" not in sub_names

def test_syllabus_hierarchy_extraction():
    """Verifies DocumentParserService extracts Units -> Topics -> Subtopics without fake placeholders."""
    sample_text = """
    UNIT 1: DATABASE CONCEPTS
    Introduction to DBMS
    * What is a database
    * File systems vs DBMS
    Database Architecture
    * Two-tier architecture
    * Three-tier architecture
    """
    sample_headings = [
        {"title": "UNIT 1: DATABASE CONCEPTS", "page": 1, "level": 1},
        {"title": "Introduction to DBMS", "page": 1, "level": 2},
        {"title": "Database Architecture", "page": 2, "level": 2},
    ]

    topics = DocumentParserService.extract_syllabus_hierarchy(sample_text, sample_headings)
    assert len(topics) >= 2
    t_names = [t["name"] for t in topics]
    assert "Introduction to DBMS" in t_names
    assert "Database Architecture" in t_names
    # Check that generic placeholders are NOT present
    assert "Core Fundamentals & Architecture" not in t_names

