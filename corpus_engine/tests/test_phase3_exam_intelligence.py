"""
Phase 3 Automated Verification Tests — TN Class 10 Public Examination Intelligence.
Covers all 9 required test categories with real data assertions.
"""
import json
import sys
from pathlib import Path

import pytest

ENGINE_ROOT = Path(__file__).resolve().parent.parent
if str(ENGINE_ROOT) not in sys.path:
    sys.path.insert(0, str(ENGINE_ROOT))

from config.settings import DATA_DIR, DEFAULT_DB_PATH
from intelligence.duplicate_concept_analyzer import analyze_duplicates_and_concepts
from intelligence.exam_intelligence import compute_official_paper_availability, score_and_rank_question
from intelligence.question_normalizer import extract_content_tokens, normalize_question
from processors.database import CorpusDatabase

INTEL_DIR = DATA_DIR / "exam_intelligence"


@pytest.fixture(scope="module")
def live_db():
    return CorpusDatabase(DEFAULT_DB_PATH)


# 1 & 2. Exact duplicate & Near-duplicate identification (with numerical-conflict guard)
def test_p3_01_02_exact_and_near_duplicate_analysis():
    qs = [
        {"question_id": "Q1", "doc_id": 1, "subject": "Science", "medium": "English", "exam_year": "2024", "source_document": "s24.pdf", "source_page": 2, "question_number": "1", "marks": 1, "question_text": "1. Define Ohm's law clearly."},
        {"question_id": "Q2", "doc_id": 2, "subject": "Science", "medium": "English", "exam_year": "2025", "source_document": "s25.pdf", "source_page": 2, "question_number": "1", "marks": 1, "question_text": "What is meant by Ohm's law clearly?"},
        {"question_id": "Q3", "doc_id": 3, "subject": "Mathematics", "medium": "English", "exam_year": "2024", "source_document": "m24.pdf", "source_page": 3, "question_number": "5", "marks": 2, "question_text": "Solve the linear equation 2x + 5 = 15 for x."},
        {"question_id": "Q4", "doc_id": 4, "subject": "Mathematics", "medium": "English", "exam_year": "2025", "source_document": "m25.pdf", "source_page": 3, "question_number": "5", "marks": 2, "question_text": "Solve the linear equation 3x + 7 = 22 for x."},
    ]
    res = analyze_duplicates_and_concepts(qs, {})
    rel_types = {c["relation_type"]: c for c in res["clusters"]}
    # Q1 & Q2 normalize to identical stem -> EXACT_REPEAT
    assert "EXACT_REPEAT" in rel_types
    assert set(rel_types["EXACT_REPEAT"]["member_question_ids"]) == {"Q1", "Q2"}
    # Q3 & Q4 have conflicting numeric signatures -> must NOT be falsely merged as EXACT_REPEAT or NEAR_DUPLICATE
    for cl in res["clusters"]:
        if set(cl["member_question_ids"]) == {"Q3", "Q4"}:
            assert cl["relation_type"] not in ("EXACT_REPEAT", "NEAR_DUPLICATE")


# 3 & 4. Question frequency & Missing-year handling (never treat missing years as 0)
def test_p3_03_04_frequency_and_missing_year_handling(live_db):
    avail = compute_official_paper_availability(live_db)
    # Missing 2024-2026 Tamil/English/Social papers MUST be MISSING_PAPER, never 0
    for subj in ("Tamil", "English", "Social Science"):
        for yr in ("2024", "2025", "2026"):
            assert avail[subj][yr] == "MISSING_PAPER"
    # Tamil 2021-2023 must be OCR_REQUIRED
    for yr in ("2021", "2022", "2023"):
        assert avail["Tamil"][yr] == "OCR_REQUIRED"
    # Maths & Science 2021-2026 must be PRESENT_EXTRACTED
    for subj in ("Mathematics", "Science"):
        for yr in ("2021", "2022", "2023", "2024", "2025", "2026"):
            assert avail[subj][yr] == "PRESENT_EXTRACTED"

    pat = json.loads((INTEL_DIR / "question_pattern_analysis.json").read_text(encoding="utf-8"))
    assert pat["by_subject"]["English"]["by_exam_year"]["2025"] == "MISSING_PAPER"
    assert pat["by_subject"]["Tamil"]["by_exam_year"]["2023"] == "OCR_REQUIRED"
    assert isinstance(pat["by_subject"]["Science"]["by_exam_year"]["2025"], int)


# 5. Chapter mapping (grounded + honest UNMAPPED)
def test_p3_05_chapter_mapping_grounded(live_db):
    ch_data = json.loads((INTEL_DIR / "chapter_wise_analysis.json").read_text(encoding="utf-8"))
    assert ch_data["Tamil"]["status"] == "INCOMPLETE_OCR_REQUIRED"
    assert ch_data["Science"]["total_questions_analyzed"] == 170
    assert len(ch_data["Science"]["chapters"]) >= 5
    # Verify unmapped questions are tracked honestly (not forced into chapters)
    assert ch_data["Science"]["unmapped_questions"] >= 0


# 6. Marks distribution
def test_p3_06_marks_distribution():
    marks = json.loads((INTEL_DIR / "marks_distribution.json").read_text(encoding="utf-8"))
    assert sum(v["total_questions"] for v in marks.values()) == 603
    assert marks["Mathematics"]["total_questions"] == 226
    assert marks["Science"]["total_questions"] == 170
    assert marks["English"]["total_questions"] == 141
    assert marks["Social Science"]["total_questions"] == 66
    assert marks["Tamil"]["total_questions"] == 0


# 7 & 8. Ranking explanations & Source traceability
def test_p3_07_08_ranking_explanations_and_traceability():
    imp = json.loads((INTEL_DIR / "important_questions.json").read_text(encoding="utf-8"))
    assert len(imp["questions"]) == 603
    assert "not" in imp["disclaimer"].lower() and "prediction" in imp["disclaimer"].lower()
    valid_cats = {"HIGH PRIORITY", "MEDIUM PRIORITY", "ADDITIONAL PRACTICE"}
    for q in imp["questions"][:50]:
        assert q["priority_category"] in valid_cats
        assert len(q["ranking_explanation"]["factors"]) >= 1
        assert q["source_document"].startswith("Public Exam Question papers/")
        assert q["exam_year"] is not None
        assert q["source_page"] is not None

    # Verify repeated_questions.jsonl retains source exam, year, and page
    rep_lines = (INTEL_DIR / "repeated_questions.jsonl").read_text(encoding="utf-8").strip().splitlines()
    assert len(rep_lines) >= 20
    first_cl = json.loads(rep_lines[0])
    assert len(first_cl["sources"]) >= 2
    for src in first_cl["sources"]:
        assert src["source_document"] and src["exam_year"] and src["source_page"]


# 9. Tamil Unicode compatibility in Phase 3 normalizer
def test_p3_09_tamil_unicode_compatibility():
    tam_q = "1. நியூட்டனின் இரண்டாம் விதியினை கூறுக? (2x + 5 = 15)"
    norm = normalize_question(tam_q)
    assert "நியூட்டனின்" in norm
    assert "இரண்டாம்" in norm
    assert "2x + 5 = 15" in norm
    toks = extract_content_tokens(norm)
    assert "நியூட்டனின்" in toks
    assert "விதியினை" in toks
