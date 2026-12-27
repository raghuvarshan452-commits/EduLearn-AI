"""
Read-Only Shared TN Class 10 Corpus Service.
Reads directly from corpus_engine/data/database/tn_class10_corpus.db in SQLite read-only mode.
Never copies corpus records into student accounts and never fabricates missing Tamil OCR data.
"""
import json
import os
import re
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.services.content_quality import (
    clean_academic_text,
    enrich_book_back_item,
    enrich_important_question_item,
)
from app.services.question_formatter import format_textbook_question

CORE_SUBJECTS = ["Tamil", "English", "Mathematics", "Science", "Social Science"]

_INDD_FOOTER_RE = re.compile(r"^.*\S+\.indd\s+\d+.*$", re.IGNORECASE | re.MULTILINE)
_DATETIME_FOOTER_RE = re.compile(r"^\s*\d{2}-\d{2}-\d{4}\s+\d{2}:\d{2}:\d{2}\s*$", re.MULTILINE)
_CTRL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_BULLET_NOISE_RE = re.compile(r"^\s*(?:z|„|v)\s*$", re.MULTILINE)
_BULLET_PREFIX_RE = re.compile(r"^\s*(?:„|v)\s+", re.MULTILINE)


def clean_textbook_page_text(raw_text: str) -> str:
    """
    Clean textbook page text via the centralized OCRArtifactCleaner, removing Adobe InDesign
    footers, scanner timestamps, publisher watermarks, and ASCII control chars while preserving
    academic paragraphs, Tamil Unicode, legitimate dates, and mathematical notation.
    """
    if not raw_text:
        return ""
    res = clean_academic_text(raw_text, content_kind="page")
    txt = _BULLET_NOISE_RE.sub("", res.cleaned_text)
    txt = _BULLET_PREFIX_RE.sub("• ", txt)
    lines = [re.sub(r"[ \t]{2,}", " ", ln).strip() for ln in txt.splitlines()]
    return "\n".join(ln for ln in lines if ln)

DEFAULT_CORPUS_DB = Path(
    os.getenv(
        "CORPUS_DB_PATH",
        str(Path(__file__).resolve().parents[3] / "corpus_engine" / "data" / "database" / "tn_class10_corpus.db"),
    )
)


class SchoolCorpusService:
    @classmethod
    def get_db_path(cls) -> Path:
        return Path(os.getenv("CORPUS_DB_PATH", str(DEFAULT_CORPUS_DB)))

    @classmethod
    def _connect_ro(cls) -> Optional[sqlite3.Connection]:
        db_path = cls.get_db_path()
        if not db_path.exists():
            return None
        uri = f"file:{db_path.as_posix()}?mode=ro"
        conn = sqlite3.connect(uri, uri=True, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    @classmethod
    def _effective_medium_for_subject(cls, subject: str, requested_medium: str) -> str:
        # Language subjects have a fixed inherent medium
        if subject == "Tamil":
            return "Tamil"
        if subject == "English":
            return "English"
        return requested_medium

    @classmethod
    def get_subjects_overview(cls, medium: str = "English") -> List[Dict[str, Any]]:
        conn = cls._connect_ro()
        if not conn:
            return []
        try:
            items: List[Dict[str, Any]] = []
            for subj in CORE_SUBJECTS:
                eff_med = cls._effective_medium_for_subject(subj, medium)
                tb = conn.execute(
                    "SELECT doc_id, relative_path, textbook_edition, num_pages, processing_status, verification_status, error_message "
                    "FROM documents WHERE document_type = 'Textbook' AND subject = ? AND medium = ? LIMIT 1",
                    (subj, eff_med),
                ).fetchone()

                ch_cnt = conn.execute(
                    "SELECT COUNT(*) FROM textbook_chapters WHERE subject = ? AND medium = ?",
                    (subj, eff_med),
                ).fetchone()[0]
                review_ch_cnt = conn.execute(
                    "SELECT COUNT(*) FROM textbook_chapters WHERE subject = ? AND medium = ? AND verification_status = 'NEEDS_REVIEW'",
                    (subj, eff_med),
                ).fetchone()[0]
                verified_ch_cnt = max(0, ch_cnt - review_ch_cnt)
                bb_cnt = conn.execute(
                    "SELECT COUNT(*) FROM book_back_questions WHERE subject = ? AND medium = ?",
                    (subj, eff_med),
                ).fetchone()[0]
                pub_q_cnt = conn.execute(
                    "SELECT COUNT(*) FROM questions q JOIN documents d ON q.doc_id = d.doc_id "
                    "WHERE d.syllabus_scope = 'FULL_SYLLABUS' AND d.source_reliability = 'OFFICIAL_BOARD' "
                    "AND q.subject = ? AND q.medium = ?",
                    (subj, eff_med),
                ).fetchone()[0]
                high_prio_cnt = conn.execute(
                    "SELECT COUNT(*) FROM exam_question_analysis e JOIN questions q ON e.question_id = q.question_id "
                    "WHERE q.subject = ? AND q.medium = ? AND e.priority_category = 'HIGH PRIORITY'",
                    (subj, eff_med),
                ).fetchone()[0]

                tb_status = tb["processing_status"] if tb else "UNAVAILABLE"
                if ch_cnt == 0:
                    availability_status = "OCR_REQUIRED"
                    notice = (
                        tb["error_message"]
                        if (tb and tb["error_message"])
                        else f"{subj} ({eff_med} Medium) requires OCR validation before chapter content is available."
                    )
                elif review_ch_cnt > 0 and verified_ch_cnt > 0:
                    availability_status = "PARTIALLY_AVAILABLE"
                    notice = (
                        tb["error_message"]
                        if (tb and tb["error_message"])
                        else f"{verified_ch_cnt} of {ch_cnt} chapters validated; {review_ch_cnt} chapter(s) flagged for review."
                    )
                elif review_ch_cnt == ch_cnt:
                    availability_status = "NEEDS_REVIEW"
                    notice = (
                        tb["error_message"]
                        if (tb and tb["error_message"])
                        else f"{ch_cnt} chapters extracted from OCR; formula/OCR-flagged pages require review."
                    )
                else:
                    availability_status = "AVAILABLE"
                    notice = (
                        tb["error_message"]
                        if (tb and tb["verification_status"] == "NEEDS_REVIEW")
                        else None
                    )

                items.append({
                    "subject": subj,
                    "medium": eff_med,
                    "textbook_edition": tb["textbook_edition"] if tb else "UNKNOWN",
                    "textbook_pages": tb["num_pages"] if tb else 0,
                    "textbook_source": tb["relative_path"] if tb else None,
                    "textbook_status": tb_status,
                    "availability_status": availability_status,
                    "notice": notice,
                    "chapters_count": ch_cnt,
                    "verified_chapters_count": verified_ch_cnt,
                    "review_chapters_count": review_ch_cnt,
                    "book_back_count": bb_cnt,
                    "public_exam_questions_count": pub_q_cnt,
                    "high_priority_count": high_prio_cnt,
                })
            return items
        finally:
            conn.close()

    @classmethod
    def get_chapters(cls, subject: str, medium: str = "English") -> Dict[str, Any]:
        conn = cls._connect_ro()
        if not conn:
            return {"subject": subject, "medium": medium, "availability_status": "UNAVAILABLE", "chapters": []}
        eff_med = cls._effective_medium_for_subject(subject, medium)
        try:
            tb = conn.execute(
                "SELECT relative_path, textbook_edition, processing_status, error_message "
                "FROM documents WHERE document_type = 'Textbook' AND subject = ? AND medium = ? LIMIT 1",
                (subject, eff_med),
            ).fetchone()
            rows = conn.execute(
                "SELECT * FROM textbook_chapters WHERE subject = ? AND medium = ? ORDER BY chapter_number ASC",
                (subject, eff_med),
            ).fetchall()

            chapters = []
            for r in rows:
                ch_id = r["chapter_id"]
                topics = [
                    dict(t)
                    for t in conn.execute(
                        "SELECT topic_id, topic_number, topic_title, source_page, verification_status "
                        "FROM textbook_topics WHERE chapter_id = ? ORDER BY source_page ASC",
                        (ch_id,),
                    ).fetchall()
                ]
                bb_cnt = conn.execute(
                    "SELECT COUNT(*) FROM book_back_questions WHERE chapter_id = ?", (ch_id,)
                ).fetchone()[0]
                pub_cnt = conn.execute(
                    "SELECT COUNT(*) FROM exam_question_analysis WHERE mapped_chapter_id = ?", (ch_id,)
                ).fetchone()[0]
                chapters.append({
                    "chapter_id": ch_id,
                    "subject": r["subject"],
                    "medium": r["medium"],
                    "subdivision": r["subdivision"],
                    "edition": r["edition"],
                    "chapter_number": r["chapter_number"],
                    "chapter_title": r["chapter_title"],
                    "book_start_page": r["book_start_page"],
                    "book_end_page": r["book_end_page"],
                    "pdf_start_page": r["pdf_start_page"],
                    "pdf_end_page": r["pdf_end_page"],
                    "source_document": r["source_document"],
                    "verification_status": r["verification_status"],
                    "topics": topics,
                    "book_back_count": bb_cnt,
                    "public_exam_count": pub_cnt,
                })

            review_ch_cnt = sum(1 for c in chapters if c.get("verification_status") == "NEEDS_REVIEW")
            verified_ch_cnt = max(0, len(chapters) - review_ch_cnt)
            if not chapters:
                avail_status = tb["processing_status"] if tb else "UNAVAILABLE"
            elif review_ch_cnt > 0 and verified_ch_cnt > 0:
                avail_status = "PARTIALLY_AVAILABLE"
            elif review_ch_cnt == len(chapters):
                avail_status = "NEEDS_REVIEW"
            else:
                avail_status = "AVAILABLE"

            return {
                "subject": subject,
                "medium": eff_med,
                "textbook_edition": tb["textbook_edition"] if tb else "UNKNOWN",
                "textbook_source": tb["relative_path"] if tb else None,
                "availability_status": avail_status,
                "verified_chapters_count": verified_ch_cnt,
                "review_chapters_count": review_ch_cnt,
                "notice": tb["error_message"] if (tb and (not chapters or avail_status != "AVAILABLE")) else None,
                "chapters": chapters,
            }
        finally:
            conn.close()

    @classmethod
    def get_chapter_detail(cls, chapter_id: str) -> Optional[Dict[str, Any]]:
        conn = cls._connect_ro()
        if not conn:
            return None
        try:
            r = conn.execute("SELECT * FROM textbook_chapters WHERE chapter_id = ?", (chapter_id,)).fetchone()
            if not r:
                return None
            topics = [
                dict(t)
                for t in conn.execute(
                    "SELECT topic_id, topic_number, topic_title, source_page, verification_status "
                    "FROM textbook_topics WHERE chapter_id = ? ORDER BY source_page ASC",
                    (chapter_id,),
                ).fetchall()
            ]
            # First 4 textbook pages of the chapter as cleaned grounded content preview
            pages = [
                {"page_number": p["page_number"], "excerpt": clean_textbook_page_text(p["cleaned_text"] or "")[:1200]}
                for p in conn.execute(
                    "SELECT page_number, cleaned_text FROM document_pages "
                    "WHERE doc_id = ? AND page_number BETWEEN ? AND ? ORDER BY page_number ASC LIMIT 4",
                    (r["doc_id"], r["pdf_start_page"] or 1, r["pdf_end_page"] or 1),
                ).fetchall()
            ]
            bb_qs = [
                format_textbook_question(enrich_book_back_item({
                    **dict(q),
                    "options": json.loads(q["options_json"] or "[]"),
                }))
                for q in conn.execute(
                    "SELECT question_id, question_number, question_text, question_type, marks, options_json, "
                    "correct_answer, answer_explanation, answer_provenance, answer_source_document, "
                    "answer_source_page, source_document, source_page, verification_status "
                    "FROM book_back_questions WHERE chapter_id = ? AND COALESCE(verification_status, '') != 'SUPERSEDED' ORDER BY source_page ASC LIMIT 40",
                    (chapter_id,),
                ).fetchall()
            ]
            pub_qs = [
                enrich_important_question_item({
                    **dict(q),
                    "ranking_explanation": json.loads(q["ranking_explanation_json"] or "{}"),
                })
                for q in conn.execute(
                    "SELECT q.question_id, q.question_number, q.question_text, q.question_type, q.marks, "
                    "q.exam_year, q.source_document, q.source_page, e.priority_score, e.priority_category, "
                    "e.chapter_mapping_status, e.ranking_explanation_json "
                    "FROM exam_question_analysis e JOIN questions q ON e.question_id = q.question_id "
                    "WHERE e.mapped_chapter_id = ? ORDER BY e.priority_score DESC LIMIT 30",
                    (chapter_id,),
                ).fetchall()
            ]
            return {
                "chapter_id": r["chapter_id"],
                "subject": r["subject"],
                "medium": r["medium"],
                "subdivision": r["subdivision"],
                "edition": r["edition"],
                "chapter_number": r["chapter_number"],
                "chapter_title": r["chapter_title"],
                "source_document": r["source_document"],
                "pdf_start_page": r["pdf_start_page"],
                "pdf_end_page": r["pdf_end_page"],
                "verification_status": r["verification_status"],
                "topics": topics,
                "content_preview_pages": pages,
                "book_back_questions": bb_qs,
                "public_exam_questions": pub_qs,
            }
        finally:
            conn.close()

    @classmethod
    def get_chapter_clean_pages(cls, chapter_id: str) -> Optional[Dict[str, Any]]:
        """Return chapter metadata + all cleaned textbook pages for grounded study-pack generation."""
        conn = cls._connect_ro()
        if not conn:
            return None
        try:
            r = conn.execute("SELECT * FROM textbook_chapters WHERE chapter_id = ?", (chapter_id,)).fetchone()
            if not r:
                return None
            doc = conn.execute(
                "SELECT processing_status, verification_status, error_message FROM documents WHERE doc_id = ?",
                (r["doc_id"],),
            ).fetchone()
            raw_pages = conn.execute(
                "SELECT page_number, cleaned_text, ocr_required, encoding_issue FROM document_pages "
                "WHERE doc_id = ? AND page_number BETWEEN ? AND ? ORDER BY page_number ASC",
                (r["doc_id"], r["pdf_start_page"] or 1, r["pdf_end_page"] or 1),
            ).fetchall()
            clean_pages = []
            for p in raw_pages:
                if p["ocr_required"]:
                    continue
                cleaned = clean_textbook_page_text(p["cleaned_text"] or "")
                if cleaned:
                    clean_pages.append({
                        "page_number": p["page_number"],
                        "text": cleaned,
                        "encoding_issue": p["encoding_issue"],
                    })
            return {
                "chapter": dict(r),
                "document_status": doc["processing_status"] if doc else "UNKNOWN",
                "document_error": doc["error_message"] if doc else None,
                "pages": clean_pages,
            }
        finally:
            conn.close()

    @classmethod
    def get_book_back_questions(
        cls,
        *,
        subject: Optional[str] = None,
        medium: Optional[str] = None,
        chapter_id: Optional[str] = None,
        question_type: Optional[str] = None,
        marks: Optional[int] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> Dict[str, Any]:
        conn = cls._connect_ro()
        if not conn:
            return {"total": 0, "items": []}
        try:
            clauses = ["COALESCE(verification_status, '') != 'SUPERSEDED'"]
            params: List[Any] = []
            if subject:
                clauses.append("subject = ?")
                params.append(subject)
                eff_med = cls._effective_medium_for_subject(subject, medium) if medium else None
                if eff_med:
                    clauses.append("medium = ?")
                    params.append(eff_med)
            elif medium:
                clauses.append("medium = ?")
                params.append(medium)
            if chapter_id:
                clauses.append("chapter_id = ?")
                params.append(chapter_id)
            if question_type:
                clauses.append("question_type = ?")
                params.append(question_type)
            if marks is not None:
                clauses.append("marks = ?")
                params.append(marks)

            where_sql = ("WHERE " + " AND ".join(clauses)) if clauses else ""
            total = conn.execute(f"SELECT COUNT(*) FROM book_back_questions {where_sql}", params).fetchone()[0]
            rows = conn.execute(
                f"SELECT question_id, subject, medium, edition, chapter_id, chapter_title, question_number, "
                f"question_text, question_type, marks, options_json, correct_answer, answer_explanation, "
                f"answer_provenance, answer_source_document, answer_source_page, answer_confidence, "
                f"source_document, source_page, verification_status "
                f"FROM book_back_questions {where_sql} "
                f"ORDER BY CASE WHEN verification_status IN ('HUMAN_APPROVED', 'STRUCTURE_VERIFIED') THEN 0 ELSE 1 END, "
                f"subject, source_page, question_id LIMIT ? OFFSET ?",
                params + [limit, offset],
            ).fetchall()

            items = []
            for r in rows:
                d = dict(r)
                d["options"] = json.loads(d.pop("options_json") or "[]")
                items.append(format_textbook_question(enrich_book_back_item(d)))
            return {"total": total, "items": items}
        finally:
            conn.close()

    @classmethod
    def get_important_questions(
        cls,
        *,
        subject: Optional[str] = None,
        medium: Optional[str] = None,
        chapter_id: Optional[str] = None,
        priority_category: Optional[str] = None,
        marks: Optional[int] = None,
        question_type: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> Dict[str, Any]:
        conn = cls._connect_ro()
        if not conn:
            return {"total": 0, "items": [], "disclaimer": "", "tamil_notice": None}
        try:
            clauses = ["d.syllabus_scope = 'FULL_SYLLABUS'", "d.source_reliability = 'OFFICIAL_BOARD'"]
            params: List[Any] = []
            if subject:
                clauses.append("q.subject = ?")
                params.append(subject)
            if medium:
                eff_med = cls._effective_medium_for_subject(subject, medium) if subject else medium
                clauses.append("q.medium = ?")
                params.append(eff_med)
            if chapter_id:
                clauses.append("e.mapped_chapter_id = ?")
                params.append(chapter_id)
            if priority_category:
                clauses.append("e.priority_category = ?")
                params.append(priority_category)
            if marks is not None:
                clauses.append("q.marks = ?")
                params.append(marks)
            if question_type:
                clauses.append("q.question_type = ?")
                params.append(question_type)

            where_sql = "WHERE " + " AND ".join(clauses)
            total = conn.execute(
                f"SELECT COUNT(*) FROM exam_question_analysis e "
                f"JOIN questions q ON e.question_id = q.question_id "
                f"JOIN documents d ON q.doc_id = d.doc_id {where_sql}",
                params,
            ).fetchone()[0]

            rows = conn.execute(
                f"SELECT q.question_id, q.subject, q.medium, q.exam_year, q.exam_type, "
                f"q.source_document, q.source_page, q.question_number, q.marks, q.question_type, "
                f"q.question_text, e.mapped_chapter_id, e.mapped_chapter_title, "
                f"e.chapter_mapping_status, e.book_back_match_id, e.book_back_similarity, "
                f"e.priority_score, e.priority_category, e.ranking_explanation_json "
                f"FROM exam_question_analysis e "
                f"JOIN questions q ON e.question_id = q.question_id "
                f"JOIN documents d ON q.doc_id = d.doc_id {where_sql} "
                f"ORDER BY e.priority_score DESC, q.exam_year DESC LIMIT ? OFFSET ?",
                params + [limit, offset],
            ).fetchall()

            items = []
            for r in rows:
                d = dict(r)
                d["ranking_explanation"] = json.loads(d.pop("ranking_explanation_json") or "{}")
                items.append(enrich_important_question_item(d))

            tamil_notice = (
                "Tamil-medium Public Examination analysis is currently incomplete because Tamil OCR "
                "(Tesseract tam pack or Gemini Vision API key) has not yet been configured and validated. "
                "No unsupported Tamil-medium predictions are displayed."
                if (medium == "Tamil" or subject == "Tamil")
                else None
            )
            return {
                "total": total,
                "items": items,
                "disclaimer": (
                    "Preparation priorities are derived strictly from historical Tamil Nadu State Board "
                    "Public Examination papers (2021–2026). Historical trends do not guarantee future examination questions."
                ),
                "tamil_notice": tamil_notice,
            }
        finally:
            conn.close()

    @classmethod
    def get_book_back_question_by_id(cls, question_id: str) -> Optional[Dict[str, Any]]:
        """Read-only lookup of a single book-back question with full chapter and provenance fields."""
        conn = cls._connect_ro()
        if not conn:
            return None
        try:
            row = conn.execute(
                "SELECT question_id, subject, medium, edition, chapter_id, chapter_title, question_number, "
                "question_text, question_type, marks, options_json, correct_answer, answer_explanation, "
                "answer_provenance, answer_source_document, answer_source_page, answer_confidence, "
                "source_document, source_page, verification_status "
                "FROM book_back_questions WHERE question_id = ? LIMIT 1",
                (question_id,),
            ).fetchone()
            if not row:
                return None
            d = dict(row)
            d["options"] = json.loads(d.pop("options_json") or "[]")
            return format_textbook_question(enrich_book_back_item(d))
        finally:
            conn.close()

    @classmethod
    def get_question_retrieval_context(cls, question: Dict[str, Any]) -> Dict[str, Any]:
        """
        Subject- and chapter-scoped read-only retrieval for AI Answer Intelligence.
        Never mixes content from unrelated subjects or chapters.
        """
        conn = cls._connect_ro()
        if not conn:
            return {
                "chapter": None,
                "topics": [],
                "textbook_pages": [],
                "related_verified_qa": [],
                "related_public_exams": [],
            }
        subject = question.get("subject") or ""
        medium = question.get("medium") or "English"
        chapter_id = question.get("chapter_id")
        question_id = question.get("question_id")
        try:
            chapter = None
            topics: List[Dict[str, Any]] = []
            textbook_pages: List[Dict[str, Any]] = []

            if chapter_id:
                ch_row = conn.execute(
                    "SELECT * FROM textbook_chapters WHERE chapter_id = ? AND subject = ? LIMIT 1",
                    (chapter_id, subject),
                ).fetchone()
                if ch_row:
                    chapter = dict(ch_row)
                    topics = [
                        dict(t)
                        for t in conn.execute(
                            "SELECT topic_id, topic_number, topic_title, source_page "
                            "FROM textbook_topics WHERE chapter_id = ? ORDER BY source_page ASC",
                            (chapter_id,),
                        ).fetchall()
                    ]
                    raw_pages = conn.execute(
                        "SELECT page_number, cleaned_text, ocr_required FROM document_pages "
                        "WHERE doc_id = ? AND page_number BETWEEN ? AND ? ORDER BY page_number ASC",
                        (ch_row["doc_id"], ch_row["pdf_start_page"] or 1, ch_row["pdf_end_page"] or 1),
                    ).fetchall()
                    for p in raw_pages:
                        if p["ocr_required"]:
                            continue
                        cleaned = clean_textbook_page_text(p["cleaned_text"] or "")
                        if cleaned:
                            textbook_pages.append({
                                "page_number": p["page_number"],
                                "text": cleaned,
                                "source_document": ch_row["source_document"],
                            })

            # Related verified Q&A strictly within the same chapter and subject
            related_qa: List[Dict[str, Any]] = []
            if chapter_id:
                qa_rows = conn.execute(
                    "SELECT question_id, question_number, question_text, correct_answer, answer_provenance, source_page "
                    "FROM book_back_questions "
                    "WHERE chapter_id = ? AND subject = ? AND medium = ? AND question_id != ? "
                    "AND answer_provenance IN ('ANSWER_GUIDE_VERIFIED', 'TEXTBOOK_VERIFIED') "
                    "AND correct_answer IS NOT NULL AND LENGTH(TRIM(correct_answer)) > 15 "
                    "LIMIT 6",
                    (chapter_id, subject, medium, question_id),
                ).fetchall()
                related_qa = [dict(r) for r in qa_rows]

            # Relevant official public exam questions strictly within the same chapter & subject
            related_exams: List[Dict[str, Any]] = []
            if chapter_id:
                ex_rows = conn.execute(
                    "SELECT q.question_id, q.exam_year, q.marks, q.question_text, q.source_document, q.source_page "
                    "FROM exam_question_analysis e JOIN questions q ON e.question_id = q.question_id "
                    "WHERE e.mapped_chapter_id = ? AND q.subject = ? "
                    "ORDER BY e.priority_score DESC LIMIT 4",
                    (chapter_id, subject),
                ).fetchall()
                related_exams = [dict(r) for r in ex_rows]

            return {
                "chapter": chapter,
                "topics": topics,
                "textbook_pages": textbook_pages,
                "related_verified_qa": related_qa,
                "related_public_exams": related_exams,
            }
        finally:
            conn.close()
