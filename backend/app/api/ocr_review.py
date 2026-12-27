"""
Human-in-the-Loop Tamil OCR Ground-Truth & 30-Page Pilot Review Router (/api/v1/ocr-review).

Phase 2A Security Hardening:
  - ALL data, image, approval, rejection, and promotion-gate endpoints require explicit
    OCR Reviewer authorization (`require_ocr_reviewer`):
      1. Valid `X-OCR-Reviewer-Key` matching configured `OCR_REVIEW_ADMIN_KEY` (constant-time), OR
      2. Authenticated JWT (`Authorization: Bearer <token>`) whose `user.email` is explicitly
         listed in `OCR_REVIEWER_EMAILS`.
  - Ordinary authenticated students are DENIED with HTTP 403 Forbidden.
  - Unauthenticated callers are DENIED with HTTP 401 Unauthorized.
  - All file-serving routes enforce strict `Path.is_relative_to()` containment checks.
  - All path identifiers (`review_id`, `pilot_id`, `question_number`, `doc_id`, `page_number`)
    are strictly validated against safe patterns and known records.
  - `GET /pilot/promotion-gate` is read-only (`write_report=False`) so GET never mutates disk.

Strictly read-only with respect to `tn_class10_corpus.db` and original PDFs.
"""
import hmac
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, status
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.security import get_current_user, oauth2_scheme

_REPO_ROOT = Path(__file__).resolve().parents[3]
_CORPUS_ROOT = _REPO_ROOT / "corpus_engine"
if str(_CORPUS_ROOT) not in sys.path:
    sys.path.insert(0, str(_CORPUS_ROOT))

from ocr_verification.ground_truth_manager import (
    GT_DATASET_PATH,
    GT_DIR,
    GT_IMG_DIR,
    save_human_approval,
)
from ocr_verification.official_answer_key_manager import (
    KEY_DIR as EX320_KEY_DIR,
    get_ex320_review_payload,
    save_ex320_human_approval,
)
from ocr_verification.pilot_validation_manager import (
    PILOT_CROPS_DIR,
    PILOT_DIR,
    PILOT_PAGES_IMG_DIR,
    evaluate_pilot_promotion_gate,
    get_pilot_review_dataset,
    save_pilot_human_review,
    save_pilot_question_review,
)

router = APIRouter(prefix="/ocr-review", tags=["Tamil OCR Ground-Truth & Pilot Review"])

_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_SAFE_QNUM_RE = re.compile(r"^[0-9]{1,3}$")


def require_ocr_reviewer(
    x_ocr_reviewer_key: Optional[str] = Header(default=None, alias="X-OCR-Reviewer-Key"),
    token: Optional[str] = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> Dict[str, str]:
    """
    Explicit reviewer authorization guard for all OCR review endpoints.
    Never grants reviewer privileges to ordinary authenticated students.
    """
    # 1. Explicit reviewer admin key header (constant-time compare)
    configured_key = (settings.OCR_REVIEW_ADMIN_KEY or "").strip()
    if x_ocr_reviewer_key and configured_key and hmac.compare_digest(x_ocr_reviewer_key.strip(), configured_key):
        return {"identity": "configured_reviewer_key", "method": "admin_key"}

    # 2. Authenticated JWT whose email is explicitly allowlisted in OCR_REVIEWER_EMAILS
    if token:
        user = get_current_user(token=token, db=db)
        allowed_emails = settings.ocr_reviewer_emails_set
        if user.email and user.email.strip().lower() in allowed_emails:
            return {"identity": user.email, "method": "reviewer_jwt"}
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Reviewer authorization required. Your account is not permitted to access OCR review operations.",
        )

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required for OCR review endpoints.",
        headers={"WWW-Authenticate": "Bearer"},
    )


def _validate_id(val: str, name: str) -> str:
    if not val or not _SAFE_ID_RE.match(val):
        raise HTTPException(status_code=400, detail=f"Invalid {name} identifier.")
    return val


def _validate_qnum(val: str) -> str:
    if not val or not _SAFE_QNUM_RE.match(val):
        raise HTTPException(status_code=400, detail="Invalid question_number identifier.")
    return val


def _safe_contained_file(base_dir: Path, rel_path: str, allowed_suffixes: tuple, not_found_msg: str) -> Path:
    """Strict Path.is_relative_to() containment check preventing any traversal or prefix bypass."""
    if not rel_path or "\x00" in rel_path or ".." in rel_path or "\\" in rel_path or rel_path.startswith("/"):
        raise HTTPException(status_code=400, detail="Invalid file path.")
    if not any(rel_path.lower().endswith(sfx) for sfx in allowed_suffixes):
        raise HTTPException(status_code=400, detail="Unsupported file type.")
    resolved_base = base_dir.resolve()
    resolved_target = (resolved_base / rel_path).resolve()
    if not resolved_target.is_relative_to(resolved_base):
        raise HTTPException(status_code=400, detail="Invalid file path.")
    if not resolved_target.is_file():
        raise HTTPException(status_code=404, detail=not_found_msg)
    return resolved_target


def _safe_png_response(base_dir: Path, filename: str, not_found_msg: str) -> FileResponse:
    if "/" in filename:
        raise HTTPException(status_code=400, detail="Invalid image filename.")
    img_path = _safe_contained_file(base_dir, filename, (".png",), not_found_msg)
    return FileResponse(str(img_path), media_type="image/png")


class HumanApprovalPayload(BaseModel):
    manually_verified_reference_transcription: str = Field(..., max_length=100000)
    validation_status: str = "HUMAN_APPROVED"  # HUMAN_APPROVED | NEEDS_CORRECTION | REJECTED
    reviewer_notes: str = Field(default="", max_length=4000)
    approved_mcqs: Optional[List[Dict[str, Any]]] = None


class PilotHumanReviewPayload(BaseModel):
    validation_status: str = "HUMAN_APPROVED"  # HUMAN_APPROVED | NEEDS_CORRECTION | REJECTED
    reviewer: str = Field(default="Human Reviewer", min_length=1, max_length=120)
    human_corrected_text: str = Field(..., max_length=100000)
    reviewer_notes: str = Field(default="", max_length=4000)
    math_visually_verified: bool = False
    human_corrected_math_expressions: Optional[List[Dict[str, Any]]] = None
    human_corrected_mcqs: Optional[List[Dict[str, Any]]] = None
    human_corrected_questions: Optional[List[Dict[str, Any]]] = None


class PilotQuestionReviewPayload(BaseModel):
    validation_status: str = "HUMAN_APPROVED"  # HUMAN_APPROVED | NEEDS_CORRECTION | REJECTED
    reviewer: str = Field(default="Human Reviewer", min_length=1, max_length=120)
    question_statement: str = Field(..., max_length=10000)
    option_a: str = Field(..., max_length=4000)
    option_b: str = Field(..., max_length=4000)
    option_c: str = Field(..., max_length=4000)
    option_d: str = Field(..., max_length=4000)
    math_visually_verified: bool = False
    reviewer_notes: str = Field(default="", max_length=4000)


class OfficialAnswerKeyReviewPayload(BaseModel):
    validation_status: str = "OFFICIAL_ANSWER_KEY_VERIFIED"  # OFFICIAL_ANSWER_KEY_VERIFIED | NEEDS_CORRECTION | REJECTED
    reviewer: str = Field(default="Human Reviewer", min_length=1, max_length=120)
    approved_option_label: str = Field(..., max_length=20)
    approved_option_text: str = Field(..., max_length=4000)
    reviewer_notes: str = Field(default="", max_length=4000)


# ---------------------------------------------------------------------------
# 20-Page Ground-Truth Endpoints (Reviewer-Authorized Only)
# ---------------------------------------------------------------------------

@router.get("/dataset")
def get_ground_truth_dataset(_reviewer: Dict[str, str] = Depends(require_ocr_reviewer)):
    if not GT_DATASET_PATH.exists():
        raise HTTPException(
            status_code=404,
            detail="20-page ground-truth dataset has not been generated yet.",
        )
    return json.loads(GT_DATASET_PATH.read_text(encoding="utf-8"))


@router.get("/image/{filename}")
def get_ground_truth_page_image(filename: str, _reviewer: Dict[str, str] = Depends(require_ocr_reviewer)):
    return _safe_png_response(GT_IMG_DIR, filename, "Page image not found.")


@router.get("/crop/{filename}")
def get_ground_truth_math_crop(filename: str, _reviewer: Dict[str, str] = Depends(require_ocr_reviewer)):
    return _safe_png_response(GT_DIR / "math_crops", filename, "Crop image not found.")


@router.post("/approve/{review_id}")
def approve_ground_truth_page(
    review_id: str,
    payload: HumanApprovalPayload,
    _reviewer: Dict[str, str] = Depends(require_ocr_reviewer),
):
    _validate_id(review_id, "review_id")
    if payload.validation_status not in ("HUMAN_APPROVED", "NEEDS_CORRECTION", "REJECTED"):
        raise HTTPException(status_code=400, detail="Invalid validation_status.")
    if payload.validation_status == "HUMAN_APPROVED" and not payload.manually_verified_reference_transcription.strip():
        raise HTTPException(
            status_code=400,
            detail="Manually verified reference transcription cannot be empty when approving.",
        )
    if GT_DATASET_PATH.exists():
        ds_check = json.loads(GT_DATASET_PATH.read_text(encoding="utf-8"))
        known_ids = {r.get("review_id") for r in ds_check.get("records", [])}
        if known_ids and review_id not in known_ids:
            raise HTTPException(status_code=404, detail="Unknown review_id.")

    saved = save_human_approval(
        review_id,
        verified_text=payload.manually_verified_reference_transcription.strip(),
        validation_status=payload.validation_status,
        reviewer_notes=payload.reviewer_notes.strip(),
        approved_mcqs=payload.approved_mcqs,
    )
    ds = json.loads(GT_DATASET_PATH.read_text(encoding="utf-8")) if GT_DATASET_PATH.exists() else {}
    return {"saved": saved, "evaluation": ds.get("evaluation")}


# ---------------------------------------------------------------------------
# 30-Page Controlled Pilot Human-Validation Endpoints (Reviewer-Authorized Only)
# ---------------------------------------------------------------------------

@router.get("/pilot/dataset")
def get_pilot_dataset_endpoint(_reviewer: Dict[str, str] = Depends(require_ocr_reviewer)):
    try:
        return get_pilot_review_dataset()
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Pilot dataset not found.")


@router.get("/pilot/image/{filename}")
def get_pilot_page_image(filename: str, _reviewer: Dict[str, str] = Depends(require_ocr_reviewer)):
    return _safe_png_response(PILOT_PAGES_IMG_DIR, filename, "Pilot page image not found.")


@router.get("/pilot/crop/{filename}")
def get_pilot_region_crop(filename: str, _reviewer: Dict[str, str] = Depends(require_ocr_reviewer)):
    return _safe_png_response(PILOT_CROPS_DIR, filename, "Pilot crop image not found.")


@router.post("/pilot/review/{pilot_id}")
def save_pilot_review_endpoint(
    pilot_id: str,
    payload: PilotHumanReviewPayload,
    _reviewer: Dict[str, str] = Depends(require_ocr_reviewer),
):
    _validate_id(pilot_id, "pilot_id")
    try:
        saved = save_pilot_human_review(
            pilot_id,
            validation_status=payload.validation_status,
            reviewer=payload.reviewer,
            human_corrected_text=payload.human_corrected_text,
            reviewer_notes=payload.reviewer_notes,
            math_visually_verified=payload.math_visually_verified,
            human_corrected_math_expressions=payload.human_corrected_math_expressions,
            human_corrected_mcqs=payload.human_corrected_mcqs,
            human_corrected_questions=payload.human_corrected_questions,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except KeyError:
        raise HTTPException(status_code=404, detail="Unknown pilot_id.")

    gate = evaluate_pilot_promotion_gate(write_report=True)
    return {
        "saved": saved,
        "promotion_gate_summary": gate["summary"],
    }


@router.get("/pilot/recovery-crop/{doc_id}/{page_number}/{filename}")
def get_pilot_recovery_question_crop(
    doc_id: int,
    page_number: int,
    filename: str,
    _reviewer: Dict[str, str] = Depends(require_ocr_reviewer),
):
    if doc_id < 1 or page_number < 1:
        raise HTTPException(status_code=400, detail="Invalid document or page number.")
    crop_dir = PILOT_DIR / f"recovery_{int(doc_id)}_p{int(page_number)}" / "crops"
    return _safe_png_response(crop_dir, filename, "Question recovery crop not found.")


@router.get("/pilot/recovery/{doc_id}/{page_number}")
def get_pilot_page_recovery(
    doc_id: int,
    page_number: int,
    _reviewer: Dict[str, str] = Depends(require_ocr_reviewer),
):
    """Return the exact recovered_mcqs.json merged with question-level human approvals."""
    if doc_id < 1 or page_number < 1:
        raise HTTPException(status_code=400, detail="Invalid document or page number.")
    rec_path = _safe_contained_file(
        PILOT_DIR,
        f"recovery_{int(doc_id)}_p{int(page_number)}/recovered_mcqs.json",
        (".json",),
        "No question-level recovery data found for this page.",
    )
    rec_data = json.loads(rec_path.read_text(encoding="utf-8"))
    ds = get_pilot_review_dataset()
    pid = f"PILOT_{int(doc_id)}_p{int(page_number):03d}"
    page_rec = next((r for r in ds["records"] if r["pilot_id"] == pid), None)
    return {
        "pilot_id": pid,
        "doc_id": int(doc_id),
        "page_number": int(page_number),
        "page_status_preserved": page_rec["validation_status"] if page_rec else "REJECTED",
        "page_audit_history": page_rec.get("audit_history", []) if page_rec else [],
        "summary": rec_data.get("summary", {}),
        "questions": rec_data.get("questions", []),
        "question_approvals": page_rec.get("question_approvals", {}) if page_rec else {},
    }


@router.get("/katex/{asset_path:path}")
def serve_local_katex_asset(
    asset_path: str,
    _reviewer: Dict[str, str] = Depends(require_ocr_reviewer),
):
    """Serve the exact installed local KaTeX library (CSS, JS, fonts) strictly inside katex/dist."""
    katex_dist = (_REPO_ROOT / "frontend" / "node_modules" / "katex" / "dist").resolve()
    target = _safe_contained_file(
        katex_dist,
        asset_path,
        (".css", ".js", ".woff2", ".woff", ".ttf"),
        "KaTeX asset not found.",
    )
    media = "application/octet-stream"
    if asset_path.endswith(".css"):
        media = "text/css"
    elif asset_path.endswith(".js"):
        media = "application/javascript"
    elif asset_path.endswith(".woff2"):
        media = "font/woff2"
    elif asset_path.endswith(".woff"):
        media = "font/woff"
    elif asset_path.endswith(".ttf"):
        media = "font/ttf"
    return FileResponse(str(target), media_type=media)


@router.post("/pilot/review-question/{pilot_id}/{question_number}")
def save_pilot_question_review_endpoint(
    pilot_id: str,
    question_number: str,
    payload: PilotQuestionReviewPayload,
    _reviewer: Dict[str, str] = Depends(require_ocr_reviewer),
):
    _validate_id(pilot_id, "pilot_id")
    _validate_qnum(question_number)
    try:
        saved = save_pilot_question_review(
            pilot_id,
            question_number,
            validation_status=payload.validation_status,
            reviewer=payload.reviewer,
            question_statement=payload.question_statement,
            option_a=payload.option_a,
            option_b=payload.option_b,
            option_c=payload.option_c,
            option_d=payload.option_d,
            math_visually_verified=payload.math_visually_verified,
            reviewer_notes=payload.reviewer_notes,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except KeyError:
        raise HTTPException(status_code=404, detail="Unknown pilot_id.")

    gate = evaluate_pilot_promotion_gate(write_report=True)
    return {
        "saved": saved,
        "promotion_gate_summary": gate["summary"],
    }


@router.get("/pilot/promotion-gate")
def get_pilot_promotion_gate(_reviewer: Dict[str, str] = Depends(require_ocr_reviewer)):
    """Read-only evaluation of the Phase 5 Promotion Gate (GET never writes to disk)."""
    try:
        return evaluate_pilot_promotion_gate(write_report=False)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Pilot dataset not found.")


# ---------------------------------------------------------------------------
# Phase 6D: Official Back-of-Book Answer-Key Verification (Reviewer-Authorized Only)
# ---------------------------------------------------------------------------

@router.get("/answer-key/5093/359")
def get_ex320_official_answer_key(_reviewer: Dict[str, str] = Depends(require_ocr_reviewer)):
    try:
        return get_ex320_review_payload()
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Official answer-key dataset not found.")


@router.get("/answer-key/image/{filename}")
def get_ex320_answer_key_image(filename: str, _reviewer: Dict[str, str] = Depends(require_ocr_reviewer)):
    return _safe_png_response(EX320_KEY_DIR, filename, "Answer-key page image not found.")


@router.post("/answer-key/5093/359/review/{question_number}")
def save_ex320_official_answer_key_review(
    question_number: str,
    payload: OfficialAnswerKeyReviewPayload,
    _reviewer: Dict[str, str] = Depends(require_ocr_reviewer),
):
    _validate_qnum(question_number)
    try:
        saved = save_ex320_human_approval(
            question_number,
            validation_status=payload.validation_status,
            reviewer=payload.reviewer,
            approved_option_label=payload.approved_option_label,
            approved_option_text=payload.approved_option_text,
            reviewer_notes=payload.reviewer_notes,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except KeyError:
        raise HTTPException(status_code=404, detail="Unknown question_number.")
    return {"saved": saved, "summary": get_ex320_review_payload()["summary"]}


# ---------------------------------------------------------------------------
# Unified Review UI (Reviewer-Authorized Only)
# ---------------------------------------------------------------------------

@router.get("/ui", response_class=HTMLResponse)
def serve_review_ui(_reviewer: Dict[str, str] = Depends(require_ocr_reviewer)):
    ui_path = _safe_contained_file(GT_DIR, "review_ui.html", (".html",), "Review UI file not found.")
    return HTMLResponse(ui_path.read_text(encoding="utf-8"))
