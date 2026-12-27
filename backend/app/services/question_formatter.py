"""
Textbook-Faithful Deterministic Question Formatter & Fidelity Validator.

DESIGN PRINCIPLE:
  Questions displayed to students must match the original Samacheer Kalvi textbook
  wording, numbers, variables, equations, subquestions, and options EXACTLY.
  This module performs ONLY deterministic visual/whitespace/structural formatting —
  NEVER AI rewriting, paraphrasing, summarization, or symbol guessing.

Maintains three separate representations:
  1. original_question_text: Immutable raw extracted textbook question.
  2. formatted_question_text: Safely normalized display text (or original if fidelity fails).
  3. textbook_reference: Structured PDF, chapter, page, and source metadata.
"""
import re
from typing import Any, Dict, List, Tuple

from app.services.content_quality import inspect_academic_text

# Non-printable control chars (preserve \n and \t)
_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
# Publisher/website watermarks that are NOT part of textbook question wording
_WATERMARK_RE = re.compile(
    r"(?:www\.tntextbooks\.net|www\.surabooks\.com|tnkalvi\.online|tamilaruvi|"
    r"kaninikkalvi|download-pdf|https?://\S+)",
    re.IGNORECASE,
)
# Numbered subquestions like "(i) ", "(ii) ", "(a) ", "(b) " inside a single line
_SUBQ_INLINE_RE = re.compile(r"(?<!^)\s+(?=\((?:[ivx]{1,4}|[a-d])\)\s)", re.IGNORECASE)
# Tokens for strict fidelity comparison: words (English/Tamil), numbers, and math operators/symbols
_TOKEN_RE = re.compile(r"[\u0B80-\u0BFF]+|[A-Za-z]+|\d+(?:\.\d+)?|[=+\-×÷∩∪∈∉≠≤≥√π°²³⁰¹⁴⁵⁶⁷⁸⁹%±<>^/]")
_NUMBER_RE = re.compile(r"\d+(?:\.\d+)?")
_MATH_SYM_RE = re.compile(r"[=+\-×÷∩∪∈∉≠≤≥√π°²³%±<>^]")
_OPTION_PREFIX_RE = re.compile(r"^\s*\(?([a-dA-D]|[1-4]|[ivxIVX]{1,4})\)?[\.\):]\s*")


def _normalize_single_text(raw: str) -> str:
    """
    Deterministic visual formatting ONLY:
    - Strip non-printable ASCII control chars.
    - Rejoin accidental mid-sentence hard line breaks while preserving paragraph breaks
      and numbered subquestions (i), (ii), (a), (b).
    - Collapse redundant horizontal spaces without dropping any word, number, or symbol.
    """
    if not raw:
        return ""
    txt = _CTRL_RE.sub(" ", raw).replace("\r\n", "\n").replace("\r", "\n")

    # Split into paragraphs (blank-line delimited)
    raw_paras = re.split(r"\n\s*\n", txt)
    formatted_paras: List[str] = []

    for para in raw_paras:
        lines = [re.sub(r"[ \t]{2,}", " ", ln).strip() for ln in para.split("\n")]
        lines = [ln for ln in lines if ln]
        if not lines:
            continue

        # Rejoin accidental line wraps inside a sentence while keeping explicit subquestions / equations separate
        merged_lines: List[str] = []
        for ln in lines:
            is_subq = bool(re.match(r"^(?:\([ivxIVXa-d0-9]+\)|[ivxIVX]+\.|[a-d]\)|\d+\.)\s+", ln))
            is_eq_line = bool(re.search(r"^\s*[A-Za-z0-9\(\)\[\]\s]{1,20}=\s*.+$", ln))
            if not merged_lines or is_subq or is_eq_line:
                merged_lines.append(ln)
            else:
                prev = merged_lines[-1]
                # Keep break if previous line ended a sentence or heading with colon
                if prev.endswith((":", "?", "!")):
                    merged_lines.append(ln)
                else:
                    merged_lines[-1] = f"{prev} {ln}"

        para_joined = "\n".join(merged_lines)
        # Put inline subquestions "(i) ... (ii) ..." on clean separate lines
        para_joined = _SUBQ_INLINE_RE.sub("\n", para_joined)
        # Clean spacing before punctuation only (never removes punctuation or alters math)
        para_joined = re.sub(r"[ \t]{2,}", " ", para_joined).strip()
        formatted_paras.append(para_joined)

    return "\n\n".join(formatted_paras).strip()


def format_options_faithfully(options: List[str]) -> Tuple[List[str], bool]:
    """
    Format MCQ options consistently while preserving exact option order and wording.
    Returns (formatted_options, order_and_tokens_preserved).
    """
    if not options:
        return [], True
    formatted: List[str] = []
    preserved = True
    for orig in options:
        orig_s = str(orig)
        norm_s = _normalize_single_text(orig_s)
        if _TOKEN_RE.findall(orig_s) != _TOKEN_RE.findall(norm_s):
            formatted.append(orig_s)
            preserved = False
        else:
            formatted.append(norm_s)
    return formatted, preserved


def validate_question_fidelity(original_text: str, normalized_text: str) -> Tuple[bool, List[str]]:
    """
    Strict deterministic fidelity check comparing normalized_text against original_text.
    Verifies:
      - Exact word & Tamil Unicode token sequence preservation
      - Exact number preservation
      - Exact mathematical symbol & variable preservation
      - Absence of OCR/encoding corruption artefacts (U+FFFD, mojibake)
    """
    issues: List[str] = []
    orig_clean_ctrl = _CTRL_RE.sub(" ", original_text or "")

    # 1. Token sequence must be 100% identical (zero words/variables/numbers added, dropped, or reordered)
    orig_tokens = _TOKEN_RE.findall(orig_clean_ctrl)
    norm_tokens = _TOKEN_RE.findall(normalized_text or "")
    if orig_tokens != norm_tokens:
        issues.append("Token sequence mismatch between original and formatted question.")

    # 2. Exact number sequence preservation
    if _NUMBER_RE.findall(orig_clean_ctrl) != _NUMBER_RE.findall(normalized_text or ""):
        issues.append("Numeric value mismatch detected.")

    # 3. Exact math symbol sequence preservation
    if _MATH_SYM_RE.findall(orig_clean_ctrl) != _MATH_SYM_RE.findall(normalized_text or ""):
        issues.append("Mathematical symbol mismatch detected.")

    # 4. Question-mark count preservation
    if orig_clean_ctrl.count("?") != (normalized_text or "").count("?"):
        issues.append("Question mark punctuation mismatch detected.")

    # 5. Tamil Unicode code-point sequence preservation
    orig_tam = re.findall(r"[\u0B80-\u0BFF]", orig_clean_ctrl)
    norm_tam = re.findall(r"[\u0B80-\u0BFF]", normalized_text or "")
    if orig_tam != norm_tam:
        issues.append("Tamil Unicode sequence mismatch detected.")

    # 6. Source OCR/encoding integrity check (ambiguous/corrupted symbols -> NEEDS_REVIEW)
    q_status, q_flags = inspect_academic_text(original_text or "")
    if q_status == "NEEDS_REVIEW":
        issues.append(f"Source OCR ambiguity/artefacts detected: {', '.join(q_flags)}")

    return len(issues) == 0, issues


def format_textbook_question(item: Dict[str, Any]) -> Dict[str, Any]:
    """
    Produce the three strictly separated representations for a textbook question:
      1. original_question_text (immutable source record)
      2. formatted_question_text (deterministically normalized; falls back to original on fidelity failure)
      3. textbook_reference (PDF, chapter, page, edition metadata)
    Plus question_fidelity_status ('VERIFIED_FAITHFUL' | 'NEEDS_REVIEW') and issues.
    """
    original_q = item.get("original_question_text") or item.get("question_text") or ""
    normalized_q = _normalize_single_text(original_q)
    fidelity_ok, fidelity_issues = validate_question_fidelity(original_q, normalized_q)

    orig_opts = list(item.get("options") or [])
    formatted_opts, opts_ok = format_options_faithfully(orig_opts)
    if not opts_ok:
        fidelity_ok = False
        fidelity_issues.append("Option token fidelity check failed; reverted affected option to original.")

    # If fidelity cannot be established, preserve original verbatim and flag NEEDS_REVIEW
    final_display_q = normalized_q if fidelity_ok else original_q
    fidelity_status = "VERIFIED_FAITHFUL" if fidelity_ok else "NEEDS_REVIEW"

    textbook_ref = {
        "source_document": item.get("source_document") or "",
        "chapter_id": item.get("chapter_id"),
        "chapter_title": item.get("chapter_title"),
        "source_page": item.get("source_page"),
        "edition": item.get("edition"),
        "subject": item.get("subject"),
        "medium": item.get("medium"),
        "question_number": item.get("question_number"),
    }

    return {
        **item,
        "original_question_text": original_q,
        "formatted_question_text": final_display_q,
        "question_text": final_display_q,
        "original_options": orig_opts,
        "options": formatted_opts,
        "textbook_reference": textbook_ref,
        "question_fidelity_status": fidelity_status,
        "question_fidelity_issues": fidelity_issues,
        "question_needs_review": (not fidelity_ok) or bool(item.get("question_needs_review")),
    }
