"""
Phase 6F: Mandatory Regression Tests for Official Exercise 3.20 Answer-Key Recovery
and Phase 6E Tamil Script / Cross-Script Contamination Validation.
"""
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "backend"))
if str(REPO_ROOT / "corpus_engine") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "corpus_engine"))

from app.services.math_answer_verifier import verify_math_mcq
from app.services.school_answer_intelligence_service import (
    validate_generated_answer,
    validate_tamil_script_hygiene,
)
import ocr_verification.official_answer_key_manager as oakm

KEY_DIR = REPO_ROOT / "corpus_engine" / "data" / "phase5" / "official_answer_keys" / "doc5093_p359"
EXTRACTION_PATH = KEY_DIR / "ex320_official_key_extraction.json"


def test_ex320_extraction_mapping_labels_and_sympy_agreement():
    assert EXTRACTION_PATH.exists()
    assert (KEY_DIR / "doc5093_p359_full.png").exists()
    assert (KEY_DIR / "doc5093_p359_ex320_table.png").exists()

    data = json.loads(EXTRACTION_PATH.read_text(encoding="utf-8"))
    summary = data["summary"]
    assert summary["doc_id"] == 5093
    assert summary["page_number"] == 359
    assert summary["total_extracted"] == 8
    assert summary["matched_to_p164_questions"] == 8
    assert summary["sympy_agrees_count"] == 7
    assert summary["sympy_conflicts_count"] == 0
    assert summary["sympy_unsupported_count"] == 1
    assert summary["official_verification_claimed"] is False

    expected_labels = {
        "1": "(ஈ)", "2": "(அ)", "3": "(ஆ)", "4": "(அ)",
        "5": "(ஆ)", "6": "(இ)", "7": "(ஈ)", "8": "(ஆ)",
    }
    for e in data["entries"]:
        qn = str(e["question_number"])
        assert e["promoted_question_id"] == f"BB_TM_V2_5093_P164_Q{qn}"
        assert e["gemini_extracted_label"] == expected_labels[qn]
        assert e["mapped_option_text"].strip()
        assert e["human_verification_status"] == "PENDING_HUMAN_APPROVAL"
        if qn != "1":
            assert e["comparison_status"] == "AGREES_WITH_SYMPY"


def test_conflicting_answer_detection_never_auto_resolved():
    data = json.loads(EXTRACTION_PATH.read_text(encoding="utf-8"))
    q2 = next(e for e in data["entries"] if str(e["question_number"]) == "2")
    # Simulate conflicting answer (இ) vs SymPy-verified (அ)
    res = verify_math_mcq(
        question_text=q2["question_statement"],
        options=q2["question_options"],
        ai_answer_text="சரியான விடை: (இ) $x = -1, y = -2, z = 3$",
    )
    assert res.status == "VERIFICATION_FAILED"
    assert res.verified_option_label == "அ"
    assert res.ai_selected_option == "இ"
    assert res.ai_agrees_with_verifier is False


def test_human_approval_required_for_official_key_status(tmp_path, monkeypatch):
    tmp_approvals = tmp_path / "ex320_human_approvals.json"
    monkeypatch.setattr(oakm, "APPROVALS_PATH", tmp_approvals)
    orig_bytes = EXTRACTION_PATH.read_bytes()

    before = oakm.get_ex320_review_payload()
    assert before["summary"]["human_approved_count"] == 0
    assert before["summary"]["official_verification_complete"] is False

    oakm.save_ex320_human_approval(
        "2",
        validation_status="OFFICIAL_ANSWER_KEY_VERIFIED",
        reviewer="Human Reviewer",
        approved_option_label="(அ)",
        approved_option_text="$x = 1, y = 2, z = 3$",
        reviewer_notes="Verified against Page 359 table crop",
    )
    after = oakm.get_ex320_review_payload()
    assert after["summary"]["human_approved_count"] == 1
    assert after["summary"]["pending_human_approval_count"] == 7
    assert EXTRACTION_PATH.read_bytes() == orig_bytes


def test_phase6e_malayalam_and_cross_script_contamination_detected():
    malayalam_contaminated = (
        "விடை: (ஆ) $\\left(y + \\frac{1}{y}\\right)^{2}$\n"
        "ഓരോ மாற்றாகச் சோதித்துச் சமம் அல்லாததைக் கண்டறிதல்."
    )
    ok, issues = validate_tamil_script_hygiene(malayalam_contaminated)
    assert ok is False
    assert any("Malayalam" in iss for iss in issues)

    val_ok, val_issues = validate_generated_answer(
        answer_text=malayalam_contaminated,
        question={"subject": "Mathematics", "medium": "Tamil", "marks": 1, "question_type": "multiple_choice"},
        cited_pages=[164],
        available_pages=[164],
    )
    assert val_ok is False
    assert any("Malayalam" in iss for iss in val_issues)


def test_phase6e_clean_tamil_unicode_english_terms_and_latex_preserved():
    clean_tamil = (
        "சரியான விடை: (ஆ) $\\left(y + \\frac{1}{y}\\right)^{2}$\n"
        "விளக்கம்: கொடுக்கப்பட்ட Algebraic expression $y^{2} + \\frac{1}{y^{2}}$ உடன் ஒப்பிட, "
        "$\\left(y + \\frac{1}{y}\\right)^{2} = y^{2} + \\frac{1}{y^{2}} + 2$ ஆகும். "
        "எனவே இது $y^{2} + \\frac{1}{y^{2}}$ -க்குச் சமம் இல்லை."
    )
    ok, issues = validate_tamil_script_hygiene(clean_tamil)
    assert ok is True
    assert issues == []

    val_ok, val_issues = validate_generated_answer(
        answer_text=clean_tamil,
        question={"subject": "Mathematics", "medium": "Tamil", "marks": 1, "question_type": "multiple_choice"},
        cited_pages=[164],
        available_pages=[164],
    )
    assert val_ok is True
    assert val_issues == []


def test_phase6g_6h_all_8_official_keys_human_approved_and_integrated():
    import sqlite3
    from app.services.school_answer_intelligence_service import get_verified_official_answer_key

    # 1. Verify all 8 human approvals persisted
    approvals = json.loads((KEY_DIR / "ex320_human_approvals.json").read_text(encoding="utf-8"))
    assert len(approvals) == 8
    for i in range(1, 9):
        assert approvals[str(i)]["validation_status"] == "OFFICIAL_ANSWER_KEY_VERIFIED"

    # 2. Verify all 8 integrated into registry & Q7 absolute-value bars preserved
    for i in range(1, 9):
        qid = f"BB_TM_V2_5093_P164_Q{i}"
        entry = get_verified_official_answer_key(qid)
        assert entry is not None
        assert entry["answer_key_source_page"] == 359
        assert entry["validation_status"] == "OFFICIAL_ANSWER_KEY_VERIFIED"
        if i == 7:
            assert r"\left|\frac{xz^{2}}{y}\right|" in entry["official_option_text"]

    # 3. Verify linked in corpus DB (read-only check) & Page 164 REJECTED status preserved
    conn = sqlite3.connect(f"file:{REPO_ROOT / 'corpus_engine' / 'data' / 'database' / 'tn_class10_corpus.db'}?mode=ro", uri=True)
    rows = conn.execute(
        "SELECT question_id, answer_provenance, answer_source_page FROM book_back_questions WHERE question_id LIKE 'BB_TM_V2_5093_P164_Q%'"
    ).fetchall()
    conn.close()
    assert len(rows) == 8
    assert all(r[1] == "TEXTBOOK_VERIFIED" and r[2] == 359 for r in rows)

    p_appr = json.loads((REPO_ROOT / "corpus_engine" / "data" / "phase5" / "tamil_pilot_30" / "pilot_human_approvals.json").read_text(encoding="utf-8"))
    assert p_appr["PILOT_5093_p164"]["validation_status"] == "REJECTED"


def test_phase6i_conflict_between_official_key_and_sympy_routes_to_needs_review(monkeypatch):
    import app.services.school_answer_intelligence_service as sais
    from app.core.database import SessionLocal

    # Simulate a conflicting official key for Q2: official=(இ) vs SymPy=(அ)
    fake_conflict_key = {
        "question_id": "BB_TM_V2_5093_P164_Q2",
        "official_option_letter": "இ",
        "official_option_label": "(இ)",
        "official_option_text": "$x = -1, y = -2, z = 3$",
        "canonical_answer": "(இ) $x = -1, y = -2, z = 3$",
        "answer_key_source_page": 359,
        "validation_status": "OFFICIAL_ANSWER_KEY_VERIFIED",
    }
    monkeypatch.setattr(sais, "get_verified_official_answer_key", lambda qid: fake_conflict_key)

    called = {"gemini": False}
    monkeypatch.setattr(sais.GeminiAIService, "_call_gemini_raw", lambda **kw: called.__setitem__("gemini", True) or "")

    db = SessionLocal()
    try:
        res = sais.SchoolAnswerIntelligenceService.get_or_generate_answer(
            db=db,
            question_id="BB_TM_V2_5093_P164_Q2",
            user_id=1,
            force_regenerate=True,
        )
    finally:
        db.close()

    assert res["provenance"] == "NEEDS_REVIEW"
    assert res["review_status"] == "NEEDS_REVIEW"
    assert res["validation_passed"] is False
    assert called["gemini"] is False  # Never silently overrode or called Gemini on conflict

