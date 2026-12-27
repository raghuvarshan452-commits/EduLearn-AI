"""
Phase 9 Regression Tests for Mathematical & Scientific OCR Validation,
LaTeX Expression Integrity, Safe Multi-Column Layout Detection, and Audited Ground-Truth Metrics.
"""
import sys
from pathlib import Path

_CORPUS_ROOT = Path(__file__).resolve().parents[1]
if str(_CORPUS_ROOT) not in sys.path:
    sys.path.insert(0, str(_CORPUS_ROOT))

from config.settings import DEFAULT_DATASET_ROOT
from ocr_verification.ground_truth_evaluator import evaluate_against_ground_truth
from ocr_verification.layout_region_extractor import detect_page_layout
from ocr_verification.math_expression_validator import (
    extract_latex_expressions,
    validate_latex_expression,
    validate_page_math_expressions,
)


def test_1_valid_fractions_roots_powers_subscripts_sets():
    valid_exprs = [
        r"\frac{a}{b}",
        r"\frac{1}{R_p} = \frac{1}{R_1} + \frac{1}{R_2} + \frac{1}{R_3}",
        r"\sqrt{x^{2} + y^{2}}",
        r"f(x) = ax^{3} + bx^{2} + cx + d, (a \ne 0)",
        r"A \cup B",
        r"A \cap B",
        r"A \times B = \{(x, y) \mid x \in A, y \in B\}",
        r"H_{2}SO_{4} + 2NaOH \rightarrow Na_{2}SO_{4} + 2H_{2}O",
        r"8.31\text{ J mol}^{-1}\text{ K}^{-1}",
        r"6.023 \times 10^{23}\text{ mol}^{-1}",
        r"g = 9.8\text{ m s}^{-2}",
    ]
    for lx in valid_exprs:
        res = validate_latex_expression(lx)
        assert res.valid is True, f"Valid LaTeX rejected: {lx} -> {res.issues}"
        assert res.status == "VALID"


def test_2_malformed_math_expressions_flagged_needs_review():
    bad_exprs = [
        r"\frac{a}{b",           # unclosed brace
        r"x^",                   # dangling superscript
        r"R_",                   # dangling subscript
        r"f(x) = ax^2 +",        # incomplete trailing operator
        r"\frac a b",            # malformed frac without braces
        r"5 01௦ IMMA 20",        # corrupted OCR glyph
    ]
    for lx in bad_exprs:
        res = validate_latex_expression(lx)
        assert res.valid is False, f"Malformed LaTeX accepted: {lx}"
        assert res.status == "NEEDS_REVIEW"
        assert len(res.issues) >= 1


def test_3_page_math_validator_extracts_and_checks_delimiters():
    page_text = (
        "ஒரு சார்பு $f: \\mathbb{R} \\to \\mathbb{R}$, $f(x) = ax^{3} + bx^{2} + cx + d$. "
        "மேலும் $H_{2}O$ மற்றும் $8.31\\text{ J mol}^{-1}\\text{ K}^{-1}$."
    )
    val = validate_page_math_expressions(page_text)
    assert val["total_expressions"] == 4
    assert val["valid_expressions"] == 4
    assert val["formula_completeness_pct"] == 100.0
    assert val["overall_status"] == "VALID"


def test_4_safe_gutter_prevents_false_column_clipping_on_maths_p38():
    maths_pdf = DEFAULT_DATASET_ROOT / "Tamil Medium Books/10th_Mathametics Tamil Medium_Text.pdf"
    if maths_pdf.exists():
        layout = detect_page_layout(maths_pdf, 38)
        # Page 38 has prose spanning across the center with a right-side graph -> must NOT clip mid-equation
        assert layout.layout_type in ("single_column", "two_column")
        if layout.layout_type == "two_column":
            assert layout.regions[0].bbox[2] > layout.page_width * 0.50


def test_5_ground_truth_evaluator_excludes_rejected_and_empty_refs():
    records = [
        {
            "review_id": "OK1",
            "validation_status": "HUMAN_APPROVED",
            "manually_verified_reference_transcription": "நிலைமம் என்பது பொருளின் நிறை சார்ந்தது. $F = ma$",
            "tesseract_extraction": "நிலைமம் என்பது வாருளின் நிறை சார்ந்தது. F = ma",
            "gemini_vision_extraction": "நிலைமம் என்பது பொருளின் நிறை சார்ந்தது. $F = ma$",
            "layout": {"layout_type": "single_column"},
        },
        {
            "review_id": "REJ1",
            "validation_status": "REJECTED",
            "manually_verified_reference_transcription": "should be excluded",
            "tesseract_extraction": "bad",
            "gemini_vision_extraction": "bad",
            "layout": {"layout_type": "two_column"},
        },
        {
            "review_id": "EMPTY1",
            "validation_status": "HUMAN_APPROVED",
            "manually_verified_reference_transcription": "",
            "tesseract_extraction": "",
            "gemini_vision_extraction": "",
            "layout": {"layout_type": "single_column"},
        },
    ]
    ev = evaluate_against_ground_truth(records)
    # Only OK1 should be evaluated; REJ1 and EMPTY1 must be excluded!
    assert ev["human_verified_pages"] == 1
    assert ev["rejected_or_needs_correction_pages"] == 1
    assert ev["ground_truth_metrics"]["gemini_vision_layout_aware"]["evaluated_pages"] == 1
    assert ev["ground_truth_metrics"]["gemini_vision_layout_aware"]["tamil_char_accuracy_pct"] == 100.0
    assert ev["ground_truth_metrics"]["gemini_vision_layout_aware"]["math_symbol_accuracy_pct"] == 100.0
    assert ev["ground_truth_metrics"]["tesseract"]["tamil_char_accuracy_pct"] < 100.0
    assert "audit_transparency" in ev
    assert ev["audit_transparency"]["exact_accepted_from_gemini_v1_count"] == 1


def test_6_remove_image_placeholders_preserve_diagram_references():
    from ocr_cleaning.ocr_artifact_cleaner import clean_academic_text

    raw = (
        "3. கீழே கொடுக்கப்பட்டுள்ள மின்சுற்றில் 5 Ω, 10 Ω மற்றும் 20 Ω மின்தடை உடைய "
        "R1, R2 மற்றும் R3 இணைக்கப்பட்டுள்ளன. [image](image) ![diagram](circuit.png) "
        "கொடுக்கப்பட்டுள்ள படத்தில் வெப்ப ஆற்றல் பரவும் திசைகள் [Image]"
    )
    res = clean_academic_text(raw, subject="Science", medium="Tamil")
    assert "[image](image)" not in res.cleaned_text
    assert "![diagram](circuit.png)" not in res.cleaned_text
    assert "[Image]" not in res.cleaned_text
    assert "கீழே கொடுக்கப்பட்டுள்ள மின்சுற்றில்" in res.cleaned_text
    assert "கொடுக்கப்பட்டுள்ள படத்தில்" in res.cleaned_text
    assert "கீழே கொடுக்கப்பட்டுள்ள மின்சுற்றில்" in res.diagram_references
    assert "கொடுக்கப்பட்டுள்ள படத்தில்" in res.diagram_references


def test_7_vision_json_parser_repairs_unescaped_latex_backslashes():
    from ocr_verification.math_ocr_engine import _parse_vision_json

    raw_json_with_single_backslashes = (
        '{\n'
        '"transcribed_text": "1. மதிப்பு $3.81\\text{ J மோல்}^{-1}$ மற்றும் $\\frac{V}{R_1}$ மற்றும் $\\Omega$",\n'
        '"math_expressions": [{"latex": "\\frac{V}{R_1}", "category": "equation", "uncertain": false}],\n'
        '"diagram_labels": ["5 ohm", "10 V"],\n'
        '"uncertainty_notes": []\n'
        '}'
    )
    # Introduce raw single-backslash LaTeX (exact failure mode observed on p.48 & p.64)
    broken_json = raw_json_with_single_backslashes.replace("\\\\text", "\\text").replace("\\\\frac", "\\frac").replace("\\\\Omega", "\\Omega")
    parsed = _parse_vision_json(broken_json)
    assert parsed is not None
    assert not parsed["transcribed_text"].startswith("{")
    assert "மதிப்பு" in parsed["transcribed_text"]
    assert len(parsed["diagram_labels"]) == 2

