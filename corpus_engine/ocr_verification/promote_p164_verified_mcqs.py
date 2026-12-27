"""
Promote Individually Verified & Human-Approved MCQs from Mathematics TM
Document 5093, Page 164 (Chapter 3: இயற்கணிதம்) into Book-Back Practice.

Strict Safety & Audit Rules:
  1. Backs up `tn_class10_corpus.db` before any additive write.
  2. Verifies `PILOT_5093_p164` retains its original `REJECTED` page status and audit history.
  3. Promotes ONLY questions with explicit persisted `HUMAN_APPROVED` status in
     `pilot_human_approvals.json`, 4 separated options (அ, ஆ, இ, ஈ), 0 LaTeX errors,
     and 0 real KaTeX errors.
  4. Never deletes legacy Tesseract rows; marks old corrupted p.164 Tesseract `NEEDS_REVIEW`
     rows as `SUPERSEDED` so Book-Back Practice displays only clean verified MCQs.
  5. Never modifies original PDFs, 20-page immutable ground-truth backup, or College Mode.
"""
import hashlib
import json
import shutil
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

_CORPUS_ROOT = Path(__file__).resolve().parents[1]
if str(_CORPUS_ROOT) not in sys.path:
    sys.path.insert(0, str(_CORPUS_ROOT))

from ocr_verification.math_expression_validator import (
    extract_latex_expressions,
    validate_page_math_expressions,
)
from ocr_verification.recover_maths_p164_mcqs import _verify_katex_via_node

DB_PATH = _CORPUS_ROOT / "data" / "database" / "tn_class10_corpus.db"
BACKUP_PATH = _CORPUS_ROOT / "data" / "database" / "backups" / "tn_class10_corpus_pre_p164_promotion.db"
PILOT_DIR = _CORPUS_ROOT / "data" / "phase5" / "tamil_pilot_30"
APPROVALS_PATH = PILOT_DIR / "pilot_human_approvals.json"
RECOVERY_DIR = PILOT_DIR / "recovery_5093_p164"
RECEIPT_PATH = RECOVERY_DIR / "promotion_receipt.json"


def promote_verified_p164_mcqs() -> Dict[str, Any]:
    approvals = json.loads(APPROVALS_PATH.read_text(encoding="utf-8"))
    p164 = approvals.get("PILOT_5093_p164")
    if not p164:
        raise RuntimeError("PILOT_5093_p164 not found in pilot_human_approvals.json")

    assert p164.get("validation_status") == "REJECTED", "Expected original page status REJECTED to be preserved!"
    q_approvals = p164.get("question_approvals", {})

    # 1. Create backup before additive write
    BACKUP_PATH.parent.mkdir(parents=True, exist_ok=True)
    if not BACKUP_PATH.exists():
        shutil.copy2(DB_PATH, BACKUP_PATH)

    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    ch = cur.execute(
        "SELECT chapter_id, chapter_title, edition, source_document FROM textbook_chapters WHERE doc_id = 5093 AND chapter_number = 3"
    ).fetchone()
    if not ch:
        conn.close()
        raise RuntimeError("Chapter 3 for doc_id=5093 not found in textbook_chapters")

    # Supersede old corrupted Tesseract rows on doc=5093 p=164 (non-destructive)
    cur.execute(
        """
        UPDATE book_back_questions
        SET verification_status = 'SUPERSEDED'
        WHERE doc_id = 5093 AND source_page = 164
          AND COALESCE(extraction_method, '') != 'gemini_vision_300dpi_question_recovery'
        """
    )
    superseded_count = cur.rowcount

    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    promoted_ids: List[str] = []
    skipped: List[Dict[str, Any]] = []

    for qnum_str in [str(i) for i in range(1, 9)]:
        qa = q_approvals.get(qnum_str)
        if not qa or qa.get("validation_status") != "HUMAN_APPROVED":
            skipped.append({"question_number": qnum_str, "reason": "Not HUMAN_APPROVED"})
            continue

        stem = (qa.get("question_statement") or "").strip()
        oa = (qa.get("option_a") or "").strip()
        ob = (qa.get("option_b") or "").strip()
        oc = (qa.get("option_c") or "").strip()
        od = (qa.get("option_d") or "").strip()
        if not stem or not all((oa, ob, oc, od)):
            skipped.append({"question_number": qnum_str, "reason": "Incomplete statement or 4 options"})
            continue

        options = [f"(அ) {oa}", f"(ஆ) {ob}", f"(இ) {oc}", f"(ஈ) {od}"]
        full_q = f"{qnum_str}. {stem}\n" + "\n".join(options)
        inline_exprs = extract_latex_expressions(full_q)
        math_val = validate_page_math_expressions(full_q)
        katex_val = _verify_katex_via_node(inline_exprs)

        if math_val.get("invalid_expressions", 0) > 0 or katex_val.get("errors"):
            skipped.append({
                "question_number": qnum_str,
                "reason": f"Math/KaTeX check failed: {katex_val.get('errors')}",
            })
            continue

        qid = f"BB_TM_V2_5093_P164_Q{qnum_str}"
        norm_hash = hashlib.sha256(f"5093|164|{qnum_str}|{stem}".encode("utf-8")).hexdigest()[:32]

        cur.execute(
            """
            INSERT INTO book_back_questions (
                question_id, doc_id, board, class_level, subject, medium, edition,
                chapter_id, chapter_title, topic_id, question_number, question_text,
                question_type, marks, options_json,
                source_document, source_page, extraction_method, confidence,
                verification_status, normalized_hash, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(question_id) DO UPDATE SET
                question_text = excluded.question_text,
                options_json = excluded.options_json,
                verification_status = excluded.verification_status,
                extraction_method = excluded.extraction_method,
                confidence = excluded.confidence
            """,
            (
                qid,
                5093,
                "TN_STATE_BOARD",
                "10",
                "Mathematics",
                "Tamil",
                ch["edition"] or "2024",
                ch["chapter_id"],
                ch["chapter_title"],
                None,
                qnum_str,
                stem,
                "MCQ",
                1,
                json.dumps(options, ensure_ascii=False),
                ch["source_document"] or "10th_Mathametics Tamil Medium_Text.pdf",
                164,
                "gemini_vision_300dpi_question_recovery",
                1.0,
                "HUMAN_APPROVED",
                norm_hash,
                now,
            ),
        )
        promoted_ids.append(qid)

    conn.commit()
    conn.close()

    receipt = {
        "promoted_at": now,
        "doc_id": 5093,
        "page_number": 164,
        "chapter_id": ch["chapter_id"],
        "chapter_title": ch["chapter_title"],
        "original_page_status_preserved": p164["validation_status"],
        "original_page_audit_history_count": len(p164.get("audit_history", [])),
        "legacy_tesseract_rows_superseded": superseded_count,
        "promoted_count": len(promoted_ids),
        "promoted_question_ids": promoted_ids,
        "skipped": skipped,
        "db_backup_path": str(BACKUP_PATH),
    }
    RECEIPT_PATH.write_text(json.dumps(receipt, indent=2, ensure_ascii=False), encoding="utf-8")
    return receipt


if __name__ == "__main__":
    res = promote_verified_p164_mcqs()
    print(json.dumps(res, indent=2, ensure_ascii=False))
