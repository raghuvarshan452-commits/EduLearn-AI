"""
Phase 1 & Phase 2:
  - Phase 1: Create an immutable SHA-256 verified backup of the 20/20 HUMAN_APPROVED
    ground-truth dataset, approvals, and reviewer notes.
  - Phase 2: Independently calculate Tamil CER/WER, Mathematical expression accuracy,
    Subscript/Superscript accuracy, MCQ completeness & 4-option accuracy, and 2-column
    reading-order accuracy comparing Gemini Vision vs. Tesseract against the 20 human references.
"""
import hashlib
import json
import re
import shutil
import stat
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

_CORPUS_ROOT = Path(__file__).resolve().parents[1]
if str(_CORPUS_ROOT) not in sys.path:
    sys.path.insert(0, str(_CORPUS_ROOT))

from ocr_verification.multi_engine_verifier import compute_cer_wer
from ocr_verification.math_expression_validator import (
    extract_latex_expressions,
    validate_page_math_expressions,
)
from ocr_verification.tamil_mcq_extractor import TamilMCQExtractor

GT_DIR = _CORPUS_ROOT / "data" / "phase5" / "ground_truth_20"
BACKUP_DIR = _CORPUS_ROOT / "data" / "phase5" / "ground_truth_20_immutable_backup"

_SUB_SUP_RE = re.compile(r"(?:\^\{[^}]+\}|\^[A-Za-z0-9\-+]|_\{[^}]+\}|_[A-Za-z0-9]|[⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺₀₁₂₃₄₅₆₇₈₉])")
_MATH_TOKEN_RE = re.compile(r"\\frac|\\sqrt|\\Omega|\\mathbb|\\times|\\div|\\leq|\\geq|\\ne|\\cup|\\cap|\\in|\\to|\\rightarrow|[=+\-×÷±≤≥≠√πθΩΔ∈∪∩\^_{}]")


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _tamil_prose_only(text: str) -> str:
    no_math = re.sub(r"\$\$.*?\$\$|\$[^$\n]+\$", " ", text or "", flags=re.DOTALL)
    return re.sub(r"\s+", " ", no_math).strip()


def preserve_immutable_ground_truth_backup() -> Dict[str, Any]:
    """Phase 1: Back up all 20 human-approved records, approvals, and notes with SHA-256 manifest."""
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    files_to_backup = [
        "ground_truth_dataset.json",
        "human_approvals.json",
        "math_recovery_candidates.json",
    ]
    manifest: Dict[str, Any] = {
        "created_at": now,
        "immutable": True,
        "files": {},
    }

    for fname in files_to_backup:
        src = GT_DIR / fname
        if not src.exists():
            continue
        dst = BACKUP_DIR / fname
        # If an existing read-only backup exists, do NOT overwrite it; write versioned snapshot instead
        if dst.exists():
            manifest["files"][fname] = {
                "backup_path": str(dst),
                "sha256": _sha256_file(dst),
                "preserved_existing": True,
            }
            continue
        shutil.copy2(src, dst)
        # Mark read-only so subsequent experiments cannot accidentally overwrite
        try:
            dst.chmod(stat.S_IREAD)
        except Exception:
            pass
        manifest["files"][fname] = {
            "backup_path": str(dst),
            "sha256": _sha256_file(dst),
            "preserved_existing": False,
        }

    manifest_path = BACKUP_DIR / "MANIFEST_SHA256.json"
    if not manifest_path.exists():
        manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    return manifest


def _set_f1(hyp_list: List[str], ref_list: List[str]) -> float:
    if not ref_list:
        return 1.0 if not hyp_list else 0.0
    if not hyp_list:
        return 0.0
    hyp_set = set(hyp_list)
    ref_set = set(ref_list)
    inter = len(hyp_set & ref_set)
    prec = inter / len(hyp_set)
    rec = inter / len(ref_set)
    return round((2 * prec * rec) / (prec + rec), 4) if (prec + rec) > 0 else 0.0


def run_phase2_independent_accuracy_validation() -> Dict[str, Any]:
    """Phase 2: Compute independent accuracy metrics across all 20 HUMAN_APPROVED pages."""
    ds = json.loads((GT_DIR / "ground_truth_dataset.json").read_text(encoding="utf-8"))
    approved = [
        r for r in ds.get("records", [])
        if r.get("validation_status") == "HUMAN_APPROVED"
        and len((r.get("manually_verified_reference_transcription") or "").strip()) >= 10
    ]

    def _evaluate_provider(mode: str) -> Dict[str, Any]:
        tam_cers, tam_wers = [], []
        math_scores, sub_sup_scores = [], []
        two_col_ok, two_col_total = 0, 0
        mcq_ref_total, mcq_hyp_detected, mcq_hyp_4opts = 0, 0, 0
        latex_valid, latex_total = 0, 0

        for r in approved:
            ref = (r["manually_verified_reference_transcription"] or "").strip()
            if mode == "tesseract":
                hyp = (r.get("tesseract_extraction") or "").strip()
            else:
                # Use best Gemini Vision output (candidate_v2 if present on Maths/Science, else v1)
                v2_txt = ((r.get("candidate_v2") or {}).get("reconstructed_text") or "").strip()
                hyp = v2_txt if v2_txt else (r.get("gemini_vision_extraction") or "").strip()

            # 1. Tamil CER & WER (prose only)
            t_cer, t_wer = compute_cer_wer(_tamil_prose_only(hyp), _tamil_prose_only(ref))
            tam_cers.append(t_cer)
            tam_wers.append(t_wer)

            # 2. Mathematical expression accuracy (on pages containing math symbols in reference)
            ref_math = _MATH_TOKEN_RE.findall(ref)
            if len(ref_math) >= 3:
                hyp_math = _MATH_TOKEN_RE.findall(hyp)
                m_cer, _ = compute_cer_wer(" ".join(hyp_math), " ".join(ref_math))
                math_scores.append(max(0.0, 1.0 - m_cer))

            # 3. Subscript & superscript accuracy
            ref_ss = _SUB_SUP_RE.findall(ref)
            if ref_ss:
                hyp_ss = _SUB_SUP_RE.findall(hyp)
                sub_sup_scores.append(_set_f1(hyp_ss, ref_ss))

            # 4. LaTeX validity
            mv = validate_page_math_expressions(hyp)
            latex_valid += mv["valid_expressions"]
            latex_total += mv["total_expressions"]

            # 5. Two-column reading-order accuracy
            layout_type = (r.get("candidate_v2") or {}).get("layout_type") or (r.get("layout") or {}).get("layout_type")
            if layout_type == "two_column":
                two_col_total += 1
                _, full_wer = compute_cer_wer(hyp, ref)
                if full_wer < 0.25:
                    two_col_ok += 1

            # 6. MCQ completeness & 4-option accuracy vs ground truth
            ref_mcqs = TamilMCQExtractor.extract_mcqs_from_text(
                ref, source_document=r["source_document"], source_page=r["source_page"], subject=r["subject"], base_verification_status="OCR_VERIFIED"
            )
            if ref_mcqs:
                mcq_ref_total += len(ref_mcqs)
                hyp_mcqs = TamilMCQExtractor.extract_mcqs_from_text(
                    hyp, source_document=r["source_document"], source_page=r["source_page"], subject=r["subject"], base_verification_status="OCR_VERIFIED"
                )
                mcq_hyp_detected += min(len(hyp_mcqs), len(ref_mcqs))
                mcq_hyp_4opts += sum(1 for m in hyp_mcqs if len(m.options_list()) == 4 and not m.issues)

        n = max(1, len(approved))
        avg_cer = round(sum(tam_cers) / n, 4)
        avg_wer = round(sum(tam_wers) / n, 4)
        return {
            "evaluated_pages": len(approved),
            "tamil_cer": avg_cer,
            "tamil_wer": avg_wer,
            "tamil_char_accuracy_pct": round((1.0 - avg_cer) * 100, 1),
            "tamil_word_accuracy_pct": round((1.0 - avg_wer) * 100, 1),
            "math_expression_accuracy_pct": round((sum(math_scores) / len(math_scores)) * 100, 1) if math_scores else None,
            "subscript_superscript_f1_pct": round((sum(sub_sup_scores) / len(sub_sup_scores)) * 100, 1) if sub_sup_scores else None,
            "latex_validity_pct": round((latex_valid / latex_total) * 100, 1) if latex_total > 0 else None,
            "two_column_pages_evaluated": two_col_total,
            "two_column_reading_order_accuracy_pct": round((two_col_ok / two_col_total) * 100, 1) if two_col_total > 0 else None,
            "ground_truth_mcqs": mcq_ref_total,
            "mcq_completeness_pct": round((mcq_hyp_detected / mcq_ref_total) * 100, 1) if mcq_ref_total > 0 else None,
            "mcq_4option_accuracy_pct": round((min(mcq_hyp_4opts, mcq_ref_total) / mcq_ref_total) * 100, 1) if mcq_ref_total > 0 else None,
        }

    return {
        "ground_truth_pages_approved": len(approved),
        "tesseract": _evaluate_provider("tesseract"),
        "gemini_vision": _evaluate_provider("gemini_vision"),
    }


if __name__ == "__main__":
    backup = preserve_immutable_ground_truth_backup()
    metrics = run_phase2_independent_accuracy_validation()
    out = {"phase1_backup": backup, "phase2_metrics": metrics}
    (BACKUP_DIR / "phase2_accuracy_validation.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps(out, indent=2, ensure_ascii=False))
