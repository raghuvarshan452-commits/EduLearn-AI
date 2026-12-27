"""
Resumable, batch-oriented corpus processing orchestrator.
Processes documents one-by-one in bounded batches without loading the full dataset into memory.
"""
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from config.settings import (
    STATUS_COMPLETED,
    STATUS_EXTRACTION_FAILED,
    STATUS_NEEDS_REVIEW,
    STATUS_OCR_REQUIRED,
    ensure_output_dirs,
)
from deduplication.deduplicator import (
    run_exact_file_deduplication,
    run_question_deduplication,
)
from extractors.pdf_extractor import extract_pdf_document
from processors.database import CorpusDatabase, utc_now_iso
from processors.question_extractor import extract_questions_from_exam_pages
from scanners.inventory_scanner import compute_sha256
from validators.quality_validator import validate_document_and_questions


def process_single_document(
    doc_meta: Dict[str, Any],
    dataset_root: Path,
    db: CorpusDatabase,
    extracted_text_dir: Path,
) -> Dict[str, Any]:
    """Process one PDF end-to-end: hash -> extract -> extract questions -> validate -> persist."""
    doc_id = doc_meta["doc_id"]
    pdf_path = dataset_root / Path(doc_meta["relative_path"])

    sha = doc_meta.get("sha256")
    if not sha and pdf_path.exists():
        sha = compute_sha256(pdf_path)

    ext_res = extract_pdf_document(pdf_path, doc_meta)

    questions: List[Dict[str, Any]] = []
    if ext_res.processing_status in (STATUS_COMPLETED, STATUS_NEEDS_REVIEW) and doc_meta["document_type"] != "Textbook":
        questions = extract_questions_from_exam_pages(doc_meta, ext_res.pages)

    ver_status, validated_qs, logs = validate_document_and_questions(
        doc_meta=doc_meta,
        pages=ext_res.pages,
        questions=questions,
        processing_status=ext_res.processing_status,
        extraction_confidence=ext_res.confidence,
    )

    # Persist pages, questions, validation logs, and document status
    if ext_res.pages:
        db.replace_document_pages(doc_id, ext_res.pages)
    if validated_qs:
        db.replace_document_questions(doc_id, validated_qs)
    if logs:
        db.add_validation_logs(logs)

    db.update_document_processing(
        doc_id=doc_id,
        sha256=sha,
        num_pages=ext_res.num_pages,
        extraction_tier=ext_res.extraction_tier,
        extraction_method=ext_res.extraction_method,
        extraction_confidence=ext_res.confidence,
        processing_status=ext_res.processing_status,
        verification_status=ver_status,
        error_message=ext_res.error_message,
    )

    # Save structured per-document page trace JSON for auditability
    if ext_res.pages:
        out_json = extracted_text_dir / f"doc_{doc_id:05d}.json"
        payload = {
            "doc_id": doc_id,
            "relative_path": doc_meta["relative_path"],
            "subject": doc_meta["subject"],
            "medium": doc_meta["medium"],
            "document_type": doc_meta["document_type"],
            "extraction_tier": ext_res.extraction_tier,
            "processing_status": ext_res.processing_status,
            "verification_status": ver_status,
            "num_pages": ext_res.num_pages,
            "pages": [
                {
                    "page_number": p["page_number"],
                    "char_count": p["char_count"],
                    "tamil_char_count": p["tamil_char_count"],
                    "watermark_only": p["watermark_only"],
                    "ocr_required": p["ocr_required"],
                    "encoding_issue": p["encoding_issue"],
                    "cleaned_text": p["cleaned_text"],
                }
                for p in ext_res.pages
            ],
        }
        out_json.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    return {
        "doc_id": doc_id,
        "relative_path": doc_meta["relative_path"],
        "processing_status": ext_res.processing_status,
        "verification_status": ver_status,
        "num_pages": ext_res.num_pages,
        "questions_extracted": len(validated_qs),
        "extraction_tier": ext_res.extraction_tier,
    }


def run_batch_pipeline(
    dataset_root: Path,
    db: CorpusDatabase,
    data_dir: Path,
    *,
    priority_tier: Optional[int] = 1,
    batch_size: int = 10,
    retry_failed_only: bool = False,
    force: bool = False,
    limit: Optional[int] = None,
    verbose: bool = True,
) -> Dict[str, Any]:
    """Execute resumable batch processing for a given priority tier."""
    dirs = ensure_output_dirs(data_dir)
    docs = db.get_documents_for_processing(
        priority_tier=priority_tier,
        retry_failed_only=retry_failed_only,
        force=force,
        limit=limit,
    )

    started_at = utc_now_iso()
    with db.connect() as conn:
        cur = conn.execute(
            "INSERT INTO processing_runs (started_at, priority_filter, status) VALUES (?, ?, 'RUNNING')",
            (started_at, str(priority_tier) if priority_tier is not None else "ALL"),
        )
        run_id = int(cur.lastrowid)

    summary = {
        "run_id": run_id,
        "attempted": 0,
        "succeeded": 0,
        "ocr_required": 0,
        "needs_review": 0,
        "failed": 0,
        "questions_extracted": 0,
    }

    total = len(docs)
    if verbose:
        print(f"[CorpusEngine] Run #{run_id}: {total} documents queued (priority={priority_tier}, batch_size={batch_size}).", flush=True)

    for start in range(0, total, max(1, batch_size)):
        batch = docs[start : start + max(1, batch_size)]
        for idx, doc_meta in enumerate(batch, start=start + 1):
            res = process_single_document(doc_meta, dataset_root, db, dirs["extracted_text"])
            summary["attempted"] += 1
            summary["questions_extracted"] += res["questions_extracted"]
            st = res["processing_status"]
            vs = res["verification_status"]
            if st == STATUS_OCR_REQUIRED:
                summary["ocr_required"] += 1
            elif st == STATUS_EXTRACTION_FAILED:
                summary["failed"] += 1
            elif vs == STATUS_NEEDS_REVIEW:
                summary["needs_review"] += 1
                summary["succeeded"] += 1
            else:
                summary["succeeded"] += 1

            if verbose:
                print(
                    f"  [{idx}/{total}] {res['relative_path']} -> {st}/{vs} "
                    f"(pages={res['num_pages']}, questions={res['questions_extracted']})",
                    flush=True,
                )

    # Run deduplication across processed documents & questions
    file_dedup = run_exact_file_deduplication(db)
    q_dedup = run_question_deduplication(db)
    summary["file_deduplication"] = file_dedup
    summary["question_deduplication"] = q_dedup

    finished_at = utc_now_iso()
    with db.connect() as conn:
        conn.execute(
            """
            UPDATE processing_runs SET
                finished_at = ?, docs_attempted = ?, docs_succeeded = ?,
                docs_ocr_required = ?, docs_needs_review = ?, docs_failed = ?,
                questions_extracted = ?, status = 'COMPLETED'
            WHERE run_id = ?
            """,
            (
                finished_at, summary["attempted"], summary["succeeded"],
                summary["ocr_required"], summary["needs_review"], summary["failed"],
                summary["questions_extracted"], run_id,
            ),
        )

    return summary
