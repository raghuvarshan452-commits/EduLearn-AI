"""
Step 5: Mathematics & Science Formula Safeguards.
Detects corrupted formulas, superscripts/subscripts, negative exponents, broken operators,
chemical formulae, scientific units, Greek symbols, and diagram/table cues in OCR output.
- NEVER silently rewrites or guesses corrupted symbols.
- Routes uncertain formula-heavy pages to Vision OCR when configured; otherwise flags NEEDS_REVIEW.
- NEVER classifies uncertain formula content as VERIFIED.
"""
import re
from typing import Any, Dict, List

# Specific hazard detectors (empirical patterns from our 300-DPI benchmark)
HAZARD_PATTERNS = {
    "negative_exponent_corruption": re.compile(
        r"(?:mol\s*[~\"'”\-!]|K\s*[7!~\"'”]|m\s*s\s*[~\"'”\-!]|மோல்\s*[”\"'~]|\^\s*[-–]\s*\d|[A-Za-z]\s*[-~]\s*!\s*|\b\d+\s*[\]\|]\s*மோல்)",
        re.IGNORECASE,
    ),
    "superscript_subscript_cue": re.compile(
        r"(?:[²³⁴⁵⁶⁷⁸⁹⁰¹⁻⁺₀₁₂₃₄₅₆₇₈₉]|x\s*\^\s*\d|\b(?:10\s*[-–]\s*\d{1,2})\b)"
    ),
    "chemical_formula_cue": re.compile(
        r"\b(?:H2O|CO2|H2SO4|NaCl|CaCO3|HCl|NaOH|NH3|CH4|Fe2O3|O2|N2|Cl2|pH)\b"
    ),
    "scientific_unit_cue": re.compile(
        r"\b(?:mol|kg|ms|m/s|km/h|kWh|Hz|kHz|MHz|nm|cm|mm|mL|Pa|J|N|W|V|A|Ω|ohm|cal|eV)\b"
    ),
    "greek_symbol_cue": re.compile(r"[αβγδεζηθικλμνξοπρστυφχψωΔΣΠΩλμθπ]"),
    "math_operator_or_equation": re.compile(
        r"(?:[=≠≤≥±×÷√∫∑∞→⇒∴∈∉⊂⊆∪∩]|f\s*\(\s*x\s*\)|sin\s*θ|cos\s*θ|tan\s*θ|\b(?:log|lim|det)\b)"
    ),
    "diagram_or_table_cue": re.compile(
        r"(?:படம்\s*\d|அட்டவணை\s*\d|Fig\.?\s*\d|Table\s*\d|வரைபடம்|அம்புக்குறி\s*படம்)",
        re.IGNORECASE,
    ),
}

# High-risk OCR corruption markers on formula/science pages
CORRUPTION_ARTIFACTS_RE = re.compile(
    r"(?:\d+\s*\]\s*(?:மோல்|mol|J|K)|mol\s*[~!]|K\s*7!|\(\s*ல\s*\)\s*\d|==|\?\?|[~`^]{2,})"
)


def inspect_formula_safeguards(text: str, subject: str) -> Dict[str, Any]:
    """
    Analyze OCR text for mathematical/scientific notation hazards.
    Returns exact detected flags without ever modifying or guessing symbols.
    """
    txt = text or ""
    detected: List[str] = []
    for name, pat in HAZARD_PATTERNS.items():
        if pat.search(txt):
            detected.append(name)

    corruption_hits = len(CORRUPTION_ARTIFACTS_RE.findall(txt))
    is_stem = subject in ("Mathematics", "Science")

    requires_review = False
    route_to_vision = False
    reason = "No formula/scientific hazards detected."

    if corruption_hits > 0 or "negative_exponent_corruption" in detected:
        requires_review = True
        route_to_vision = True
        reason = f"Detected likely formula/exponent OCR corruption ({corruption_hits} corruption patterns; flags={detected})."
    elif is_stem and len(detected) >= 2:
        requires_review = True
        route_to_vision = True
        reason = f"STEM page with multiple formula/unit/diagram cues ({detected}); requires Vision OCR or human verification."
    elif is_stem and ("math_operator_or_equation" in detected or "chemical_formula_cue" in detected or "greek_symbol_cue" in detected):
        requires_review = True
        route_to_vision = False
        reason = f"STEM page contains equations/chemical/Greek symbols ({detected}); marked NEEDS_REVIEW."

    return {
        "subject": subject,
        "hazards_detected": detected,
        "corruption_hits": corruption_hits,
        "requires_review": requires_review,
        "route_to_vision_recommended": route_to_vision,
        "recommended_status": "NEEDS_REVIEW" if requires_review else "OCR_EXTRACTED",
        "reason": reason,
    }
