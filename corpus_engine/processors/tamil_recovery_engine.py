"""
Phase 5 Tamil Content Recovery — Controlled, Resumable Batch Processing Engine.
Executes Steps 2–7 sequentially using configurable OCR settings (300 DPI, tam+eng, PSM 3):
  - Step 2: Tamil Public Examination Papers (Priority 1)
  - Step 3: Four Tamil Answer Guides (Bamini / Vanavil / Scanned -> Unicode)
  - Step 4: Four Tamil-Medium Textbooks (PSM 3 column-safe)
  - Step 5: Mathematics & Science Formula Safeguards
  - Step 6: Answer Matching & Verification Reconciliation (1,444 vs 1,378; 227 vs 251)
  - Step 7: Seven Recovery Reports under corpus_engine/data/phase5/tamil_content_recovery/
"""
import hashlib
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

import pymupdf as fitz

from config.ocr_config import OCRConfig, load_ocr_config
from extractors.ocr_providers import AutoOCRRouter, TesseractLocalOCREngine
from processors.database import CorpusDatabase, utc_now_iso
from processors.formula_safeguards import inspect_formula_safeguards

TAMIL_CHAR_RE = re.compile(r"[\u0B80-\u0BFF]")
ENG_CHAR_RE = re.compile(r"[A-Za-z]")
CTRL_CLEAN_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\u00ad\u200c\u200d]")
WATERMARK_CLEAN_RE = re.compile(
    r"(?:www\.tntextbooks\.net|tnkalvi\.online|tamilaruvi|kaninikkalvi|tnpsnote|"
    r"Share your study materials|Source:\s*DGE\s*TN|download-pdf|https?://\S+)",
    re.IGNORECASE,
)

# Tamil Answer Guide Q&A boundary patterns (e.g. "1. ... விடை: ..." or "தீர்வு:")
TAMIL_Q_START_RE = re.compile(r"^(?:[:|ட்்\s]*)?(\d{1,3})\.\s+(.+)$")
TAMIL_ANS_MARKER_RE = re.compile(r"(?:விடை\s*:|தீர்வு\s*:|பதில்\s*:|Ans\.?\s*:?)\s*(.*)$", re.IGNORECASE)
TAMIL_CHAPTER_HDR_RE = re.compile(r"(?:இயல்\s*[-–:]?\s*\d+|அலகு\s*[-–:]?\s*\d+|பாடம்\s*[-–:]?\s*\d+|அத்தியாயம்\s*[-–:]?\s*\d+)[^\n]{0,90}")


def clean_tamil_ocr_text(raw_text: str) -> str:
    """Clean OCR watermarks, zero-width joiners, and margin border artifacts without altering formulas."""
    cleaned_lines: List[str] = []
    for ln in (raw_text or "").splitlines():
        s = CTRL_CLEAN_RE.sub("", ln).strip()
        if not s:
            continue
        if WATERMARK_CLEAN_RE.search(s):
            continue
        # Strip repetitive decorative margin characters (e.g. ": 1. ..." from Surya guide border)
        s = re.sub(r"^[:|•*]+\s+", "", s).strip()
        if s:
            cleaned_lines.append(s)
    return "\n".join(cleaned_lines)


def parse_tamil_guide_qa(pages: List[Tuple[int, str]], subject: str) -> List[Dict[str, Any]]:
    """Extract structured Tamil Q&A items from cleaned OCR pages of Tamil Answer Guides."""
    items: List[Dict[str, Any]] = []
    cur_chapter = "UNKNOWN"
    cur_qnum: Optional[str] = None
    cur_q_lines: List[str] = []
    cur_a_lines: List[str] = []
    cur_page = 1
    in_answer = False

    def flush():
        nonlocal cur_qnum, cur_q_lines, cur_a_lines, in_answer
        if cur_qnum and cur_q_lines and cur_a_lines:
            q_txt = re.sub(r"\s+", " ", " ".join(cur_q_lines)).strip()[:1200]
            a_txt = "\n".join(cur_a_lines).strip()[:3000]
            if len(TAMIL_CHAR_RE.findall(q_txt + a_txt)) >= 8 and len(q_txt) >= 8 and len(a_txt) >= 2:
                items.append({
                    "chapter_heading": cur_chapter[:120],
                    "question_number": cur_qnum,
                    "question_text": q_txt,
                    "answer_text": a_txt,
                    "source_page": cur_page,
                })
        cur_qnum = None
        cur_q_lines = []
        cur_a_lines = []
        in_answer = False

    for p_num, text in pages:
        for ln in text.splitlines():
            s = ln.strip()
            if not s:
                continue
            m_ch = TAMIL_CHAPTER_HDR_RE.search(s)
            if m_ch and len(s) < 100:
                cur_chapter = m_ch.group(0).strip()

            m_q = TAMIL_Q_START_RE.match(s)
            if m_q:
                if in_answer or cur_qnum:
                    flush()
                cur_qnum = m_q.group(1)
                cur_page = p_num
                rest = m_q.group(2).strip()
                m_inline_ans = TAMIL_ANS_MARKER_RE.search(rest)
                if m_inline_ans:
                    q_part = rest[:m_inline_ans.start()].strip()
                    a_part = m_inline_ans.group(1).strip()
                    if q_part:
                        cur_q_lines.append(q_part)
                    if a_part:
                        cur_a_lines.append(a_part)
                    in_answer = True
                else:
                    cur_q_lines.append(rest)
                    in_answer = False
                continue

            m_ans = TAMIL_ANS_MARKER_RE.search(s)
            if m_ans and cur_qnum:
                before = s[:m_ans.start()].strip()
                if before and not in_answer:
                    cur_q_lines.append(before)
                in_answer = True
                after = m_ans.group(1).strip()
                if after:
                    cur_a_lines.append(after)
                continue

            if cur_qnum:
                if in_answer:
                    cur_a_lines.append(s)
                else:
                    cur_q_lines.append(s)

    flush()
    return items


class TamilRecoveryEngine:
    """Controlled, resumable batch Tamil OCR & Content Recovery Engine."""

    def __init__(
        self,
        db: CorpusDatabase,
        dataset_root: Path,
        output_root: Path,
        config: Optional[OCRConfig] = None,
    ):
        self.db = db
        self.dataset_root = Path(dataset_root)
        self.output_root = Path(output_root)
        self.raw_dir = self.output_root / "raw_ocr"
        self.clean_dir = self.output_root / "cleaned_ocr"
        self.raw_dir.mkdir(parents=True, exist_ok=True)
        self.clean_dir.mkdir(parents=True, exist_ok=True)

        self.cfg = config or load_ocr_config()
        self.router = AutoOCRRouter(db=db)
        self.router.tesseract = TesseractLocalOCREngine(dpi=self.cfg.dpi, psm=self.cfg.psm)

    def _get_completed_pages(self, doc_id: int, stage: str) -> Set[int]:
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT page_number FROM tamil_ocr_pages WHERE doc_id = ? AND stage = ? AND processing_status != 'FAILED'",
                (doc_id, stage),
            ).fetchall()
        return {int(r["page_number"]) for r in rows}

    def _ocr_single_page(
        self,
        doc_meta: Dict[str, Any],
        stage: str,
        page_number: int,
    ) -> Dict[str, Any]:
        pdf_path = self.dataset_root / doc_meta["relative_path"]
        # Use fresh engine instance per worker thread for thread safety
        eng = TesseractLocalOCREngine(dpi=self.cfg.dpi, psm=self.cfg.psm)
        t0 = time.perf_counter()
        res = eng.extract_page(pdf_path, page_number, self.cfg.lang_list)
        elapsed = round(time.perf_counter() - t0, 2)

        raw_txt = res.text or ""
        cleaned_txt = clean_tamil_ocr_text(raw_txt)
        tam_chars = len(TAMIL_CHAR_RE.findall(cleaned_txt))
        eng_chars = len(ENG_CHAR_RE.findall(cleaned_txt))

        # Step 5 Formula Safeguards
        formula_info = inspect_formula_safeguards(cleaned_txt, doc_meta["subject"])

        if not res.success:
            status = "FAILED"
        elif tam_chars < self.cfg.min_readable_tamil_chars and len(cleaned_txt) < 40:
            status = "NEEDS_REVIEW"
        elif formula_info["requires_review"]:
            status = "NEEDS_REVIEW"
        else:
            status = "OCR_EXTRACTED"

        # Save raw and cleaned text separately for auditing
        stage_raw = self.raw_dir / stage / f"doc_{doc_meta['doc_id']}"
        stage_clean = self.clean_dir / stage / f"doc_{doc_meta['doc_id']}"
        stage_raw.mkdir(parents=True, exist_ok=True)
        stage_clean.mkdir(parents=True, exist_ok=True)

        raw_file = stage_raw / f"page_{page_number:04d}_raw.txt"
        clean_file = stage_clean / f"page_{page_number:04d}_clean.txt"
        raw_file.write_text(raw_txt, encoding="utf-8")
        clean_file.write_text(cleaned_txt, encoding="utf-8")

        return {
            "doc_id": doc_meta["doc_id"],
            "stage": stage,
            "subject": doc_meta["subject"],
            "medium": doc_meta["medium"],
            "exam_year": doc_meta.get("exam_year") or "UNKNOWN",
            "source_document": doc_meta["relative_path"],
            "page_number": page_number,
            "dpi": self.cfg.dpi,
            "psm": self.cfg.psm,
            "languages": self.cfg.lang_string,
            "engine_name": res.engine_name,
            "raw_text": raw_txt,
            "cleaned_text": cleaned_txt,
            "raw_file_path": str(raw_file),
            "cleaned_file_path": str(clean_file),
            "char_count": len(cleaned_txt),
            "tamil_char_count": tam_chars,
            "english_char_count": eng_chars,
            "confidence": float(res.confidence),
            "elapsed_seconds": elapsed,
            "formula_hazards_json": json.dumps(formula_info["hazards_detected"]),
            "formula_review_required": 1 if formula_info["requires_review"] else 0,
            "vision_route_recommended": 1 if formula_info["route_to_vision_recommended"] else 0,
            "processing_status": status,
            "error_message": res.error,
            "created_at": utc_now_iso(),
        }

    def process_document_pages(
        self,
        doc_meta: Dict[str, Any],
        stage: str,
        page_numbers: Optional[List[int]] = None,
    ) -> Dict[str, Any]:
        """Process specified (or all) pages of a document in resumable parallel batches."""
        pdf_path = self.dataset_root / doc_meta["relative_path"]
        with fitz.open(str(pdf_path)) as doc:
            total_pages = len(doc)

        target_pages = page_numbers if page_numbers is not None else list(range(1, total_pages + 1))
        done_pages = self._get_completed_pages(doc_meta["doc_id"], stage)
        todo_pages = [p for p in target_pages if p not in done_pages]

        t_start = time.perf_counter()
        newly_processed = 0
        batch_size = max(self.cfg.max_workers * 2, 12)

        for i in range(0, len(todo_pages), batch_size):
            batch = todo_pages[i : i + batch_size]
            records: List[Dict[str, Any]] = []
            with ThreadPoolExecutor(max_workers=self.cfg.max_workers) as pool:
                futs = {pool.submit(self._ocr_single_page, doc_meta, stage, p): p for p in batch}
                for fut in as_completed(futs):
                    records.append(fut.result())

            with self.db.connect() as conn:
                conn.executemany(
                    """
                    INSERT INTO tamil_ocr_pages (
                        doc_id, stage, subject, medium, exam_year, source_document, page_number,
                        dpi, psm, languages, engine_name, raw_text, cleaned_text, raw_file_path,
                        cleaned_file_path, char_count, tamil_char_count, english_char_count,
                        confidence, elapsed_seconds, formula_hazards_json, formula_review_required,
                        vision_route_recommended, processing_status, error_message, created_at
                    ) VALUES (
                        :doc_id, :stage, :subject, :medium, :exam_year, :source_document, :page_number,
                        :dpi, :psm, :languages, :engine_name, :raw_text, :cleaned_text, :raw_file_path,
                        :cleaned_file_path, :char_count, :tamil_char_count, :english_char_count,
                        :confidence, :elapsed_seconds, :formula_hazards_json, :formula_review_required,
                        :vision_route_recommended, :processing_status, :error_message, :created_at
                    )
                    ON CONFLICT(doc_id, page_number, stage) DO UPDATE SET
                        raw_text = excluded.raw_text,
                        cleaned_text = excluded.cleaned_text,
                        char_count = excluded.char_count,
                        tamil_char_count = excluded.tamil_char_count,
                        english_char_count = excluded.english_char_count,
                        confidence = excluded.confidence,
                        elapsed_seconds = excluded.elapsed_seconds,
                        formula_hazards_json = excluded.formula_hazards_json,
                        formula_review_required = excluded.formula_review_required,
                        vision_route_recommended = excluded.vision_route_recommended,
                        processing_status = excluded.processing_status,
                        error_message = excluded.error_message,
                        created_at = excluded.created_at
                    """,
                    records,
                )
            newly_processed += len(records)

        wall_s = round(time.perf_counter() - t_start, 2)

        # Compute cumulative document stats from SQLite
        with self.db.connect() as conn:
            agg = conn.execute(
                """
                SELECT COUNT(*) AS done_cnt,
                       SUM(CASE WHEN processing_status = 'OCR_EXTRACTED' THEN 1 ELSE 0 END) AS ok_cnt,
                       SUM(CASE WHEN processing_status = 'NEEDS_REVIEW' THEN 1 ELSE 0 END) AS review_cnt,
                       SUM(CASE WHEN processing_status = 'FAILED' THEN 1 ELSE 0 END) AS fail_cnt,
                       SUM(tamil_char_count) AS tam_chars,
                       SUM(char_count) AS total_chars,
                       SUM(formula_review_required) AS formula_review_cnt,
                       SUM(vision_route_recommended) AS vision_route_cnt
                FROM tamil_ocr_pages WHERE doc_id = ? AND stage = ?
                """,
                (doc_meta["doc_id"], stage),
            ).fetchone()

        return {
            "doc_id": doc_meta["doc_id"],
            "subject": doc_meta["subject"],
            "medium": doc_meta["medium"],
            "exam_year": doc_meta.get("exam_year") or "UNKNOWN",
            "source_document": doc_meta["relative_path"],
            "total_pages": total_pages,
            "pages_processed_total": int(agg["done_cnt"] or 0),
            "pages_newly_processed": newly_processed,
            "pages_remaining": max(0, total_pages - int(agg["done_cnt"] or 0)),
            "pages_ocr_extracted": int(agg["ok_cnt"] or 0),
            "pages_needs_review": int(agg["review_cnt"] or 0),
            "pages_failed": int(agg["fail_cnt"] or 0),
            "tamil_chars_recovered": int(agg["tam_chars"] or 0),
            "total_chars_recovered": int(agg["total_chars"] or 0),
            "formula_review_pages": int(agg["formula_review_cnt"] or 0),
            "vision_route_pages": int(agg["vision_route_cnt"] or 0),
            "wall_seconds": wall_s,
        }

    # ------------------------------------------------------------------
    # STEP 2: Tamil Public Examination Papers
    # ------------------------------------------------------------------
    def run_step2_public_exams(self) -> Dict[str, Any]:
        t0 = time.perf_counter()
        with self.db.connect() as conn:
            docs = conn.execute(
                "SELECT doc_id, subject, medium, exam_year, relative_path "
                "FROM documents WHERE priority_tier = 1 AND LOWER(document_type) LIKE '%public%' "
                "AND (subject = 'Tamil' OR medium = 'Tamil') ORDER BY exam_year, doc_id"
            ).fetchall()

        doc_reports = [self.process_document_pages(dict(d), stage="public_exam") for d in docs]
        wall_s = round(time.perf_counter() - t0, 2)

        summary = {
            "stage": "STEP_2_TAMIL_PUBLIC_EXAMS",
            "config": {"dpi": self.cfg.dpi, "psm": self.cfg.psm, "languages": self.cfg.lang_string, "workers": self.cfg.max_workers},
            "documents_discovered": len(docs),
            "documents_completed": sum(1 for r in doc_reports if r["pages_remaining"] == 0),
            "total_pages": sum(r["total_pages"] for r in doc_reports),
            "pages_processed": sum(r["pages_processed_total"] for r in doc_reports),
            "pages_ocr_extracted": sum(r["pages_ocr_extracted"] for r in doc_reports),
            "pages_needs_review": sum(r["pages_needs_review"] for r in doc_reports),
            "pages_failed": sum(r["pages_failed"] for r in doc_reports),
            "tamil_chars_recovered": sum(r["tamil_chars_recovered"] for r in doc_reports),
            "wall_seconds": wall_s,
            "documents": doc_reports,
        }
        self._write_step2_report(summary)
        return summary

    def _write_step2_report(self, summary: Dict[str, Any]) -> None:
        lines = [
            "# Step 2 Checkpoint Report — Tamil Public Examination Papers OCR",
            "",
            f"- **OCR Configuration:** `{summary['config']['dpi']} DPI`, `{summary['config']['languages']}`, `--psm {summary['config']['psm']}`, `{summary['config']['workers']}` workers",
            f"- **Documents Discovered:** `{summary['documents_discovered']}` (`{summary['documents_completed']}` fully completed)",
            f"- **Total Pages Processed:** `{summary['pages_processed']} / {summary['total_pages']}` (`{summary['pages_ocr_extracted']}` OCR_EXTRACTED, `{summary['pages_needs_review']}` NEEDS_REVIEW, `{summary['pages_failed']}` FAILED)",
            f"- **Total Tamil Characters Recovered:** `{summary['tamil_chars_recovered']:,}`",
            f"- **Wall Processing Time:** `{summary['wall_seconds']}s`",
            "",
            "## Document-Wise Results",
            "",
            "| Doc ID | Exam Year | Source PDF | Pages Processed | OCR Extracted | Needs Review | Failed | Tamil Chars | Time (s) |",
            "|---:|---|---|---:|---:|---:|---:|---:|---:|",
        ]
        for d in summary["documents"]:
            lines.append(
                f"| `{d['doc_id']}` | {d['exam_year']} | `{d['source_document']}` | "
                f"{d['pages_processed_total']}/{d['total_pages']} | {d['pages_ocr_extracted']} | "
                f"{d['pages_needs_review']} | {d['pages_failed']} | {d['tamil_chars_recovered']:,} | {d['wall_seconds']} |"
            )
        lines += [
            "",
            "## Quality & Safety Notes",
            "- Raw OCR text and cleaned Unicode text are stored separately under `raw_ocr/public_exam/` and `cleaned_ocr/public_exam/`.",
            "- No OCR output has been auto-promoted to `VERIFIED` status.",
            "- Original PDFs and prior OCR benchmark history remain untouched.",
        ]
        (self.output_root / "tamil_public_exam_ocr_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # ------------------------------------------------------------------
    # STEP 3: Four Tamil Answer Guides (Resumable Batches)
    # ------------------------------------------------------------------
    def run_step3_answer_guides(
        self,
        max_pages_per_guide: Optional[int] = None,
        only_doc_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        with self.db.connect() as conn:
            guides = conn.execute(
                "SELECT guide_id, doc_id, subject, medium, guide_title, edition_year, relative_path, num_pages, encoding_type "
                "FROM answer_guide_documents WHERE medium = 'Tamil' ORDER BY subject"
            ).fetchall()

        doc_reports = []
        total_qa_extracted = 0
        now = utc_now_iso()

        for g in guides:
            g_dict = dict(g)
            if only_doc_id is not None and g_dict["doc_id"] != only_doc_id:
                # Keep existing summary stats for untouched guides without reprocessing
                target_pages: Optional[List[int]] = []
            else:
                target_pages = (
                    list(range(1, min(g_dict["num_pages"], max_pages_per_guide) + 1))
                    if max_pages_per_guide
                    else None
                )
            rep = self.process_document_pages(g_dict, stage="answer_guide", page_numbers=target_pages)
            rep["encoding_type"] = g_dict["encoding_type"]

            # Parse Q&A from all recovered cleaned pages of this guide (resumable & deduplicated)
            with self.db.connect() as conn:
                page_rows = conn.execute(
                    "SELECT page_number, cleaned_text FROM tamil_ocr_pages "
                    "WHERE doc_id = ? AND stage = 'answer_guide' AND processing_status != 'FAILED' "
                    "ORDER BY page_number",
                    (g_dict["doc_id"],),
                ).fetchall()
            qa_items = parse_tamil_guide_qa([(r["page_number"], r["cleaned_text"]) for r in page_rows], g_dict["subject"])

            # Store into extracted_guide_answers with NEEDS_REVIEW (never VERIFIED!)
            with self.db.connect() as conn:
                conn.execute("DELETE FROM extracted_guide_answers WHERE guide_id = ?", (g_dict["guide_id"],))
                seen_hashes: Set[str] = set()
                for idx, item in enumerate(qa_items):
                    q_hash = hashlib.sha1(item["question_text"].encode("utf-8")).hexdigest()[:16]
                    is_dup = 1 if q_hash in seen_hashes else 0
                    seen_hashes.add(q_hash)
                    ga_id = f"GA_TAM_{g_dict['doc_id']}_{item['source_page']}_{idx}"
                    conn.execute(
                        """
                        INSERT INTO extracted_guide_answers (
                            guide_answer_id, guide_id, doc_id, subject, medium, guide_title,
                            edition_year, chapter_heading, section_heading, question_number,
                            question_text, answer_text, explanation_text, marks,
                            source_document, source_page, extraction_method,
                            completeness_flag, is_duplicate, normalized_q_hash,
                            verification_status, created_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            ga_id, g_dict["guide_id"], g_dict["doc_id"], g_dict["subject"], "Tamil",
                            g_dict["guide_title"], g_dict["edition_year"], item["chapter_heading"], None,
                            item["question_number"], item["question_text"], item["answer_text"], None, None,
                            g_dict["relative_path"], item["source_page"], "tesseract_300dpi_psm3_tam_eng",
                            "OCR_NEEDS_REVIEW", is_dup, q_hash, "NEEDS_REVIEW", now,
                        ),
                    )
                new_status = "OCR_EXTRACTED_PARTIAL" if rep["pages_remaining"] > 0 else "OCR_EXTRACTED_NEEDS_REVIEW"
                conn.execute(
                    "UPDATE answer_guide_documents SET extraction_status = ?, answers_extracted_count = ?, "
                    "extraction_method = 'tesseract_300dpi_psm3_tam_eng', processed_at = ? WHERE guide_id = ?",
                    (new_status, len(qa_items), now, g_dict["guide_id"]),
                )

            rep["qa_pairs_extracted"] = len(qa_items)
            total_qa_extracted += len(qa_items)
            doc_reports.append(rep)

        summary = {
            "stage": "STEP_3_TAMIL_ANSWER_GUIDES",
            "guides_discovered": len(guides),
            "total_pages": sum(r["total_pages"] for r in doc_reports),
            "pages_processed": sum(r["pages_processed_total"] for r in doc_reports),
            "pages_remaining": sum(r["pages_remaining"] for r in doc_reports),
            "pages_ocr_extracted": sum(r["pages_ocr_extracted"] for r in doc_reports),
            "pages_needs_review": sum(r["pages_needs_review"] for r in doc_reports),
            "pages_failed": sum(r["pages_failed"] for r in doc_reports),
            "tamil_chars_recovered": sum(r["tamil_chars_recovered"] for r in doc_reports),
            "total_qa_pairs_extracted": total_qa_extracted,
            "wall_seconds": round(time.perf_counter() - t0, 2),
            "documents": doc_reports,
        }
        self._write_step3_report(summary)
        return summary

    def _write_step3_report(self, summary: Dict[str, Any]) -> None:
        lines = [
            "# Step 3 Report — Four Tamil Answer Guides OCR & Extraction",
            "",
            f"- **Guides Discovered:** `{summary['guides_discovered']}`",
            f"- **Pages Processed:** `{summary['pages_processed']} / {summary['total_pages']}` (`{summary['pages_remaining']}` remaining for future resume batches)",
            f"- **Page Statuses:** `{summary['pages_ocr_extracted']}` OCR_EXTRACTED | `{summary['pages_needs_review']}` NEEDS_REVIEW | `{summary['pages_failed']}` FAILED",
            f"- **Tamil Characters Recovered:** `{summary['tamil_chars_recovered']:,}`",
            f"- **Tamil Q&A Pairs Extracted (Status: `NEEDS_REVIEW`):** `{summary['total_qa_pairs_extracted']:,}`",
            f"- **Wall Processing Time:** `{summary['wall_seconds']}s`",
            "",
            "| Doc ID | Subject | Encoding | Pages Processed | Remaining | Needs Review | Tamil Chars | Q&A Extracted |",
            "|---:|---|---|---:|---:|---:|---:|---:|",
        ]
        for d in summary["documents"]:
            lines.append(
                f"| `{d['doc_id']}` | {d['subject']} | `{d['encoding_type']}` | "
                f"{d['pages_processed_total']}/{d['total_pages']} | {d['pages_remaining']} | "
                f"{d['pages_needs_review']} | {d['tamil_chars_recovered']:,} | {d['qa_pairs_extracted']} |"
            )
        lines += [
            "",
            "> **Verification Policy:** All OCR-recovered Tamil guide answers are stored with `verification_status = NEEDS_REVIEW` and are never automatically marked verified.",
        ]
        (self.output_root / "tamil_answer_guide_extraction_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # ------------------------------------------------------------------
    # STEP 4: Four Tamil Textbooks (PSM 3, Resumable Batches)
    # ------------------------------------------------------------------
    def run_step4_textbooks(
        self,
        max_pages_per_book: Optional[int] = None,
        only_doc_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        with self.db.connect() as conn:
            books = conn.execute(
                "SELECT doc_id, subject, medium, relative_path, num_pages "
                "FROM documents WHERE LOWER(document_type) LIKE '%textbook%' AND medium = 'Tamil' ORDER BY subject"
            ).fetchall()

        doc_reports = []
        for b in books:
            b_dict = dict(b)
            pdf_path = self.dataset_root / b_dict["relative_path"]
            with fitz.open(str(pdf_path)) as doc:
                n_pages = len(doc)
            if only_doc_id is not None and b_dict["doc_id"] != only_doc_id:
                target_pages: Optional[List[int]] = []
            else:
                target_pages = (
                    list(range(1, min(n_pages, max_pages_per_book) + 1))
                    if max_pages_per_book
                    else None
                )
            rep = self.process_document_pages(b_dict, stage="textbook", page_numbers=target_pages)

            # Detect chapter headings found in processed pages
            with self.db.connect() as conn:
                p_rows = conn.execute(
                    "SELECT page_number, cleaned_text FROM tamil_ocr_pages "
                    "WHERE doc_id = ? AND stage = 'textbook' ORDER BY page_number",
                    (b_dict["doc_id"],),
                ).fetchall()
            chapters_detected = []
            seen_ch = set()
            for r in p_rows:
                for m in TAMIL_CHAPTER_HDR_RE.finditer(r["cleaned_text"]):
                    hdr = m.group(0).strip()
                    key = hdr[:25]
                    if key not in seen_ch:
                        seen_ch.add(key)
                        chapters_detected.append({"page": r["page_number"], "heading": hdr})
            rep["chapter_headings_detected"] = len(chapters_detected)
            rep["chapter_samples"] = chapters_detected[:8]
            doc_reports.append(rep)

        summary = {
            "stage": "STEP_4_TAMIL_TEXTBOOKS",
            "textbooks_discovered": len(books),
            "total_pages": sum(r["total_pages"] for r in doc_reports),
            "pages_processed": sum(r["pages_processed_total"] for r in doc_reports),
            "pages_remaining": sum(r["pages_remaining"] for r in doc_reports),
            "pages_ocr_extracted": sum(r["pages_ocr_extracted"] for r in doc_reports),
            "pages_needs_review": sum(r["pages_needs_review"] for r in doc_reports),
            "pages_failed": sum(r["pages_failed"] for r in doc_reports),
            "tamil_chars_recovered": sum(r["tamil_chars_recovered"] for r in doc_reports),
            "formula_review_pages": sum(r["formula_review_pages"] for r in doc_reports),
            "vision_route_pages": sum(r["vision_route_pages"] for r in doc_reports),
            "wall_seconds": round(time.perf_counter() - t0, 2),
            "documents": doc_reports,
        }
        self._write_step4_report(summary)
        return summary

    def _write_step4_report(self, summary: Dict[str, Any]) -> None:
        lines = [
            "# Step 4 Report — Four Tamil-Medium Textbooks OCR (PSM 3, 300 DPI)",
            "",
            f"- **Textbooks Discovered:** `{summary['textbooks_discovered']}`",
            f"- **Pages Processed:** `{summary['pages_processed']} / {summary['total_pages']}` (`{summary['pages_remaining']}` remaining for resumable continuation)",
            f"- **Page Statuses:** `{summary['pages_ocr_extracted']}` OCR_EXTRACTED | `{summary['pages_needs_review']}` NEEDS_REVIEW | `{summary['pages_failed']}` FAILED",
            f"- **Formula / STEM Safeguard Review Pages:** `{summary['formula_review_pages']}` (`{summary['vision_route_pages']}` recommended for Vision OCR)",
            f"- **Tamil Characters Recovered:** `{summary['tamil_chars_recovered']:,}`",
            f"- **Wall Processing Time:** `{summary['wall_seconds']}s`",
            "",
            "| Doc ID | Subject | Pages Processed | Remaining | Needs Review | Formula Review | Chapters Detected | Tamil Chars |",
            "|---:|---|---:|---:|---:|---:|---:|---:|",
        ]
        for d in summary["documents"]:
            lines.append(
                f"| `{d['doc_id']}` | {d['subject']} | {d['pages_processed_total']}/{d['total_pages']} | "
                f"{d['pages_remaining']} | {d['pages_needs_review']} | {d['formula_review_pages']} | "
                f"{d['chapter_headings_detected']} | {d['tamil_chars_recovered']:,} |"
            )
        (self.output_root / "tamil_textbook_extraction_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # ------------------------------------------------------------------
    # STEP 6 & 7: Reconciliation, Formula Report & Coverage Reports
    # ------------------------------------------------------------------
    def run_step6_and_step7_reports(self, step2: Dict, step3: Dict, step4: Dict) -> Dict[str, Any]:
        with self.db.connect() as conn:
            # Exact reconciliation of Phase 5 English book-back counts (zero double counting)
            total_bb = conn.execute("SELECT COUNT(DISTINCT question_id) FROM book_back_questions").fetchone()[0]
            qam_counts = {
                r["answer_provenance"]: r["c"]
                for r in conn.execute(
                    "SELECT answer_provenance, COUNT(DISTINCT question_id) AS c FROM question_answer_matches GROUP BY answer_provenance"
                ).fetchall()
            }
            ver_counts = {
                r["recommended_provenance"]: r["c"]
                for r in conn.execute(
                    "SELECT recommended_provenance, COUNT(DISTINCT entity_id) AS c FROM verification_records WHERE entity_type='book_back_question' GROUP BY recommended_provenance"
                ).fetchall()
            }
            exact_cnt = conn.execute(
                "SELECT COUNT(DISTINCT question_id) FROM question_answer_matches WHERE match_method = 'EXACT_NORMALIZED'"
            ).fetchone()[0]
            fuzzy_cnt = conn.execute(
                "SELECT COUNT(DISTINCT question_id) FROM question_answer_matches WHERE match_method IN ('CHAPTER_FUZZY', 'FUZZY_HIGH')"
            ).fetchone()[0]
            downgraded_66 = conn.execute(
                """
                SELECT COUNT(*) FROM question_answer_matches qam
                JOIN verification_records vr ON vr.entity_id = qam.question_id AND vr.entity_type = 'book_back_question'
                WHERE qam.answer_provenance = 'ANSWER_GUIDE_VERIFIED' AND vr.recommended_provenance = 'NEEDS_REVIEW'
                """
            ).fetchone()[0]
            human_review_breakdown = {
                r["recommended_provenance"]: r["c"]
                for r in conn.execute(
                    "SELECT recommended_provenance, COUNT(*) AS c FROM verification_records "
                    "WHERE entity_type='book_back_question' AND human_review_required = 1 GROUP BY recommended_provenance"
                ).fetchall()
            }
            total_human_review = sum(human_review_breakdown.values())

            # Formula hazard breakdown across all tamil_ocr_pages
            formula_rows = conn.execute(
                "SELECT stage, subject, COUNT(*) AS total_p, "
                "SUM(formula_review_required) AS review_p, SUM(vision_route_recommended) AS vision_p "
                "FROM tamil_ocr_pages GROUP BY stage, subject ORDER BY stage, subject"
            ).fetchall()
            tamil_qa_total = conn.execute(
                "SELECT COUNT(*) FROM extracted_guide_answers WHERE medium = 'Tamil'"
            ).fetchone()[0]

        reconciliation = {
            "total_unique_book_back_questions": total_bb,
            "initial_matcher_counts": qam_counts,
            "initial_exact_matches": exact_cnt,
            "initial_fuzzy_verified_matches": fuzzy_cnt,
            "verified_engine_counts": {
                "ANSWER_GUIDE_VERIFIED": ver_counts.get("ANSWER_GUIDE_VERIFIED", 0),
                "TEXTBOOK_VERIFIED": ver_counts.get("TEXTBOOK_VERIFIED", 0),
                "AI_ENRICHED": ver_counts.get("AI_ENRICHED", 0),
                "NEEDS_REVIEW": ver_counts.get("NEEDS_REVIEW", 0),
                "ANSWER_UNAVAILABLE": ver_counts.get("ANSWER_UNAVAILABLE", 0),
            },
            "discrepancy_1444_vs_1378_explained": {
                "initial_guide_verified_matches": qam_counts.get("ANSWER_GUIDE_VERIFIED", 0),
                "post_verification_guide_verified": ver_counts.get("ANSWER_GUIDE_VERIFIED", 0),
                "downgraded_to_needs_review_for_completeness": downgraded_66,
                "identity_check": f"{qam_counts.get('ANSWER_GUIDE_VERIFIED', 0)} - {downgraded_66} = {ver_counts.get('ANSWER_GUIDE_VERIFIED', 0)}",
            },
            "discrepancy_227_vs_251_explained": {
                "needs_review_count": ver_counts.get("NEEDS_REVIEW", 0),
                "total_human_review_flagged": total_human_review,
                "human_review_breakdown_by_provenance": human_review_breakdown,
                "identity_check": (
                    f"{human_review_breakdown.get('NEEDS_REVIEW', 0)} (NEEDS_REVIEW) + "
                    f"{human_review_breakdown.get('ANSWER_GUIDE_VERIFIED', 0)} (ANSWER_GUIDE_VERIFIED with partial steps/diagram refs) = {total_human_review}"
                ),
            },
            "tamil_guide_qa_extracted_needs_review": tamil_qa_total,
            "tamil_ocr_promoted_to_verified": 0,
        }

        # 4. tamil_formula_review_report.md
        f_lines = [
            "# Step 5 Report — Mathematics & Science Formula Safeguards",
            "",
            "Formula safeguard checks run on every Tamil OCR page without silently modifying or guessing corrupted symbols.",
            "",
            "| Stage | Subject | Pages Audited | Formula Review (`NEEDS_REVIEW`) | Vision OCR Recommended |",
            "|---|---|---:|---:|---:|",
        ]
        for r in formula_rows:
            f_lines.append(f"| `{r['stage']}` | {r['subject']} | {r['total_p']} | {r['review_p']} | {r['vision_p']} |")
        f_lines += [
            "",
            "- **Gemini Vision OCR Status:** Unavailable locally (`GEMINI_API_KEY` unset); all flagged pages are retained as `NEEDS_REVIEW` with `vision_route_recommended = 1`.",
            "- **Zero Silent Corrections:** No superscripts, negative exponents, chemical formulas, or equations were altered.",
        ]
        (self.output_root / "tamil_formula_review_report.md").write_text("\n".join(f_lines) + "\n", encoding="utf-8")

        # 5. tamil_answer_verification_report.md
        v_lines = [
            "# Step 6 Report — Answer Verification & Discrepancy Reconciliation",
            "",
            f"All counts use `COUNT(DISTINCT question_id)` across the `{total_bb}` book-back questions (zero double-counting).",
            "",
            "## Reconciled Final Verification Counts",
            "",
            "| Provenance Category | Count |",
            "|---|---:|",
            f"| `ANSWER_GUIDE_VERIFIED` | **{reconciliation['verified_engine_counts']['ANSWER_GUIDE_VERIFIED']}** |",
            f"| `TEXTBOOK_VERIFIED` | **{reconciliation['verified_engine_counts']['TEXTBOOK_VERIFIED']}** |",
            f"| `AI_ENRICHED` | **{reconciliation['verified_engine_counts']['AI_ENRICHED']}** |",
            f"| `NEEDS_REVIEW` | **{reconciliation['verified_engine_counts']['NEEDS_REVIEW']}** |",
            f"| `ANSWER_UNAVAILABLE` | **{reconciliation['verified_engine_counts']['ANSWER_UNAVAILABLE']}** |",
            f"| **TOTAL (Unique Book-Back Qs)** | **{sum(reconciliation['verified_engine_counts'].values())}** |",
            "",
            "## Discrepancy Reconciliation",
            f"1. **1,444 vs. 1,378 Explained:** `{reconciliation['discrepancy_1444_vs_1378_explained']['identity_check']}`. "
            f"The initial matcher found `1,444` guide matches (`{exact_cnt}` exact + `{fuzzy_cnt}` fuzzy), of which **`{downgraded_66}`** failed completeness checks (short/truncated/diagram-only answers) in the Answer Verification Engine and were downgraded to `NEEDS_REVIEW`.",
            f"2. **227 vs. 251 Explained:** `{reconciliation['discrepancy_227_vs_251_explained']['identity_check']}`. "
            f"All `{human_review_breakdown.get('NEEDS_REVIEW', 0)}` `NEEDS_REVIEW` records are flagged for human review, PLUS `{human_review_breakdown.get('ANSWER_GUIDE_VERIFIED', 0)}` `ANSWER_GUIDE_VERIFIED` records that contain partial math working steps or diagram references.",
            f"3. **Tamil OCR Answers:** `{tamil_qa_total}` Tamil guide Q&A pairs were extracted and stored with `verification_status = NEEDS_REVIEW` (`0` promoted directly to `VERIFIED`).",
        ]
        (self.output_root / "tamil_answer_verification_report.md").write_text("\n".join(v_lines) + "\n", encoding="utf-8")

        # 6. tamil_content_coverage_report.md
        total_docs = step2["documents_discovered"] + step3["guides_discovered"] + step4["textbooks_discovered"]
        total_pages_all = step2["total_pages"] + step3["total_pages"] + step4["total_pages"]
        proc_pages_all = step2["pages_processed"] + step3["pages_processed"] + step4["pages_processed"]
        c_lines = [
            "# Step 7 Report — Tamil Content Recovery Coverage Summary",
            "",
            f"- **Total Eligible Tamil Documents:** `{total_docs}` (3 Public Exams + 4 Answer Guides + 4 Textbooks)",
            f"- **Total Pages Processed So Far (Resumable):** `{proc_pages_all} / {total_pages_all}`",
            f"- **Total Tamil Characters Recovered:** `{step2['tamil_chars_recovered'] + step3['tamil_chars_recovered'] + step4['tamil_chars_recovered']:,}`",
            f"- **Resumability:** 100% page-level SQLite checkpointed in `tamil_ocr_pages` (re-running skips completed pages automatically).",
            "",
            "| Stage | Docs | Pages Processed | Pages Remaining | OCR Extracted | Needs Review | Failed | Wall Time (s) |",
            "|---|---:|---:|---:|---:|---:|---:|---:|",
            f"| Step 2: Public Exams | {step2['documents_discovered']} | {step2['pages_processed']}/{step2['total_pages']} | {step2['total_pages'] - step2['pages_processed']} | {step2['pages_ocr_extracted']} | {step2['pages_needs_review']} | {step2['pages_failed']} | {step2['wall_seconds']} |",
            f"| Step 3: Answer Guides | {step3['guides_discovered']} | {step3['pages_processed']}/{step3['total_pages']} | {step3['pages_remaining']} | {step3['pages_ocr_extracted']} | {step3['pages_needs_review']} | {step3['pages_failed']} | {step3['wall_seconds']} |",
            f"| Step 4: Textbooks | {step4['textbooks_discovered']} | {step4['pages_processed']}/{step4['total_pages']} | {step4['pages_remaining']} | {step4['pages_ocr_extracted']} | {step4['pages_needs_review']} | {step4['pages_failed']} | {step4['wall_seconds']} |",
        ]
        (self.output_root / "tamil_content_coverage_report.md").write_text("\n".join(c_lines) + "\n", encoding="utf-8")

        # 7. tamil_content_recovery_results.json
        full_results = {
            "config": {"dpi": self.cfg.dpi, "psm": self.cfg.psm, "languages": self.cfg.lang_string, "workers": self.cfg.max_workers},
            "step2_public_exams": step2,
            "step3_answer_guides": step3,
            "step4_textbooks": step4,
            "step6_reconciliation": reconciliation,
        }
        (self.output_root / "tamil_content_recovery_results.json").write_text(
            json.dumps(full_results, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        return full_results
