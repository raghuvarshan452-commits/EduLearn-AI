"""
Regression Tests for Multi-Engine Tamil OCR Verification, Question/Option Reconstruction,
5-State Confidence Gate, AI Answer Safeguard, Provider Failure Handling, and OCR Caching.
"""
import sys
from pathlib import Path

_CORPUS_ROOT = Path(__file__).resolve().parents[1]
_REPO_ROOT = _CORPUS_ROOT.parent
if str(_CORPUS_ROOT) not in sys.path:
    sys.path.insert(0, str(_CORPUS_ROOT))
if str(_REPO_ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT / "backend"))

from extractors.ocr_interface import OCRPageResult
from extractors.ocr_providers import AutoOCRRouter, GoogleDocumentAIOCREngine
from ocr_cleaning.ocr_artifact_cleaner import clean_academic_text
from ocr_verification.multi_engine_verifier import compute_cer_wer, verify_page_multi_engine
from ocr_verification.tamil_question_validator import (
    reconstruct_mcq_structure,
    validate_tamil_question,
)
from app.services.school_answer_intelligence_service import SchoolAnswerIntelligenceService


def test_1_tamil_character_recognition_corruption_detected():
    res = validate_tamil_question(
        question_text="கீழ்க்கண்டவற்றுல் நிலைமம் எதனைச் சார்ந்தது",
        question_type="multiple_choice",
        options=["(அ) வாருளின் எடை", "(ஆ) கோளின் ஈர்ப்பு முடுக்கம்", "(இ) வாருளின் நிறை", "(ஈ) அ மற்றும் ஆ"],
        question_number="1",
        source_page=20,
        source_document="10th_Science_TM_Text.pdf",
        medium="Tamil",
        subject="Science",
        base_verification_status="OCR_VERIFIED",
    )
    assert res.status == "NEEDS_REVIEW"
    assert res.eligible_for_ai_answer is False
    assert any("glyph corruption" in i.lower() for i in res.issues)


def test_2_tamil_question_completeness():
    res = validate_tamil_question(
        question_text="ஆம் ஆண்டில் ஜப்பான் சீனாவுடன் போரிட்டது.",
        question_type="fill_in_the_blanks",
        question_number="1",
        source_page=22,
        medium="Tamil",
        subject="Social Science",
        base_verification_status="OCR_VERIFIED",
    )
    assert res.status == "NEEDS_REVIEW"
    assert res.eligible_for_ai_answer is False


def test_3_mcq_option_extraction_and_completeness():
    raw_q = (
        "நிலைமம் எதனைச் சார்ந்தது? "
        "(அ) பொருளின் எடை (ஆ) கோளின் ஈர்ப்பு முடுக்கம் "
        "(இ) பொருளின் நிறை (ஈ) அ மற்றும் ஆ"
    )
    stem, opts, issues = reconstruct_mcq_structure(raw_q, [])
    assert stem == "நிலைமம் எதனைச் சார்ந்தது?"
    assert len(opts) == 4
    assert not issues
    val = validate_tamil_question(
        question_text=stem,
        question_type="multiple_choice",
        options=opts,
        question_number="1",
        source_page=20,
        source_document="10th_Science_TM_Text.pdf",
        medium="Tamil",
        subject="Science",
        base_verification_status="OCR_VERIFIED",
    )
    assert val.status == "STRUCTURE_VERIFIED"
    assert val.eligible_for_ai_answer is True


def test_4_incomplete_mcq_options_rejected_for_ai():
    val = validate_tamil_question(
        question_text="கணத்தாக்கு கீழ்க்கண்டவற்றுள் எதற்குச் சமமானது?",
        question_type="multiple_choice",
        options=[],
        question_number="2",
        source_page=20,
        medium="Tamil",
        subject="Science",
        base_verification_status="OCR_VERIFIED",
    )
    assert val.status == "NEEDS_REVIEW"
    assert val.eligible_for_ai_answer is False
    assert any("incomplete mcq options (0/4" in i.lower() for i in val.issues)


def test_5_question_numbering_required():
    val = validate_tamil_question(
        question_text="நிலைமம் என்பது யாது? அதன் வகைகள் யாவை?",
        question_type="short_answer",
        question_number="",
        source_page=20,
        medium="Tamil",
        subject="Science",
        base_verification_status="OCR_VERIFIED",
    )
    assert val.status == "NEEDS_REVIEW"
    assert any("question number" in i.lower() for i in val.issues)


def test_6_subquestion_column_interleaving_detected():
    val = validate_tamil_question(
        question_text="பின்வருவனவற்றில் எவை 2. பின்வருவனவற்றில் எவை A-யிலிருந்து B-க்கான உறவாகும்?",
        question_type="mathematical_problem",
        question_number="1",
        source_page=13,
        medium="Tamil",
        subject="Mathematics",
        base_verification_status="OCR_VERIFIED",
    )
    assert val.status == "NEEDS_REVIEW"
    assert any("interleaving" in i.lower() for i in val.issues)


def test_7_mathematical_expression_preservation():
    raw = "A = {1, 2, 3} மற்றும் B = {x | x < 10} எனில் A × B காண்க."
    res = clean_academic_text(raw, subject="Mathematics", medium="Tamil")
    assert "{x | x < 10}" in res.cleaned_text
    assert "A × B" in res.cleaned_text


def test_8_historical_date_preservation():
    raw = "முதல் உலகப்போர் 1914ஆம் ஆண்டில் வெடித்தது. 10-02-2023 12:10:31 |"
    res = clean_academic_text(raw, subject="Social Science", medium="Tamil")
    assert "1914ஆம் ஆண்டில்" in res.cleaned_text
    assert "10-02-2023" not in res.cleaned_text


def test_9_source_page_mapping_required():
    val = validate_tamil_question(
        question_text="உந்தம் என்பது யாது?",
        question_type="short_answer",
        question_number="3",
        source_page=None,
        medium="Tamil",
        subject="Science",
        base_verification_status="OCR_VERIFIED",
    )
    assert val.status == "NEEDS_REVIEW"
    assert any("source page" in i.lower() for i in val.issues)


def test_10_ai_safeguard_blocks_corrupted_question_without_calling_gemini():
    corrupted_q = {
        "question_id": "BB_TM_CORRUPT_TEST",
        "subject": "Science",
        "medium": "Tamil",
        "chapter_id": "CH_TM_1",
        "chapter_title": "இயக்க விதிகள்",
        "question_number": "2",
        "question_type": "multiple_choice",
        "marks": 1,
        "question_text": "கணத்தாக்கு கீழ்க்கண்டவற்றுல் எதற்குச் சமமானது.",
        "options": [],
        "source_page": 20,
        "source_document": "10th_Science_TM_Text.pdf",
        "verification_status": "OCR_EXTRACTED",
    }
    res = SchoolAnswerIntelligenceService.get_or_generate_answer(
        db=None,  # Should return BEFORE touching DB or Gemini!
        question_id="BB_TM_CORRUPT_TEST",
        user_id=1,
        question_override=corrupted_q,
    )
    assert res["provenance"] == "NEEDS_REVIEW"
    assert res["review_status"] == "NEEDS_REVIEW"
    assert res["answer_text"] == ""
    assert res["validation_passed"] is False
    assert "paused for academic safety" in (res["diagnostic"] or "").lower()


def test_11_rejected_empty_or_non_tamil_question():
    val = validate_tamil_question(
        question_text="|||",
        question_type="short_answer",
        question_number="1",
        source_page=10,
        medium="Tamil",
        subject="Tamil",
    )
    assert val.status == "REJECTED"
    assert val.eligible_for_ai_answer is False


def test_12_provider_failure_and_cer_wer_handling():
    docai = GoogleDocumentAIOCREngine()
    if not docai.is_available():
        fail_res = docai.extract_page(Path("missing.pdf"), 1, ["tam"])
        assert fail_res.success is False
        assert fail_res.error

    cer, wer = compute_cer_wer("வாருளின் எடை", "பொருளின் எடை")
    assert 0.0 < cer < 0.5
    assert wer > 0.0

    # Mock router where all providers fail gracefully
    class _FailingRouter(AutoOCRRouter):
        def ocr_page_multi_engine(self, *args, **kwargs):
            return {
                "tesseract": OCRPageResult(1, "", 0.0, "tesseract_local", "tam", False, "mock error")
            }

    me = verify_page_multi_engine(_FailingRouter(), Path("missing.pdf"), "missing.pdf", 1, ["tam"])
    assert me.verification_status == "NEEDS_REVIEW"
    assert me.disagreements
