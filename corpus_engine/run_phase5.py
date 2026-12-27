"""
Phase 5 CLI Runner — Academic Content Completion & Answer Intelligence Engine.
Executes:
  1. Answer Guide Extraction (all 8 Priority-2 guides via PyMuPDF)
  2. Book-Back Question-Answer Matching (against 2,363 book-back questions)
  3. Chapter Content & Topic Completion (65 English chapters incl. Science & Social Science)
  4. Tamil OCR Validation (reusing AutoOCRRouter — honest environment & 4-sample check)
  5. Answer Verification Engine & 6 JSONL/CSV Exports
"""
import json
import sys
from pathlib import Path

ENGINE_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ENGINE_ROOT))

from processors.answer_guide_engine import AnswerGuideEngine
from processors.answer_verification_engine import AnswerVerificationEngine
from processors.chapter_topic_enricher import ChapterTopicEnricher
from processors.database import CorpusDatabase
from processors.tamil_ocr_validator import TamilOCRValidator

DB_PATH = ENGINE_ROOT / "data" / "database" / "tn_class10_corpus.db"
DATASET_ROOT = Path(r"C:\Users\raghu\Downloads\10th")
EXPORT_DIR = ENGINE_ROOT / "data" / "phase5"


def main() -> None:
    db = CorpusDatabase(DB_PATH)

    print("[Phase 5] Step 1/5: Extracting all 8 answer guides...")
    guide_engine = AnswerGuideEngine(db=db, dataset_root=DATASET_ROOT)
    guide_summary = guide_engine.extract_all_guides()
    print(f"  Inspected={guide_summary['guides_inspected']} | Extracted={guide_summary['guides_extracted']} | OCR_Required={guide_summary['guides_ocr_required']} | Total Answers={guide_summary['total_answers_extracted']}")

    print("[Phase 5] Step 2/5: Matching guide answers to 2,363 book-back questions...")
    match_summary = guide_engine.match_answers_to_book_back()
    print(
        f"  Total={match_summary['total_book_back']} | Exact={match_summary['exact_matches']} | "
        f"FuzzyVerified={match_summary['fuzzy_verified_matches']} | NeedsReview={match_summary['uncertain_needs_review']} | "
        f"Unavailable={match_summary['answer_unavailable']}"
    )

    print("[Phase 5] Step 3/5: Enriching chapter topics & structured content sections (65 chapters)...")
    topic_enricher = ChapterTopicEnricher(db=db)
    topic_summary = topic_enricher.enrich_all_chapters()
    print(f"  Chapters={topic_summary['chapters_processed']} | TotalTopics={topic_summary['topics_total']} | TotalSections={topic_summary['sections_total']}")
    for subj, st in topic_summary["by_subject"].items():
        print(f"    {subj}: chapters={st['chapters']}, chapters_with_topics={st['chapters_with_topics']}, topics={st['topics']}, sections={st['sections']}")

    print("[Phase 5] Step 4/5: Running Tamil OCR environment check & 4-sample validation...")
    ocr_validator = TamilOCRValidator(db=db, dataset_root=DATASET_ROOT)
    ocr_summary = ocr_validator.run_validation()
    print(f"  TamilOCRReady={ocr_summary['tamil_ocr_ready']} | SamplesTested={ocr_summary['samples_tested']} | Passed={ocr_summary['samples_passed']}")

    print("[Phase 5] Step 5/5: Running Answer Verification Engine & exporting 6 JSONL/CSV files...")
    verifier = AnswerVerificationEngine(db=db, export_dir=EXPORT_DIR)
    ver_summary = verifier.verify_all_book_back_answers()
    export_paths = verifier.export_all_artifacts()
    print(
        f"  Evaluated={ver_summary['total_evaluated']} | GuideVerified={ver_summary['answer_guide_verified']} | "
        f"NeedsReview={ver_summary['needs_review']} | Unavailable={ver_summary['answer_unavailable']} | "
        f"HumanReviewFlagged={ver_summary['human_review_required']}"
    )

    full_summary = {
        "guide_extraction": guide_summary,
        "book_back_matching": match_summary,
        "topic_enrichment": topic_summary,
        "tamil_ocr_validation": ocr_summary,
        "answer_verification": ver_summary,
        "exports": export_paths,
    }
    summary_path = EXPORT_DIR / "phase5_run_summary.json"
    summary_path.write_text(json.dumps(full_summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[Phase 5] Done! Summary saved to {summary_path}")


if __name__ == "__main__":
    main()
