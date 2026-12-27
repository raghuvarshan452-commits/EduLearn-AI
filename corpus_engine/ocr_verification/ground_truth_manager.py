"""
Phase 1: 20-Page Representative Tamil Ground-Truth Dataset Builder & Human Approval Store.

Builds a manually verifiable reference dataset of 20 representative pages (4 from each of
the 5 Tamil categories: Tamil textbook, Maths TM, Science TM, Social Science TM, Tamil
Public Exams). Never invents ground-truth text — leaves `manually_verified_reference_transcription`
empty (`null`) until a human reviewer approves or enters it via the Review Interface.

Human-approved corrections are stored separately in `human_approvals.json` so they are
never overwritten by re-runs and `tn_class10_corpus.db` remains strictly read-only from School Mode.
"""
import json
import os
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

_CORPUS_ROOT = Path(__file__).resolve().parents[1]
_REPO_ROOT = _CORPUS_ROOT.parent
if str(_CORPUS_ROOT) not in sys.path:
    sys.path.insert(0, str(_CORPUS_ROOT))

# Load GEMINI_API_KEY / AI_MODEL from backend/.env if present
_ENV_FILE = _REPO_ROOT / "backend" / ".env"
if _ENV_FILE.exists():
    for _ln in _ENV_FILE.read_text(encoding="utf-8", errors="ignore").splitlines():
        if "=" in _ln and not _ln.strip().startswith("#"):
            _k, _v = _ln.split("=", 1)
            _k = _k.strip()
            _v = _v.strip().strip('"').strip("'")
            if _k in ("GEMINI_API_KEY", "AI_MODEL") and not os.getenv(_k):
                os.environ[_k] = _v

from config.settings import DEFAULT_DATASET_ROOT, DEFAULT_DB_PATH
from extractors.ocr_providers import AutoOCRRouter, render_pdf_page_png
from ocr_cleaning.ocr_artifact_cleaner import clean_academic_text
from ocr_verification.ground_truth_evaluator import (
    classify_confidence_tier,
    evaluate_against_ground_truth,
)
from ocr_verification.layout_region_extractor import (
    detect_page_layout,
    extract_page_by_regions,
)
from ocr_verification.multi_engine_verifier import compute_cer_wer
from ocr_verification.tamil_mcq_extractor import TamilMCQExtractor
from processors.database import CorpusDatabase

GT_DIR = _CORPUS_ROOT / "data" / "phase5" / "ground_truth_20"
GT_IMG_DIR = GT_DIR / "images"
GT_DATASET_PATH = GT_DIR / "ground_truth_dataset.json"
GT_APPROVALS_PATH = GT_DIR / "human_approvals.json"


def load_human_approvals() -> Dict[str, Dict[str, Any]]:
    if not GT_APPROVALS_PATH.exists():
        return {}
    try:
        return json.loads(GT_APPROVALS_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_human_approval(
    review_id: str,
    *,
    verified_text: str,
    validation_status: str = "HUMAN_APPROVED",
    reviewer_notes: str = "",
    approved_mcqs: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Persist a human-approved ground-truth transcription separately from raw/cleaned OCR."""
    GT_DIR.mkdir(parents=True, exist_ok=True)
    approvals = load_human_approvals()
    entry = {
        "review_id": review_id,
        "manually_verified_reference_transcription": verified_text,
        "validation_status": validation_status,
        "reviewer_notes": reviewer_notes,
        "approved_mcqs": approved_mcqs,
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    approvals[review_id] = entry
    GT_APPROVALS_PATH.write_text(
        json.dumps(approvals, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    # Also refresh dataset view if it exists
    if GT_DATASET_PATH.exists():
        ds = json.loads(GT_DATASET_PATH.read_text(encoding="utf-8"))
        for rec in ds.get("records", []):
            if rec["review_id"] == review_id:
                rec["manually_verified_reference_transcription"] = verified_text
                rec["validation_status"] = validation_status
                rec["reviewer_notes"] = reviewer_notes
                if approved_mcqs is not None:
                    rec["mcq_options"] = approved_mcqs
        ds["evaluation"] = evaluate_against_ground_truth(ds.get("records", []))
        GT_DATASET_PATH.write_text(
            json.dumps(ds, indent=2, ensure_ascii=False), encoding="utf-8"
        )
    return entry


def build_20_page_ground_truth_dataset(use_vision_api: bool = True) -> Dict[str, Any]:
    """
    Build the 20-page representative Tamil ground-truth review dataset (4 pages per category).
    Uses SQLite ocr_cache for Gemini Vision calls so re-runs never duplicate API spend.
    Never invents ground-truth text.
    """
    GT_DIR.mkdir(parents=True, exist_ok=True)
    GT_IMG_DIR.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(str(DEFAULT_DB_PATH))
    conn.row_factory = sqlite3.Row
    db_wrapper = CorpusDatabase(DEFAULT_DB_PATH)
    router = AutoOCRRouter(db=db_wrapper)
    existing_approvals = load_human_approvals()

    # 16 textbook pages (4 per subject) + 4 Tamil public exam pages = 20 pages
    page_specs: List[Dict[str, Any]] = [
        # Tamil textbook (5097)
        {"category": "Tamil Textbook", "subject": "Tamil", "doc_id": 5097, "page": 26},
        {"category": "Tamil Textbook", "subject": "Tamil", "doc_id": 5097, "page": 47},
        {"category": "Tamil Textbook", "subject": "Tamil", "doc_id": 5097, "page": 72},
        {"category": "Tamil Textbook", "subject": "Tamil", "doc_id": 5097, "page": 97},
        # Mathematics TM (5093)
        {"category": "Mathematics TM", "subject": "Mathematics", "doc_id": 5093, "page": 13},
        {"category": "Mathematics TM", "subject": "Mathematics", "doc_id": 5093, "page": 20},
        {"category": "Mathematics TM", "subject": "Mathematics", "doc_id": 5093, "page": 38},
        {"category": "Mathematics TM", "subject": "Mathematics", "doc_id": 5093, "page": 80},
        # Science TM (5094)
        {"category": "Science TM", "subject": "Science", "doc_id": 5094, "page": 20},
        {"category": "Science TM", "subject": "Science", "doc_id": 5094, "page": 37},
        {"category": "Science TM", "subject": "Science", "doc_id": 5094, "page": 48},
        {"category": "Science TM", "subject": "Science", "doc_id": 5094, "page": 64},
        # Social Science TM (5095)
        {"category": "Social Science TM", "subject": "Social Science", "doc_id": 5095, "page": 22},
        {"category": "Social Science TM", "subject": "Social Science", "doc_id": 5095, "page": 35},
        {"category": "Social Science TM", "subject": "Social Science", "doc_id": 5095, "page": 48},
        {"category": "Social Science TM", "subject": "Social Science", "doc_id": 5095, "page": 62},
    ]

    # Add 4 Tamil Public Exam pages from tamil_ocr_pages
    pub_rows = conn.execute(
        """
        SELECT doc_id, page_number, subject
        FROM tamil_ocr_pages
        WHERE stage = 'public_exam' AND tamil_char_count >= 100
        ORDER BY doc_id ASC, page_number ASC
        LIMIT 4
        """
    ).fetchall()
    for pr in pub_rows:
        page_specs.append(
            {
                "category": "Tamil Public Exams",
                "subject": pr["subject"] or "Tamil",
                "doc_id": int(pr["doc_id"]),
                "page": int(pr["page_number"]),
            }
        )

    records: List[Dict[str, Any]] = []
    for idx, spec in enumerate(page_specs, start=1):
        did = spec["doc_id"]
        pno = spec["page"]
        subj = spec["subject"]
        review_id = f"GT20_{idx:02d}_DOC{did}_P{pno:03d}"

        tess_row = conn.execute(
            "SELECT source_document, raw_text, cleaned_text FROM tamil_ocr_pages WHERE doc_id = ? AND page_number = ? LIMIT 1",
            (did, pno),
        ).fetchone()
        rel_path = tess_row["source_document"] if tess_row else ""
        tess_text = (tess_row["cleaned_text"] or tess_row["raw_text"] or "") if tess_row else ""
        tess_clean = clean_academic_text(tess_text, source_document=rel_path, source_page=pno, subject=subj, medium="Tamil", content_kind="page").cleaned_text

        pdf_full = DEFAULT_DATASET_ROOT / rel_path if rel_path else Path("")
        img_name = f"{review_id}.png"
        img_out = GT_IMG_DIR / img_name
        img_exists = False
        layout_dict: Dict[str, Any] = {"layout_type": "unknown", "regions": []}

        if rel_path and pdf_full.exists():
            if not img_out.exists():
                render_pdf_page_png(pdf_full, pno, img_out, dpi=180)
            img_exists = True
            layout_obj = detect_page_layout(pdf_full, pno)
            layout_dict = layout_obj.to_dict()

        # Layout-aware Gemini Vision extraction (cached per page in ocr_cache!)
        gem_text = ""
        if use_vision_api and rel_path and pdf_full.exists() and router.gemini.is_available():
            cache_lang = "tam+eng+layout"
            cached = router._get_cached_by_provider(rel_path, pno, cache_lang, router.gemini.name)
            if cached:
                gem_text = cached.text
            else:
                # Also check standard tam+eng cache first for single-column pages
                std_cached = (
                    router._get_cached_by_provider(rel_path, pno, "tam+eng", router.gemini.name)
                    if layout_dict.get("layout_type") == "single_column"
                    else None
                )
                if std_cached:
                    gem_text = std_cached.text
                else:
                    reg_res = extract_page_by_regions(
                        pdf_full, pno, router.gemini, ["tam", "eng"], dpi=200
                    )
                    gem_text = reg_res.reconstructed_text
                    layout_dict = reg_res.to_dict()
                    from extractors.ocr_interface import OCRPageResult
                    router._save_cache(
                        did,
                        rel_path,
                        pno,
                        cache_lang,
                        OCRPageResult(
                            page_number=pno,
                            text=gem_text,
                            confidence=0.92 if gem_text else 0.0,
                            engine_name=router.gemini.name,
                            language_hint=cache_lang,
                            success=bool(gem_text),
                            error=None if gem_text else "Empty Vision output",
                        ),
                    )

        gem_clean = (
            clean_academic_text(gem_text, source_document=rel_path, source_page=pno, subject=subj, medium="Tamil", content_kind="page").cleaned_text
            if gem_text
            else ""
        )

        selected_text = gem_clean if gem_clean else tess_clean
        selected_provider = "gemini_vision_layout_aware" if gem_clean else "tesseract_local"

        # Dedicated Tamil MCQ Extraction on both Tesseract and Layout-Aware Gemini Vision
        tess_mcqs = [
            m.to_dict()
            for m in TamilMCQExtractor.extract_mcqs_from_text(
                tess_clean, source_document=rel_path, source_page=pno, subject=subj, base_verification_status="OCR_EXTRACTED"
            )
        ]
        gem_mcqs = [
            m.to_dict()
            for m in TamilMCQExtractor.extract_mcqs_from_text(
                selected_text, source_document=rel_path, source_page=pno, subject=subj, base_verification_status="OCR_EXTRACTED"
            )
        ]

        # Cross-engine disagreement diagnostic (NOT ground truth!)
        cer_diag, wer_diag = (compute_cer_wer(tess_clean, gem_clean) if (tess_clean and gem_clean) else (None, None))

        # Merge any existing human approval (never invent ground truth!)
        approval = existing_approvals.get(review_id)
        human_ref = approval["manually_verified_reference_transcription"] if approval else None
        v_status = approval["validation_status"] if approval else "PENDING_HUMAN_VERIFICATION"
        is_human_approved = v_status == "HUMAN_APPROVED" and bool(human_ref)

        # Phase 5 Confidence-Based Routing
        routing = classify_confidence_tier(
            question_text=selected_text[:600],
            question_type="multiple_choice" if gem_mcqs else "short_answer",
            options=gem_mcqs[0]["options"] if gem_mcqs else [],
            question_number=gem_mcqs[0]["question_number"] if gem_mcqs else "1",
            source_page=pno,
            source_document=rel_path,
            subject=subj,
            medium="Tamil",
            provider_cer_disagreement=cer_diag,
            human_approved=is_human_approved,
        )

        # Existing segmented questions on this page
        seg_rows = conn.execute(
            "SELECT question_id, question_number, question_type, question_text, options_json, verification_status "
            "FROM book_back_questions WHERE doc_id = ? AND source_page = ? LIMIT 12",
            (did, pno),
        ).fetchall()
        question_seg = [
            {
                "question_id": sr["question_id"],
                "question_number": sr["question_number"],
                "question_type": sr["question_type"],
                "question_text": sr["question_text"],
                "options": json.loads(sr["options_json"] or "[]"),
                "verification_status": sr["verification_status"],
            }
            for sr in seg_rows
        ]

        records.append(
            {
                "review_id": review_id,
                "category": spec["category"],
                "subject": subj,
                "doc_id": did,
                "source_document": rel_path,
                "source_page": pno,
                "image_file": img_name if img_exists else None,
                "image_path": str(img_out) if img_exists else None,
                "layout": layout_dict,
                "tesseract_extraction": tess_clean,
                "gemini_vision_extraction": gem_clean,
                "current_selected_provider": selected_provider,
                "current_selected_extraction": selected_text,
                "manually_verified_reference_transcription": human_ref,
                "question_segmentation": question_seg,
                "tesseract_mcqs": tess_mcqs,
                "mcq_options": gem_mcqs,
                "provider_disagreement_cer": cer_diag,
                "provider_disagreement_wer": wer_diag,
                "confidence_routing": routing.to_dict(),
                "validation_status": v_status,
                "reviewer_notes": approval.get("reviewer_notes", "") if approval else "",
            }
        )

    conn.close()

    evaluation = evaluate_against_ground_truth(records)
    dataset = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "environment": router.environment_report(),
        "total_pages": len(records),
        "evaluation": evaluation,
        "records": records,
    }
    GT_DATASET_PATH.write_text(
        json.dumps(dataset, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return dataset


if __name__ == "__main__":
    ds = build_20_page_ground_truth_dataset(use_vision_api=True)
    print(json.dumps({
        "total_pages": ds["total_pages"],
        "evaluation": ds["evaluation"],
    }, indent=2, ensure_ascii=False))
