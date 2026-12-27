import pytest
from app.services.document_parser import DocumentParserService
from app.services.exam_note_generator import ExamNoteGeneratorService
from app.schemas.exam_notes import StructuredKnowledge


class MockProcessedDoc:
    def __init__(self, text, headings):
        self.extracted_text = text
        self.structured_headings = headings


class MockMaterial:
    def __init__(self, name, text, headings):
        self.file_name = name
        self.processed_doc = MockProcessedDoc(text, headings)


def test_topic_normalization():
    """Verify conversational and syllabus prefixes are cleaned while preserving acronyms."""
    assert DocumentParserService.normalize_topic_name("So, we can define AI as:") == "Definition of Artificial Intelligence"
    assert DocumentParserService.normalize_topic_name("1.1 What is AI?") == "Definition of Artificial Intelligence"
    assert DocumentParserService.normalize_topic_name("Chapter 1: Database Architecture - Levels of Abstraction:") == "Database Architecture - Levels of Abstraction"
    assert DocumentParserService.normalize_topic_name("Define Intelligent Agents:") == "Intelligent Agents"


def test_topic_bounded_chunk_retrieval():
    """Verify chunk retrieval excludes unrelated modules (e.g. Optimal search) when querying AI definition."""
    doc_text = (
        "UNIT I INTELLIGENT AGENTS\n\n"
        "Introduction to AI Possible questions\n\n"
        "Define Artificial Intelligence (AI). Explain the techniques of AI. (13) (APRIL / MAY 2021)\n\n"
        "Artificial Intelligence is composed of two words Artificial and Intelligence, where Artificial defines man-made and intelligence defines thinking power.\n\n"
        "So, we can define AI as:\n\n"
        "It is a branch of computer science by which we can create intelligent machines which can behave like a human, think like humans, and able to make decisions.\n\n"
        "Goals of Artificial Intelligence\n\n"
        "Replicate human intelligence and solve knowledge-intensive tasks.\n\n"
        "CHAPTER 4: Search Algorithms and Problem Solving\n\n"
        "Optimal: In an optimal search algorithm, finding the least cost path is guaranteed under admissible heuristics."
    )

    headings = [
        {"title": "UNIT I INTELLIGENT AGENTS", "page": 1, "level": 1},
        {"title": "So, we can define AI as:", "page": 1, "level": 1},
        {"title": "CHAPTER 4: Search Algorithms and Problem Solving", "page": 2, "level": 1}
    ]

    materials = [MockMaterial("AI_Lecture_Notes.docx", doc_text, headings)]

    chunks = DocumentParserService.retrieve_topic_chunks(
        materials=materials,
        topic_name="So, we can define AI as:",
        unit_name="UNIT I INTELLIGENT AGENTS"
    )

    assert len(chunks) > 0
    # Verify no chunk belongs to the distant Search Algorithms / Optimal section
    for c in chunks:
        assert "Optimal:" not in c["section"]
        assert "Search Algorithms" not in c["section"]
        assert "least cost path" not in c["text"].lower()

    # Verify AI definition was captured
    combined = " ".join([c["text"] for c in chunks])
    assert "branch of computer science" in combined.lower()


def test_exam_note_generator_all_tiers():
    """Verify progressive 3-tier compression and quality requirements."""
    retrieved_chunks = [
        {
            "file_name": "AI_Notes.docx",
            "page": 1,
            "section": "So, we can define AI as:",
            "relevance_score": 30.0,
            "text": "Artificial Intelligence is a branch of computer science by which we can create intelligent machines which can behave like humans.",
            "excerpt": "Artificial Intelligence is a branch of computer science..."
        }
    ]

    result = ExamNoteGeneratorService.generate_all_tiers(
        subject_name="Artificial Intelligence",
        topic_name="So, we can define AI as:",
        unit_name="UNIT I INTELLIGENT AGENTS",
        retrieved_chunks=retrieved_chunks
    )

    assert "structured_data" in result
    assert "detailed" in result
    assert "exam_notes" in result
    assert "quick" in result

    detailed_text = result["detailed"]["content_markdown"]
    exam_notes_text = result["exam_notes"]["content_markdown"]
    quick_text = result["quick"]["content_markdown"]

    d_words = len(detailed_text.split())
    e_words = len(exam_notes_text.split())
    q_words = len(quick_text.split())

    # Verify compression pyramid: Detailed > Exam Notes > Quick
    assert d_words > e_words > q_words

    # Verify zero raw extraction tags
    for tier_name, tier_data in [("detailed", detailed_text), ("exam_notes", exam_notes_text), ("quick", quick_text)]:
        assert "--- Document:" not in tier_data
        assert "--- Page" not in tier_data

    # Verify key exam sections exist in Detailed
    assert "## 2. Important Definitions" in detailed_text
    assert "## 3. 2-Mark Questions" in detailed_text
    assert "## 4. Short Answers" in detailed_text
    assert "## 5. Long Answers" in detailed_text

    # Verify Quick has rapid recall format
    assert "## 1. Rapid Recall Definitions" in quick_text
    assert "## 2. Core Architecture & Workflow" in quick_text

