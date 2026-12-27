"""
Three-Tier PDF Extraction Engine (PyMuPDF primary, pypdf fallback).
- Tier 1: Clean digital PDF text extraction with watermark stripping and page traceability.
- Tier 2: Scanned / image-only / watermark-only PDF detection -> OCR_REQUIRED.
- Tier 3: Special PDF handling (InDesign Tamil glyph corruption, legacy Tamil fonts,
          custom math symbol fonts, pypdf decompression-limit PDFs via PyMuPDF).
"""
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from config.settings import (
    STATUS_COMPLETED,
    STATUS_EXTRACTION_FAILED,
    STATUS_NEEDS_REVIEW,
    STATUS_OCR_REQUIRED,
    VERIFIED_TEXTBOOK_META,
    WATERMARK_PATTERNS,
)

try:
    import pymupdf as fitz  # PyMuPDF
    PYMUPDF_AVAILABLE = True
except ImportError:
    PYMUPDF_AVAILABLE = False

try:
    from pypdf import PdfReader
    PYPDF_AVAILABLE = True
except ImportError:
    PYPDF_AVAILABLE = False

# InDesign Tamil PDF glyph-corruption signatures discovered during Step 1 Audit
INDESIGN_CORRUPTION_RE = re.compile(
    r"(/uni0B[0-9A-F]{2}|/tm_[a-z_]+|தமிழ்்நநாடு|பநா்டநூல்|விமையில்ைநாப்|்நநாடு|விலையிலைநாப்|தீணடநாலை)",
    re.IGNORECASE,
)

# Custom math symbol font mapping signature from TN Samacheer Kalvi English Maths textbook p. 3
CUSTOM_MATH_FONT_RE = re.compile(
    r"(!\s*not equal to|j\s+union|k\s+intersection|d\s+belongs to|z\s+does not belong to)",
    re.IGNORECASE,
)


def strip_watermarks(raw_text: str) -> str:
    """Remove known Tamil Nadu portal watermark strings while preserving real question text."""
    cleaned = raw_text or ""
    for pat in WATERMARK_PATTERNS:
        cleaned = pat.sub(" ", cleaned)
    # Collapse excessive spaces per line while preserving paragraph newlines
    lines = [re.sub(r"[ \t]{2,}", " ", ln).strip() for ln in cleaned.splitlines()]
    return "\n".join(ln for ln in lines if ln)


def analyze_text_script(text: str) -> Dict[str, int]:
    tamil = 0
    ascii_alpha = 0
    digits = 0
    non_ascii_other = 0
    for ch in text:
        o = ord(ch)
        if 0x0B80 <= o <= 0x0BFF:
            tamil += 1
        elif (65 <= o <= 90) or (97 <= o <= 122):
            ascii_alpha += 1
        elif 48 <= o <= 57:
            digits += 1
        elif o > 127:
            non_ascii_other += 1
    non_ws = len(re.sub(r"\s+", "", text))
    return {
        "char_count": non_ws,
        "tamil_char_count": tamil,
        "ascii_alpha_count": ascii_alpha,
        "digit_count": digits,
        "non_ascii_other": non_ascii_other,
    }


def detect_page_encoding_issue(
    cleaned_text: str,
    stats: Dict[str, int],
    medium: str,
    subject: str,
    known_doc_issue: Optional[str] = None,
) -> Optional[str]:
    if known_doc_issue == "indesign_tamil_glyph_corruption":
        return "indesign_tamil_glyph_corruption"
    if INDESIGN_CORRUPTION_RE.search(cleaned_text):
        return "indesign_tamil_glyph_corruption"
    if known_doc_issue == "custom_math_symbol_font" or CUSTOM_MATH_FONT_RE.search(cleaned_text):
        if subject == "Mathematics" and medium == "English":
            return "custom_math_symbol_font"

    tamil = stats["tamil_char_count"]
    ascii_a = stats["ascii_alpha_count"]
    other = stats["non_ascii_other"]

    if medium == "Tamil" or subject == "Tamil":
        if stats["char_count"] >= 40 and tamil < 15 and (other >= 20 or ascii_a >= 40):
            return "legacy_tamil_font_encoding"
    elif medium == "Bilingual":
        if stats["char_count"] >= 40 and tamil < 15 and other >= 15 and ascii_a >= 30:
            return "bilingual_legacy_tamil_font"
    return None


@dataclass
class DocumentExtractionResult:
    num_pages: int
    extraction_tier: str
    extraction_method: str
    processing_status: str
    verification_status: str
    confidence: float
    pages: List[Dict[str, Any]] = field(default_factory=list)
    error_message: Optional[str] = None


def extract_pdf_document(pdf_path: Path, doc_meta: Dict[str, Any]) -> DocumentExtractionResult:
    """
    Stream-extract a single PDF page-by-page using PyMuPDF (preferred) or pypdf fallback.
    Closes PDF handles immediately after extraction so memory usage stays bounded.
    """
    if not pdf_path.exists():
        return DocumentExtractionResult(
            num_pages=0,
            extraction_tier="ERROR",
            extraction_method="none",
            processing_status=STATUS_EXTRACTION_FAILED,
            verification_status=STATUS_EXTRACTION_FAILED,
            confidence=0.0,
            error_message=f"File not found: {pdf_path}",
        )

    if pdf_path.stat().st_size == 0:
        return DocumentExtractionResult(
            num_pages=0,
            extraction_tier="TIER_2",
            extraction_method="none",
            processing_status=STATUS_EXTRACTION_FAILED,
            verification_status=STATUS_EXTRACTION_FAILED,
            confidence=0.0,
            error_message="Empty 0-byte PDF file.",
        )

    rel_path = doc_meta.get("relative_path", "")
    medium = doc_meta.get("medium", "UNKNOWN")
    subject = doc_meta.get("subject", "UNKNOWN")
    known_issue = (VERIFIED_TEXTBOOK_META.get(rel_path) or {}).get("known_issue")

    raw_pages: List[str] = []
    method_used = "pymupdf"

    try:
        if PYMUPDF_AVAILABLE:
            with fitz.open(str(pdf_path)) as doc:
                if doc.is_encrypted and not doc.authenticate(""):
                    return DocumentExtractionResult(
                        num_pages=0,
                        extraction_tier="TIER_3",
                        extraction_method="pymupdf",
                        processing_status=STATUS_EXTRACTION_FAILED,
                        verification_status=STATUS_EXTRACTION_FAILED,
                        confidence=0.0,
                        error_message="Password-encrypted PDF.",
                    )
                for page in doc:
                    raw_pages.append(page.get_text("text") or "")
        elif PYPDF_AVAILABLE:
            method_used = "pypdf"
            reader = PdfReader(str(pdf_path), strict=False)
            for page in reader.pages:
                raw_pages.append(page.extract_text() or "")
        else:
            raise RuntimeError("Neither PyMuPDF (fitz) nor pypdf is installed.")
    except Exception as exc:
        return DocumentExtractionResult(
            num_pages=0,
            extraction_tier="ERROR",
            extraction_method=method_used,
            processing_status=STATUS_EXTRACTION_FAILED,
            verification_status=STATUS_EXTRACTION_FAILED,
            confidence=0.0,
            error_message=f"{type(exc).__name__}: {str(exc)[:240]}",
        )

    num_pages = len(raw_pages)
    if num_pages == 0:
        return DocumentExtractionResult(
            num_pages=0,
            extraction_tier="ERROR",
            extraction_method=method_used,
            processing_status=STATUS_EXTRACTION_FAILED,
            verification_status=STATUS_EXTRACTION_FAILED,
            confidence=0.0,
            error_message="PDF contains 0 pages.",
        )

    page_records: List[Dict[str, Any]] = []
    ocr_pages = 0
    watermark_only_pages = 0
    indesign_corrupt_pages = 0
    legacy_tamil_only_pages = 0
    bilingual_legacy_pages = 0
    custom_math_pages = 0

    for idx, raw_txt in enumerate(raw_pages, start=1):
        raw_non_ws = len(re.sub(r"\s+", "", raw_txt))
        cleaned_txt = strip_watermarks(raw_txt)
        stats = analyze_text_script(cleaned_txt)
        clean_chars = stats["char_count"]

        is_watermark_only = raw_non_ws >= 40 and clean_chars < 25
        is_scanned_empty = clean_chars < 25
        enc_issue = detect_page_encoding_issue(cleaned_txt, stats, medium, subject, known_issue)

        page_ocr_req = False
        page_conf = 0.92
        page_method = f"{method_used}_digital"

        if is_watermark_only:
            watermark_only_pages += 1
            ocr_pages += 1
            page_ocr_req = True
            page_conf = 0.0
            page_method = f"{method_used}_watermark_only_ocr_required"
        elif is_scanned_empty:
            ocr_pages += 1
            page_ocr_req = True
            page_conf = 0.0
            page_method = f"{method_used}_scanned_ocr_required"
        elif enc_issue == "indesign_tamil_glyph_corruption":
            indesign_corrupt_pages += 1
            ocr_pages += 1
            page_ocr_req = True
            page_conf = 0.20
            page_method = f"{method_used}_indesign_tamil_vision_ocr_required"
        elif enc_issue == "legacy_tamil_font_encoding":
            legacy_tamil_only_pages += 1
            ocr_pages += 1
            page_ocr_req = True
            page_conf = 0.25
            page_method = f"{method_used}_legacy_tamil_font_ocr_required"
        elif enc_issue == "bilingual_legacy_tamil_font":
            bilingual_legacy_pages += 1
            page_conf = 0.85  # English side is clean digital; Tamil side flagged for converter/OCR
            page_method = f"{method_used}_bilingual_english_digital_tamil_legacy"
        elif enc_issue == "custom_math_symbol_font":
            custom_math_pages += 1
            page_conf = 0.78
            page_method = f"{method_used}_digital_custom_math_symbols"

        page_records.append({
            "page_number": idx,
            "raw_text": raw_txt,
            "cleaned_text": cleaned_txt,
            "char_count": clean_chars,
            "tamil_char_count": stats["tamil_char_count"],
            "ascii_alpha_count": stats["ascii_alpha_count"],
            "watermark_only": is_watermark_only,
            "ocr_required": page_ocr_req,
            "encoding_issue": enc_issue,
            "extraction_method": page_method,
            "confidence": page_conf,
        })

    # Determine document-level Tier, Status, and Confidence honestly
    ocr_ratio = ocr_pages / num_pages
    if known_issue == "indesign_tamil_glyph_corruption" or (indesign_corrupt_pages / num_pages) >= 0.4:
        return DocumentExtractionResult(
            num_pages=num_pages,
            extraction_tier="TIER_3_VISION_OCR_REQUIRED",
            extraction_method=f"{method_used}_indesign_tamil_detected",
            processing_status=STATUS_OCR_REQUIRED,
            verification_status=STATUS_OCR_REQUIRED,
            confidence=0.20,
            pages=page_records,
            error_message="InDesign Tamil glyph-order corruption detected; queued for Vision OCR.",
        )

    if (legacy_tamil_only_pages / num_pages) >= 0.5:
        return DocumentExtractionResult(
            num_pages=num_pages,
            extraction_tier="TIER_3_LEGACY_FONT_OCR_REQUIRED",
            extraction_method=f"{method_used}_legacy_tamil_font_detected",
            processing_status=STATUS_OCR_REQUIRED,
            verification_status=STATUS_OCR_REQUIRED,
            confidence=0.25,
            pages=page_records,
            error_message="Legacy non-Unicode Tamil font encoding detected; requires font converter or OCR.",
        )

    if ocr_ratio >= 0.6:
        reason = (
            "Watermark-only scanned PDF detected; queued for OCR."
            if watermark_only_pages > 0
            else "Scanned/image-only PDF detected; queued for OCR."
        )
        return DocumentExtractionResult(
            num_pages=num_pages,
            extraction_tier="TIER_2_OCR_REQUIRED",
            extraction_method=f"{method_used}_ocr_required",
            processing_status=STATUS_OCR_REQUIRED,
            verification_status=STATUS_OCR_REQUIRED,
            confidence=0.0,
            pages=page_records,
            error_message=reason,
        )

    if bilingual_legacy_pages > 0:
        return DocumentExtractionResult(
            num_pages=num_pages,
            extraction_tier="TIER_3_BILINGUAL_MIXED",
            extraction_method=f"{method_used}_bilingual_english_digital_tamil_legacy",
            processing_status=STATUS_COMPLETED,
            verification_status=STATUS_NEEDS_REVIEW,
            confidence=0.85,
            pages=page_records,
            error_message="English text extracted cleanly; Tamil portion uses legacy non-Unicode font and requires converter/OCR.",
        )

    if custom_math_pages > 0:
        return DocumentExtractionResult(
            num_pages=num_pages,
            extraction_tier="TIER_3_CUSTOM_MATH_FONT",
            extraction_method=f"{method_used}_digital_custom_math_symbols",
            processing_status=STATUS_COMPLETED,
            verification_status=STATUS_NEEDS_REVIEW,
            confidence=0.78,
            pages=page_records,
            error_message="English prose extracted cleanly; math symbols use custom font encoding and require formula verification.",
        )

    if ocr_pages > 0:
        avg_conf = round(sum(p["confidence"] for p in page_records) / num_pages, 3)
        return DocumentExtractionResult(
            num_pages=num_pages,
            extraction_tier="TIER_2_MIXED_PARTIAL_OCR",
            extraction_method=f"{method_used}_mixed_digital_and_scanned",
            processing_status=STATUS_NEEDS_REVIEW,
            verification_status=STATUS_NEEDS_REVIEW,
            confidence=avg_conf,
            pages=page_records,
            error_message=f"{ocr_pages}/{num_pages} pages require OCR.",
        )

    avg_conf = round(sum(p["confidence"] for p in page_records) / num_pages, 3)
    return DocumentExtractionResult(
        num_pages=num_pages,
        extraction_tier="TIER_1_DIGITAL",
        extraction_method=f"{method_used}_digital",
        processing_status=STATUS_COMPLETED,
        verification_status="AUTO_VERIFIED",
        confidence=avg_conf,
        pages=page_records,
    )
