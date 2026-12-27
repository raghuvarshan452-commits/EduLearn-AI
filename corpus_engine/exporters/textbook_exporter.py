"""
Phase 2 Textbook Intelligence Exporters & OCR Sample Benchmark Reporter.
Exports chapters, topics, book-back questions (JSONL + CSV), guide inspection, and OCR verification report.
"""
import csv
import json
from pathlib import Path
from typing import Any, Dict, List

from extractors.ocr_providers import AutoOCRRouter, token_overlap_accuracy
from processors.database import CorpusDatabase, utc_now_iso


def run_ocr_sample_verification(
    dataset_root: Path,
    db: CorpusDatabase,
    data_dir: Path,
) -> Dict[str, Any]:
    """
    Runs the required 4-page representative OCR sample verification:
      1. Tamil textbook page
      2. Tamil public examination page
      3. Mixed Tamil-English page
      4. English Mathematics page containing equations
    Records honest accuracy / missing prerequisites without fabricating Tamil OCR output.
    """
    router = AutoOCRRouter(db=db)
    env_info = router.environment_report()

    samples = [
        {
            "label": "1. Tamil Textbook Page",
            "relative_path": "Tamil and English Book/Class 10 Tamil Full Textbook 2025-2026 Download PDF New01.pdf",
            "page_number": 16,
            "languages": ["tam"],
            "has_clean_digital_ref": False,
        },
        {
            "label": "2. Tamil Public Examination Page",
            "relative_path": "Public Exam Question papers/10th-part-i-tamil-public-exam-mar-2023-tnkalvi-online.pdf",
            "page_number": 2,
            "languages": ["tam"],
            "has_clean_digital_ref": False,
        },
        {
            "label": "3. Mixed Tamil-English Public Exam Page (English OCR check)",
            "relative_path": "Public Exam Question papers/10th-a-science-public-exam-mar-2024-tnkalvi-online.pdf",
            "page_number": 2,
            "languages": ["eng"],  # Test English side locally; Tamil side explicitly noted as missing tam pack
            "requested_full_languages": ["tam", "eng"],
            "has_clean_digital_ref": True,
        },
        {
            "label": "4. English Mathematics Page Containing Equations",
            "relative_path": "English Medium Books/10th_Mathametics English Medium_Text.pdf",
            "page_number": 16,
            "languages": ["eng"],
            "has_clean_digital_ref": True,
        },
    ]

    results: List[Dict[str, Any]] = []
    with db.connect() as conn:
        for s in samples:
            pdf_path = dataset_root / Path(s["relative_path"])
            doc_row = conn.execute(
                "SELECT doc_id FROM documents WHERE relative_path = ?", (s["relative_path"],)
            ).fetchone()
            doc_id = int(doc_row["doc_id"]) if doc_row else None

            ref_text = ""
            if doc_id and s["has_clean_digital_ref"]:
                p_row = conn.execute(
                    "SELECT cleaned_text FROM document_pages WHERE doc_id = ? AND page_number = ?",
                    (doc_id, s["page_number"]),
                ).fetchone()
                ref_text = (p_row["cleaned_text"] or "") if p_row else ""

            ocr_res = router.ocr_page(
                pdf_path=pdf_path,
                source_document=s["relative_path"],
                page_number=s["page_number"],
                languages=s["languages"],
                doc_id=doc_id,
            )

            acc = token_overlap_accuracy(ocr_res.text, ref_text) if (ocr_res.success and ref_text) else None
            results.append({
                "sample": s["label"],
                "source_document": s["relative_path"],
                "source_page": s["page_number"],
                "languages_tested": s["languages"],
                "requested_full_languages": s.get("requested_full_languages", s["languages"]),
                "engine_used": ocr_res.engine_name,
                "success": ocr_res.success,
                "ocr_char_count": len(ocr_res.text),
                "token_recall_vs_digital_ref": acc,
                "sample_snippet": ocr_res.text[:260].replace("\n", " | ") if ocr_res.text else "",
                "error": ocr_res.error,
                "human_verification_status": "NEEDS_REVIEW" if ocr_res.success else "OCR_REQUIRED",
            })

    reports_dir = data_dir / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    payload = {"generated_at": utc_now_iso(), "environment": env_info, "samples": results}
    json_path = reports_dir / "ocr_verification_report.json"
    md_path = reports_dir / "ocr_verification_report.md"
    json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    md_lines = [
        "# Phase 2 OCR Sample Verification Report",
        f"\n**Generated At:** {payload['generated_at']}",
        "\n## OCR Environment Assessment",
        f"- **Gemini Vision (`google.genai`):** {'AVAILABLE' if env_info['gemini_vision_available'] else 'NOT CONFIGURED (`GEMINI_API_KEY` unset)'} (Model: `{env_info['gemini_model']}`)",
        f"- **Local Tesseract CLI:** {'AVAILABLE' if env_info['tesseract_available'] else 'NOT FOUND'} (`{env_info['tesseract_binary']}`)",
        f"- **Installed Tesseract Language Packs:** `{env_info['tesseract_languages']}`",
        f"- **English Local OCR Ready:** **{env_info['english_ocr_ready']}**",
        f"- **Tamil OCR Ready:** **{env_info['tamil_ocr_ready']}** *(requires either `tam.traineddata` in Tesseract tessdata OR configuring `GEMINI_API_KEY`)*",
        "\n## 4-Page Representative Sample Verification",
        "| Sample | Source Page | Engine | Success | Chars | Token Recall vs Digital Ref | Status | Notes / Error |",
        "|---|---:|---|---|---:|---:|---|---|",
    ]
    for r in results:
        acc_str = f"{r['token_recall_vs_digital_ref']:.1%}" if r["token_recall_vs_digital_ref"] is not None else "N/A"
        note = r["error"] or (f"Snippet: `{r['sample_snippet'][:90]}...`")
        md_lines.append(
            f"| {r['sample']} | p.{r['source_page']} | `{r['engine_used']}` | {r['success']} | {r['ocr_char_count']} | {acc_str} | `{r['human_verification_status']}` | {note} |"
        )

    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    return {"payload": payload, "json_path": str(json_path), "md_path": str(md_path)}


def export_textbook_intelligence(db: CorpusDatabase, data_dir: Path, guide_info: List[Dict[str, Any]]) -> Dict[str, str]:
    tb_dir = data_dir / "textbooks"
    tb_dir.mkdir(parents=True, exist_ok=True)
    outputs: Dict[str, str] = {}

    with db.connect() as conn:
        chapters = [dict(r) for r in conn.execute("SELECT * FROM textbook_chapters ORDER BY subject, medium, chapter_number").fetchall()]
        topics = [dict(r) for r in conn.execute("SELECT * FROM textbook_topics ORDER BY doc_id, source_page").fetchall()]
        bb_qs = [dict(r) for r in conn.execute("SELECT * FROM book_back_questions ORDER BY subject, medium, source_page, question_id").fetchall()]

    # Chapters JSONL & CSV
    ch_jsonl = tb_dir / "chapters.jsonl"
    ch_csv = tb_dir / "chapters.csv"
    with open(ch_jsonl, "w", encoding="utf-8") as f:
        for c in chapters:
            rec = {
                "chapter_id": c["chapter_id"],
                "subject": c["subject"],
                "medium": c["medium"],
                "subdivision": c["subdivision"],
                "edition": c["edition"],
                "chapter_number": c["chapter_number"],
                "chapter_title": c["chapter_title"],
                "topics": [t["topic_title"] for t in topics if t["chapter_id"] == c["chapter_id"]],
                "source_document": c["source_document"],
                "source_pages": json.loads(c["source_pages_json"] or "[]"),
                "verification_status": c["verification_status"],
            }
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    if chapters:
        with open(ch_csv, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(chapters[0].keys()))
            w.writeheader()
            w.writerows(chapters)
    outputs["chapters_jsonl"] = str(ch_jsonl)
    outputs["chapters_csv"] = str(ch_csv)

    # Topics JSONL
    tp_jsonl = tb_dir / "topics.jsonl"
    with open(tp_jsonl, "w", encoding="utf-8") as f:
        for t in topics:
            f.write(json.dumps(t, ensure_ascii=False) + "\n")
    outputs["topics_jsonl"] = str(tp_jsonl)

    # Book-back questions JSONL & CSV
    bb_jsonl = tb_dir / "book_back_questions.jsonl"
    bb_csv = tb_dir / "book_back_questions.csv"
    bb_fields = [
        "question_id", "board", "class_level", "subject", "medium", "edition",
        "chapter_id", "chapter_title", "question_number", "question_text", "question_type",
        "marks", "options", "correct_answer", "answer_explanation", "answer_provenance",
        "answer_source_document", "answer_source_page", "answer_confidence",
        "source_document", "source_page", "extraction_method", "confidence", "verification_status",
    ]
    with open(bb_jsonl, "w", encoding="utf-8") as jf, open(bb_csv, "w", newline="", encoding="utf-8") as cf:
        w = csv.DictWriter(cf, fieldnames=bb_fields)
        w.writeheader()
        for q in bb_qs:
            opts = json.loads(q["options_json"] or "[]")
            rec = {k: (opts if k == "options" else q.get(k)) for k in bb_fields}
            jf.write(json.dumps(rec, ensure_ascii=False) + "\n")
            csv_rec = dict(rec)
            csv_rec["options"] = " | ".join(opts)
            w.writerow(csv_rec)
    outputs["book_back_questions_jsonl"] = str(bb_jsonl)
    outputs["book_back_questions_csv"] = str(bb_csv)

    # Guide inspection JSON
    g_json = tb_dir / "guide_inspection.json"
    g_json.write_text(json.dumps(guide_info, indent=2, ensure_ascii=False), encoding="utf-8")
    outputs["guide_inspection_json"] = str(g_json)

    return outputs
