"""
CLI Runner for Phase 5 Tamil Content Recovery (Steps 2–7).
Supports sequential, resumable execution per step with configurable OCR settings.
"""
import argparse
import json
import sys
from pathlib import Path

ENGINE_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ENGINE_ROOT))

from processors.database import CorpusDatabase
from processors.tamil_recovery_engine import TamilRecoveryEngine

DB_PATH = ENGINE_ROOT / "data" / "database" / "tn_class10_corpus.db"
DATASET_ROOT = Path(r"C:\Users\raghu\Downloads\10th")
OUT_ROOT = ENGINE_ROOT / "data" / "phase5" / "tamil_content_recovery"


def main():
    ap = argparse.ArgumentParser(description="Phase 5 Tamil Content Recovery (Steps 2-7)")
    ap.add_argument("--step", choices=["2", "3", "4", "6-7", "all"], required=True)
    ap.add_argument("--max-guide-pages", type=int, default=None, help="Optional page cap per Tamil answer guide (resumable)")
    ap.add_argument("--max-textbook-pages", type=int, default=None, help="Optional page cap per Tamil textbook (resumable)")
    ap.add_argument("--doc-id", type=int, default=None, help="Optional single doc_id to process in this controlled batch")
    args = ap.parse_args()

    db = CorpusDatabase(DB_PATH)
    engine = TamilRecoveryEngine(db=db, dataset_root=DATASET_ROOT, output_root=OUT_ROOT)

    state_file = OUT_ROOT / "_step_state.json"
    state = json.loads(state_file.read_text(encoding="utf-8")) if state_file.exists() else {}

    if args.step in ("2", "all"):
        print("[Step 2] Processing eligible Tamil Public Exam PDFs (300 DPI, tam+eng, PSM 3)...", flush=True)
        s2 = engine.run_step2_public_exams()
        state["step2"] = s2
        state_file.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
        print(
            f"  Step 2 DONE: docs={s2['documents_completed']}/{s2['documents_discovered']} | "
            f"pages={s2['pages_processed']}/{s2['total_pages']} | ok={s2['pages_ocr_extracted']} | "
            f"review={s2['pages_needs_review']} | failed={s2['pages_failed']} | "
            f"tamil_chars={s2['tamil_chars_recovered']:,} | time={s2['wall_seconds']}s",
            flush=True,
        )

    if args.step in ("3", "all"):
        print(f"[Step 3] Processing 4 Tamil Answer Guides (cap={args.max_guide_pages}, doc_id={args.doc_id})...", flush=True)
        s3 = engine.run_step3_answer_guides(max_pages_per_guide=args.max_guide_pages, only_doc_id=args.doc_id)
        state["step3"] = s3
        state_file.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
        print(
            f"  Step 3 DONE: pages={s3['pages_processed']}/{s3['total_pages']} (rem={s3['pages_remaining']}) | "
            f"ok={s3['pages_ocr_extracted']} | review={s3['pages_needs_review']} | failed={s3['pages_failed']} | "
            f"tamil_chars={s3['tamil_chars_recovered']:,} | qa_pairs={s3['total_qa_pairs_extracted']} | time={s3['wall_seconds']}s",
            flush=True,
        )

    if args.step in ("4", "all"):
        print(f"[Step 4] Processing 4 Tamil Textbooks (cap={args.max_textbook_pages}, doc_id={args.doc_id})...", flush=True)
        s4 = engine.run_step4_textbooks(max_pages_per_book=args.max_textbook_pages, only_doc_id=args.doc_id)
        state["step4"] = s4
        state_file.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
        print(
            f"  Step 4 DONE: pages={s4['pages_processed']}/{s4['total_pages']} (rem={s4['pages_remaining']}) | "
            f"ok={s4['pages_ocr_extracted']} | review={s4['pages_needs_review']} | formula_review={s4['formula_review_pages']} | "
            f"failed={s4['pages_failed']} | tamil_chars={s4['tamil_chars_recovered']:,} | time={s4['wall_seconds']}s",
            flush=True,
        )

    if args.step in ("6-7", "all"):
        print("[Step 6-7] Reconciling Answer Verification & generating all 7 reports...", flush=True)
        full = engine.run_step6_and_step7_reports(
            state.get("step2", {}), state.get("step3", {}), state.get("step4", {})
        )
        rec = full["step6_reconciliation"]
        print(
            f"  Step 6-7 DONE: verified={rec['verified_engine_counts']} | "
            f"1444->1378: {rec['discrepancy_1444_vs_1378_explained']['identity_check']} | "
            f"227->251: {rec['discrepancy_227_vs_251_explained']['identity_check']}",
            flush=True,
        )


if __name__ == "__main__":
    main()
