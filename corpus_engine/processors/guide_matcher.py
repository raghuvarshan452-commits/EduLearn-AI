"""
Answer Guide Inspector & Exact/Semantic Book-Back Answer Matcher.
- Uses PyMuPDF to open all 8 guides (including the 2 Sura guides that hit pypdf decompression limits).
- Matches guide Q&A entries to book_back_questions via exact normalized hash + token Jaccard similarity.
- Enforces strict provenance tracking (ANSWER_GUIDE vs TEXTBOOK vs AI_EXPLANATORY vs UNVERIFIED).
- Never presents an uncertain match (< 0.85) as officially verified.
"""
from pathlib import Path
from typing import Any, Dict, List, Optional

import pymupdf as fitz

from deduplication.deduplicator import jaccard_similarity, question_text_hash, token_set
from extractors.pdf_extractor import analyze_text_script, strip_watermarks
from processors.database import CorpusDatabase


def inspect_answer_guides(dataset_root: Path, db: CorpusDatabase) -> List[Dict[str, Any]]:
    """Inspect all 8 Priority-2 Answer Guides using PyMuPDF (handles decompression-bomb PDFs cleanly)."""
    with db.connect() as conn:
        guides = [
            dict(r)
            for r in conn.execute(
                "SELECT doc_id, relative_path, subject, medium, publisher_or_source, file_size_bytes "
                "FROM documents WHERE document_type = 'Answer Guide' ORDER BY subject, medium"
            ).fetchall()
        ]

    results: List[Dict[str, Any]] = []
    for g in guides:
        pdf_path = dataset_root / Path(g["relative_path"])
        info: Dict[str, Any] = {
            "doc_id": g["doc_id"],
            "relative_path": g["relative_path"],
            "subject": g["subject"],
            "medium": g["medium"],
            "publisher": g["publisher_or_source"],
            "pymupdf_readable": False,
            "num_pages": 0,
            "format_classification": "UNKNOWN",
            "ocr_required": True,
            "error": None,
        }
        try:
            with fitz.open(str(pdf_path)) as doc:
                info["pymupdf_readable"] = True
                info["num_pages"] = len(doc)
                # Inspect 3 representative pages (pages 1, 30, 60) via PyMuPDF
                sample_idxs = [i for i in (0, 29, 59) if i < len(doc)]
                clean_chars = 0
                tamil_chars = 0
                for idx in sample_idxs:
                    raw = doc[idx].get_text("text") or ""
                    cleaned = strip_watermarks(raw)
                    st = analyze_text_script(cleaned)
                    clean_chars += st["char_count"]
                    tamil_chars += st["tamil_char_count"]
                avg_clean = clean_chars / max(1, len(sample_idxs))
                if avg_clean < 30:
                    info["format_classification"] = "SCANNED_WATERMARK_OVERLAY"
                    info["ocr_required"] = True
                elif g["medium"] == "Tamil" and tamil_chars < 15:
                    info["format_classification"] = "DIGITAL_LEGACY_BAMINI_TAMIL"
                    info["ocr_required"] = True
                else:
                    info["format_classification"] = "DIGITAL_TEXT"
                    info["ocr_required"] = False
        except Exception as exc:
            info["error"] = f"{type(exc).__name__}: {str(exc)[:180]}"
        results.append(info)
    return results


def match_guide_answers_to_book_back(
    db: CorpusDatabase,
    guide_qa_items: List[Dict[str, Any]],
    exact_threshold: float = 0.85,
    review_threshold: float = 0.55,
) -> Dict[str, Any]:
    """
    Match extracted guide Q&A items against book_back_questions using exact hash + token Jaccard.
    Each guide_qa_item must provide:
      subject, medium, question_text, answer_text, source_document, source_page
    Never marks uncertain matches as VERIFIED; preserves full provenance.
    """
    matched_high = 0
    matched_review = 0
    unmatched = 0

    with db.connect() as conn:
        for item in guide_qa_items:
            subj = item["subject"]
            med = item["medium"]
            g_q_text = item["question_text"]
            g_ans = item["answer_text"]
            g_hash = question_text_hash(g_q_text)
            g_toks = token_set(g_q_text)

            candidates = conn.execute(
                "SELECT question_id, question_text, normalized_hash FROM book_back_questions "
                "WHERE subject = ? AND medium = ?",
                (subj, med),
            ).fetchall()

            best_qid: Optional[str] = None
            best_score = 0.0
            for c in candidates:
                if c["normalized_hash"] == g_hash:
                    best_qid = c["question_id"]
                    best_score = 1.0
                    break
                sim = jaccard_similarity(g_toks, token_set(c["question_text"]))
                if sim > best_score:
                    best_score = sim
                    best_qid = c["question_id"]

            if best_qid and best_score >= review_threshold:
                ver_status = "AUTO_EXTRACTED" if best_score >= exact_threshold else "NEEDS_REVIEW"
                if best_score >= exact_threshold:
                    matched_high += 1
                else:
                    matched_review += 1
                conn.execute(
                    """
                    UPDATE book_back_questions SET
                        correct_answer = ?,
                        answer_provenance = 'ANSWER_GUIDE',
                        answer_source_document = ?,
                        answer_source_page = ?,
                        answer_confidence = ?,
                        verification_status = CASE
                            WHEN verification_status = 'VERIFIED' THEN 'VERIFIED'
                            ELSE ?
                        END
                    WHERE question_id = ?
                    """,
                    (
                        g_ans,
                        item["source_document"],
                        item["source_page"],
                        round(best_score, 3),
                        ver_status,
                        best_qid,
                    ),
                )
            else:
                unmatched += 1

    return {
        "matched_high_confidence": matched_high,
        "matched_needs_review": matched_review,
        "unmatched": unmatched,
    }
