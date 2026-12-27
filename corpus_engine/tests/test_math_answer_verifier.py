"""
Phase 6C: Regression Tests for SymPy Mathematical Answer Verification Engine
and Tamil Linguistic Negation Analyzer.
"""
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "backend"))

from app.services.math_answer_verifier import (
    analyze_tamil_math_linguistics,
    classify_math_question,
    verify_math_mcq,
)

P164_PATH = REPO_ROOT / "corpus_engine" / "data" / "phase5" / "tamil_pilot_30" / "recovery_5093_p164" / "recovered_mcqs.json"
DISCOVERY_PATH = REPO_ROOT / "corpus_engine" / "data" / "phase5" / "tamil_pilot_30" / "recovery_5093_p164" / "answer_key_discovery_report.json"


def _load_p164_q(qnum: str):
    data = json.loads(P164_PATH.read_text(encoding="utf-8"))
    return next(q for q in data["questions"] if str(q["question_number"]) == str(qnum))


def test_mandatory_p164_q2_simultaneous_equations_option_a():
    q2 = _load_p164_q("2")
    res = verify_math_mcq(question_text=q2["question_statement"], options=q2["options"])
    assert res.status == "MATHEMATICALLY_VERIFIED"
    assert res.verified_option_label == "அ"
    assert res.category == "Simultaneous equations"


def test_mandatory_p164_q5_tamil_negation_samam_illai_option_b():
    q5 = _load_p164_q("5")
    res = verify_math_mcq(question_text=q5["question_statement"], options=q5["options"])
    assert res.linguistics["is_negated"] is True
    assert "சமம் இல்லை" in res.linguistics["detected_terms"]
    assert res.status == "MATHEMATICALLY_VERIFIED"
    assert res.verified_option_label == "ஆ"


def test_mandatory_p164_q7_square_root_absolute_value_option_d():
    q7 = _load_p164_q("7")
    res = verify_math_mcq(question_text=q7["question_statement"], options=q7["options"])
    assert res.status == "MATHEMATICALLY_VERIFIED"
    assert res.verified_option_label == "ஈ"


def test_sign_error_in_ai_answer_flagged_verification_failed():
    q2 = _load_p164_q("2")
    wrong_ai = "சரியான விடை: (இ) $x = -1, y = -2, z = 3$"
    res = verify_math_mcq(question_text=q2["question_statement"], options=q2["options"], ai_answer_text=wrong_ai)
    assert res.status == "VERIFICATION_FAILED"
    assert res.verified_option_label == "அ"
    assert res.ai_selected_option == "இ"
    assert res.ai_agrees_with_verifier is False


def test_negation_error_in_ai_answer_flagged_verification_failed():
    q5 = _load_p164_q("5")
    wrong_ai = "சரியான விடை: (இ) $\\left(y - \\frac{1}{y}\\right)^{2} + 2$"
    res = verify_math_mcq(question_text=q5["question_statement"], options=q5["options"], ai_answer_text=wrong_ai)
    assert res.status == "VERIFICATION_FAILED"
    assert res.verified_option_label == "ஆ"
    assert res.ai_selected_option == "இ"
    assert res.ai_agrees_with_verifier is False


def test_fraction_calculations_and_equivalent_expressions_q3_q4_q6_q8():
    for qnum, expected_lbl in [("3", "ஆ"), ("4", "அ"), ("6", "இ"), ("8", "ஆ")]:
        q = _load_p164_q(qnum)
        res = verify_math_mcq(question_text=q["question_statement"], options=q["options"])
        assert res.status == "MATHEMATICALLY_VERIFIED", f"Q{qnum} failed: {res.issues}"
        assert res.verified_option_label == expected_lbl, f"Q{qnum}: expected {expected_lbl}, got {res.verified_option_label}"


def test_multiple_correct_options_returns_verification_failed():
    # Both (அ) and (இ) are algebraically equal to y^2 + 1/y^2 under positive "சமம்"
    res = verify_math_mcq(
        question_text="கீழ்க்கண்டவற்றுள் எது $y^{2} + \\frac{1}{y^{2}}$ -க்குச் சமம்?",
        options=[
            "(அ) $\\frac{y^{4} + 1}{y^{2}}$",
            "(ஆ) $\\left(y + \\frac{1}{y}\\right)^{2}$",
            "(இ) $\\left(y - \\frac{1}{y}\\right)^{2} + 2$",
            "(ஈ) $y^{2} + 5$",
        ],
    )
    assert res.status == "VERIFICATION_FAILED"
    assert len(res.matching_options) == 2
    assert any("multiple options" in iss.lower() for iss in res.issues)


def test_unsupported_conceptual_math_question_returns_verification_unsupported():
    q1 = _load_p164_q("1")
    res = verify_math_mcq(question_text=q1["question_statement"], options=q1["options"])
    assert res.status == "VERIFICATION_UNSUPPORTED"
    assert res.verified_option_label is None


def test_tamil_linguistic_keywords_and_categories():
    for neg_word in ("சமம் இல்லை", "அல்ல", "தவறான", "அல்லாதது"):
        la = analyze_tamil_math_linguistics(f"இதில் எது {neg_word}?")
        assert la.is_negated is True
        assert neg_word in la.detected_terms

    for pos_word in ("சமம்", "சரியான", "மிகுதி", "குறைவு", "வேறுபாடு"):
        la = analyze_tamil_math_linguistics(f"இதில் எது {pos_word}?")
        assert la.is_negated is False
        assert pos_word in la.detected_terms

    assert classify_math_question("$\\sin^{2}\\theta + \\cos^{2}\\theta$") == "Trigonometry"
    assert classify_math_question("ஒரு பகடை உருட்டப்படும்போது நிகழ்தகவு") == "Probability"
    assert classify_math_question("திட்டவிலக்கம் மற்றும் சராசரி") == "Statistics"
    assert classify_math_question("$A \\cup B$ கணம்") == "Set theory"
    assert classify_math_question("வட்டம் தொடுகோடு முக்கோணம்") == "Geometry"
    assert classify_math_question("$f(x) = 2x + 1$ சார்பு வீச்சகம்") == "Relations and functions"


def test_phase6b_answer_key_discovery_report_present():
    assert DISCOVERY_PATH.exists()
    rep = json.loads(DISCOVERY_PATH.read_text(encoding="utf-8"))
    assert rep["total_answer_guides_in_corpus"] == 8
