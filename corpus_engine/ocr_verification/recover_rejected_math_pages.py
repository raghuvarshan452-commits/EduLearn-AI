"""
Phase 6: Recover the 8 Non-Approved Mathematics TM & Science TM Ground-Truth Pages
Using the Dedicated 280-DPI Region-Based Mathematical OCR Engine.

Strict Safety Guarantees:
  - Preserves all 12 HUMAN_APPROVED records completely untouched.
  - Preserves all 8 original Tesseract, previous Gemini Vision, and human rejection records.
  - Attaches the new extraction strictly as `candidate_v2` (`candidate_status: CANDIDATE_READY`)
    for human review in `/api/v1/ocr-review/ui`.
  - NEVER automatically promotes any recovered page to `HUMAN_APPROVED`.
  - Does NOT run bulk OCR or bulk AI answer generation.
"""
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

_CORPUS_ROOT = Path(__file__).resolve().parents[1]
_REPO_ROOT = _CORPUS_ROOT.parent
if str(_CORPUS_ROOT) not in sys.path:
    sys.path.insert(0, str(_CORPUS_ROOT))

# Load GEMINI_API_KEY / AI_MODEL from backend/.env
_ENV_FILE = _REPO_ROOT / "backend" / ".env"
if _ENV_FILE.exists():
    for _ln in _ENV_FILE.read_text(encoding="utf-8", errors="ignore").splitlines():
        if "=" in _ln and not _ln.strip().startswith("#"):
            _k, _v = _ln.split("=", 1)
            _k, _v = _k.strip(), _v.strip().strip('"').strip("'")
            if _k in ("GEMINI_API_KEY", "AI_MODEL") and not os.getenv(_k):
                os.environ[_k] = _v

from config.settings import DEFAULT_DATASET_ROOT
from ocr_cleaning.ocr_artifact_cleaner import clean_academic_text
from ocr_verification.ground_truth_evaluator import evaluate_against_ground_truth
from ocr_verification.ground_truth_manager import GT_DATASET_PATH, GT_DIR
from ocr_verification.math_ocr_engine import MathematicalOCREngine
from ocr_verification.tamil_mcq_extractor import TamilMCQExtractor

MATH_CROP_DIR = GT_DIR / "math_crops"
CANDIDATES_ARCHIVE_PATH = GT_DIR / "math_recovery_candidates.json"


def recover_non_approved_math_pages() -> Dict[str, Any]:
    if not GT_DATASET_PATH.exists():
        raise FileNotFoundError(f"Ground truth dataset not found at {GT_DATASET_PATH}")

    ds = json.loads(GT_DATASET_PATH.read_text(encoding="utf-8"))
    engine = MathematicalOCREngine(dpi=280)
    MATH_CROP_DIR.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    recovered_summary: List[Dict[str, Any]] = []

    for rec in ds.get("records", []):
        # NEVER touch the 12 HUMAN_APPROVED records!
        if rec.get("validation_status") == "HUMAN_APPROVED":
            continue

        rel_path = rec.get("source_document") or ""
        pno = int(rec["source_page"])
        subj = rec.get("subject") or ""
        review_id = rec["review_id"]
        pdf_full = DEFAULT_DATASET_ROOT / rel_path

        if not pdf_full.exists():
            rec["candidate_v2"] = {
                "candidate_status": "ERROR",
                "error": f"Source PDF not found: {pdf_full}",
                "generated_at": now,
            }
            continue

        res = engine.extract_math_page(
            pdf_path=pdf_full,
            source_document=rel_path,
            page_number=pno,
            crop_dir=MATH_CROP_DIR,
            review_id_prefix=review_id,
        )

        cleaned_text = clean_academic_text(
            res.reconstructed_text,
            source_document=rel_path,
            source_page=pno,
            subject=subj,
            medium="Tamil",
            content_kind="page",
        ).cleaned_text

        cand_mcqs = [
            m.to_dict()
            for m in TamilMCQExtractor.extract_mcqs_from_text(
                cleaned_text,
                source_document=rel_path,
                source_page=pno,
                subject=subj,
                base_verification_status="OCR_EXTRACTED",
            )
        ]

        # Attach as candidate_v2 ONLY — never overwrite previous extraction or auto-approve!
        rec["candidate_v2"] = {
            "candidate_status": "CANDIDATE_READY" if res.success else "NEEDS_REVIEW",
            "generated_at": now,
            "dpi": res.dpi,
            "model_name": res.model_name,
            "layout_type": res.layout_type,
            "reconstructed_text": cleaned_text,
            "math_expressions": res.math_expressions,
            "diagram_labels": res.diagram_labels,
            "uncertainty_notes": res.uncertainty_notes,
            "crops": [c.to_dict() for c in res.crops],
            "validation": res.validation,
            "mcqs": cand_mcqs,
            "error": res.error,
        }

        recovered_summary.append(
            {
                "review_id": review_id,
                "category": rec["category"],
                "page": pno,
                "previous_status": rec["validation_status"],
                "new_layout_type": res.layout_type,
                "crops_count": len(res.crops),
                "math_expressions_count": res.validation.get("total_expressions", 0),
                "valid_expressions": res.validation.get("valid_expressions", 0),
                "formula_completeness_pct": res.validation.get("formula_completeness_pct"),
                "validation_status": res.validation.get("overall_status"),
                "mcqs_extracted": len(cand_mcqs),
                "candidate_status": rec["candidate_v2"]["candidate_status"],
            }
        )

    # Recompute audited evaluation (strictly excluding unapproved & rejected pages!)
    ds["evaluation"] = evaluate_against_ground_truth(ds["records"])
    ds["math_recovery_updated_at"] = now

    GT_DATASET_PATH.write_text(
        json.dumps(ds, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    CANDIDATES_ARCHIVE_PATH.write_text(
        json.dumps(
            {
                "generated_at": now,
                "recovered_pages_count": len(recovered_summary),
                "pages": recovered_summary,
                "evaluation": ds["evaluation"],
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return {
        "recovered_pages_count": len(recovered_summary),
        "pages": recovered_summary,
        "evaluation": ds["evaluation"],
    }


if __name__ == "__main__":
    out = recover_non_approved_math_pages()
    print(json.dumps(out, indent=2, ensure_ascii=False))
