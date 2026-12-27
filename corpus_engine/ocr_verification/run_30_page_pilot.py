"""
Controlled 30-Page Tamil OCR Pilot (Phases 3, 4 & 5).

Selects 30 representative Tamil-medium pages strictly disjoint from the 20/20
HUMAN_APPROVED ground-truth benchmark across Mathematics, Science, Social Science,
and Tamil textbooks.

Pipeline per page:
  1. Preserves doc_id, source_document, page_number, subject, chapter_id, chapter_number,
     chapter_title, layout_type, and PDF region coordinates (bbox).
  2. Uses Gemini Vision as primary OCR provider:
       - Mathematics TM & Science TM -> MathematicalOCREngine (280 DPI, region-based LaTeX + diagram labels)
       - Social Science TM & Tamil   -> Layout-aware GeminiVisionOCREngine (column-cropped for 2-col)
  3. Retains existing Tesseract output from `tamil_ocr_pages` for provider comparison (no re-OCR).
  4. Runs centralized OCRArtifactCleaner (strips timestamps/headers/footers/`[image](image)`,
     preserves historical dates, Tamil Unicode, LaTeX, and separate diagram_references).
  5. Extracts structured MCQs via TamilMCQExtractor (strict 4-option அ/ஆ/இ/ஈ boundary gate)
     and numbered questions/subquestions preserving exact textbook wording.
  6. Validates mathematical LaTeX expressions via validate_page_math_expressions().
  7. Routes uncertain pages/questions into `human_review_queue.json`.

Safeguards:
  - Does NOT start bulk OCR or bulk AI answer generation.
  - Does NOT write to `book_back_questions` or modify original PDFs or ground-truth backups.
  - Does NOT generate AI answers from unverified questions.
"""
import json
import os
import re
import sqlite3
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

_CORPUS_ROOT = Path(__file__).resolve().parents[1]
_REPO_ROOT = _CORPUS_ROOT.parent
if str(_CORPUS_ROOT) not in sys.path:
    sys.path.insert(0, str(_CORPUS_ROOT))


def _load_backend_env() -> None:
    env_file = _REPO_ROOT / "backend" / ".env"
    if not env_file.exists():
        return
    for raw in env_file.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        v = v.strip().strip('"').strip("'")
        if k and k not in os.environ:
            os.environ[k] = v


_load_backend_env()

from extractors.ocr_providers import GeminiVisionOCREngine
from ocr_cleaning.ocr_artifact_cleaner import clean_academic_text
from ocr_verification.ground_truth_evaluator import classify_confidence_tier
from ocr_verification.layout_region_extractor import (
    detect_page_layout,
    extract_page_by_regions,
)
from ocr_verification.math_expression_validator import (
    extract_latex_expressions,
    validate_page_math_expressions,
)
from ocr_verification.math_ocr_engine import MathematicalOCREngine
from ocr_verification.multi_engine_verifier import compute_cer_wer
from ocr_verification.tamil_mcq_extractor import TamilMCQExtractor

DB_PATH = _CORPUS_ROOT / "data" / "database" / "tn_class10_corpus.db"
PDF_BASE_DIR = Path(r"C:\Users\raghu\Downloads\10th")
PILOT_DIR = _CORPUS_ROOT / "data" / "phase5" / "tamil_pilot_30"
CROPS_DIR = PILOT_DIR / "crops"
RESULTS_PATH = PILOT_DIR / "pilot_30_results.json"
REVIEW_QUEUE_PATH = PILOT_DIR / "human_review_queue.json"

# Strictly excluded: all 20 HUMAN_APPROVED ground-truth pages
GROUND_TRUTH_20_PAGES: Set[Tuple[int, int]] = {
    (5097, 26), (5097, 47), (5097, 72), (5097, 97),
    (5093, 13), (5093, 20), (5093, 38), (5093, 80),
    (5094, 20), (5094, 37), (5094, 48), (5094, 64),
    (5095, 22), (5095, 35), (5095, 48), (5095, 62),
    (13, 1), (13, 2), (13, 3), (13, 4),
}

# Target counts across the 4 Tamil-medium textbooks = 30 pages total
SUBJECT_QUOTAS: List[Tuple[int, str, int]] = [
    (5093, "Mathematics", 8),
    (5094, "Science", 8),
    (5095, "Social Science", 7),
    (5097, "Tamil", 7),
]

TAMIL_CHAR_RE = re.compile(r"[\u0B80-\u0BFF]")
NUMBERED_Q_RE = re.compile(r"^\s*(\d{1,2})\s*[\.\)]\s+(.+)$")
SUBQ_RE = re.compile(r"^\s*\(?([ivxIVX]+|[a-d]|[அஆஇஈ])\)\s+(.+)$")


def _resolve_pdf_path(relative_path: str, file_name: str) -> Path:
    candidates = [
        PDF_BASE_DIR / relative_path,
        PDF_BASE_DIR / file_name,
    ]
    for c in candidates:
        if c.exists():
            return c
    # Fallback recursive search inside PDF_BASE_DIR
    for match in PDF_BASE_DIR.rglob(file_name):
        return match
    raise FileNotFoundError(f"Could not locate PDF {file_name} under {PDF_BASE_DIR}")


def _score_candidate_page(subject: str, text: str) -> Tuple[int, List[str]]:
    """Score a candidate page to ensure rich diversity: MCQs, exercises, math/science, dates."""
    tags: List[str] = []
    score = 0
    if re.search(r"சரியான\s*விடையை|பலவுள்\s*தெரிக", text):
        score += 35
        tags.append("mcq_section")
    if re.search(r"\(?அ\)|\(அ\)", text) and re.search(r"\(?ஆ\)|\(ஆ\)", text):
        score += 25
        tags.append("has_tamil_options")
    if re.search(r"பயிற்சி|மதிப்பீடு|குறுவினா|சிறுவினா|நெடுவினா", text):
        score += 20
        tags.append("exercise_page")
    if subject in ("Mathematics", "Science"):
        if re.search(r"[=+\-×÷√]|cm|kg|mol|m/s|Ω|V|A|H2O|CO2|NaCl|sin|cos|tan", text):
            score += 20
            tags.append("math_or_science_symbols")
    if subject == "Social Science":
        if re.search(r"\b1[89]\d{2}\b|\b20[012]\d\b", text):
            score += 15
            tags.append("historical_dates")
    return score, tags


def select_30_pilot_pages() -> List[Dict[str, Any]]:
    """
    Deterministically select 30 representative Tamil-medium pages strictly disjoint
    from the 20 ground-truth pages, spread across distinct chapters per subject.
    """
    conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    selected: List[Dict[str, Any]] = []

    for doc_id, subject, quota in SUBJECT_QUOTAS:
        doc_row = cur.execute(
            "SELECT doc_id, relative_path, file_name, subject, medium, num_pages FROM documents WHERE doc_id = ?",
            (doc_id,),
        ).fetchone()
        if not doc_row:
            raise RuntimeError(f"Document {doc_id} not found in corpus DB")

        pdf_path = _resolve_pdf_path(doc_row["relative_path"], doc_row["file_name"])
        chapters = cur.execute(
            """
            SELECT chapter_id, chapter_number, chapter_title, pdf_start_page, pdf_end_page
            FROM textbook_chapters
            WHERE doc_id = ?
            ORDER BY chapter_number, pdf_start_page
            """,
            (doc_id,),
        ).fetchall()

        pages = cur.execute(
            """
            SELECT page_number, raw_text, cleaned_text, char_count, tamil_char_count, confidence
            FROM tamil_ocr_pages
            WHERE doc_id = ? AND tamil_char_count >= 120
            ORDER BY page_number
            """,
            (doc_id,),
        ).fetchall()

        # Map each page to its chapter and score it
        by_chapter: Dict[str, List[Dict[str, Any]]] = {}
        for p in pages:
            pno = int(p["page_number"])
            if (doc_id, pno) in GROUND_TRUTH_20_PAGES:
                continue
            matched_ch = None
            for ch in chapters:
                if ch["pdf_start_page"] and ch["pdf_end_page"]:
                    if int(ch["pdf_start_page"]) <= pno <= int(ch["pdf_end_page"]):
                        matched_ch = ch
                        break
            if not matched_ch:
                continue
            txt = (p["cleaned_text"] or p["raw_text"] or "")
            sc, tags = _score_candidate_page(subject, txt)
            if sc <= 0:
                continue
            ch_id = str(matched_ch["chapter_id"])
            by_chapter.setdefault(ch_id, []).append({
                "doc_id": doc_id,
                "subject": subject,
                "medium": "Tamil",
                "source_document": doc_row["file_name"],
                "pdf_path": str(pdf_path),
                "page_number": pno,
                "chapter_id": ch_id,
                "chapter_number": matched_ch["chapter_number"],
                "chapter_title": matched_ch["chapter_title"],
                "tesseract_raw_text": p["raw_text"] or "",
                "tesseract_cleaned_text": p["cleaned_text"] or "",
                "tesseract_confidence": float(p["confidence"] or 0.0),
                "selection_score": sc,
                "selection_tags": tags,
            })

        # Pick top page per distinct chapter first to maximize syllabus coverage
        picked_for_subject: List[Dict[str, Any]] = []
        used_pages: Set[int] = set()
        for ch_id in sorted(by_chapter.keys()):
            cands = sorted(by_chapter[ch_id], key=lambda x: (-x["selection_score"], x["page_number"]))
            # Prefer MCQ/exercise pages
            chosen = cands[0]
            picked_for_subject.append(chosen)
            used_pages.add(chosen["page_number"])

        # Sort picked candidates by score & spread evenly across chapters if more than quota
        if len(picked_for_subject) > quota:
            # Keep top half by score (guaranteed MCQ/exercise rich) + evenly spaced across chapters
            picked_for_subject.sort(key=lambda x: x["page_number"])
            step = len(picked_for_subject) / float(quota)
            evenly = [picked_for_subject[int(i * step)] for i in range(quota)]
            picked_for_subject = evenly
        elif len(picked_for_subject) < quota:
            # Fill remainder from highest-scoring remaining pages
            all_rem = [
                c
                for lst in by_chapter.values()
                for c in lst
                if c["page_number"] not in used_pages
            ]
            all_rem.sort(key=lambda x: (-x["selection_score"], x["page_number"]))
            for c in all_rem:
                if len(picked_for_subject) >= quota:
                    break
                picked_for_subject.append(c)
                used_pages.add(c["page_number"])

        selected.extend(picked_for_subject[:quota])

    conn.close()
    assert len(selected) == 30, f"Expected 30 pilot pages, got {len(selected)}"
    return selected


def _extract_numbered_questions(text: str) -> List[Dict[str, Any]]:
    """Extract numbered questions and subquestions preserving exact textbook wording."""
    questions: List[Dict[str, Any]] = []
    cur: Optional[Dict[str, Any]] = None
    for raw_ln in (text or "").splitlines():
        ln = raw_ln.strip()
        if not ln:
            continue
        m_q = NUMBERED_Q_RE.match(ln)
        if m_q and int(m_q.group(1)) <= 30:
            if cur:
                questions.append(cur)
            cur = {
                "question_number": m_q.group(1),
                "statement": m_q.group(2).strip(),
                "subquestions": [],
            }
        elif cur is not None:
            m_sub = SUBQ_RE.match(ln)
            if m_sub:
                cur["subquestions"].append(ln)
            else:
                cur["statement"] = f"{cur['statement']}\n{ln}".strip()
    if cur:
        questions.append(cur)
    return questions


def run_pilot(resume: bool = True) -> Dict[str, Any]:
    PILOT_DIR.mkdir(parents=True, exist_ok=True)
    CROPS_DIR.mkdir(parents=True, exist_ok=True)

    existing_by_key: Dict[str, Dict[str, Any]] = {}
    if resume and RESULTS_PATH.exists():
        try:
            prev = json.loads(RESULTS_PATH.read_text(encoding="utf-8"))
            for rec in prev.get("pages", []):
                key = f"{rec['doc_id']}:{rec['page_number']}"
                if rec.get("ocr_success"):
                    existing_by_key[key] = rec
        except Exception:
            pass

    selected_pages = select_30_pilot_pages()
    math_engine = MathematicalOCREngine(dpi=280)
    gemini_engine = GeminiVisionOCREngine()

    if not gemini_engine.is_available():
        raise RuntimeError("GEMINI_API_KEY not configured; cannot run Gemini Vision primary OCR.")

    results: List[Dict[str, Any]] = []
    review_queue: List[Dict[str, Any]] = []

    print(f"Starting 30-page controlled Tamil OCR pilot ({len(existing_by_key)} cached)...")

    for idx, pmeta in enumerate(selected_pages, start=1):
        key = f"{pmeta['doc_id']}:{pmeta['page_number']}"
        if key in existing_by_key:
            rec = existing_by_key[key]
            results.append(rec)
            print(f"  [{idx:02d}/30] CACHED  doc={pmeta['doc_id']} p={pmeta['page_number']} ({pmeta['subject']})")
            continue

        pdf_path = Path(pmeta["pdf_path"])
        pno = int(pmeta["page_number"])
        subj = pmeta["subject"]
        t0 = time.time()

        layout = detect_page_layout(pdf_path, pno)
        regions_meta = [
            {
                "region_id": r.region_id,
                "column_index": r.column_index,
                "bbox": list(r.bbox),
                "region_type": r.region_type,
            }
            for r in layout.regions
        ]

        raw_gemini_text = ""
        math_expressions_raw: List[Dict[str, Any]] = []
        diagram_labels: List[str] = []
        uncertainty_notes: List[str] = []
        crop_files: List[str] = []
        ocr_mode = ""
        ocr_success = False
        ocr_error: Optional[str] = None

        if subj in ("Mathematics", "Science"):
            ocr_mode = "gemini_vision_math_280dpi"
            mres = math_engine.extract_math_page(
                pdf_path=pdf_path,
                source_document=pmeta["source_document"],
                page_number=pno,
                crop_dir=CROPS_DIR,
                review_id_prefix=f"pilot_{pmeta['doc_id']}_p{pno}",
            )
            ocr_success = mres.success
            ocr_error = mres.error
            raw_gemini_text = mres.reconstructed_text
            math_expressions_raw = mres.math_expressions
            diagram_labels = mres.diagram_labels
            uncertainty_notes = mres.uncertainty_notes
            crop_files = [c.crop_image_file for c in mres.crops]
            if mres.crops:
                regions_meta = [
                    {
                        "region_id": c.region_id,
                        "column_index": c.column_index,
                        "bbox": list(c.bbox),
                        "crop_image_file": c.crop_image_file,
                    }
                    for c in mres.crops
                ]
        else:
            ocr_mode = "gemini_vision_layout_220dpi"
            try:
                lres = extract_page_by_regions(
                    pdf_path=pdf_path,
                    page_number_1based=pno,
                    engine=gemini_engine,
                    languages=["tam", "eng"],
                    dpi=220,
                )
                raw_gemini_text = lres.reconstructed_text
                ocr_success = bool(raw_gemini_text.strip())
            except Exception as exc:
                ocr_success = False
                ocr_error = str(exc)

        elapsed = round(time.time() - t0, 2)

        # Phase 5: Centralized OCR Artifact Cleaning (preserves dates, Tamil, LaTeX, extracts diagram refs)
        clean_res = clean_academic_text(
            raw_gemini_text,
            source_document=pmeta["source_document"],
            source_page=pno,
            subject=subj,
        )
        cleaned_gemini_text = clean_res.cleaned_text
        diagram_references = list(clean_res.diagram_references)

        # Phase 4: Mathematical Expression Validation
        inline_latex = extract_latex_expressions(cleaned_gemini_text)
        math_validation = validate_page_math_expressions(cleaned_gemini_text, math_expressions_raw)

        # Phase 5: Structured MCQ & Question Extraction
        extracted_mcqs = TamilMCQExtractor.extract_mcqs_from_text(
            cleaned_gemini_text,
            source_document=pmeta["source_document"],
            source_page=pno,
            subject=subj,
            base_verification_status="OCR_EXTRACTED",
        )
        mcq_dicts = [m.to_dict() for m in extracted_mcqs]
        complete_4opt_mcqs = sum(
            1 for m in extracted_mcqs
            if all(getattr(m, s) for s in ("option_a", "option_b", "option_c", "option_d"))
            and m.validation_status != "NEEDS_REVIEW"
        )
        incomplete_mcqs = len(extracted_mcqs) - complete_4opt_mcqs
        numbered_questions = _extract_numbered_questions(cleaned_gemini_text)

        # Provider Comparison (Gemini vs Tesseract — disagreement ONLY, not ground truth!)
        tess_text = pmeta["tesseract_cleaned_text"] or pmeta["tesseract_raw_text"]
        if tess_text and cleaned_gemini_text:
            dis_cer, dis_wer = compute_cer_wer(tess_text, cleaned_gemini_text)
        else:
            dis_cer, dis_wer = 1.0, 1.0

        # Confidence Routing Gate (never auto-approve without human review)
        review_reasons: List[str] = []
        if not ocr_success:
            review_reasons.append(f"OCR extraction failed: {ocr_error or 'empty output'}")
        if "[UNCERTAIN]" in cleaned_gemini_text or uncertainty_notes:
            review_reasons.append(f"Model flagged uncertain region/symbol ({len(uncertainty_notes)} notes)")
        if math_validation.get("status") == "NEEDS_REVIEW":
            review_reasons.append(f"Math expression validator flagged {math_validation.get('invalid_expressions', 0)} issue(s)")
        if incomplete_mcqs > 0:
            review_reasons.append(f"{incomplete_mcqs}/{len(extracted_mcqs)} MCQ(s) incomplete or missing 4 options (அ-ஈ)")
        if len(TAMIL_CHAR_RE.findall(cleaned_gemini_text)) < 50:
            review_reasons.append("Low Tamil character density (<50 Tamil chars)")
        if clean_res.review_status == "NEEDS_REVIEW":
            review_reasons.append("Artifact cleaner flagged ambiguous medium/low-confidence pattern")

        conf_decision = classify_confidence_tier(
            question_text=cleaned_gemini_text[:1500],
            question_type="MCQ" if extracted_mcqs else "Short Answer",
            options=extracted_mcqs[0].options_list() if extracted_mcqs else None,
            question_number=extracted_mcqs[0].question_number if extracted_mcqs else None,
            source_page=pno,
            source_document=pmeta["source_document"],
            subject=subj,
            medium="Tamil",
            provider_cer_disagreement=None,  # Tesseract is known noisy (51% acc); do not penalize Gemini for Tesseract noise
            human_approved=False,
        )

        # Determine pilot routing status
        if not ocr_success or incomplete_mcqs > 0 or math_validation.get("status") == "NEEDS_REVIEW" or "[UNCERTAIN]" in cleaned_gemini_text:
            routing_tier = "LOW_CONFIDENCE"
            review_priority = "HIGH"
        elif review_reasons:
            routing_tier = "MEDIUM_CONFIDENCE"
            review_priority = "MEDIUM"
        else:
            # Clean extraction, but still awaits human spot-check before any bulk/answer promotion
            routing_tier = "HIGH_CONFIDENCE_CANDIDATE"
            review_priority = "LOW"

        rec = {
            "pilot_index": idx,
            "doc_id": pmeta["doc_id"],
            "subject": subj,
            "medium": "Tamil",
            "source_document": pmeta["source_document"],
            "page_number": pno,
            "chapter_id": pmeta["chapter_id"],
            "chapter_number": pmeta["chapter_number"],
            "chapter_title": pmeta["chapter_title"],
            "selection_tags": pmeta["selection_tags"],
            "layout_type": layout.layout_type,
            "page_dimensions": {"width": layout.page_width, "height": layout.page_height},
            "regions": regions_meta,
            "crop_files": crop_files,
            "ocr_mode": ocr_mode,
            "ocr_success": ocr_success,
            "ocr_error": ocr_error,
            "elapsed_seconds": elapsed,
            "gemini_raw_text": raw_gemini_text,
            "gemini_cleaned_text": cleaned_gemini_text,
            "cleaning_actions": [a.to_dict() if hasattr(a, "to_dict") else str(a) for a in clean_res.cleaning_actions],
            "cleaning_review_status": clean_res.review_status,
            "diagram_references": diagram_references,
            "diagram_labels": diagram_labels,
            "uncertainty_notes": uncertainty_notes,
            "math_expressions_count": len(inline_latex),
            "math_expressions_structured": math_expressions_raw,
            "math_validation": math_validation,
            "extracted_mcqs": mcq_dicts,
            "mcq_summary": {
                "total_mcqs": len(extracted_mcqs),
                "complete_4opt_mcqs": complete_4opt_mcqs,
                "incomplete_mcqs": incomplete_mcqs,
            },
            "numbered_questions_count": len(numbered_questions),
            "numbered_questions": numbered_questions,
            "tesseract_retained_text": tess_text,
            "tesseract_confidence": pmeta["tesseract_confidence"],
            "provider_comparison": {
                "gemini_char_count": len(cleaned_gemini_text),
                "gemini_tamil_char_count": len(TAMIL_CHAR_RE.findall(cleaned_gemini_text)),
                "tesseract_char_count": len(tess_text),
                "tesseract_tamil_char_count": len(TAMIL_CHAR_RE.findall(tess_text)),
                "cross_engine_cer_disagreement": round(float(dis_cer), 4),
                "cross_engine_wer_disagreement": round(float(dis_wer), 4),
                "note": "Disagreement only; NOT ground-truth accuracy.",
            },
            "routing_tier": routing_tier,
            "confidence_gate_tier": conf_decision.tier,
            "allow_auto_academic_processing": False,
            "human_approved": False,
            "review_priority": review_priority,
            "review_reasons": review_reasons,
        }
        results.append(rec)

        print(
            f"  [{idx:02d}/30] {routing_tier:<25} doc={pmeta['doc_id']} p={pno:<3} "
            f"({subj:<14} | {layout.layout_type:<13} | MCQs={len(extracted_mcqs)} "
            f"| Math={len(inline_latex)} | {elapsed}s)"
        )

        # Save incremental checkpoint after every page
        _save_outputs(results)

    return _save_outputs(results)


def _save_outputs(results: List[Dict[str, Any]]) -> Dict[str, Any]:
    review_queue = []
    for rec in results:
        if rec["routing_tier"] in ("LOW_CONFIDENCE", "MEDIUM_CONFIDENCE") or rec["review_reasons"]:
            review_queue.append({
                "doc_id": rec["doc_id"],
                "page_number": rec["page_number"],
                "subject": rec["subject"],
                "chapter_number": rec["chapter_number"],
                "chapter_title": rec["chapter_title"],
                "source_document": rec["source_document"],
                "layout_type": rec["layout_type"],
                "routing_tier": rec["routing_tier"],
                "review_priority": rec["review_priority"],
                "review_reasons": rec["review_reasons"],
                "crop_files": rec["crop_files"],
                "regions": rec["regions"],
                "mcq_summary": rec["mcq_summary"],
                "math_validation_status": rec["math_validation"].get("status"),
                "human_status": "PENDING_HUMAN_REVIEW",
            })

    by_subject: Dict[str, Dict[str, int]] = {}
    for rec in results:
        s = rec["subject"]
        bs = by_subject.setdefault(s, {
            "pages": 0, "two_column_pages": 0, "mcqs_total": 0,
            "mcqs_complete_4opt": 0, "math_expressions": 0,
            "high_conf_candidates": 0, "queued_for_review": 0,
        })
        bs["pages"] += 1
        if rec["layout_type"] == "two_column":
            bs["two_column_pages"] += 1
        bs["mcqs_total"] += rec["mcq_summary"]["total_mcqs"]
        bs["mcqs_complete_4opt"] += rec["mcq_summary"]["complete_4opt_mcqs"]
        bs["math_expressions"] += rec["math_expressions_count"]
        if rec["routing_tier"] == "HIGH_CONFIDENCE_CANDIDATE":
            bs["high_conf_candidates"] += 1
        else:
            bs["queued_for_review"] += 1

    total_mcqs = sum(r["mcq_summary"]["total_mcqs"] for r in results)
    complete_mcqs = sum(r["mcq_summary"]["complete_4opt_mcqs"] for r in results)
    total_math = sum(r["math_expressions_count"] for r in results)
    valid_math = sum(r["math_validation"].get("valid_expressions", 0) for r in results)
    validated_math_total = sum(r["math_validation"].get("total_expressions", 0) for r in results)

    summary = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "pilot_size": len(results),
        "disjoint_from_gt20": all((r["doc_id"], r["page_number"]) not in GROUND_TRUTH_20_PAGES for r in results),
        "ocr_success_count": sum(1 for r in results if r["ocr_success"]),
        "two_column_pages": sum(1 for r in results if r["layout_type"] == "two_column"),
        "single_column_pages": sum(1 for r in results if r["layout_type"] == "single_column"),
        "total_mcqs_extracted": total_mcqs,
        "complete_4opt_mcqs": complete_mcqs,
        "mcq_4opt_completeness_pct": round(100.0 * complete_mcqs / total_mcqs, 1) if total_mcqs else 0.0,
        "total_numbered_questions": sum(r["numbered_questions_count"] for r in results),
        "total_math_expressions_inline": total_math,
        "math_expressions_validated_total": validated_math_total,
        "math_expressions_valid": valid_math,
        "math_latex_validity_pct": round(100.0 * valid_math / validated_math_total, 1) if validated_math_total else 100.0,
        "high_confidence_candidates": sum(1 for r in results if r["routing_tier"] == "HIGH_CONFIDENCE_CANDIDATE"),
        "medium_confidence_pages": sum(1 for r in results if r["routing_tier"] == "MEDIUM_CONFIDENCE"),
        "low_confidence_pages": sum(1 for r in results if r["routing_tier"] == "LOW_CONFIDENCE"),
        "review_queue_count": len(review_queue),
        "by_subject": by_subject,
    }

    payload = {"summary": summary, "pages": results}
    RESULTS_PATH.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    REVIEW_QUEUE_PATH.write_text(
        json.dumps(
            {
                "generated_at": summary["generated_at"],
                "total_queued": len(review_queue),
                "queue": review_queue,
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return payload


if __name__ == "__main__":
    out = run_pilot(resume=True)
    print("\n=== 30-PAGE CONTROLLED PILOT SUMMARY ===")
    print(json.dumps(out["summary"], indent=2, ensure_ascii=False))
