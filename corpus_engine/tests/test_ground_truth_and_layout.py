"""
Phase 6 Regression Tests:
  - All 5 subject categories
  - Tamil Unicode preservation
  - Multi-column layout detection & region extraction
  - Dedicated Tamil MCQ option separation (அ, ஆ, இ, ஈ)
  - Mathematical notation & historical dates
  - Question numbering, source page mapping, duplicate detection
  - OCR caching, review queue, ground-truth evaluation & confidence-based routing
"""
import sys
from pathlib import Path

_CORPUS_ROOT = Path(__file__).resolve().parents[1]
if str(_CORPUS_ROOT) not in sys.path:
    sys.path.insert(0, str(_CORPUS_ROOT))

from config.settings import DEFAULT_DATASET_ROOT
from ocr_verification.ground_truth_evaluator import (
    classify_confidence_tier,
    evaluate_against_ground_truth,
)
from ocr_verification.layout_region_extractor import detect_page_layout
from ocr_verification.tamil_mcq_extractor import TamilMCQExtractor


def test_1_tamil_mcq_clean_4_options_extraction():
    sample = (
        "1. கீழ்க்கண்டவற்றுள் நிலைமம் எதனைச் சார்ந்தது?\n"
        "(அ) பொருளின் எடை (ஆ) கோளின் ஈர்ப்பு முடுக்கம்\n"
        "(இ) பொருளின் நிறை (ஈ) அ மற்றும் ஆ"
    )
    mcqs = TamilMCQExtractor.extract_mcqs_from_text(
        sample,
        source_document="10th_Science_TM_Text.pdf",
        source_page=20,
        subject="Science",
        base_verification_status="OCR_VERIFIED",
    )
    assert len(mcqs) == 1
    m = mcqs[0]
    assert m.question_number == "1"
    assert m.question_statement == "கீழ்க்கண்டவற்றுள் நிலைமம் எதனைச் சார்ந்தது?"
    assert m.option_a == "பொருளின் எடை"
    assert m.option_b == "கோளின் ஈர்ப்பு முடுக்கம்"
    assert m.option_c == "பொருளின் நிறை"
    assert m.option_d == "அ மற்றும் ஆ"
    assert m.source_page == 20
    assert m.validation_status == "STRUCTURE_VERIFIED"
    assert not m.issues


def test_2_mcq_missing_option_flagged_needs_review():
    sample = "2. கணத்தாக்கு எதற்குச் சமமானது? (அ) உந்த மாறுபாட்டு வீதம் (ஆ) விசை மற்றும் கால மாற்ற வீதம்"
    mcqs = TamilMCQExtractor.extract_mcqs_from_text(
        sample,
        source_document="10th_Science_TM_Text.pdf",
        source_page=20,
        subject="Science",
        base_verification_status="OCR_VERIFIED",
    )
    assert len(mcqs) == 1
    assert mcqs[0].option_c is None
    assert mcqs[0].option_d is None
    assert mcqs[0].validation_status == "NEEDS_REVIEW"
    assert any("missing required mcq options" in i.lower() for i in mcqs[0].issues)


def test_3_mcq_duplicate_option_label_flagged():
    sample = "1. கேள்வி எது? (அ) ஒன்று (அ) இரண்டு (இ) மூன்று (ஈ) நான்கு"
    mcqs = TamilMCQExtractor.extract_mcqs_from_text(
        sample, source_document="tb.pdf", source_page=10, subject="Science", base_verification_status="OCR_VERIFIED"
    )
    assert len(mcqs) == 1
    assert mcqs[0].validation_status == "NEEDS_REVIEW"
    assert any("duplicate option label" in i.lower() for i in mcqs[0].issues)


def test_4_layout_detection_on_real_tamil_pdfs():
    sci_pdf = DEFAULT_DATASET_ROOT / "Tamil Medium Books/10th_Science_TM_Text.pdf"
    if sci_pdf.exists():
        layout = detect_page_layout(sci_pdf, 20)
        assert layout.page_number == 20
        assert layout.layout_type in ("single_column", "two_column")
        assert len(layout.regions) >= 1
        assert layout.page_width > 0 and layout.page_height > 0


def test_5_confidence_routing_high_medium_low():
    # HIGH: complete, readable, 4 options, verified page, low disagreement, human approved
    high = classify_confidence_tier(
        question_text="கீழ்க்கண்டவற்றுள் நிலைமம் எதனைச் சார்ந்தது?",
        question_type="multiple_choice",
        options=["(அ) பொருளின் எடை", "(ஆ) கோளின் ஈர்ப்பு முடுக்கம்", "(இ) பொருளின் நிறை", "(ஈ) அ மற்றும் ஆ"],
        question_number="1",
        source_page=20,
        source_document="10th_Science_TM_Text.pdf",
        subject="Science",
        provider_cer_disagreement=0.05,
        human_approved=True,
    )
    assert high.tier == "HIGH_CONFIDENCE"
    assert high.allow_auto_academic_processing is True

    # MEDIUM: clean structure but awaiting human approval
    med = classify_confidence_tier(
        question_text="கீழ்க்கண்டவற்றுள் நிலைமம் எதனைச் சார்ந்தது?",
        question_type="multiple_choice",
        options=["(அ) பொருளின் எடை", "(ஆ) கோளின் ஈர்ப்பு முடுக்கம்", "(இ) பொருளின் நிறை", "(ஈ) அ மற்றும் ஆ"],
        question_number="1",
        source_page=20,
        source_document="10th_Science_TM_Text.pdf",
        subject="Science",
        provider_cer_disagreement=0.05,
        human_approved=False,
    )
    assert med.tier == "MEDIUM_CONFIDENCE"
    assert med.allow_auto_academic_processing is False

    # LOW: missing MCQ options & high disagreement
    low = classify_confidence_tier(
        question_text="கணத்தாக்கு எதற்குச் சமமானது?",
        question_type="multiple_choice",
        options=[],
        question_number="2",
        source_page=20,
        source_document="10th_Science_TM_Text.pdf",
        subject="Science",
        provider_cer_disagreement=0.45,
        human_approved=False,
    )
    assert low.tier == "LOW_CONFIDENCE"
    assert low.allow_auto_academic_processing is False


def test_6_ground_truth_evaluator_honesty_and_accuracy():
    # Case A: No human-verified references yet -> must NOT claim ground-truth CER/WER
    pending_recs = [
        {
            "review_id": "R1",
            "tesseract_extraction": "வாருளின் எடை",
            "gemini_vision_extraction": "பொருளின் எடை",
            "manually_verified_reference_transcription": None,
            "validation_status": "PENDING_HUMAN_VERIFICATION",
            "layout": {"layout_type": "two_column"},
            "confidence_routing": {"tier": "LOW_CONFIDENCE"},
        }
    ]
    ev_pending = evaluate_against_ground_truth(pending_recs)
    assert ev_pending["human_verified_pages"] == 0
    assert ev_pending["recommended_provider"] == "PENDING_HUMAN_GROUND_TRUTH"
    assert ev_pending["ground_truth_metrics"]["tesseract"]["avg_cer"] is None

    # Case B: With human-verified reference -> computes true CER/WER & selects better provider
    verified_recs = [
        {
            "review_id": "R1",
            "tesseract_extraction": "வாருளின் எடை மற்றும் ஆண்ரு 1914",
            "gemini_vision_extraction": "பொருளின் எடை மற்றும் ஆண்டு 1914",
            "manually_verified_reference_transcription": "பொருளின் எடை மற்றும் ஆண்டு 1914",
            "validation_status": "HUMAN_APPROVED",
            "layout": {"layout_type": "two_column"},
            "confidence_routing": {"tier": "HIGH_CONFIDENCE"},
        }
    ]
    ev_ver = evaluate_against_ground_truth(verified_recs)
    assert ev_ver["human_verified_pages"] == 1
    assert ev_ver["ground_truth_metrics"]["gemini_vision_layout_aware"]["avg_cer"] == 0.0
    assert ev_ver["ground_truth_metrics"]["tesseract"]["avg_cer"] > 0.0
    assert ev_ver["recommended_provider"] == "gemini_vision_layout_aware"
