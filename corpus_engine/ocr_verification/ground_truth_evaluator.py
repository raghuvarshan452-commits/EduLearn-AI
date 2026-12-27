"""
Phase 4 & 5: Ground-Truth OCR Accuracy Evaluator & Confidence-Based Routing.

Strict Honesty Principle:
  - Provider agreement is NEVER treated as proof of ground-truth correctness.
  - Accuracy metrics (CER, WER, completeness, MCQ option accuracy, reading-order accuracy,
    Tamil Unicode integrity) are computed strictly against human-verified reference
    transcriptions when present.
  - Pages without human-verified ground truth are explicitly reported as
    `PENDING_HUMAN_VERIFICATION`.
"""
from dataclasses import asdict, dataclass, field
import re
from typing import Any, Dict, List, Optional, Sequence

from ocr_verification.multi_engine_verifier import compute_cer_wer
from ocr_verification.tamil_question_validator import TAMIL_CHAR_RE, validate_tamil_question

CONFIDENCE_TIERS = ("HIGH_CONFIDENCE", "MEDIUM_CONFIDENCE", "LOW_CONFIDENCE")


@dataclass
class ConfidenceRoutingDecision:
    tier: str  # HIGH_CONFIDENCE | MEDIUM_CONFIDENCE | LOW_CONFIDENCE
    allow_auto_academic_processing: bool
    reasons: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def classify_confidence_tier(
    *,
    question_text: str,
    question_type: str = "",
    options: Optional[Sequence[str]] = None,
    question_number: Optional[str] = None,
    source_page: Optional[int] = None,
    source_document: str = "",
    subject: str = "",
    medium: str = "Tamil",
    provider_cer_disagreement: Optional[float] = None,
    human_approved: bool = False,
) -> ConfidenceRoutingDecision:
    """
    Phase 5 Confidence-Based Routing:
      - LOW_CONFIDENCE: Missing words, corrupted Tamil, merged columns, incomplete options,
        or missing source page.
      - MEDIUM_CONFIDENCE: Minor provider disagreements, potential glyph substitutions,
        or awaiting human ground-truth sign-off.
      - HIGH_CONFIDENCE: Complete, readable, cleanly separated options, verified source page,
        no significant provider disagreement, and validated/approved.
    """
    val = validate_tamil_question(
        question_text=question_text,
        question_type=question_type,
        options=options,
        question_number=question_number,
        source_page=source_page,
        source_document=source_document,
        medium=medium,
        subject=subject,
        base_verification_status="STRUCTURE_VERIFIED" if human_approved else "OCR_EXTRACTED",
    )

    low_reasons: List[str] = []
    med_reasons: List[str] = []

    if val.status == "REJECTED":
        low_reasons.extend(val.issues or ["Question rejected by validation gate."])
    else:
        for iss in val.issues:
            low_iss = iss.lower()
            if any(k in low_iss for k in ("incomplete mcq", "interleaving", "empty", "truncated", "lacks valid tamil", "mojibake")):
                low_reasons.append(iss)
            else:
                med_reasons.append(iss)

    if provider_cer_disagreement is not None:
        if provider_cer_disagreement > 0.30:
            low_reasons.append(f"High cross-engine disagreement (CER={provider_cer_disagreement:.1%}).")
        elif provider_cer_disagreement > 0.12:
            med_reasons.append(f"Moderate cross-engine disagreement (CER={provider_cer_disagreement:.1%}).")

    if low_reasons:
        return ConfidenceRoutingDecision(
            tier="LOW_CONFIDENCE",
            allow_auto_academic_processing=False,
            reasons=low_reasons + med_reasons,
        )

    if med_reasons or not human_approved:
        if not human_approved:
            med_reasons.append("Awaiting human ground-truth approval.")
        return ConfidenceRoutingDecision(
            tier="MEDIUM_CONFIDENCE",
            allow_auto_academic_processing=False,
            reasons=med_reasons,
        )

    return ConfidenceRoutingDecision(
        tier="HIGH_CONFIDENCE",
        allow_auto_academic_processing=True,
        reasons=["Complete structure, readable Tamil Unicode, verified source page, and human-approved."],
    )


def evaluate_against_ground_truth(records: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Phase 4 & Phase 8 Audited Evaluator:
      - Uses ONLY independently HUMAN_APPROVED records with non-empty reference text.
      - Explicitly excludes REJECTED, NEEDS_CORRECTION, PENDING_HUMAN_VERIFICATION, and empty refs.
      - Evaluates Tesseract and Gemini Vision independently against the exact same reference set.
      - Separates Tamil prose accuracy (char/word) from mathematical expression accuracy & completeness.
    """
    from ocr_verification.math_expression_validator import (
        extract_latex_expressions,
        validate_page_math_expressions,
    )

    verified_pages = [
        r for r in records
        if r.get("validation_status") == "HUMAN_APPROVED"
        and len((r.get("manually_verified_reference_transcription") or "").strip()) >= 10
    ]
    rejected_or_correction = [
        r for r in records if r.get("validation_status") in ("REJECTED", "NEEDS_CORRECTION")
    ]
    pending_pages = [
        r for r in records
        if r not in verified_pages and r not in rejected_or_correction
    ]

    _MATH_SYM_RE = re.compile(r"[=+\-×÷±≤≥≠√πθΩΔ∈∪∩\^_\\{}]|\\frac|\\sqrt|\\Omega|\\mathbb")

    def _tamil_only(text: str) -> str:
        # Strip LaTeX math spans before measuring pure Tamil prose accuracy
        no_math = re.sub(r"\$\$.*?\$\$|\$[^$\n]+\$", " ", text or "", flags=re.DOTALL)
        return re.sub(r"\s+", " ", no_math).strip()

    def _eval_provider(field_name: str) -> Dict[str, Any]:
        if not verified_pages:
            return {
                "evaluated_pages": 0,
                "avg_cer": None,
                "avg_wer": None,
                "tamil_char_accuracy_pct": None,
                "tamil_word_accuracy_pct": None,
                "tamil_unicode_integrity_pct": None,
                "reading_order_accuracy_pct": None,
                "math_symbol_accuracy_pct": None,
                "formula_completeness_pct": None,
                "status": "PENDING_HUMAN_GROUND_TRUTH",
            }
        cers, wers, tam_cers, tam_wers = [], [], [], []
        uni_ok, order_ok = 0, 0
        math_sym_scores: List[float] = []
        formula_valid_total, formula_all_total = 0, 0

        for r in verified_pages:
            ref = (r["manually_verified_reference_transcription"] or "").strip()
            hyp = (r.get(field_name) or "").strip()
            cer, wer = compute_cer_wer(hyp, ref)
            cers.append(cer)
            wers.append(wer)

            # Separate Tamil prose CER/WER
            t_cer, t_wer = compute_cer_wer(_tamil_only(hyp), _tamil_only(ref))
            tam_cers.append(t_cer)
            tam_wers.append(t_wer)

            if len(TAMIL_CHAR_RE.findall(hyp)) >= max(5, int(0.75 * len(TAMIL_CHAR_RE.findall(ref)))):
                uni_ok += 1
            if wer < 0.25:
                order_ok += 1

            # Separate mathematical symbol accuracy (only on pages containing math/science symbols in ref)
            ref_ms = _MATH_SYM_RE.findall(ref)
            if ref_ms:
                hyp_ms = _MATH_SYM_RE.findall(hyp)
                m_cer, _ = compute_cer_wer(" ".join(hyp_ms), " ".join(ref_ms))
                math_sym_scores.append(max(0.0, 1.0 - m_cer))

            m_val = validate_page_math_expressions(hyp)
            formula_valid_total += m_val["valid_expressions"]
            formula_all_total += m_val["total_expressions"]

        n = len(verified_pages)
        avg_cer = round(sum(cers) / n, 4)
        avg_wer = round(sum(wers) / n, 4)
        avg_t_cer = round(sum(tam_cers) / n, 4)
        avg_t_wer = round(sum(tam_wers) / n, 4)
        return {
            "evaluated_pages": n,
            "avg_cer": avg_cer,
            "avg_wer": avg_wer,
            "tamil_char_accuracy_pct": round((1.0 - avg_t_cer) * 100, 1),
            "tamil_word_accuracy_pct": round((1.0 - avg_t_wer) * 100, 1),
            "tamil_unicode_integrity_pct": round((uni_ok / n) * 100, 1),
            "reading_order_accuracy_pct": round((order_ok / n) * 100, 1),
            "math_symbol_accuracy_pct": (
                round((sum(math_sym_scores) / len(math_sym_scores)) * 100, 1)
                if math_sym_scores
                else None
            ),
            "formula_completeness_pct": (
                round((formula_valid_total / formula_all_total) * 100, 1)
                if formula_all_total > 0
                else None
            ),
            "status": "EVALUATED_AGAINST_GROUND_TRUTH",
        }

    tess_eval = _eval_provider("tesseract_extraction")
    gem_eval = _eval_provider("gemini_vision_extraction")

    # Audit transparency: distinguish independently human-edited pages from exact-accepted Gemini pages
    exact_accepted_v1 = 0
    exact_accepted_v2 = 0
    human_edited_pages: List[Dict[str, Any]] = []
    for r in verified_pages:
        ref = (r.get("manually_verified_reference_transcription") or "").strip()
        v1 = (r.get("gemini_vision_extraction") or "").strip()
        v2 = ((r.get("candidate_v2") or {}).get("reconstructed_text") or "").strip()
        if ref == v1:
            exact_accepted_v1 += 1
        elif v2 and ref == v2:
            exact_accepted_v2 += 1
        else:
            human_edited_pages.append(r)

    def _eval_subset(subset: Sequence[Dict[str, Any]], field_name: str) -> Optional[Dict[str, Any]]:
        if not subset:
            return None
        cers, wers = [], []
        for r in subset:
            ref = (r["manually_verified_reference_transcription"] or "").strip()
            hyp = (r.get(field_name) or "").strip()
            c, w = compute_cer_wer(_tamil_only(hyp), _tamil_only(ref))
            cers.append(c)
            wers.append(w)
        n = len(subset)
        return {
            "evaluated_pages": n,
            "tamil_char_accuracy_pct": round((1.0 - sum(cers) / n) * 100, 1),
            "tamil_word_accuracy_pct": round((1.0 - sum(wers) / n) * 100, 1),
        }

    audit_transparency = {
        "approval_rate_pct": round((len(verified_pages) / max(1, len(records))) * 100, 1),
        "human_edited_pages_count": len(human_edited_pages),
        "exact_accepted_from_gemini_v1_count": exact_accepted_v1,
        "exact_accepted_from_candidate_v2_count": exact_accepted_v2,
        "human_edited_only_metrics": {
            "tesseract": _eval_subset(human_edited_pages, "tesseract_extraction"),
            "gemini_vision": _eval_subset(human_edited_pages, "gemini_vision_extraction"),
        },
        "note": (
            f"{exact_accepted_v1 + exact_accepted_v2} of {len(verified_pages)} approved pages were accepted "
            "verbatim from Gemini output after visual inspection; human_edited_only_metrics isolates the "
            f"{len(human_edited_pages)} pages with manual edits."
            if (exact_accepted_v1 + exact_accepted_v2) > 0
            else "All approved pages were independently transcribed/edited."
        ),
    }

    # Structural & Math Recovery diagnostics across all 20 pages (explicitly separated from ground truth)
    total_mcqs_tess = 0
    complete_mcqs_tess = 0
    total_mcqs_gem = 0
    complete_mcqs_gem = 0
    two_col_pages = 0
    candidate_v2_pages = 0
    candidate_v2_exprs_total = 0
    candidate_v2_exprs_valid = 0
    tier_counts = {"HIGH_CONFIDENCE": 0, "MEDIUM_CONFIDENCE": 0, "LOW_CONFIDENCE": 0}

    for r in records:
        if (r.get("layout") or {}).get("layout_type") == "two_column":
            two_col_pages += 1
        for m in r.get("tesseract_mcqs") or []:
            total_mcqs_tess += 1
            if len(m.get("options") or []) == 4 and not m.get("issues"):
                complete_mcqs_tess += 1
        for m in r.get("mcq_options") or []:
            total_mcqs_gem += 1
            if len(m.get("options") or []) == 4 and not m.get("issues"):
                complete_mcqs_gem += 1
        cand = r.get("candidate_v2")
        if cand:
            candidate_v2_pages += 1
            cv = cand.get("validation") or {}
            candidate_v2_exprs_total += cv.get("total_expressions", 0)
            candidate_v2_exprs_valid += cv.get("valid_expressions", 0)
        tier = (r.get("confidence_routing") or {}).get("tier")
        if tier in tier_counts:
            tier_counts[tier] += 1

    recommended_provider = "PENDING_HUMAN_GROUND_TRUTH"
    if verified_pages and tess_eval["avg_cer"] is not None and gem_eval["avg_cer"] is not None:
        recommended_provider = (
            "gemini_vision_layout_aware"
            if gem_eval["avg_cer"] <= tess_eval["avg_cer"]
            else "tesseract_local"
        )

    return {
        "total_pages_in_dataset": len(records),
        "human_verified_pages": len(verified_pages),
        "rejected_or_needs_correction_pages": len(rejected_or_correction),
        "pending_human_verification_pages": len(pending_pages),
        "two_column_pages_detected": two_col_pages,
        "recommended_provider": recommended_provider,
        "ground_truth_metrics": {
            "tesseract": tess_eval,
            "gemini_vision_layout_aware": gem_eval,
        },
        "audit_transparency": audit_transparency,
        "pre_approval_structural_diagnostics": {
            "tesseract_mcqs_detected": total_mcqs_tess,
            "tesseract_mcqs_complete_4opts": complete_mcqs_tess,
            "gemini_layout_mcqs_detected": total_mcqs_gem,
            "gemini_layout_mcqs_complete_4opts": complete_mcqs_gem,
            "math_recovery_candidate_pages": candidate_v2_pages,
            "math_recovery_expressions_total": candidate_v2_exprs_total,
            "math_recovery_expressions_valid": candidate_v2_exprs_valid,
            "math_recovery_formula_completeness_pct": (
                round((candidate_v2_exprs_valid / candidate_v2_exprs_total) * 100, 1)
                if candidate_v2_exprs_total > 0
                else None
            ),
            "confidence_tier_distribution": tier_counts,
        },
    }
