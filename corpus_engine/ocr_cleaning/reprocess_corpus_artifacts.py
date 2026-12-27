"""
Resumable, Auditable OCR Artefact Reprocessing Pipeline.

Reads existing raw OCR & derived academic records in `tn_class10_corpus.db`,
builds document-level repeated header/footer profiles, applies ONLY HIGH_CONFIDENCE
artefact removals via `OCRArtifactCleaner`, logs every change into the additive
`ocr_cleaning_audit` table (preserving immutable raw text), and updates derived
cleaned/display columns without ever rerunning OCR or touching PDFs.
"""
import argparse
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

_CORPUS_ROOT = Path(__file__).resolve().parents[1]
if str(_CORPUS_ROOT) not in sys.path:
    sys.path.insert(0, str(_CORPUS_ROOT))

from ocr_cleaning.ocr_artifact_cleaner import (
    DocumentArtifactProfile,
    OCRArtifactCleaner,
    clean_academic_text,
    clean_question_and_options,
)

DEFAULT_DB_PATH = _CORPUS_ROOT / "data" / "database" / "tn_class10_corpus.db"


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def ensure_audit_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS ocr_cleaning_audit (
            audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
            entity_type TEXT NOT NULL,
            entity_id TEXT NOT NULL,
            source_document TEXT,
            source_page INTEGER,
            raw_ocr_text TEXT NOT NULL,
            cleaned_text TEXT NOT NULL,
            cleaning_actions_json TEXT NOT NULL,
            cleaning_confidence TEXT NOT NULL,
            review_status TEXT NOT NULL,
            preserved_dates_json TEXT,
            cleaned_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_ocr_cleaning_audit_entity ON ocr_cleaning_audit(entity_type, entity_id)"
    )


def reprocess_corpus(db_path: Path = DEFAULT_DB_PATH, dry_run: bool = False) -> Dict[str, Any]:
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    now = utc_now_iso()

    if not dry_run:
        ensure_audit_table(conn)

    stats: Dict[str, Any] = {
        "run_at": now,
        "dry_run": dry_run,
        "pages_inspected": 0,
        "tamil_ocr_pages_cleaned": 0,
        "document_pages_cleaned": 0,
        "book_back_questions_inspected": 0,
        "book_back_questions_cleaned": 0,
        "book_back_answers_cleaned": 0,
        "book_back_review_flagged": 0,
        "public_exam_questions_inspected": 0,
        "public_exam_questions_cleaned": 0,
        "guide_answers_inspected": 0,
        "guide_answers_cleaned": 0,
        "total_artefacts_detected": 0,
        "total_artefacts_removed": 0,
        "legitimate_dates_preserved_count": 0,
        "failed_operations": 0,
        "before_after_samples": [],
    }

    def record_audit(
        entity_type: str,
        entity_id: str,
        source_document: str,
        source_page: Any,
        raw_text: str,
        cleaned_text: str,
        actions: List[Dict[str, Any]],
        confidence: str,
        review_status: str,
        preserved_dates: List[str],
    ) -> None:
        if dry_run:
            return
        conn.execute(
            """
            INSERT INTO ocr_cleaning_audit (
                entity_type, entity_id, source_document, source_page,
                raw_ocr_text, cleaned_text, cleaning_actions_json,
                cleaning_confidence, review_status, preserved_dates_json, cleaned_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                entity_type,
                str(entity_id),
                source_document,
                int(source_page) if source_page is not None else None,
                raw_text,
                cleaned_text,
                json.dumps(actions, ensure_ascii=False),
                confidence,
                review_status,
                json.dumps(preserved_dates, ensure_ascii=False),
                now,
            ),
        )

    # 1. Build document-level repeated header/footer profiles from tamil_ocr_pages (raw_text immutable)
    doc_profiles: Dict[int, DocumentArtifactProfile] = {}
    tam_doc_ids = [
        r[0] for r in conn.execute("SELECT DISTINCT doc_id FROM tamil_ocr_pages").fetchall()
    ]
    for did in tam_doc_ids:
        rows = conn.execute(
            "SELECT id, page_number, source_document, subject, medium, raw_text, cleaned_text FROM tamil_ocr_pages WHERE doc_id = ? ORDER BY page_number",
            (did,),
        ).fetchall()
        if not rows:
            continue
        src_doc = rows[0]["source_document"] or ""
        profile = DocumentArtifactProfile.from_pages(
            [(int(r["page_number"]), r["raw_text"] or "") for r in rows],
            source_document=src_doc,
        )
        doc_profiles[did] = profile
        cleaner = OCRArtifactCleaner(doc_profile=profile)

        for r in rows:
            stats["pages_inspected"] += 1
            raw = r["raw_text"] or ""
            res = cleaner.clean(
                raw,
                source_document=src_doc,
                source_page=r["page_number"],
                subject=r["subject"] or "",
                medium=r["medium"] or "",
                content_kind="page",
            )
            applied = [a for a in res.cleaning_actions if a["applied"]]
            stats["total_artefacts_detected"] += len(res.cleaning_actions)
            stats["total_artefacts_removed"] += len(applied)
            stats["legitimate_dates_preserved_count"] += len(res.preserved_dates)

            if res.cleaned_text != (r["cleaned_text"] or ""):
                stats["tamil_ocr_pages_cleaned"] += 1
                if not dry_run:
                    conn.execute(
                        "UPDATE tamil_ocr_pages SET cleaned_text = ? WHERE id = ?",
                        (res.cleaned_text, r["id"]),
                    )
                    # Keep synced textbook document_pages.cleaned_text clean as well
                    conn.execute(
                        "UPDATE document_pages SET cleaned_text = ? WHERE doc_id = ? AND page_number = ? AND extraction_method = 'tesseract_tam_eng_ocr'",
                        (res.cleaned_text, did, r["page_number"]),
                    )

    # 2. Clean English & other document_pages.cleaned_text (leaving raw_text immutable)
    dp_rows = conn.execute(
        """
        SELECT dp.page_id, dp.doc_id, dp.page_number, dp.cleaned_text, d.relative_path, d.subject, d.medium
        FROM document_pages dp
        LEFT JOIN documents d ON d.doc_id = dp.doc_id
        WHERE dp.cleaned_text IS NOT NULL AND dp.extraction_method != 'tesseract_tam_eng_ocr'
        """
    ).fetchall()
    for r in dp_rows:
        stats["pages_inspected"] += 1
        cur_txt = r["cleaned_text"] or ""
        res = clean_academic_text(
            cur_txt,
            source_document=r["relative_path"] or "",
            source_page=r["page_number"],
            subject=r["subject"] or "",
            medium=r["medium"] or "",
            content_kind="page",
        )
        applied = [a for a in res.cleaning_actions if a["applied"]]
        stats["total_artefacts_detected"] += len(res.cleaning_actions)
        stats["total_artefacts_removed"] += len(applied)
        stats["legitimate_dates_preserved_count"] += len(res.preserved_dates)
        if applied and res.cleaned_text != cur_txt:
            stats["document_pages_cleaned"] += 1
            if not dry_run:
                conn.execute(
                    "UPDATE document_pages SET cleaned_text = ? WHERE page_id = ?",
                    (res.cleaned_text, r["page_id"]),
                )

    # 3. Clean book_back_questions (question_text, options_json, correct_answer) with full audit log
    bb_rows = conn.execute(
        """
        SELECT question_id, doc_id, subject, medium, source_document, source_page,
               question_text, options_json, correct_answer, answer_source_document, answer_source_page
        FROM book_back_questions
        """
    ).fetchall()
    for r in bb_rows:
        stats["book_back_questions_inspected"] += 1
        q_raw = r["question_text"] or ""
        opts_raw = json.loads(r["options_json"] or "[]")
        profile = doc_profiles.get(r["doc_id"])

        q_res, opt_res_list = clean_question_and_options(
            q_raw,
            opts_raw,
            source_document=r["source_document"] or "",
            source_page=r["source_page"],
            subject=r["subject"] or "",
            medium=r["medium"] or "",
            doc_profile=profile,
        )
        q_applied = [a for a in q_res.cleaning_actions if a["applied"]]
        opts_cleaned = [o.cleaned_text for o in opt_res_list]
        opts_changed = any(
            o.cleaned_text != str(orig) for o, orig in zip(opt_res_list, opts_raw)
        )
        opt_applied_cnt = sum(
            len([a for a in o.cleaning_actions if a["applied"]]) for o in opt_res_list
        )

        stats["total_artefacts_detected"] += len(q_res.cleaning_actions) + sum(
            len(o.cleaning_actions) for o in opt_res_list
        )
        stats["total_artefacts_removed"] += len(q_applied) + opt_applied_cnt
        stats["legitimate_dates_preserved_count"] += len(q_res.preserved_dates)

        if q_res.review_status == "NEEDS_REVIEW":
            stats["book_back_review_flagged"] += 1

        if (q_applied and q_res.cleaned_text != q_raw) or opts_changed:
            stats["book_back_questions_cleaned"] += 1
            record_audit(
                "book_back_question",
                r["question_id"],
                r["source_document"] or "",
                r["source_page"],
                q_raw,
                q_res.cleaned_text,
                q_res.cleaning_actions,
                q_res.cleaning_confidence,
                q_res.review_status,
                q_res.preserved_dates,
            )
            if len(stats["before_after_samples"]) < 8 and q_res.cleaned_text != q_raw:
                stats["before_after_samples"].append(
                    {
                        "entity_id": r["question_id"],
                        "subject": r["subject"],
                        "medium": r["medium"],
                        "page": r["source_page"],
                        "before": q_raw[:220],
                        "after": q_res.cleaned_text[:220],
                        "actions": [a["action"] for a in q_applied],
                    }
                )
            if not dry_run:
                conn.execute(
                    """
                    UPDATE book_back_questions
                    SET question_text = ?, options_json = ?
                    WHERE question_id = ?
                    """,
                    (
                        q_res.cleaned_text,
                        json.dumps(opts_cleaned, ensure_ascii=False),
                        r["question_id"],
                    ),
                )

        # Clean correct_answer if present
        a_raw = r["correct_answer"]
        if a_raw:
            a_res = clean_academic_text(
                a_raw,
                source_document=r["answer_source_document"] or r["source_document"] or "",
                source_page=r["answer_source_page"] or r["source_page"],
                subject=r["subject"] or "",
                medium=r["medium"] or "",
                content_kind="answer",
            )
            a_applied = [a for a in a_res.cleaning_actions if a["applied"]]
            stats["total_artefacts_detected"] += len(a_res.cleaning_actions)
            stats["total_artefacts_removed"] += len(a_applied)
            if a_applied and a_res.cleaned_text != a_raw:
                stats["book_back_answers_cleaned"] += 1
                record_audit(
                    "book_back_answer",
                    r["question_id"],
                    r["answer_source_document"] or "",
                    r["answer_source_page"],
                    a_raw,
                    a_res.cleaned_text,
                    a_res.cleaning_actions,
                    a_res.cleaning_confidence,
                    a_res.review_status,
                    a_res.preserved_dates,
                )
                if not dry_run:
                    conn.execute(
                        "UPDATE book_back_questions SET correct_answer = ? WHERE question_id = ?",
                        (a_res.cleaned_text, r["question_id"]),
                    )

    # 4. Clean Public Exam questions
    pub_rows = conn.execute(
        "SELECT question_id, subject, medium, source_document, source_page, question_text FROM questions"
    ).fetchall()
    for r in pub_rows:
        stats["public_exam_questions_inspected"] += 1
        q_raw = r["question_text"] or ""
        res = clean_academic_text(
            q_raw,
            source_document=r["source_document"] or "",
            source_page=r["source_page"],
            subject=r["subject"] or "",
            medium=r["medium"] or "",
            content_kind="question",
        )
        applied = [a for a in res.cleaning_actions if a["applied"]]
        stats["total_artefacts_detected"] += len(res.cleaning_actions)
        stats["total_artefacts_removed"] += len(applied)
        stats["legitimate_dates_preserved_count"] += len(res.preserved_dates)
        if applied and res.cleaned_text != q_raw:
            stats["public_exam_questions_cleaned"] += 1
            record_audit(
                "public_exam_question",
                r["question_id"],
                r["source_document"] or "",
                r["source_page"],
                q_raw,
                res.cleaned_text,
                res.cleaning_actions,
                res.cleaning_confidence,
                res.review_status,
                res.preserved_dates,
            )
            if not dry_run:
                conn.execute(
                    "UPDATE questions SET question_text = ? WHERE question_id = ?",
                    (res.cleaned_text, r["question_id"]),
                )

    # 5. Clean extracted_guide_answers (question_text & answer_text)
    ga_rows = conn.execute(
        "SELECT guide_answer_id, subject, medium, source_document, source_page, question_text, answer_text FROM extracted_guide_answers"
    ).fetchall()
    for r in ga_rows:
        stats["guide_answers_inspected"] += 1
        q_raw = r["question_text"] or ""
        a_raw = r["answer_text"] or ""
        q_res = clean_academic_text(
            q_raw,
            source_document=r["source_document"] or "",
            source_page=r["source_page"],
            subject=r["subject"] or "",
            medium=r["medium"] or "",
            content_kind="question",
        )
        a_res = clean_academic_text(
            a_raw,
            source_document=r["source_document"] or "",
            source_page=r["source_page"],
            subject=r["subject"] or "",
            medium=r["medium"] or "",
            content_kind="answer",
        )
        q_app = [a for a in q_res.cleaning_actions if a["applied"]]
        a_app = [a for a in a_res.cleaning_actions if a["applied"]]
        stats["total_artefacts_detected"] += len(q_res.cleaning_actions) + len(a_res.cleaning_actions)
        stats["total_artefacts_removed"] += len(q_app) + len(a_app)
        if (q_app and q_res.cleaned_text != q_raw) or (a_app and a_res.cleaned_text != a_raw):
            stats["guide_answers_cleaned"] += 1
            if not dry_run:
                conn.execute(
                    "UPDATE extracted_guide_answers SET question_text = ?, answer_text = ? WHERE guide_answer_id = ?",
                    (q_res.cleaned_text, a_res.cleaned_text, r["guide_answer_id"]),
                )

    if not dry_run:
        conn.commit()
    conn.close()
    return stats


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Auditable OCR artefact reprocessing across corpus DB.")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    out = reprocess_corpus(dry_run=args.dry_run)
    print(json.dumps(out, indent=2, ensure_ascii=False))
