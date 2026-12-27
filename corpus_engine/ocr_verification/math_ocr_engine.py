"""
Phases 2, 3 & 4: Dedicated High-Resolution Mathematical & Scientific OCR Engine.

Uses Gemini Vision on 280-DPI original PDF page images and cropped mathematical/column
regions to extract:
  - Exact Tamil academic prose (never paraphrased, never translated, never simplified)
  - Structured LaTeX mathematical & scientific notation ($...$ / $$...$$)
  - Diagram / circuit / graph labels
  - Expression-level validation results

Never guesses uncertain symbols — flags uncertain expressions as NEEDS_REVIEW.
Never modifies original PDFs.
"""
from dataclasses import asdict, dataclass, field
import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pymupdf as fitz

from ocr_verification.layout_region_extractor import (
    detect_page_layout,
    render_region_crop_png,
)
from ocr_verification.math_expression_validator import (
    extract_latex_expressions,
    validate_page_math_expressions,
)

try:
    from google import genai
    from google.genai import types as genai_types
    GENAI_AVAILABLE = True
except ImportError:
    GENAI_AVAILABLE = False


MATH_OCR_PROMPT = """You are a high-precision academic OCR transcription engine for Tamil Nadu Class 10 Samacheer Kalvi Mathematics and Science (Tamil Medium) textbooks.

CRITICAL RULES:
1. Transcribe ALL Tamil prose and mathematical/scientific expressions from this high-resolution textbook image in exact reading order.
2. Preserve EVERY Tamil word verbatim in clean Tamil Unicode. NEVER paraphrase, translate, summarize, or invent text.
3. Represent ALL mathematical and scientific expressions using standard LaTeX wrapped in `$ ... $` (inline) or `$$ ... $$` (display):
   - Fractions: `$\\frac{a}{b}$`
   - Roots: `$\\sqrt{x}$`, `$\\sqrt[3]{x}$`
   - Powers/Superscripts: `$x^{2}$`, `$10^{-1}$`, `$\\text{m s}^{-2}$`, `$\\text{J mol}^{-1}\\text{ K}^{-1}$`
   - Subscripts & Chemical Formulae: `$R_{1}$`, `$R_{2}$`, `$H_{2}O$`, `$H_{2}SO_{4}$`
   - Sets & Relations: `$A \\cup B$`, `$A \\cap B$`, `$A \\times B$`, `$\\mathbb{R}$`, `$\\in$`, `$\\subseteq$`, `$\\ne$`, `$\\leq$`, `$\\geq$`
   - Greek & Physics symbols: `$\\Omega$`, `$\\theta$`, `$\\pi$`, `$\\Delta$`, `$\\mu$`
   - Ordered pairs, matrices, equations, and inequalities preserved EXACTLY as printed (NEVER solve or simplify!).
4. Include any labels visible inside diagrams, circuits, tables, or graphs (e.g. `5 \\Omega`, `10 \\Omega`, `20 \\Omega`, `10\\text{ V}`).
5. Preserve question numbers (`1.`, `2.`, `A)`, `B)`, `C)`) and MCQ options (`அ)`, `ஆ)`, `இ)`, `ஈ)`) cleanly separated on distinct lines.
6. Ignore page headers, footers, `.indd` filenames, and scanner timestamps.
7. If any symbol or character is genuinely illegible in the image, mark it `[UNCERTAIN]` rather than guessing.

Return STRICTLY a JSON object with these keys:
{
  "transcribed_text": "Full exact Tamil prose with inline $...$ and display $$...$$ LaTeX expressions in reading order.",
  "math_expressions": [
    {"latex": "LaTeX without outer $", "category": "fraction|equation|set|unit|chemical|algebra|geometry|diagram_label|other", "uncertain": false}
  ],
  "diagram_labels": ["list of labels visible in diagrams/circuits/graphs, if any"],
  "uncertainty_notes": ["list of any genuinely illegible parts, or empty list"]
}"""


@dataclass
class MathRegionCrop:
    region_id: str
    page_number: int
    column_index: int
    bbox: Tuple[float, float, float, float]
    crop_image_file: str
    crop_image_path: str
    transcribed_text: str = ""
    math_expressions: List[Dict[str, Any]] = field(default_factory=list)
    diagram_labels: List[str] = field(default_factory=list)
    uncertainty_notes: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class MathOCRPageResult:
    source_document: str
    page_number: int
    dpi: int
    layout_type: str
    model_name: str
    reconstructed_text: str
    math_expressions: List[Dict[str, Any]] = field(default_factory=list)
    diagram_labels: List[str] = field(default_factory=list)
    uncertainty_notes: List[str] = field(default_factory=list)
    crops: List[MathRegionCrop] = field(default_factory=list)
    validation: Dict[str, Any] = field(default_factory=dict)
    success: bool = False
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            **asdict(self),
            "crops": [c.to_dict() for c in self.crops],
        }


_LATEX_ESCAPED_CTRL_FIXES = [
    ("\text{", r"\text{"),
    ("\times", r"\times"),
    ("\theta", r"\theta"),
    ("\tan", r"\tan"),
    ("\tau", r"\tau"),
    ("\to ", r"\to "),
    ("\frac", r"\frac"),
    ("\forall", r"\forall"),
    ("\beta", r"\beta"),
    ("\bar", r"\bar"),
    ("\binom", r"\binom"),
    ("\rightarrow", r"\rightarrow"),
    ("\right", r"\right"),
    ("\rceil", r"\rceil"),
    ("\rfloor", r"\rfloor"),
    ("\rangle", r"\rangle"),
    ("\rho", r"\rho"),
]


def _restore_latex_commands(val: Any) -> Any:
    if isinstance(val, str):
        s = val
        for bad, good in _LATEX_ESCAPED_CTRL_FIXES:
            s = s.replace(bad, good)
        return s
    if isinstance(val, list):
        return [_restore_latex_commands(x) for x in val]
    if isinstance(val, dict):
        return {k: _restore_latex_commands(v) for k, v in val.items()}
    return val


def _parse_vision_json(raw_text: str) -> Optional[Dict[str, Any]]:
    if not raw_text:
        return None
    cleaned = re.sub(
        r"^```(?:json)?\s*|\s*```$", "", raw_text.strip(), flags=re.IGNORECASE | re.MULTILINE
    )
    candidates = [cleaned]
    m = re.search(r"\{.*\}", cleaned, re.DOTALL)
    if m and m.group(0) != cleaned:
        candidates.append(m.group(0))

    for cand in candidates:
        # Escape LaTeX commands whose first letter collides with JSON escapes (\right, \text, \frac, \theta, \times, \rightarrow, \beta, etc.)
        prepped = re.sub(
            r'(?<!\\)\\(?=(?:text|times|theta|tan|tau|to\b|frac|forall|beta|bar|binom|rightarrow|right|rceil|rfloor|rangle|rho|neq|ne\b|nu))',
            r'\\\\',
            cand,
        )
        # 1. Direct JSON parse
        try:
            obj = json.loads(prepped)
            if isinstance(obj, dict):
                return _restore_latex_commands(obj)
        except Exception:
            pass
        # 2. Repair any remaining unescaped LaTeX backslashes (\Omega, \sqrt, \longleftarrow, etc.)
        try:
            repaired = re.sub(r'(?<!\\)\\(?!["\\/nrtu])', r'\\\\', prepped)
            obj = json.loads(repaired)
            if isinstance(obj, dict):
                return _restore_latex_commands(obj)
        except Exception:
            pass

    # 3. Regex extraction of "transcribed_text" field if JSON is truncated
    m_txt = re.search(r'"transcribed_text"\s*:\s*"(.*?)"\s*,\s*"math_expressions"', cleaned, re.DOTALL)
    if m_txt:
        extracted = m_txt.group(1).replace("\\n", "\n").replace('\\"', '"')
        return _restore_latex_commands({
            "transcribed_text": extracted,
            "math_expressions": [],
            "diagram_labels": [],
            "uncertainty_notes": ["Recovered transcribed_text from malformed Vision JSON."],
        })
    return None


class MathematicalOCREngine:
    """High-resolution region-based Mathematical & Scientific OCR engine powered by Gemini Vision."""

    def __init__(self, model_name: Optional[str] = None, dpi: int = 280):
        self.api_key = os.getenv("GEMINI_API_KEY", "").strip()
        self.model_name = (model_name or os.getenv("AI_MODEL", "gemini-2.5-flash")).strip()
        self.dpi = dpi

    def is_available(self) -> bool:
        return bool(self.api_key and GENAI_AVAILABLE)

    def _call_vision_on_crop(self, img_path: Path) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
        if not self.is_available():
            return None, "GEMINI_API_KEY is not configured or google-genai SDK is unavailable."
        try:
            client = genai.Client(api_key=self.api_key)
            resp = client.models.generate_content(
                model=self.model_name,
                contents=[
                    MATH_OCR_PROMPT,
                    genai_types.Part.from_bytes(
                        data=img_path.read_bytes(), mime_type="image/png"
                    ),
                ],
                config=genai_types.GenerateContentConfig(
                    temperature=0.0,
                    response_mime_type="application/json",
                ),
            )
            parsed = _parse_vision_json(resp.text or "")
            if parsed and parsed.get("transcribed_text"):
                return parsed, None
            # Graceful fallback if model returned plain text instead of JSON
            raw_out = (resp.text or "").strip()
            if raw_out and not raw_out.startswith("{"):
                exprs = [{"latex": lx, "category": "other", "uncertain": False} for lx in extract_latex_expressions(raw_out)]
                return {
                    "transcribed_text": raw_out,
                    "math_expressions": exprs,
                    "diagram_labels": [],
                    "uncertainty_notes": [],
                }, None
            return None, "Could not parse structured JSON response from Gemini Vision."
        except Exception as exc:
            return None, f"{type(exc).__name__}: {str(exc)[:180]}"

    def extract_math_page(
        self,
        pdf_path: Path,
        source_document: str,
        page_number: int,
        crop_dir: Path,
        review_id_prefix: str = "MATH",
    ) -> MathOCRPageResult:
        """
        1. Detect true page layout (single_column vs. two_column).
        2. Render high-resolution (280 DPI) crops for each detected column/region.
        3. Run Gemini Vision structured Math+Tamil OCR on each crop independently.
        4. Reconstruct reading order, deduplicate expressions, and validate all LaTeX.
        """
        crop_dir.mkdir(parents=True, exist_ok=True)
        layout = detect_page_layout(pdf_path, page_number)

        crops_out: List[MathRegionCrop] = []
        region_texts: List[str] = []
        all_exprs: List[Dict[str, Any]] = []
        all_labels: List[str] = []
        all_uncertainties: List[str] = []
        errors: List[str] = []

        for reg in sorted(layout.regions, key=lambda r: r.column_index):
            crop_filename = f"{review_id_prefix}_p{page_number:03d}_col{reg.column_index}.png"
            crop_path = crop_dir / crop_filename
            render_region_crop_png(pdf_path, page_number, reg.bbox, crop_path, dpi=self.dpi)

            parsed, err = self._call_vision_on_crop(crop_path)
            if err:
                errors.append(f"col{reg.column_index}: {err}")
                crops_out.append(
                    MathRegionCrop(
                        region_id=reg.region_id,
                        page_number=page_number,
                        column_index=reg.column_index,
                        bbox=reg.bbox,
                        crop_image_file=crop_filename,
                        crop_image_path=str(crop_path),
                    )
                )
                continue

            txt = (parsed.get("transcribed_text") or "").strip()
            exprs = parsed.get("math_expressions") or []
            labels = parsed.get("diagram_labels") or []
            uncert = parsed.get("uncertainty_notes") or []

            crops_out.append(
                MathRegionCrop(
                    region_id=reg.region_id,
                    page_number=page_number,
                    column_index=reg.column_index,
                    bbox=reg.bbox,
                    crop_image_file=crop_filename,
                    crop_image_path=str(crop_path),
                    transcribed_text=txt,
                    math_expressions=exprs,
                    diagram_labels=labels,
                    uncertainty_notes=uncert,
                )
            )
            if txt:
                region_texts.append(txt)
            all_exprs.extend(exprs)
            all_labels.extend(labels)
            all_uncertainties.extend(uncert)

        reconstructed = "\n\n".join(region_texts).strip()
        validation = validate_page_math_expressions(reconstructed, all_exprs)
        if all_uncertainties or "[UNCERTAIN]" in reconstructed:
            validation["overall_status"] = "NEEDS_REVIEW"

        return MathOCRPageResult(
            source_document=source_document,
            page_number=page_number,
            dpi=self.dpi,
            layout_type=layout.layout_type,
            model_name=self.model_name,
            reconstructed_text=reconstructed,
            math_expressions=all_exprs,
            diagram_labels=list(dict.fromkeys(str(l) for l in all_labels if l)),
            uncertainty_notes=list(dict.fromkeys(str(u) for u in all_uncertainties if u)),
            crops=crops_out,
            validation=validation,
            success=bool(reconstructed),
            error="; ".join(errors) if errors else None,
        )
