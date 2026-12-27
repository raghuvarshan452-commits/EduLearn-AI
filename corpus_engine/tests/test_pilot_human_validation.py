"""
Regression tests for the 30-Page Pilot Human-Validation Workflow (Phases 1–6).
"""
import json
from pathlib import Path

import pytest

import ocr_verification.pilot_validation_manager as pvm
from ocr_verification.tamil_mcq_extractor import TamilMCQExtractor


def test_phase1_all_30_pilot_pdf_images_rendered_and_priority_sorted():
    ds = pvm.get_pilot_review_dataset()
    records = ds["records"]
    assert len(records) == 30

    # Priority Special Review (Maths doc 5093 p.40) must be sorted FIRST
    first = records[0]
    assert first["pilot_id"] == "PILOT_5093_p040"
    assert first["is_priority_special_review"] is True
    assert first["special_advisory"] is not None

    for r in records:
        img_path = pvm.PILOT_PAGES_IMG_DIR / r["page_image_file"]
        assert img_path.exists(), f"Missing rendered PDF page PNG: {img_path}"
        assert r["original_gemini_text"]
        assert r["tesseract_comparison_text"]


def test_phase3_maths_doc5093_p40_q6_math_variable_b_not_misparsed_as_option():
    sample_q6 = (
        "6. $(a + 2, 4)$ மற்றும் $(5, 2a + b)$ ஆகிய வரிசைச் சோடிகள் சமம் எனில், $(a, b)$ என்பது\n"
        "(அ) $(2, -2)$   (ஆ) $(5, 1)$   (இ) $(2, 3)$   (ஈ) $(3, -2)$"
    )
    mcqs = TamilMCQExtractor.extract_mcqs_from_text(
        sample_q6,
        source_document="10th_Mathametics Tamil Medium_Text.pdf",
        source_page=40,
        subject="Mathematics",
    )
    assert len(mcqs) == 1
    q6 = mcqs[0]
    assert q6.question_number == "6"
    assert q6.issues == []
    assert q6.validation_status != "NEEDS_REVIEW"
    assert q6.option_a == "$(2, -2)$"
    assert q6.option_b == "$(5, 1)$"
    assert q6.option_c == "$(2, 3)$"
    assert q6.option_d == "$(3, -2)$"


def test_phase4_and_5_human_approval_isolation_and_strict_promotion_gate(tmp_path, monkeypatch):
    # Redirect approvals & gate report to tmp_path so real pilot state is untouched
    tmp_approvals = tmp_path / "pilot_human_approvals.json"
    tmp_gate_report = tmp_path / "pilot_promotion_gate_report.json"
    monkeypatch.setattr(pvm, "PILOT_APPROVALS_PATH", tmp_approvals)
    monkeypatch.setattr(pvm, "PROMOTION_GATE_REPORT_PATH", tmp_gate_report)

    orig_results_bytes = pvm.PILOT_RESULTS_PATH.read_bytes()

    # 1. Before any human approval: 0 promotion-eligible (HIGH_CONFIDENCE_CANDIDATE must NOT auto-promote!)
    gate_before = pvm.evaluate_pilot_promotion_gate(write_report=True)
    assert gate_before["summary"]["promotion_eligible_pages"] == 0
    assert gate_before["summary"]["blocked_pending_human_approval"] == 30
    assert gate_before["summary"]["bulk_ocr_allowed"] is False
    assert gate_before["summary"]["unapproved_ai_answer_generation_allowed"] is False

    # 2. Approve Maths doc 5093 p.40 WITHOUT math_visually_verified -> must FAIL gate (syntax != correctness)
    ds = pvm.get_pilot_review_dataset()
    p40 = next(r for r in ds["records"] if r["pilot_id"] == "PILOT_5093_p040")
    pvm.save_pilot_human_review(
        "PILOT_5093_p040",
        validation_status="HUMAN_APPROVED",
        reviewer="Dr. QA Reviewer",
        human_corrected_text=p40["original_gemini_text"],
        reviewer_notes="Testing strict math visual check gate",
        math_visually_verified=False,
        human_corrected_mcqs=p40["human_corrected_mcqs"],
    )
    gate_unverified_math = pvm.evaluate_pilot_promotion_gate(write_report=True)
    p40_gate = next(p for p in gate_unverified_math["pages"] if p["pilot_id"] == "PILOT_5093_p040")
    assert p40_gate["gate_decision"] == "BLOCKED_GATE_FAILURE"
    assert p40_gate["checks"]["math_visually_verified"] is False

    # 3. Approve Maths doc 5093 p.40 WITH math_visually_verified=True -> PROMOTION_ELIGIBLE & audit history grows
    saved = pvm.save_pilot_human_review(
        "PILOT_5093_p040",
        validation_status="HUMAN_APPROVED",
        reviewer="Dr. QA Reviewer",
        human_corrected_text=p40["original_gemini_text"],
        reviewer_notes="Verified Q6 options and all LaTeX against original PDF p.40",
        math_visually_verified=True,
        human_corrected_mcqs=p40["human_corrected_mcqs"],
    )
    assert len(saved["audit_history"]) == 2
    assert saved["reviewer"] == "Dr. QA Reviewer"
    assert saved["reviewed_at"]

    gate_after = pvm.evaluate_pilot_promotion_gate(write_report=True)
    assert gate_after["summary"]["promotion_eligible_pages"] == 1
    assert gate_after["summary"]["blocked_pending_human_approval"] == 29

    # 4. Original pilot_30_results.json remained 100% immutable
    assert pvm.PILOT_RESULTS_PATH.read_bytes() == orig_results_bytes


def test_p164_recovery_8_mcqs_katex_and_right_delimiter_fix():
    from ocr_verification.math_expression_validator import validate_latex_expression
    from ocr_verification.math_ocr_engine import _parse_vision_json

    # Verify JSON \right escape fix & validator catching legacy \r corruption
    parsed = _parse_vision_json(r'{"transcribed_text": "$\\left(y + \\frac{1}{y}\\right)^{2}$"}')
    assert parsed is not None
    assert r"\right)" in parsed["transcribed_text"]
    assert "\r" not in parsed["transcribed_text"]

    bad_val = validate_latex_expression("\\left(y + \\frac{1}{y}\right)^{2}")
    assert bad_val.valid is False

    # Verify all 8 recovered MCQs on doc=5093 p=164
    rec_path = pvm.PILOT_DIR / "recovery_5093_p164" / "recovered_mcqs.json"
    assert rec_path.exists()
    rec = json.loads(rec_path.read_text(encoding="utf-8"))
    assert rec["summary"]["total_mcqs"] == 8
    assert rec["summary"]["recovered_clean_count"] == 8
    assert rec["summary"]["katex_total_expressions"] == 40
    assert rec["summary"]["katex_rendered_ok"] == 40
    assert rec["summary"]["katex_errors_count"] == 0
    assert rec["summary"]["auto_approved_count"] == 0

    for q in rec["questions"]:
        assert q["all_4_options_present"] is True
        assert (pvm.PILOT_DIR / "recovery_5093_p164" / "crops" / q["crop_image_file"]).exists()
        assert "\r" not in q["question_statement"]
        for opt in q["options"]:
            assert "\r" not in opt


def test_question_level_approval_preserves_rejected_page_audit_and_promotes_individually(tmp_path, monkeypatch):
    tmp_approvals = tmp_path / "pilot_human_approvals.json"
    tmp_gate_report = tmp_path / "pilot_promotion_gate_report.json"
    monkeypatch.setattr(pvm, "PILOT_APPROVALS_PATH", tmp_approvals)
    monkeypatch.setattr(pvm, "PROMOTION_GATE_REPORT_PATH", tmp_gate_report)

    # Seed PILOT_5093_p164 as REJECTED at the page level
    pvm.save_pilot_human_review(
        "PILOT_5093_p164",
        validation_status="REJECTED",
        reviewer="Human Reviewer",
        human_corrected_text="original rejected page",
        reviewer_notes="Q5 and Q7 had broken \\right",
        math_visually_verified=False,
    )

    rec = json.loads((pvm.PILOT_DIR / "recovery_5093_p164" / "recovered_mcqs.json").read_text(encoding="utf-8"))
    q5 = next(q for q in rec["questions"] if q["question_number"] == "5")

    # Approve ONLY Q5 individually
    pvm.save_pilot_question_review(
        "PILOT_5093_p164",
        "5",
        validation_status="HUMAN_APPROVED",
        reviewer="Human Reviewer",
        question_statement=q5["question_statement"],
        option_a=q5["option_a"],
        option_b=q5["option_b"],
        option_c=q5["option_c"],
        option_d=q5["option_d"],
        math_visually_verified=True,
        reviewer_notes="Q5 verified against 300-DPI crop",
    )

    # Page status REJECTED and audit history must remain strictly preserved
    saved_all = json.loads(tmp_approvals.read_text(encoding="utf-8"))
    assert saved_all["PILOT_5093_p164"]["validation_status"] == "REJECTED"
    assert saved_all["PILOT_5093_p164"]["audit_history"][0]["validation_status"] == "REJECTED"

    # Promotion gate promotes Q5 individually while keeping the other 7 MCQs pending
    gate = pvm.evaluate_pilot_promotion_gate(write_report=True)
    assert gate["summary"]["question_level_total_tracked"] == 8
    assert gate["summary"]["question_level_promotion_eligible"] == 1
    assert gate["summary"]["question_level_pending_human_approval"] == 7
    q5_gate = next(q for q in gate["question_level_promotion"] if q["question_id"] == "PILOT_5093_p164_Q5")
    assert q5_gate["gate_decision"] == "QUESTION_PROMOTION_ELIGIBLE"
    assert q5_gate["page_status_preserved"] == "REJECTED"

