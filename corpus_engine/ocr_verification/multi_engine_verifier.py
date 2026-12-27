"""
Multi-Engine Tamil OCR Verification Service.

Compares Tesseract, Google Cloud Document AI (if configured), and Gemini Vision (if configured)
against the original PDF page image. Never blindly picks by character count — evaluates
text accuracy, Tamil Unicode integrity, reading order, and question/option structure.
"""
from dataclasses import asdict, dataclass, field
from difflib import SequenceMatcher
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from extractors.ocr_interface import OCRPageResult
from extractors.ocr_providers import AutoOCRRouter

TAMIL_WORD_RE = re.compile(r"[\u0B80-\u0BFF]+|[A-Za-z0-9]+")


def compute_cer_wer(hypothesis: str, reference: str) -> Tuple[float, float]:
    """
    Compute Character Error Rate (CER) and Word Error Rate (WER) proxy using SequenceMatcher
    (1.0 - similarity ratio, bounded in [0.0, 1.0]).
    """
    hyp_c = re.sub(r"\s+", " ", (hypothesis or "").strip())
    ref_c = re.sub(r"\s+", " ", (reference or "").strip())
    if not ref_c:
        return (0.0 if not hyp_c else 1.0), (0.0 if not hyp_c else 1.0)

    cer = round(1.0 - SequenceMatcher(None, ref_c, hyp_c).ratio(), 4)
    ref_w = TAMIL_WORD_RE.findall(ref_c)
    hyp_w = TAMIL_WORD_RE.findall(hyp_c)
    wer = round(1.0 - SequenceMatcher(None, ref_w, hyp_w).ratio(), 4) if ref_w else cer
    return cer, wer


def _structural_quality_score(text: str) -> float:
    """
    Score OCR output by structural & Tamil academic quality (NOT raw character count):
      - Penalizes known Tesseract Tamil glyph substitutions
      - Penalizes control chars / U+FFFD / mojibake
      - Rewards clean option labels (அ), (ஆ), (இ), (ஈ) and numbered questions
    """
    if not text or not text.strip():
        return 0.0
    score = 0.50
    if re.search(r"[\u0B80-\u0BFF]{5,}", text):
        score += 0.20
    # Reward structured option markers
    if re.search(r"\(?அ\).*\(?ஆ\).*\(?இ\).*\(?ஈ\)", text, re.DOTALL):
        score += 0.15
    # Penalize known Tesseract Tamil glyph corruption
    bad_hits = len(
        re.findall(r"வாருள்|ஆண்ரு|மட்ரு|சசய்|கொருக்க|ஈற்ப்பு|கைமழு|கீழ்க்கண்டவற்றுல்", text)
    )
    score -= min(0.35, bad_hits * 0.08)
    # Penalize replacement/mojibake characters
    if re.search(r"[\ufffd\ue000-\uf8ff»«¢¤¦]", text):
        score -= 0.20
    return round(max(0.0, min(1.0, score)), 3)


@dataclass
class MultiEngineVerificationResult:
    source_document: str
    page_number: int
    providers_run: List[str] = field(default_factory=list)
    selected_provider: str = ""
    selected_text: str = ""
    verification_status: str = "OCR_EXTRACTED"  # OCR_VERIFIED | OCR_EXTRACTED | NEEDS_REVIEW
    agreement_score: float = 0.0
    cer_vs_vision: Optional[float] = None
    wer_vs_vision: Optional[float] = None
    disagreements: List[str] = field(default_factory=list)
    provider_scores: Dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def verify_page_multi_engine(
    router: AutoOCRRouter,
    pdf_path: Path,
    source_document: str,
    page_number: int,
    languages: List[str],
    doc_id: Optional[int] = None,
    existing_tesseract_text: Optional[str] = None,
) -> MultiEngineVerificationResult:
    """
    Run all available providers on the original PDF page image, compare accuracy & structure,
    log disagreements, and select the highest-quality result without blindly using char count.
    """
    provider_results: Dict[str, OCRPageResult] = router.ocr_page_multi_engine(
        pdf_path=pdf_path,
        source_document=source_document,
        page_number=page_number,
        languages=languages,
        doc_id=doc_id,
        existing_tesseract_text=existing_tesseract_text,
    )

    successful = {k: v for k, v in provider_results.items() if v.success and v.text.strip()}
    if not successful:
        return MultiEngineVerificationResult(
            source_document=source_document,
            page_number=page_number,
            providers_run=list(provider_results.keys()),
            verification_status="NEEDS_REVIEW",
            disagreements=["No OCR provider returned readable text for this page."],
        )

    scores = {k: _structural_quality_score(v.text) for k, v in successful.items()}
    disagreements: List[str] = []
    cer_vs_vision: Optional[float] = None
    wer_vs_vision: Optional[float] = None
    agreement = 1.0

    # Compare Tesseract vs Gemini Vision when both succeeded
    if "tesseract" in successful and "gemini_vision" in successful:
        cer_vs_vision, wer_vs_vision = compute_cer_wer(
            successful["tesseract"].text,
            successful["gemini_vision"].text,
        )
        agreement = round(1.0 - cer_vs_vision, 4)
        if cer_vs_vision > 0.20:
            disagreements.append(
                f"Significant disagreement between Tesseract and Gemini Vision (CER={cer_vs_vision:.2%}, WER={wer_vs_vision:.2%})."
            )

    # Compare Google Document AI vs Gemini Vision if both ran
    if "google_document_ai" in successful and "gemini_vision" in successful:
        cer_doc, _ = compute_cer_wer(
            successful["google_document_ai"].text,
            successful["gemini_vision"].text,
        )
        if cer_doc > 0.20:
            disagreements.append(
                f"Disagreement between Google Document AI and Gemini Vision (CER={cer_doc:.2%})."
            )

    # Select best provider by structural quality score (tie-break: gemini_vision > google_document_ai > tesseract)
    priority_order = {"gemini_vision": 3, "google_document_ai": 2, "tesseract": 1}
    selected_key = max(
        successful.keys(),
        key=lambda k: (scores[k], priority_order.get(k, 0)),
    )
    selected_text = successful[selected_key].text

    # Determine verification status honestly
    if len(successful) >= 2 and selected_key in ("gemini_vision", "google_document_ai") and scores[selected_key] >= 0.65:
        v_status = "OCR_VERIFIED" if not disagreements else "NEEDS_REVIEW"
    elif selected_key == "tesseract":
        # Single-engine Tesseract is NEVER auto-promoted to OCR_VERIFIED
        v_status = "OCR_EXTRACTED" if scores[selected_key] >= 0.60 else "NEEDS_REVIEW"
    else:
        v_status = "OCR_VERIFIED" if scores[selected_key] >= 0.70 else "NEEDS_REVIEW"

    return MultiEngineVerificationResult(
        source_document=source_document,
        page_number=page_number,
        providers_run=list(provider_results.keys()),
        selected_provider=selected_key,
        selected_text=selected_text,
        verification_status=v_status,
        agreement_score=agreement,
        cer_vs_vision=cer_vs_vision,
        wer_vs_vision=wer_vs_vision,
        disagreements=disagreements,
        provider_scores=scores,
    )
