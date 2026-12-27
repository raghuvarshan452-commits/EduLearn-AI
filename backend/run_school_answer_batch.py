"""
Controlled, Resumable AI-First Book-Back Answer Batch Generator & 20-Question Sample Validator.

Usage:
  1. Initial 20-question validation batch (4 Maths, 4 Science, 4 Social Science, 4 Tamil, 4 English):
       python run_school_answer_batch.py --mode sample20
  2. Resumable bulk generation (run ONLY after sample20 is reviewed and approved):
       python run_school_answer_batch.py --mode bulk --batch-size 20 --max-questions 100

Safety:
  - Corpus DB (tn_class10_corpus.db) is opened strictly in read-only mode.
  - Generated answers are cached in school_generated_answers (edufusion.db) using deterministic cache keys.
  - Already-cached valid answers are automatically skipped (zero duplicate Gemini calls).
  - Never prints or logs API keys.
"""
import argparse
import json
import sqlite3
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

BACKEND_ROOT = Path(__file__).resolve().parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.core.config import settings
from app.core.database import Base, SessionLocal, engine
from app.models import school_models  # noqa: F401
from app.services.content_quality import enrich_book_back_item
from app.services.question_formatter import format_textbook_question
from app.services.school_answer_intelligence_service import (
    ANSWER_PROMPT_VERSION,
    SchoolAnswerIntelligenceService,
    answer_rate_limiter,
)
from app.services.school_corpus_service import SchoolCorpusService

REPORTS_DIR = BACKEND_ROOT / "reports"
REPORTS_DIR.mkdir(parents=True, exist_ok=True)


def _select_sample20_questions() -> List[Dict[str, Any]]:
    """
    Select 20 representative questions across all 5 subjects (4 each):
      - Mathematics, Science, Social Science, English: from book_back_questions
        covering Case A (verified guide), Case B (partial/needs_review), and Case C (unavailable).
      - Tamil: from recovered Tamil corpus (extracted_guide_answers + tamil_ocr_pages doc 5097),
        since Tamil textbook book_back_questions parsing is a separate downstream stage.
    """
    conn = SchoolCorpusService._connect_ro()
    if not conn:
        raise RuntimeError("Read-only corpus DB not found.")
    selected: List[Dict[str, Any]] = []
    try:
        for subj in ("Mathematics", "Science", "Social Science", "English"):
            # Pick up to 2 verified guide (Case A), 1 partial/needs_review (Case B), 1 missing (Case C)
            picked_ids = set()
            queries = [
                (
                    "SELECT question_id FROM book_back_questions WHERE subject=? AND answer_provenance='ANSWER_GUIDE_VERIFIED' "
                    "AND LENGTH(TRIM(question_text)) BETWEEN 25 AND 280 AND LENGTH(TRIM(correct_answer)) > 40 LIMIT 2",
                    (subj,),
                ),
                (
                    "SELECT question_id FROM book_back_questions WHERE subject=? AND answer_provenance='NEEDS_REVIEW' "
                    "AND correct_answer IS NOT NULL AND LENGTH(TRIM(correct_answer)) > 5 AND LENGTH(TRIM(question_text)) BETWEEN 25 AND 280 LIMIT 1",
                    (subj,),
                ),
                (
                    "SELECT question_id FROM book_back_questions WHERE subject=? AND answer_provenance='ANSWER_UNAVAILABLE' "
                    "AND LENGTH(TRIM(question_text)) BETWEEN 20 AND 280 LIMIT 1",
                    (subj,),
                ),
            ]
            for sql, params in queries:
                for row in conn.execute(sql, params).fetchall():
                    qid = row["question_id"]
                    if qid not in picked_ids:
                        picked_ids.add(qid)
                        q = SchoolCorpusService.get_book_back_question_by_id(qid)
                        if q:
                            selected.append({"source_kind": "book_back_questions", "question": q, "context": None})

            # Top up to 4 per subject if a bucket had fewer rows
            if len(picked_ids) < 4:
                needed = 4 - len(picked_ids)
                for row in conn.execute(
                    "SELECT question_id FROM book_back_questions WHERE subject=? AND LENGTH(TRIM(question_text)) > 20 LIMIT 20",
                    (subj,),
                ).fetchall():
                    qid = row["question_id"]
                    if qid not in picked_ids:
                        picked_ids.add(qid)
                        q = SchoolCorpusService.get_book_back_question_by_id(qid)
                        if q:
                            selected.append({"source_kind": "book_back_questions", "question": q, "context": None})
                        if len(picked_ids) == 4:
                            break

        # 4 Tamil questions from recovered Tamil OCR guide + Tamil textbook pages (doc 5097)
        tamil_tb_pages = [
            {
                "page_number": r["page_number"],
                "text": r["cleaned_text"] or "",
                "source_document": r["source_document"],
            }
            for r in conn.execute(
                "SELECT page_number, cleaned_text, source_document FROM tamil_ocr_pages "
                "WHERE doc_id = 5097 AND stage = 'textbook' AND processing_status != 'FAILED' "
                "ORDER BY page_number ASC LIMIT 40"
            ).fetchall()
        ]
        tam_rows = conn.execute(
            "SELECT guide_answer_id, chapter_heading, question_number, question_text, answer_text, "
            "source_document, source_page FROM extracted_guide_answers "
            "WHERE subject='Tamil' AND medium='Tamil' AND LENGTH(TRIM(question_text)) BETWEEN 20 AND 220 "
            "AND LENGTH(TRIM(answer_text)) > 30 LIMIT 4"
        ).fetchall()
        for idx, r in enumerate(tam_rows):
            # Include 2 with guide support (Case B) and 2 simulating missing guide (Case C) for balanced Tamil testing
            has_guide = idx < 2
            q_dict = format_textbook_question(
                enrich_book_back_item({
                    "question_id": r["guide_answer_id"],
                    "subject": "Tamil",
                    "medium": "Tamil",
                    "edition": "2025-2026",
                    "chapter_id": f"TAM_CH_{idx + 1}",
                    "chapter_title": r["chapter_heading"] or "தமிழ் இயல்",
                    "question_number": str(r["question_number"] or (idx + 1)),
                    "question_text": r["question_text"],
                    "question_type": "short_answer",
                    "marks": 2,
                    "options": [],
                    "correct_answer": r["answer_text"] if has_guide else None,
                    "answer_provenance": "NEEDS_REVIEW" if has_guide else "ANSWER_UNAVAILABLE",
                    "answer_source_document": r["source_document"] if has_guide else None,
                    "answer_source_page": r["source_page"] if has_guide else None,
                    "source_document": "Tamil and English Book/Class 10 Tamil Full Textbook 2025-2026 Download PDF New01.pdf",
                    "source_page": r["source_page"],
                    "verification_status": "NEEDS_REVIEW",
                })
            )
            ctx = {
                "chapter": {
                    "chapter_number": idx + 1,
                    "chapter_title": r["chapter_heading"] or "தமிழ் இயல்",
                    "source_document": "Tamil and English Book/Class 10 Tamil Full Textbook 2025-2026 Download PDF New01.pdf",
                },
                "topics": [],
                "textbook_pages": tamil_tb_pages,
                "related_verified_qa": [],
                "related_public_exams": [],
            }
            selected.append({"source_kind": "tamil_ocr_recovered_corpus", "question": q_dict, "context": ctx})
    finally:
        conn.close()
    return selected


def run_sample20(delay_seconds: float = 4.5) -> Dict[str, Any]:
    Base.metadata.create_all(bind=engine)
    # Allow batch script up to 100 calls in its administrative session
    answer_rate_limiter.max_requests = 100
    answer_rate_limiter.reset()

    items = _select_sample20_questions()
    db = SessionLocal()
    results: List[Dict[str, Any]] = []
    t0 = time.perf_counter()
    stats = {
        "total_attempted": len(items),
        "api_calls_made": 0,
        "cache_hits": 0,
        "validation_passed": 0,
        "fidelity_passed": 0,
        "provenance_counts": {},
        "model_name": settings.AI_MODEL,
        "prompt_version": ANSWER_PROMPT_VERSION,
    }

    try:
        for idx, entry in enumerate(items, 1):
            q = entry["question"]
            ctx = entry["context"]
            t_q = time.perf_counter()
            res = SchoolAnswerIntelligenceService.get_or_generate_answer(
                db=db,
                question_id=q["question_id"],
                user_id=0,
                improve_verified=True,
                question_override=q if ctx is not None else None,
                context_override=ctx,
            )
            elapsed = round(time.perf_counter() - t_q, 2)

            if res.get("cached"):
                stats["cache_hits"] += 1
            elif res.get("ai_configured") and res.get("provenance") not in ("ANSWER_GUIDE_VERIFIED", "TEXTBOOK_VERIFIED"):
                stats["api_calls_made"] += 1
                if delay_seconds > 0 and idx < len(items):
                    time.sleep(delay_seconds)

            if res.get("validation_passed"):
                stats["validation_passed"] += 1
            if q.get("question_fidelity_status") == "VERIFIED_FAITHFUL":
                stats["fidelity_passed"] += 1

            prov = res.get("provenance", "UNKNOWN")
            stats["provenance_counts"][prov] = stats["provenance_counts"].get(prov, 0) + 1

            sample_rec = {
                "index": idx,
                "question_id": q["question_id"],
                "subject": q["subject"],
                "medium": q["medium"],
                "chapter_title": q.get("chapter_title"),
                "question_type": q.get("question_type"),
                "marks": q.get("marks"),
                "source_kind": entry["source_kind"],
                "original_question": q.get("original_question_text"),
                "formatted_question": q.get("formatted_question_text"),
                "question_fidelity_status": q.get("question_fidelity_status"),
                "question_fidelity_issues": q.get("question_fidelity_issues") or [],
                "original_guide_answer": q.get("correct_answer"),
                "final_ai_answer": res.get("answer_text"),
                "supplementary_explanation": res.get("supplementary_explanation"),
                "source_references": res.get("source_references") or [],
                "ai_contributions": res.get("ai_contributions") or [],
                "answer_case": res.get("answer_case"),
                "provenance": prov,
                "validation_passed": res.get("validation_passed"),
                "validation_issues": res.get("validation_issues") or [],
                "cached": res.get("cached"),
                "elapsed_seconds": elapsed,
            }
            results.append(sample_rec)
            print(
                f"[{idx:02d}/{len(items)}] {q['subject']:14s} | {q['question_id']} | "
                f"fidelity={q.get('question_fidelity_status')} | case={res.get('answer_case')} | "
                f"prov={prov} | valid={res.get('validation_passed')} | {elapsed}s",
                flush=True,
            )
    finally:
        db.close()

    stats["wall_seconds"] = round(time.perf_counter() - t0, 2)
    report = {"generated_at": datetime.utcnow().isoformat(), "stats": stats, "samples": results}

    json_path = REPORTS_DIR / "initial_20_question_sample_report.json"
    md_path = REPORTS_DIR / "initial_20_question_sample_report.md"
    json_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    # Build readable Markdown report
    lines = [
        "# Initial 20-Question AI-First Validation Sample Report",
        "",
        f"- **Model:** `{stats['model_name']}` | **Prompt Version:** `{stats['prompt_version']}`",
        f"- **Questions Evaluated:** `{stats['total_attempted']}` (4 Mathematics, 4 Science, 4 Social Science, 4 Tamil, 4 English)",
        f"- **Question Fidelity Passed:** `{stats['fidelity_passed']} / {stats['total_attempted']}`",
        f"- **Answer Validation Passed:** `{stats['validation_passed']} / {stats['total_attempted']}`",
        f"- **Gemini API Calls:** `{stats['api_calls_made']}` | **Cache Hits:** `{stats['cache_hits']}` | **Wall Time:** `{stats['wall_seconds']}s`",
        f"- **Provenance Breakdown:** `{json.dumps(stats['provenance_counts'])}`",
        "",
        "---",
        "",
    ]
    for s in results:
        lines += [
            f"## {s['index']}. [{s['subject']}] `{s['question_id']}` ({s['answer_case']} -> `{s['provenance']}`)",
            f"- **Chapter:** {s['chapter_title']} | **Type:** `{s['question_type']}` | **Marks:** `{s['marks']}`",
            f"- **1. Original Textbook Question:** {s['original_question']}",
            f"- **2. Professionally Formatted Question:** {s['formatted_question']}",
            f"- **3. Question Fidelity Validation:** `{s['question_fidelity_status']}` {s['question_fidelity_issues'] or ''}",
            f"- **4. Original Guide Answer:** {(s['original_guide_answer'] or 'None available')[:300]}",
            f"- **5. Final AI-Generated Answer:**\n\n{s['final_ai_answer']}\n",
            f"- **6. Source References:** {', '.join(r['label'] for r in s['source_references']) or 'None'}",
            f"- **7. Provenance:** `{s['provenance']}` (cached={s['cached']})",
            f"- **8. Academic Validation Result:** `{'PASSED' if s['validation_passed'] else 'NEEDS_REVIEW'}` {s['validation_issues'] or ''}",
            "",
        ]
    md_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nSaved sample reports to:\n  - {json_path}\n  - {md_path}", flush=True)
    return report


def run_bulk(batch_size: int = 20, max_questions: int = 20) -> None:
    """Resumable bulk runner for the remaining unique book-back questions (run only after sample approval)."""
    Base.metadata.create_all(bind=engine)
    answer_rate_limiter.max_requests = max(max_questions + 50, 500)
    answer_rate_limiter.reset()

    conn = SchoolCorpusService._connect_ro()
    if not conn:
        raise RuntimeError("Read-only corpus DB not found.")
    try:
        all_qids = [
            r["question_id"]
            for r in conn.execute("SELECT DISTINCT question_id FROM book_back_questions ORDER BY subject, question_id").fetchall()
        ]
    finally:
        conn.close()

    target = all_qids[:max_questions]
    db = SessionLocal()
    processed = 0
    cached_hits = 0
    api_calls = 0
    failures = 0
    try:
        for i in range(0, len(target), batch_size):
            chunk = target[i : i + batch_size]
            for qid in chunk:
                try:
                    res = SchoolAnswerIntelligenceService.get_or_generate_answer(
                        db=db, question_id=qid, user_id=0, improve_verified=True
                    )
                    processed += 1
                    if res.get("cached"):
                        cached_hits += 1
                    else:
                        api_calls += 1
                except Exception as exc:
                    failures += 1
                    print(f"  FAILED {qid}: {type(exc).__name__}", flush=True)
            print(
                f"Batch {i // batch_size + 1}: processed={processed}/{len(target)} | "
                f"api_calls={api_calls} | cache_hits={cached_hits} | failures={failures}",
                flush=True,
            )
    finally:
        db.close()


def main():
    ap = argparse.ArgumentParser(description="Class 10 AI-First Book-Back Answer Batch Generator")
    ap.add_argument("--mode", choices=["sample20", "bulk"], default="sample20")
    ap.add_argument("--batch-size", type=int, default=20)
    ap.add_argument("--max-questions", type=int, default=20)
    ap.add_argument("--delay-seconds", type=float, default=4.5, help="Pacing delay between live Gemini API calls (respects Free Tier 15 RPM)")
    args = ap.parse_args()

    if args.mode == "sample20":
        run_sample20(delay_seconds=args.delay_seconds)
    else:
        run_bulk(batch_size=args.batch_size, max_questions=args.max_questions)


if __name__ == "__main__":
    main()
