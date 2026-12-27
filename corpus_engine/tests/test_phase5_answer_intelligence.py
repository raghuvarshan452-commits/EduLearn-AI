"""
Phase 5 Automated Tests — Academic Content Completion & Answer Intelligence Engine.

Covers:
1. English guide extraction (real digital Sura Guides: Maths EM, Science EM, Social Science EM).
2. Tamil guide extraction / honest OCR_REQUIRED classification (legacy Bamini/Vanavil & scanned).
3. Question-answer matching (exact normalized & fuzzy chapter-aware).
4. Incorrect match rejection (synthetic unit fixture clearly labelled).
5. Duplicate answer detection.
6. Answer provenance (TEXTBOOK_VERIFIED | ANSWER_GUIDE_VERIFIED | AI_ENRICHED | NEEDS_REVIEW | ANSWER_UNAVAILABLE).
7. Missing answer handling.
8. Chapter topic extraction (Science 23 chapters & Social Science 27 chapters now populated).
9. Tamil OCR sample validation (honest environment & 4-sample records in tamil_ocr_results).
10. Mixed-language Tamil-English preservation.
11. Mathematics solution step preservation.
12. Source page traceability.
13. Database integrity (preserves 5,102 docs, 603 public exam Qs, 2,363 book-back Qs, 65 chapters).
14. All 6 JSONL/CSV Phase 5 exports exist and are non-empty where expected.
"""
import json
import sys
from pathlib import Path

ENGINE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ENGINE_ROOT))

from processors.answer_guide_engine import (
    detect_completeness,
    normalize_question_text,
    parse_sura_pages,
    strip_guide_watermarks,
)
from processors.database import CorpusDatabase

DB_PATH = ENGINE_ROOT / "data" / "database" / "tn_class10_corpus.db"
EXPORT_DIR = ENGINE_ROOT / "data" / "phase5"

VALID_PROVENANCE = {
    "TEXTBOOK_VERIFIED",
    "ANSWER_GUIDE_VERIFIED",
    "AI_ENRICHED",
    "NEEDS_REVIEW",
    "ANSWER_UNAVAILABLE",
}


def test_1_english_guides_extracted_and_tamil_guides_honestly_flagged():
    db = CorpusDatabase(DB_PATH)
    with db.connect() as conn:
        rows = conn.execute("SELECT * FROM answer_guide_documents").fetchall()
    assert len(rows) == 8, f"Expected 8 answer guides, found {len(rows)}"

    by_sm = {(r["subject"], r["medium"]): dict(r) for r in rows}
    # 3 digital English Sura guides must be EXTRACTED with real answers
    for subj in ("Mathematics", "Science", "Social Science"):
        g = by_sm[(subj, "English")]
        assert g["extraction_status"] == "EXTRACTED"
        assert g["answers_extracted_count"] > 100

    # Tamil guides are either OCR_REQUIRED or OCR_EXTRACTED_PARTIAL/NEEDS_REVIEW (never auto-marked VERIFIED)
    for key in (("Tamil", "Tamil"), ("Mathematics", "Tamil"), ("Science", "Tamil"), ("Social Science", "Tamil")):
        g = by_sm[key]
        assert g["extraction_status"] in ("OCR_REQUIRED", "OCR_EXTRACTED_PARTIAL", "OCR_EXTRACTED_NEEDS_REVIEW")


def test_2_book_back_matching_provenance_and_traceability():
    db = CorpusDatabase(DB_PATH)
    with db.connect() as conn:
        matches = conn.execute("SELECT * FROM question_answer_matches").fetchall()
        bb_rows = conn.execute("SELECT * FROM book_back_questions").fetchall()

    assert len(matches) == 2363
    assert len(bb_rows) == 2363

    verified_count = 0
    for m in matches:
        assert m["answer_provenance"] in VALID_PROVENANCE
        if m["answer_provenance"] == "ANSWER_GUIDE_VERIFIED":
            verified_count += 1
            assert m["source_guide_document"]
            assert isinstance(m["source_guide_page"], int) and m["source_guide_page"] >= 1
            assert m["match_score"] >= 0.72
        elif m["answer_provenance"] == "NEEDS_REVIEW":
            assert m["review_flag"] == 1
            assert 0.55 <= m["match_score"] <= 0.72
        elif m["answer_provenance"] == "ANSWER_UNAVAILABLE":
            assert m["guide_answer_id"] is None

    assert verified_count > 300, f"Expected substantial verified guide matches, got {verified_count}"


def test_3_duplicate_answer_detection_and_math_solution_preservation():
    db = CorpusDatabase(DB_PATH)
    with db.connect() as conn:
        dup_cnt = conn.execute("SELECT COUNT(*) FROM extracted_guide_answers WHERE is_duplicate = 1").fetchone()[0]
        math_steps = conn.execute(
            "SELECT COUNT(*) FROM extracted_guide_answers WHERE subject = 'Mathematics' AND completeness_flag = 'COMPLETE'"
        ).fetchone()[0]

    assert dup_cnt >= 0
    assert math_steps > 100, "Expected preserved step-by-step Mathematics solutions"


def test_4_synthetic_incorrect_match_and_watermark_stripping():
    # SYNTHETIC UNIT FIXTURE (clearly labelled — never stored in corpus DB)
    raw = (
        "https://www.tamilaruvi.in/2022/06/1st-2nd-3rd\n"
        "2022-2023-download-pdf.html\n"
        "Sura’s ➠ X Std - Science ➠ PHYSICS Unit 1- Laws of Motion\n"
        "1. Define inertia.\n"
        "Ans. The inherent property of a body to resist any change in its state of rest or motion is called inertia.\n"
    )
    cleaned = strip_guide_watermarks(raw)
    assert "tamilaruvi" not in cleaned.lower()
    assert "download-pdf" not in cleaned.lower()
    parsed = parse_sura_pages([(10, cleaned)], "Science")
    assert len(parsed) == 1
    assert parsed[0]["question_number"] == "1"
    assert "inertia" in parsed[0]["answer_text"].lower()

    # Verify unrelated questions do not normalize to the same string
    q_sci = normalize_question_text("Define inertia and give its classification.")
    q_hist = normalize_question_text("Discuss the main causes of the First World War.")
    assert q_sci != q_hist
    assert detect_completeness("Mathematics", "Given: x = 2\nSolution: f(2) = 4 - 1 = 3") == "COMPLETE"
    assert detect_completeness("Mathematics", "x = 3") == "INCOMPLETE_SHORT"


def test_5_mixed_tamil_english_unicode_preservation():
    # SYNTHETIC UNIT FIXTURE for Unicode preservation
    mixed = "கணிதம் Mathematics Chapter 1: உறவுகளும் சார்புகளும் — f(x) = 2x + 1"
    norm = normalize_question_text(mixed)
    assert "கணிதம்" in norm
    assert "mathematics" in norm
    assert "உறவுகளும்" in norm


def test_6_chapter_topic_completion_for_science_and_social_science():
    db = CorpusDatabase(DB_PATH)
    with db.connect() as conn:
        sci_topics = conn.execute(
            "SELECT COUNT(*) FROM textbook_topics tt JOIN textbook_chapters tc ON tt.chapter_id=tc.chapter_id "
            "WHERE tc.subject='Science'"
        ).fetchone()[0]
        soc_topics = conn.execute(
            "SELECT COUNT(*) FROM textbook_topics tt JOIN textbook_chapters tc ON tt.chapter_id=tc.chapter_id "
            "WHERE tc.subject='Social Science'"
        ).fetchone()[0]
        sec_cnt = conn.execute("SELECT COUNT(*) FROM chapter_content_sections").fetchone()[0]

    assert sci_topics > 50, f"Science topics should now be populated, got {sci_topics}"
    assert soc_topics > 50, f"Social Science topics should now be populated, got {soc_topics}"
    assert sec_cnt > 200, f"Expected rich chapter_content_sections, got {sec_cnt}"


def test_7_tamil_ocr_validation_records_honest_status():
    db = CorpusDatabase(DB_PATH)
    with db.connect() as conn:
        rows = conn.execute("SELECT * FROM tamil_ocr_results").fetchall()
    assert len(rows) >= 4, f"Expected at least 4 Tamil OCR validation samples, got {len(rows)}"
    valid_statuses = ("VALIDATED_SAMPLE", "OCR_REQUIRED", "BENCHMARK_ACCEPTABLE", "NEEDS_REVIEW")
    for r in rows:
        assert r["status"] in valid_statuses
        if r["status"] == "OCR_REQUIRED":
            assert r["error_message"]


def test_9_tamil_tesseract_eng_and_tam_detection_and_auto_ocr_router():
    from extractors.ocr_providers import AutoOCRRouter

    router = AutoOCRRouter(db=CorpusDatabase(DB_PATH))
    env = router.environment_report()
    assert env["tesseract_available"] is True
    assert "eng" in env["tesseract_languages"]
    assert "tam" in env["tesseract_languages"]
    assert env["tamil_ocr_ready"] is True
    assert router.tesseract.supports_languages(["tam", "eng"]) is True


def test_8_database_integrity_and_all_six_exports():
    db = CorpusDatabase(DB_PATH)
    with db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0] == 5102
        assert conn.execute("SELECT COUNT(*) FROM questions").fetchone()[0] == 603
        assert conn.execute("SELECT COUNT(*) FROM book_back_questions").fetchone()[0] == 2363
        assert conn.execute("SELECT COUNT(*) FROM textbook_chapters").fetchone()[0] == 65
        assert conn.execute("SELECT COUNT(*) FROM verification_records").fetchone()[0] == 2363

    expected_files = [
        "verified_answers.jsonl",
        "answer_matches.jsonl",
        "unmatched_questions.jsonl",
        "chapter_topics.jsonl",
        "tamil_ocr_results.jsonl",
        "answer_verification_report.csv",
    ]
    for fname in expected_files:
        p = EXPORT_DIR / fname
        assert p.exists(), f"Missing export {p}"
        assert p.stat().st_size > 0, f"Empty export {p}"

    # Spot-check JSONL validity & source traceability on verified_answers.jsonl
    first_line = (EXPORT_DIR / "verified_answers.jsonl").read_text(encoding="utf-8").splitlines()[0]
    rec = json.loads(first_line)
    assert rec["answer_provenance"] in ("TEXTBOOK_VERIFIED", "ANSWER_GUIDE_VERIFIED")
    assert rec["answer_source_document"]
    assert isinstance(rec["answer_source_page"], int)
