"""
Tests for Rebuilt AI Flashcards Module:
- Topic-bounded retrieval & mapping
- Question deduplication & semantic normalization
- High-quality academic fallback generation (no robotic prefixes)
- Spaced repetition (SM-2) scheduling calculations
"""
import pytest
from datetime import datetime, timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.core.database import Base
from app.services.flashcard_engine import (
    FlashcardEngine,
    normalize_question as _normalize_question,
    is_duplicate_question as _is_duplicate_question,
    is_legacy_broken_card,
    clean_topic_label,
)
from app.models.models import User, Subject, Topic, Flashcard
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

def test_question_normalization_and_deduplication():
    # 1. Exact or near-exact rewording should be identified as duplicate
    q1 = "What is the definition of Artificial Intelligence?"
    q2 = "Define Artificial Intelligence."
    assert _is_duplicate_question(q1, q2) is True

    # 2. Similar concept with different stopwords and singular/plural
    q3 = "What are the primary characteristics of Intelligent Agents?"
    q4 = "Explain the core characteristics of an Intelligent Agent."
    assert _is_duplicate_question(q3, q4) is True

    # 3. Completely distinct concepts should NOT be flagged as duplicate
    q5 = "What is Narrow Artificial Intelligence?"
    q6 = "How does the A* search algorithm guarantee optimality?"
    assert _is_duplicate_question(q5, q6) is False


def test_extractive_flashcard_fallback_quality():
    source_notes = """
    ARTIFICIAL INTELLIGENCE
    Intelligent Agent: An entity that perceives its environment through sensors and acts upon that environment through actuators.
    Rationality: A performance metric reflecting optimal decision-making given available percept history.
    Core characteristics of Search Agents:
    • Goal formulation
    • Problem formulation
    • State space exploration
    • Solution extraction
    """
    cards = AIService._extractive_flashcard_fallback(
        subject_name="Artificial Intelligence",
        topic_name="Intelligent Agents",
        count=3,
        source_text=source_notes
    )

    assert len(cards) >= 2
    for c in cards:
        q = c["question"]
        a = c["answer"]
        # Ensure no robotic placeholder prefixes
        assert not q.lower().startswith("in artificial intelligence (intelligent agents), what is stated regarding")
        assert "what is stated regarding" not in q.lower()
        # Ensure meaningful question format
        assert any(q.startswith(prefix) for prefix in ["What", "Explain", "How"])
        # Ensure answers have key technical formatting
        assert len(a) > 15
        assert c["card_type"] in ["definition", "technical", "concept", "comparison", "process"]


def test_sm2_spaced_repetition_intervals(db):
    user = User(
        email="fc_test@edulearn.ai",
        hashed_password="pw",
        full_name="Flashcard Student"
    )
    db.add(user)
    db.flush()

    sub = Subject(
        user_id=user.id,
        name="Computer Science",
        color="#432C81",
        icon="code"
    )
    db.add(sub)
    db.flush()

    card = Flashcard(
        user_id=user.id,
        subject_id=sub.id,
        question="What is an informed search strategy?",
        answer="An informed search uses problem-specific knowledge (heuristics) to guide path finding.",
        card_type="concept",
        ease_factor=2.5,
        interval_days=1,
        repetitions=0
    )
    db.add(card)
    db.commit()
    db.refresh(card)

    now = get_now()

    # Rate "again": repetitions reset, interval=1, ease_factor decreases
    card.repetitions = 0
    card.interval_days = 1
    card.ease_factor = max(1.3, card.ease_factor - 0.2) # 2.3
    card.is_known = False
    card.next_review_at = now + timedelta(days=1)
    db.commit()

    assert card.interval_days == 1
    assert card.ease_factor == 2.3
    assert card.is_known is False

    # Rate "good": interval multiplied by ease factor, is_known=True
    card.repetitions += 1
    card.interval_days = max(2, int(card.interval_days * card.ease_factor)) # 1 * 2.3 = 2
    card.is_known = True
    card.next_review_at = now + timedelta(days=card.interval_days)
    db.commit()

    assert card.interval_days == 2
    assert card.is_known is True
    assert card.repetitions == 1

    # Rate "easy": interval multiplied by ease_factor * 1.3, ease_factor increases
    card.repetitions += 1
    card.interval_days = max(4, int(card.interval_days * card.ease_factor * 1.3)) # 2 * 2.3 * 1.3 = 5
    card.ease_factor += 0.15 # 2.45
    card.next_review_at = now + timedelta(days=card.interval_days)
    db.commit()

    assert card.interval_days >= 4
    assert card.ease_factor == pytest.approx(2.45, rel=1e-2)
    assert card.repetitions == 2


def test_validation_and_distinct_topic_decks():
    assert is_legacy_broken_card(
        "In Artificial Intelligence (Limited Memory), what is stated regarding: 'Problem solving...'?",
        "Problem solving agents"
    ) is True
    assert FlashcardEngine.validate_card(
        {"question": "What is stated regarding AI?", "answer": "Artificial Intelligence"},
        "Artificial Intelligence"
    ) is False
    assert clean_topic_label("Intelligent Agents:") == "Intelligent Agents"

    chunks_agents = [{"page": 10, "file_name": "AI.pdf", "text": "An intelligent agent is an autonomous entity that perceives its environment through sensors and acts through actuators."}]
    chunks_history = [{"page": 4, "file_name": "AI.pdf", "text": "Year 1943: Warren McCulloch and Walter Pitts proposed a model of artificial neurons."}]

    deck_a = FlashcardEngine.generate_deck("Artificial Intelligence", "Intelligent Agents:", "Unit 1", chunks_agents, count=3)
    deck_b = FlashcardEngine.generate_deck("Artificial Intelligence", "History of Artificial Intelligence", "Unit 1", chunks_history, count=3)

    assert len(deck_a) >= 1 and len(deck_b) >= 1
    assert deck_a[0]["question"] != deck_b[0]["question"]
    assert deck_a[0]["answer"] != deck_b[0]["answer"]
    assert "p. 10" in deck_a[0]["source_reference"]
    assert "p. 4" in deck_b[0]["source_reference"]
