"""
CLI entry point for the independent Tamil Nadu Class 10 Corpus Processing Engine.
Examples:
  python run.py --scan --priority 1 --export --report
  python run.py --priority 1 --batch-size 5 --resume
  python run.py --retry-failed
"""
import argparse
import sys
from pathlib import Path

ENGINE_ROOT = Path(__file__).resolve().parent
if str(ENGINE_ROOT) not in sys.path:
    sys.path.insert(0, str(ENGINE_ROOT))

from config.settings import DATA_DIR, DEFAULT_DATASET_ROOT, DEFAULT_DB_PATH, ensure_output_dirs
from exporters.exporter import export_all
from exporters.textbook_exporter import export_textbook_intelligence, run_ocr_sample_verification
from intelligence.exam_intelligence import run_phase3_exam_intelligence
from processors.cross_medium_linker import link_cross_medium_chapters
from processors.database import CorpusDatabase
from processors.guide_matcher import inspect_answer_guides
from processors.pipeline import run_batch_pipeline
from processors.textbook_parser import parse_all_textbooks
from reports.report_generator import generate_processing_report
from scanners.inventory_scanner import scan_inventory


def main() -> int:
    parser = argparse.ArgumentParser(description="TN Class 10 Corpus Processing Engine (Independent Offline Pipeline)")
    parser.add_argument("--dataset-root", type=Path, default=DEFAULT_DATASET_ROOT, help="Read-only dataset directory")
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR, help="Output data directory")
    parser.add_argument("--scan", action="store_true", help="Scan dataset directory into inventory DB")
    parser.add_argument("--priority", type=int, choices=[1, 2, 3, 4], default=None, help="Process only a specific priority tier")
    parser.add_argument("--batch-size", type=int, default=10, help="Batch size for processing")
    parser.add_argument("--limit", type=int, default=None, help="Maximum documents to process in this run")
    parser.add_argument("--retry-failed", action="store_true", help="Retry only EXTRACTION_FAILED documents")
    parser.add_argument("--force", action="store_true", help="Reprocess already completed documents")
    parser.add_argument("--export", action="store_true", help="Export CSV and JSONL artifacts")
    parser.add_argument("--report", action="store_true", help="Generate Markdown and JSON processing reports")
    parser.add_argument("--phase2-textbooks", action="store_true", help="Run Phase 2 Textbook Intelligence (chapters, topics, book-back, guides, cross-medium)")
    parser.add_argument("--ocr-sample", action="store_true", help="Run 4-page representative OCR sample verification")
    parser.add_argument("--phase3-exam-intel", action="store_true", help="Run Phase 3 Official Public Examination Intelligence")
    args = parser.parse_args()

    dirs = ensure_output_dirs(args.data_dir)
    db_path = dirs["database"] / DEFAULT_DB_PATH.name
    db = CorpusDatabase(db_path)

    if args.scan:
        print(f"[CorpusEngine] Scanning dataset inventory from: {args.dataset_root}", flush=True)
        scan_counts = scan_inventory(args.dataset_root, db, priority_filter=None, hash_on_scan=False)
        print(f"[CorpusEngine] Inventory scan complete: {scan_counts}", flush=True)

    if args.priority is not None or args.retry_failed:
        summary = run_batch_pipeline(
            dataset_root=args.dataset_root,
            db=db,
            data_dir=args.data_dir,
            priority_tier=args.priority,
            batch_size=args.batch_size,
            retry_failed_only=args.retry_failed,
            force=args.force,
            limit=args.limit,
            verbose=True,
        )
        print(f"[CorpusEngine] Batch processing summary: {summary}", flush=True)

    if args.export:
        out = export_all(db, args.data_dir)
        print(f"[CorpusEngine] Exported artifacts: {out}", flush=True)

    if args.report:
        rep = generate_processing_report(db, args.data_dir)
        print(f"[CorpusEngine] Generated report: {rep['md_path']}", flush=True)

    if args.ocr_sample:
        ocr_rep = run_ocr_sample_verification(args.dataset_root, db, args.data_dir)
        print(f"[CorpusEngine] OCR sample verification report: {ocr_rep['md_path']}", flush=True)

    if args.phase2_textbooks:
        tb_sum = parse_all_textbooks(db)
        print(f"[CorpusEngine] Phase 2 Textbook parsing summary: {tb_sum}", flush=True)
        guide_info = inspect_answer_guides(args.dataset_root, db)
        print(f"[CorpusEngine] Inspected {len(guide_info)} Answer Guides via PyMuPDF.", flush=True)
        cm = link_cross_medium_chapters(db)
        print(f"[CorpusEngine] Cross-medium chapter linking: {cm}", flush=True)
        tb_out = export_textbook_intelligence(db, args.data_dir, guide_info)
        print(f"[CorpusEngine] Exported textbook intelligence artifacts: {tb_out}", flush=True)

    if args.phase3_exam_intel:
        p3_res = run_phase3_exam_intelligence(db, args.data_dir)
        print(f"[CorpusEngine] Phase 3 Exam Intelligence summary: {p3_res}", flush=True)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
