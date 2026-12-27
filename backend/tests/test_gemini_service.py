import pytest
from app.services.gemini_service import GeminiAIService
from app.schemas.exam_notes import StructuredKnowledge

def test_gemini_service_structured_knowledge_and_three_tiers():
    chunks = [
        {
            "file_name": "AI_Unit1.docx",
            "page": 1,
            "section": "Definition of AI",
            "relevance_score": 45.0,
            "text": (
                "Artificial Intelligence (AI) is a branch of computer science by which we can create intelligent machines "
                "which can behave like a human, think like humans, and be able to make decisions. "
                "An intelligent agent perceives its environment through sensors and acts upon that environment using actuators."
            ),
            "excerpt": "Artificial Intelligence (AI) is a branch of computer science..."
        },
        {
            "file_name": "AI_Unit1.docx",
            "page": 2,
            "section": "Goals of AI",
            "relevance_score": 35.0,
            "text": (
                "The primary goals of Artificial Intelligence are: 1. Replicate human intelligence, 2. Solve knowledge-intensive tasks, "
                "3. Build an intelligent connection between perception and action. "
                "Rational agents act to achieve the best outcome or best expected outcome under uncertainty."
            ),
            "excerpt": "The primary goals of Artificial Intelligence are..."
        }
    ]

    # 1. Generate Structured Knowledge
    knowledge = GeminiAIService.generate_structured_knowledge(
        subject="Artificial Intelligence",
        topic="Definition of Artificial Intelligence",
        raw_topic="So, we can define AI as:",
        unit="Unit I",
        retrieved_chunks=chunks
    )

    assert isinstance(knowledge, StructuredKnowledge)
    assert knowledge.subject == "Artificial Intelligence"
    assert "Artificial Intelligence" in knowledge.topic
    assert len(knowledge.definitions) >= 1
    assert len(knowledge.two_mark_questions) >= 1
    assert len(knowledge.short_answers) >= 1
    assert len(knowledge.long_answers) >= 1

    # Verify provenance tracking
    for d in knowledge.definitions:
        assert d.source_status in ["SOURCE_VERIFIED", "AI_ENRICHED", "INFERRED"]
        assert len(d.definition.strip()) > 15

    for q in knowledge.two_mark_questions:
        assert len(q.question.strip()) > 5
        assert len(q.answer.strip()) > 10

    # 2. Progressive 3-Tier Rendering
    detailed_md = GeminiAIService.generateDetailedSummary(knowledge)
    exam_notes_md = GeminiAIService.generateExamNotes(knowledge)
    quick_md = GeminiAIService.generateQuickSummary(knowledge)

    # Verify Information Pyramid Hierarchy (Detailed > Exam Notes > Quick)
    assert len(detailed_md) > len(exam_notes_md), "Detailed must be longer and more comprehensive than Exam Notes"
    assert len(exam_notes_md) > len(quick_md), "Exam Notes must be longer and more comprehensive than Quick Recall"

    # Verify clean output - NO internal document extraction tags
    for text in [detailed_md, exam_notes_md, quick_md]:
        assert "--- Page" not in text
        assert "--- Document" not in text
        assert "Optimal:" not in text

def test_gemini_service_granular_methods():
    chunks = [
        {
            "file_name": "DBMS_Unit1.pdf",
            "page": 1,
            "section": "Database Architecture",
            "relevance_score": 30.0,
            "text": "The three-tier ANSI-SPARC database architecture divides the system into external, conceptual, and internal levels.",
            "excerpt": "The three-tier ANSI-SPARC..."
        }
    ]

    # Test definitions
    defs = GeminiAIService.generateDefinitions("DBMS", "Database Architecture", chunks)
    assert len(defs) >= 1
    assert any("architecture" in d.term.lower() or "dbms" in d.term.lower() for d in defs)

    # Test 2-mark questions
    two_m = GeminiAIService.generateTwoMarkQuestions("DBMS", "Database Architecture", chunks)
    assert len(two_m) >= 1
    assert len(two_m[0].answer) > 10

    # Test short answers
    short_ans = GeminiAIService.generateShortAnswers("DBMS", "Database Architecture", chunks)
    assert len(short_ans) >= 1

    # Test long answers
    long_ans = GeminiAIService.generateLongAnswers("DBMS", "Database Architecture", chunks)
    assert len(long_ans) >= 1

def test_gemini_service_quiz_and_flashcards():
    chunks = [
        {
            "file_name": "AI_Notes.docx",
            "page": 1,
            "section": "Agents",
            "relevance_score": 25.0,
            "text": (
                "An agent is anything that can be viewed as perceiving its environment through sensors and acting upon that environment through actuators. "
                "A rational agent is one that does the right thing, conceptually maximizing its performance measure."
            ),
            "excerpt": "An agent is anything that..."
        }
    ]

    # Quiz generation
    quiz_qs = GeminiAIService.generateQuiz(
        subject="Artificial Intelligence",
        topic="Intelligent Agents",
        chunks=chunks,
        count=3,
        difficulty="medium"
    )
    assert len(quiz_qs) >= 1
    for q in quiz_qs:
        assert len(q["options"]) == 4
        assert q["correct_answer"] in q["options"]
        assert len(q["explanation"]) > 10
        assert q["difficulty"] in ["easy", "medium", "hard"]

    # Flashcard generation
    cards = GeminiAIService.generateFlashcards(
        subject="Artificial Intelligence",
        topic="Intelligent Agents",
        chunks=chunks,
        count=4
    )
    assert len(cards) >= 1
    for c in cards:
        assert len(c["question"]) > 5
        assert len(c["answer"]) > 5
        assert c["card_type"] in ["qa", "fill_blank", "true_false", "formula"]

def test_gemini_service_study_coach():
    profile = {"daily_hours_weekday": 3.0, "daily_hours_weekend": 5.0, "target_exam_session": "Finals 2026"}
    priorities = [{"subject_name": "Artificial Intelligence", "days_remaining": 5, "priority_score": 85.0}]
    weak_topics = [{"topic_name": "Rational Agents", "mastery_pct": 35.0}]

    rec = GeminiAIService.generateStudyCoachRecommendation(
        student_profile=profile,
        subject_priorities=priorities,
        weak_topics=weak_topics
    )
    assert "title" in rec
    assert "primary_recommendation" in rec
    assert "factors" in rec
    assert len(rec["factors"]) >= 2
