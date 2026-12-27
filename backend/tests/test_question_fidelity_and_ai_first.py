"""
Part 7 & Part 8 Automated Test Suites:
  - Question Fidelity Validation (strict non-paraphrasing, exact words/numbers/variables/math/Tamil/options/pages)
  - AI-First Answer Generation (Case A -> AI_ENRICHED, Case B -> AI_GENERATED_WITH_GUIDE_SUPPORT, Case C -> AI_GENERATED)
  - Publisher metadata stripping & validation rejection
"""
import json
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base
from app.services.gemini_service import GeminiAIService
from app.services.question_formatter import (
    format_options_faithfully,
    format_textbook_question,
    validate_question_fidelity,
)
from app.services.school_answer_intelligence_service import (
    SchoolAnswerIntelligenceService,
    answer_rate_limiter,
    strip_publisher_metadata,
    validate_generated_answer,
)


# ---------------------------------------------------------------------------
# PART 7: QUESTION FIDELITY TESTS
# ---------------------------------------------------------------------------
def test_fidelity_exact_word_number_variable_and_math_preservation():
    raw_q = (
        "If   A = {1, 2, 3}  and\n"
        "B = {x ∈ N | x ≤ 5}, find  (i) A ∪ B  (ii) A ∩ B  (iii) √(x² + 16) = 5?"
    )
    item = {
        "question_id": "Q_MATH_FID_1",
        "subject": "Mathematics",
        "medium": "English",
        "chapter_id": "CH_1",
        "chapter_title": "Relations and Functions",
        "question_number": "4",
        "question_text": raw_q,
        "options": [],
        "source_document": "Maths_TB.pdf",
        "source_page": 14,
        "edition": "2024",
    }
    res = format_textbook_question(item)
    assert res["original_question_text"] == raw_q
    assert res["question_fidelity_status"] == "VERIFIED_FAITHFUL"
    assert res["question_fidelity_issues"] == []
    assert res["textbook_reference"]["source_page"] == 14
    assert res["textbook_reference"]["source_document"] == "Maths_TB.pdf"
    # Subquestions formatted onto clean lines while preserving exact tokens
    assert "(i) A ∪ B" in res["formatted_question_text"]
    assert "(ii) A ∩ B" in res["formatted_question_text"]
    assert "√(x² + 16) = 5?" in res["formatted_question_text"]


def test_fidelity_tamil_unicode_and_option_ordering_preserved():
    raw_tam = "அன்னை  மொழியே  பாடலில்\nதமிழ்  மொழியின்  சிறப்புகள்  யாவை?"
    opts = ["(a) தொன்மை   மற்றும் இனிமை", "(b) வளமை", "(c) எளிமை", "(d) அனைத்தும்"]
    res = format_textbook_question({
        "question_id": "Q_TAM_FID_1",
        "subject": "Tamil",
        "medium": "Tamil",
        "question_text": raw_tam,
        "options": opts,
        "source_document": "Tamil_TB.pdf",
        "source_page": 5,
    })
    assert res["question_fidelity_status"] == "VERIFIED_FAITHFUL"
    assert res["original_options"] == opts
    assert len(res["options"]) == 4
    assert res["options"][0].startswith("(a)") and res["options"][3].startswith("(d)")
    assert "அன்னை மொழியே பாடலில் தமிழ் மொழியின் சிறப்புகள் யாவை?" == res["formatted_question_text"]


def test_fidelity_rejects_paraphrasing_number_change_and_corrupted_ocr():
    # Paraphrased / altered word -> MUST fail fidelity
    ok_para, issues_para = validate_question_fidelity(
        "State Newton's second law of motion.",
        "Explain Newton's 2nd law.",
    )
    assert ok_para is False
    assert any("Token sequence mismatch" in i for i in issues_para)

    # Altered number -> MUST fail fidelity
    ok_num, issues_num = validate_question_fidelity(
        "Solve 2x + 5 = 15.",
        "Solve 2x + 6 = 15.",
    )
    assert ok_num is False
    assert any("Numeric value mismatch" in i for i in issues_num)

    # Corrupted OCR (U+FFFD or A»x) -> preserves original verbatim and flags NEEDS_REVIEW
    corrupt_q = "Find the value of A»x + \ufffd = 10."
    res = format_textbook_question({
        "question_id": "Q_CORRUPT_1",
        "subject": "Mathematics",
        "medium": "English",
        "question_text": corrupt_q,
        "options": [],
        "source_document": "Maths_TB.pdf",
        "source_page": 22,
    })
    assert res["question_fidelity_status"] == "NEEDS_REVIEW"
    assert res["formatted_question_text"] == corrupt_q  # Verbatim fallback, never guesses!
    assert res["question_needs_review"] is True


# ---------------------------------------------------------------------------
# PART 8: AI-FIRST ANSWER GENERATION & PUBLISHER METADATA GUARD
# ---------------------------------------------------------------------------
def test_publisher_metadata_stripped_and_rejected_in_validation():
    dirty_guide = "Sura's 10th Science Guide www.surabooks.com Newton's first law defines inertia."
    cleaned = strip_publisher_metadata(dirty_guide)
    assert "surabooks" not in cleaned.lower()
    assert "sura" not in cleaned.lower()
    assert "inertia" in cleaned.lower()

    ok, issues = validate_generated_answer(
        answer_text="According to www.surabooks.com, inertia is the property of matter.",
        question={"subject": "Science", "medium": "English", "marks": 2, "question_type": "short_answer"},
        cited_pages=[],
        available_pages=[],
    )
    assert ok is False
    assert any("publisher metadata" in i.lower() for i in issues)


def test_ai_first_case_a_uses_verified_guide_as_reference_and_returns_ai_enriched(tmp_path):
    answer_rate_limiter.reset()
    eng = create_engine(f"sqlite:///{tmp_path / 'ai_first.db'}", connect_args={"check_same_thread": False})
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=eng)
    Base.metadata.create_all(bind=eng)
    db = SessionLocal()

    mock_json = json.dumps({
        "answer_text": "False. The linear momentum of a system of particles is conserved only when no external unbalanced force acts on the system.",
        "textbook_supported_section": "Law of conservation of linear momentum requires zero net external force.",
        "supplementary_explanation": None,
        "cited_textbook_pages": [],
        "ai_contributions": ["Refined verified guide solution into clean exam-ready format."],
    })
    try:
        with patch.object(SchoolAnswerIntelligenceService, "_is_ai_configured", return_value=(True, "gemini-3.5-flash-lite", "OK")), \
             patch.object(GeminiAIService, "_call_gemini_raw", return_value=mock_json):
            res = SchoolAnswerIntelligenceService.get_or_generate_answer(
                db=db,
                question_id="BBQ_AEC015076C1BC2",
                user_id=1,
            )
            # Default AI-First behavior for Case A: AI_ENRICHED (NOT raw ANSWER_GUIDE_VERIFIED)
            assert res["answer_case"] == "GUIDE_VERIFIED"
            assert res["provenance"] == "AI_ENRICHED"
            assert res["validation_passed"] is True
            assert "surabooks" not in res["answer_text"].lower()
    finally:
        db.close()
        eng.dispose()
        answer_rate_limiter.reset()
