"""
Quality Control & Validation Engine.
Implements all 9 required checks and assigns explicit verification statuses:
PENDING | AUTO_VERIFIED | NEEDS_REVIEW | OCR_REQUIRED | EXTRACTION_FAILED
"""
from typing import Any, Dict, List, Tuple

from config.settings import (
    STATUS_AUTO_VERIFIED,
    STATUS_EXTRACTION_FAILED,
    STATUS_NEEDS_REVIEW,
    STATUS_OCR_REQUIRED,
)


def validate_document_and_questions(
    doc_meta: Dict[str, Any],
    pages: List[Dict[str, Any]],
    questions: List[Dict[str, Any]],
    processing_status: str,
    extraction_confidence: float,
) -> Tuple[str, List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Validate extracted pages and questions.
    Returns: (doc_verification_status, updated_questions, validation_logs)
    """
    doc_id = doc_meta["doc_id"]
    logs: List[Dict[str, Any]] = []

    if processing_status == STATUS_EXTRACTION_FAILED:
        logs.append({
            "doc_id": doc_id, "question_id": None,
            "check_name": "empty_or_failed_extraction", "severity": "ERROR",
            "message": "Document failed extraction.",
        })
        return STATUS_EXTRACTION_FAILED, questions, logs

    if processing_status == STATUS_OCR_REQUIRED:
        logs.append({
            "doc_id": doc_id, "question_id": None,
            "check_name": "ocr_required_gate", "severity": "WARNING",
            "message": "Document requires OCR / Vision OCR before text can be verified.",
        })
        return STATUS_OCR_REQUIRED, questions, logs

    # 1. Missing page sequence check
    page_nums = [p["page_number"] for p in pages]
    if page_nums and page_nums != list(range(1, len(page_nums) + 1)):
        logs.append({
            "doc_id": doc_id, "question_id": None,
            "check_name": "missing_page_detection", "severity": "WARNING",
            "message": "Non-contiguous page numbering detected.",
        })

    # 2. Watermark-only pages check
    wm_pages = [p["page_number"] for p in pages if p.get("watermark_only")]
    if wm_pages:
        logs.append({
            "doc_id": doc_id, "question_id": None,
            "check_name": "watermark_only_page_detection", "severity": "WARNING",
            "message": f"Watermark-only pages detected: {wm_pages[:10]}",
        })

    # 3. Empty extraction check
    total_chars = sum(p.get("char_count", 0) for p in pages)
    if total_chars == 0:
        logs.append({
            "doc_id": doc_id, "question_id": None,
            "check_name": "empty_extraction_detection", "severity": "ERROR",
            "message": "Zero non-watermark characters extracted.",
        })
        return STATUS_OCR_REQUIRED, questions, logs

    # 4. Subject classification sanity check
    if doc_meta.get("subject") == "UNKNOWN":
        logs.append({
            "doc_id": doc_id, "question_id": None,
            "check_name": "subject_classification_check", "severity": "WARNING",
            "message": "Document subject is UNKNOWN; manual review needed.",
        })

    # 5. Tamil Unicode preservation check (for Tamil medium documents)
    if doc_meta.get("medium") == "Tamil":
        total_tamil = sum(p.get("tamil_char_count", 0) for p in pages)
        if total_tamil < 20:
            logs.append({
                "doc_id": doc_id, "question_id": None,
                "check_name": "tamil_unicode_preservation", "severity": "WARNING",
                "message": "Tamil medium document has <20 Tamil Unicode characters.",
            })

    # 6. Question-level validation (numbering, marks, low confidence, intra-doc duplicates)
    seen_q_hashes = set()
    prev_q_num = 0
    non_monotonic = 0
    invalid_marks_count = 0

    for q in questions:
        q_issues = []
        marks = q.get("marks")
        if marks is not None and (marks <= 0 or marks > 20):
            invalid_marks_count += 1
            q_issues.append("invalid_marks")
            logs.append({
                "doc_id": doc_id, "question_id": q["question_id"],
                "check_name": "invalid_marks_detection", "severity": "WARNING",
                "message": f"Invalid marks value {marks} on Q{q.get('question_number')}.",
            })

        try:
            q_int = int(q.get("question_number") or 0)
            if q_int > 0:
                if q_int < prev_q_num:
                    non_monotonic += 1
                prev_q_num = q_int
        except ValueError:
            pass

        nh = q.get("normalized_hash")
        if nh and nh in seen_q_hashes:
            q_issues.append("intra_doc_duplicate")
        elif nh:
            seen_q_hashes.add(nh)

        if float(q.get("confidence", 0.0)) < 0.70 or len(q.get("question_text", "")) < 15:
            q_issues.append("low_confidence")

        if q_issues:
            q["verification_status"] = STATUS_NEEDS_REVIEW
        elif doc_meta.get("medium") == "Bilingual":
            # English side clean, Tamil side pending converter/OCR
            q["verification_status"] = STATUS_AUTO_VERIFIED if float(q.get("confidence", 0.0)) >= 0.80 else STATUS_NEEDS_REVIEW
        else:
            q["verification_status"] = STATUS_AUTO_VERIFIED

    if non_monotonic > 3:
        logs.append({
            "doc_id": doc_id, "question_id": None,
            "check_name": "question_numbering_validation", "severity": "INFO",
            "message": f"Detected {non_monotonic} non-monotonic question number transitions (common in multi-part papers).",
        })

    # 7. Low-confidence document check
    needs_review = (
        extraction_confidence < 0.80
        or invalid_marks_count > 0
        or doc_meta.get("subject") == "UNKNOWN"
        or bool(wm_pages)
        or any(p.get("encoding_issue") for p in pages)
    )
    doc_status = STATUS_NEEDS_REVIEW if needs_review else STATUS_AUTO_VERIFIED
    return doc_status, questions, logs
