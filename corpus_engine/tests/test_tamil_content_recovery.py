"""
Automated Tests — Phase 5 Tamil Content Recovery (Steps 2–7).
Verifies:
1. Configurable OCR settings (300 DPI, tam+eng, PSM 3).
2. Step 5 formula safeguards (detects corrupted exponents/units/equations; never silently alters text; never marks VERIFIED).
3. Step 2 (3/3 Tamil Public Exams, 32/32 pages), Step 3 (4 Tamil Answer Guides Batch 1), Step 4 (4 Tamil Textbooks Batch 1)
   checkpoints in `tamil_ocr_pages` + separate raw & cleaned text files on disk.
4. Zero OCR output promoted to VERIFIED; prior OCR benchmark & audit records preserved.
5. Step 6 exact reconciliation (1,444 - 66 = 1,378; 227 + 24 = 251; 2,363 unique book-back Qs).
6. All 7 required reports exist under corpus_engine/data/phase5/tamil_content_recovery/.
"""
import json
import sys
from pathlib import Path

ENGINE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ENGINE_ROOT))

from config.ocr_config import load_ocr_config
from processors.database import CorpusDatabase
from processors.formula_safeguards import inspect_formula_safeguards

DB_PATH = ENGINE_ROOT / "data" / "database" / "tn_class10_corpus.db"
OUT_ROOT = ENGINE_ROOT / "data" / "phase5" / "tamil_content_recovery"


def test_1_configurable_ocr_settings():
    cfg = load_ocr_config()
    assert cfg.dpi == 300
    assert cfg.psm == 3
    assert cfg.lang_string == "tam+eng"
    assert cfg.max_workers >= 2


def test_2_formula_safeguards_detect_corruption_without_silent_edits():
    # SYNTHETIC UNIT FIXTURE based on actual benchmark Q3 output
    corrupted = "3. பொது வாயு மாறிலியின் மதிப்பு: (a) 3.81J mol~!K7! (d) 8.31] மோல்” 11 1"
    res = inspect_formula_safeguards(corrupted, "Science")
    assert res["requires_review"] is True
    assert res["route_to_vision_recommended"] is True
    assert res["recommended_status"] == "NEEDS_REVIEW"
    assert res["recommended_status"] != "VERIFIED"
    assert res["corruption_hits"] >= 1

    # Pure Tamil prose page should not falsely trigger formula review
    prose = "அன்னை மொழியே! அழகு நிறைந்த செழுந்தமிழே! பத்துப்பாட்டே! எட்டுத்தொகையே!"
    res_p = inspect_formula_safeguards(prose, "Tamil")
    assert res_p["requires_review"] is False
    assert res_p["recommended_status"] == "OCR_EXTRACTED"


def test_3_step2_step3_step4_checkpoints_and_separate_raw_cleaned_files():
    db = CorpusDatabase(DB_PATH)
    with db.connect() as conn:
        pe_cnt = conn.execute("SELECT COUNT(*) FROM tamil_ocr_pages WHERE stage = 'public_exam'").fetchone()[0]
        ag_cnt = conn.execute("SELECT COUNT(*) FROM tamil_ocr_pages WHERE stage = 'answer_guide'").fetchone()[0]
        tb_cnt = conn.execute("SELECT COUNT(*) FROM tamil_ocr_pages WHERE stage = 'textbook'").fetchone()[0]
        sample = conn.execute(
            "SELECT raw_file_path, cleaned_file_path, processing_status FROM tamil_ocr_pages LIMIT 5"
        ).fetchall()
        # Verify prior benchmark audit rows in tamil_ocr_results were preserved
        prior_audit = conn.execute("SELECT COUNT(*) FROM tamil_ocr_results").fetchone()[0]
        # Verify ZERO Tamil guide answers were auto-promoted to VERIFIED
        tam_verified = conn.execute(
            "SELECT COUNT(*) FROM extracted_guide_answers WHERE medium = 'Tamil' AND verification_status = 'VERIFIED'"
        ).fetchone()[0]

    assert pe_cnt == 32, f"Expected all 32 Tamil Public Exam pages, got {pe_cnt}"
    assert ag_cnt >= 48, f"Expected >= 48 Tamil Answer Guide pages, got {ag_cnt}"
    assert tb_cnt >= 60, f"Expected >= 60 Tamil Textbook pages, got {tb_cnt}"
    assert prior_audit >= 8
    assert tam_verified == 0

    for r in sample:
        assert Path(r["raw_file_path"]).exists()
        assert Path(r["cleaned_file_path"]).exists()
        assert r["raw_file_path"] != r["cleaned_file_path"]
        assert r["processing_status"] != "VERIFIED"


def test_4_step6_reconciliation_and_all_seven_reports_exist():
    expected_reports = [
        "tamil_public_exam_ocr_report.md",
        "tamil_answer_guide_extraction_report.md",
        "tamil_textbook_extraction_report.md",
        "tamil_formula_review_report.md",
        "tamil_answer_verification_report.md",
        "tamil_content_coverage_report.md",
        "tamil_content_recovery_results.json",
    ]
    for fname in expected_reports:
        p = OUT_ROOT / fname
        assert p.exists(), f"Missing report: {p}"
        assert p.stat().st_size > 0, f"Empty report: {p}"

    results = json.loads((OUT_ROOT / "tamil_content_recovery_results.json").read_text(encoding="utf-8"))
    rec = results["step6_reconciliation"]
    assert rec["total_unique_book_back_questions"] == 2363
    assert sum(rec["verified_engine_counts"].values()) == 2363
    assert rec["discrepancy_1444_vs_1378_explained"]["downgraded_to_needs_review_for_completeness"] == 66
    assert rec["discrepancy_227_vs_251_explained"]["total_human_review_flagged"] == 251
    assert rec["tamil_ocr_promoted_to_verified"] == 0
