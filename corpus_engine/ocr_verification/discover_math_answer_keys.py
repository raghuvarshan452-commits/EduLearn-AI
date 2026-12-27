"""
Phase 6B: Official Answer-Key Discovery across the Class 10 Corpus & Answer Guides.

Inspects all answer guides and the back-of-book answer pages of Mathematics Tamil Medium
(`doc_id=5093`) in `tn_class10_corpus.db` (strictly read-only) to determine actual
availability and matching coverage for Exercise 3.20 (Page 164, Chapter 3).

Never assumes an answer key exists — reports actual findings honestly.
"""
import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

CORPUS_ROOT = Path(__file__).resolve().parents[1]
DB_PATH = CORPUS_ROOT / "data" / "database" / "tn_class10_corpus.db"
OUT_PATH = CORPUS_ROOT / "data" / "phase5" / "tamil_pilot_30" / "recovery_5093_p164" / "answer_key_discovery_report.json"


def discover_answer_keys() -> Dict[str, Any]:
    conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    # 1. List all answer guides in the corpus
    guides = [
        dict(r)
        for r in cur.execute(
            """
            SELECT doc_id, file_name, relative_path, subject, medium, document_type, num_pages, processing_status
            FROM documents
            WHERE lower(COALESCE(document_type, '')) LIKE '%guide%'
               OR lower(COALESCE(file_name, '')) LIKE '%guide%'
               OR lower(COALESCE(relative_path, '')) LIKE '%guide%'
            ORDER BY subject, medium, doc_id
            """
        ).fetchall()
    ]

    # 2. Search for Exercise 3.20 across tamil_ocr_pages and document_pages
    ex320_tamil_hits = [
        {
            "doc_id": r["doc_id"],
            "stage": r["stage"],
            "subject": r["subject"],
            "medium": r["medium"],
            "source_document": r["source_document"],
            "page_number": r["page_number"],
            "excerpt": (r["cleaned_text"] or r["raw_text"] or "")[:300],
        }
        for r in cur.execute(
            """
            SELECT doc_id, stage, subject, medium, source_document, page_number, cleaned_text, raw_text
            FROM tamil_ocr_pages
            WHERE cleaned_text LIKE '%3.20%' OR raw_text LIKE '%3.20%'
            ORDER BY doc_id, page_number
            """
        ).fetchall()
    ]

    ex320_doc_hits = [
        {
            "doc_id": r["doc_id"],
            "page_number": r["page_number"],
            "file_name": r["file_name"],
            "subject": r["subject"],
            "medium": r["medium"],
            "excerpt": (r["cleaned_text"] or "")[:300],
        }
        for r in cur.execute(
            """
            SELECT dp.doc_id, dp.page_number, d.file_name, d.subject, d.medium, dp.cleaned_text
            FROM document_pages dp
            JOIN documents d ON dp.doc_id = d.doc_id
            WHERE dp.cleaned_text LIKE '%3.20%'
            ORDER BY dp.doc_id, dp.page_number
            """
        ).fetchall()
    ]

    # 3. Inspect back-of-book answer pages of doc_id=5093 (Maths TM Textbook, pages 340..368)
    back_of_book_hits = [
        {
            "page_number": r["page_number"],
            "excerpt": (r["cleaned_text"] or r["raw_text"] or "")[:500],
        }
        for r in cur.execute(
            """
            SELECT page_number, cleaned_text, raw_text
            FROM tamil_ocr_pages
            WHERE doc_id = 5093 AND page_number >= 340
              AND (cleaned_text LIKE '%3.20%' OR cleaned_text LIKE '%விடை%' OR raw_text LIKE '%3.20%')
            ORDER BY page_number
            """
        ).fetchall()
    ]

    # 4. Check existing answer_guide_entries or book_back_questions answers for Maths TM
    maths_tm_guides = [g for g in guides if g.get("subject") == "Mathematics" and g.get("medium") == "Tamil"]
    maths_em_guides = [g for g in guides if g.get("subject") == "Mathematics" and g.get("medium") == "English"]

    conn.close()

    # Check whether Exercise 3.20 official answer key exists in back-of-book or any guide
    back_has_320 = any("3.20" in h["excerpt"] for h in back_of_book_hits)
    tamil_guide_has_320 = any(
        h["stage"] == "answer_guide" and h["subject"] == "Mathematics" and h["medium"] == "Tamil"
        for h in ex320_tamil_hits
    )
    english_guide_has_320 = any(
        h["subject"] == "Mathematics" and h["medium"] == "English"
        for h in ex320_doc_hits
    )

    report = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "total_answer_guides_in_corpus": len(guides),
        "answer_guides": guides,
        "mathematics_tamil_medium_guides_count": len(maths_tm_guides),
        "mathematics_english_medium_guides_count": len(maths_em_guides),
        "exercise_3_20_availability": {
            "in_tamil_math_answer_guide": tamil_guide_has_320,
            "in_tamil_math_textbook_back_answers": back_has_320,
            "in_english_math_documents": english_guide_has_320,
            "tamil_ocr_hits_count": len(ex320_tamil_hits),
            "document_pages_hits_count": len(ex320_doc_hits),
            "back_of_book_doc5093_pages_checked": len(back_of_book_hits),
        },
        "ex320_tamil_ocr_hits": ex320_tamil_hits,
        "ex320_document_pages_hits": ex320_doc_hits,
        "back_of_book_doc5093_hits": back_of_book_hits,
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report


if __name__ == "__main__":
    rep = discover_answer_keys()
    print("TOTAL GUIDES:", rep["total_answer_guides_in_corpus"])
    for g in rep["answer_guides"]:
        print(f"  doc={g['doc_id']} | {g['subject']:<14} | {g['medium']:<7} | {g['file_name']} ({g['num_pages']}p)")
    print("\nEX 3.20 AVAILABILITY:", json.dumps(rep["exercise_3_20_availability"], indent=2))
    print("\nEX 3.20 TAMIL OCR HITS:")
    for h in rep["ex320_tamil_ocr_hits"]:
        print(f"  doc={h['doc_id']} stage={h['stage']} p={h['page_number']} ({h['source_document']})")
    print("\nBACK-OF-BOOK DOC 5093 HITS:", [h["page_number"] for h in rep["back_of_book_doc5093_hits"]])
