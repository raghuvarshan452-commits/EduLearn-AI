"""
Phase 2: Layout-Aware Page Region & Column Extraction for Tamil Textbooks & Exams.

Implements:
  1. Page layout detection (single-column vs. 2-column via PyMuPDF block geometry).
  2. Column detection & independent column image cropping (preserving PDF coordinates).
  3. Header/footer margin exclusion so running footers/timestamps never contaminate regions.
  4. Per-column OCR extraction (Gemini Vision or Tesseract) + deterministic reading-order
     reconstruction (left column top-to-bottom, then right column top-to-bottom).

Never modifies original PDFs.
"""
from dataclasses import asdict, dataclass, field
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pymupdf as fitz

from extractors.ocr_interface import BaseOCREngine, OCRPageResult


@dataclass
class PageRegion:
    region_id: str
    page_number: int
    column_index: int  # 0 = full-width/left, 1 = right
    bbox: Tuple[float, float, float, float]  # (x0, y0, x1, y1) in PDF points
    region_type: str  # full_column | left_column | right_column | question_band
    extracted_text: str = ""
    engine_name: str = ""
    confidence: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class LayoutAnalysisResult:
    source_document: str
    page_number: int
    page_width: float
    page_height: float
    layout_type: str  # single_column | two_column
    gutter_x: Optional[float]
    regions: List[PageRegion] = field(default_factory=list)
    reconstructed_text: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            **asdict(self),
            "regions": [r.to_dict() for r in self.regions],
        }


def detect_page_layout(pdf_path: Path, page_number_1based: int) -> LayoutAnalysisResult:
    """
    Detect whether a PDF page uses a single-column or two-column academic layout
    by inspecting text/image block bounding boxes in the body area (excluding top 7% header
    and bottom 7% footer margins).
    """
    with fitz.open(str(pdf_path)) as doc:
        if page_number_1based < 1 or page_number_1based > len(doc):
            raise ValueError(f"Page {page_number_1based} out of range (1..{len(doc)})")
        page = doc[page_number_1based - 1]
        w, h = float(page.rect.width), float(page.rect.height)
        top_y = h * 0.06
        bot_y = h * 0.93

        blocks = page.get_text("blocks") or []
        left_blocks = 0
        right_blocks = 0
        spanning_blocks = 0
        crossing_mid = 0
        mid_x = w * 0.50

        for b in blocks:
            x0, y0, x1, y1 = float(b[0]), float(b[1]), float(b[2]), float(b[3])
            if y1 < top_y or y0 > bot_y:
                continue
            bw = x1 - x0
            if bw < 10 or (y1 - y0) < 4:
                continue
            # Strictly detect any block that genuinely crosses the center gutter
            if x0 < mid_x - w * 0.03 and x1 > mid_x + w * 0.03:
                crossing_mid += 1
                if bw > w * 0.55:
                    spanning_blocks += 1
            elif x1 <= mid_x + w * 0.02:
                left_blocks += 1
            elif x0 >= mid_x - w * 0.02:
                right_blocks += 1

        # Only split into two columns if a genuine center gutter exists (minimal crossing blocks)
        is_two_col = (
            left_blocks >= 3
            and right_blocks >= 3
            and crossing_mid <= 1
            and (left_blocks + right_blocks) > spanning_blocks * 2
        )

        regions: List[PageRegion] = []
        if is_two_col:
            # Generous padding around gutter (±2% overlap) so edge symbols/equations are never clipped
            regions.append(
                PageRegion(
                    region_id=f"p{page_number_1based}_col0",
                    page_number=page_number_1based,
                    column_index=0,
                    bbox=(round(w * 0.02, 1), round(top_y, 1), round(mid_x + w * 0.02, 1), round(bot_y, 1)),
                    region_type="left_column",
                )
            )
            regions.append(
                PageRegion(
                    region_id=f"p{page_number_1based}_col1",
                    page_number=page_number_1based,
                    column_index=1,
                    bbox=(round(mid_x - w * 0.02, 1), round(top_y, 1), round(w * 0.98, 1), round(bot_y, 1)),
                    region_type="right_column",
                )
            )
            layout_type = "two_column"
            gutter_x = round(mid_x, 1)
        else:
            regions.append(
                PageRegion(
                    region_id=f"p{page_number_1based}_full",
                    page_number=page_number_1based,
                    column_index=0,
                    bbox=(round(w * 0.03, 1), round(top_y, 1), round(w * 0.97, 1), round(bot_y, 1)),
                    region_type="full_column",
                )
            )
            layout_type = "single_column"
            gutter_x = None

    return LayoutAnalysisResult(
        source_document=pdf_path.name,
        page_number=page_number_1based,
        page_width=round(w, 1),
        page_height=round(h, 1),
        layout_type=layout_type,
        gutter_x=gutter_x,
        regions=regions,
    )


def render_region_crop_png(
    pdf_path: Path,
    page_number_1based: int,
    bbox: Tuple[float, float, float, float],
    out_png: Path,
    dpi: int = 220,
) -> Path:
    """Render a specific PDF bounding-box region to PNG in memory without modifying the PDF."""
    out_png.parent.mkdir(parents=True, exist_ok=True)
    with fitz.open(str(pdf_path)) as doc:
        page = doc[page_number_1based - 1]
        clip = fitz.Rect(*bbox)
        pix = page.get_pixmap(dpi=dpi, clip=clip)
        pix.save(str(out_png))
    return out_png


def extract_page_by_regions(
    pdf_path: Path,
    page_number_1based: int,
    engine: BaseOCREngine,
    languages: List[str],
    dpi: int = 220,
) -> LayoutAnalysisResult:
    """
    Detect page layout, crop each column/region independently, run the OCR engine on each
    region (preserving exact PDF coordinates), and reconstruct reading order cleanly.
    """
    layout = detect_page_layout(pdf_path, page_number_1based)

    # For single-column pages, delegate directly to extract_page (avoids extra overhead while keeping region metadata)
    if layout.layout_type == "single_column" and layout.regions:
        res: OCRPageResult = engine.extract_page(pdf_path, page_number_1based, languages)
        layout.regions[0].extracted_text = res.text or ""
        layout.regions[0].engine_name = res.engine_name
        layout.regions[0].confidence = res.confidence
        layout.reconstructed_text = (res.text or "").strip()
        return layout

    # For two-column pages, crop left column then right column independently
    from google import genai
    from google.genai import types as genai_types

    is_gemini = engine.name.startswith("gemini_vision") and getattr(engine, "is_available", lambda: False)()
    col_texts: List[str] = []

    with tempfile.TemporaryDirectory() as td:
        for reg in sorted(layout.regions, key=lambda r: r.column_index):
            crop_png = Path(td) / f"{reg.region_id}.png"
            render_region_crop_png(pdf_path, page_number_1based, reg.bbox, crop_png, dpi=dpi)

            if is_gemini:
                try:
                    client = genai.Client(api_key=engine.api_key)
                    prompt = (
                        "Transcribe ALL Tamil and English academic text from this single column crop "
                        "of a Tamil Nadu Class 10 textbook/exam page in exact top-to-bottom reading order. "
                        "Preserve exact Tamil Unicode, question numbers, MCQ option labels (அ), (ஆ), (இ), (ஈ), "
                        "and mathematical/scientific notation. Do not paraphrase or invent text. "
                        "Return only the transcribed column text."
                    )
                    resp = client.models.generate_content(
                        model=engine.model_name,
                        contents=[
                            prompt,
                            genai_types.Part.from_bytes(data=crop_png.read_bytes(), mime_type="image/png"),
                        ],
                    )
                    txt = (resp.text or "").strip()
                    reg.extracted_text = txt
                    reg.engine_name = engine.name
                    reg.confidence = 0.92 if txt else 0.0
                except Exception:
                    reg.extracted_text = ""
                    reg.engine_name = engine.name
                    reg.confidence = 0.0
            else:
                # Fallback: run engine on full page if custom crop call isn't supported
                res = engine.extract_page(pdf_path, page_number_1based, languages)
                reg.extracted_text = res.text or ""
                reg.engine_name = res.engine_name
                reg.confidence = res.confidence
                col_texts.append(reg.extracted_text)
                break

            if reg.extracted_text:
                col_texts.append(reg.extracted_text)

    layout.reconstructed_text = "\n\n".join(t for t in col_texts if t.strip()).strip()
    return layout
