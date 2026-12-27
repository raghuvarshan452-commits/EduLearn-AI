"""
Tamil Academic Content Validation, Question/Option Structure Reconstruction,
and 5-State Confidence Gate for EduLearn AI.

Quality Statuses:
  - OCR_EXTRACTED       : Raw/cleaned OCR output, not yet verified against source PDF image.
  - OCR_VERIFIED        : Text verified via multi-engine/vision agreement against PDF page.
  - STRUCTURE_VERIFIED  : Verified text + complete question stem, numbering, options, and page ref.
  - NEEDS_REVIEW        : OCR glyph corruption, reading-order interleaving, or incomplete options.
  - REJECTED            : Severely corrupted, empty, or non-question fragment.

Strict Gate Policy:
  A Tamil question is eligible for AI answer generation ONLY when:
    1. Its verification status is OCR_VERIFIED or STRUCTURE_VERIFIED (or verified English).
    2. Question stem is complete and readable without known Tesseract Tamil glyph corruption.
    3. For MCQs, all 4 options are present with clean boundaries (no merged/empty options).
    4. Question numbering and source page reference exist.
"""
from dataclasses import asdict, dataclass, field
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

QUESTION_STATUSES = {
    "OCR_EXTRACTED",
    "OCR_VERIFIED",
    "STRUCTURE_VERIFIED",
    "NEEDS_REVIEW",
    "REJECTED",
}

TAMIL_CHAR_RE = re.compile(r"[\u0B80-\u0BFF]")

# Known high-precision Tesseract Tamil glyph substitution patterns observed in Class 10 textbooks
# (never silently rewritten — detected and flagged NEEDS_REVIEW for vision/human verification)
_TESSERACT_TAMIL_CORRUPTION_PATTERNS: List[Tuple[str, re.Pattern]] = [
    ("glyph_sub_porul_varul", re.compile(r"வாருள்|வாருளின்|வபாருள்")),
    ("glyph_sub_du_ru", re.compile(r"ஆண்ரு|மட்ரு(?:ம்|மே)|கொருக்கப்|நார(?:ு|கள்)|இரண்ரு")),
    ("glyph_sub_se_sasa", re.compile(r"சசய்(?:து|ய|க)|சசால்")),
    ("glyph_sub_ri_rri", re.compile(r"போறிட்ட|தெறிந்த|ஈற்ப்பு|ஆசிறிய|வலுவா")),
    ("glyph_sub_zha_ma", re.compile(r"கைமழுத்திட")),
    ("glyph_sub_ul_ul", re.compile(r"கீழ்க்கண்டவற்றுல்|கீழ்கண்டவற்றுல்")),
    ("glyph_sub_kadha_vanru", re.compile(r"கதவான்று|தொகுப்பு\s+பெறியதாக")),
    ("latin_gibberish_inside_tamil", re.compile(r"[\u0B80-\u0BFF]\s*[-–]?\s*[&@£€]{1,2}[\u0B80-\u0BFFA-Za-z]|[\u0B80-\u0BFF]\s+\b(?:Cc|Ww|pe|es|Lis|ro)\b")),
    ("broken_tamil_numeral_mix", re.compile(r"\(௧\d\)|[0-9][௧-௯]|[௧-௯][0-9]")),
]

# Reading-order interleaving indicators (2-column merge artifacts)
_INTERLEAVING_PATTERNS: List[Tuple[str, re.Pattern]] = [
    ("merged_two_questions_inline", re.compile(r".{12,}\s+[2-9]\.\s+[\u0B80-\u0BFF]{4,}")),
    ("merged_subquestions_pipe", re.compile(r"\(i\).{4,}\|\s*[\(@].*\(ii\)")),
]

# Option label regexes (Tamil & English)
_OPT_LABEL_RE = re.compile(r"(?:^|\s)\(?([அஆஇஈ]|[a-dA-D])\)[\.\s]+")
_MERGED_OPT_RE = re.compile(r"\(?([ஆஇஈ]|[b-dB-D])\)\s+")


@dataclass
class TamilQuestionValidationResult:
    status: str  # OCR_EXTRACTED | OCR_VERIFIED | STRUCTURE_VERIFIED | NEEDS_REVIEW | REJECTED
    eligible_for_ai_answer: bool
    issues: List[str] = field(default_factory=list)
    metrics: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def reconstruct_mcq_structure(
    raw_question_text: str,
    existing_options: Optional[Sequence[str]] = None,
) -> Tuple[str, List[str], List[str]]:
    """
    Separate MCQ stem cleanly from inline options `(அ)... (ஆ)... (இ)... (ஈ)...` without
    paraphrasing, translating, or inventing missing options.

    Returns: (clean_stem, reconstructed_options, structure_issues)
    """
    issues: List[str] = []
    q_txt = (raw_question_text or "").strip()
    opts = [str(o).strip() for o in (existing_options or []) if str(o).strip()]

    # Find inline option markers inside the question text
    inline_matches = list(_OPT_LABEL_RE.finditer(q_txt))
    if len(inline_matches) >= 2:
        stem = q_txt[: inline_matches[0].start()].strip()
        extracted_opts: List[str] = []
        for idx, m in enumerate(inline_matches):
            s = m.end()
            e = inline_matches[idx + 1].start() if idx + 1 < len(inline_matches) else len(q_txt)
            val = q_txt[s:e].strip(" ;,.")
            if val:
                extracted_opts.append(f"({m.group(1)}) {val}")
        if not opts or len(extracted_opts) > len(opts):
            opts = extracted_opts[:4]
        if stem:
            q_txt = stem

    # Check if any single option accidentally contains a merged subsequent option label
    for i, opt in enumerate(opts):
        # Strip leading option label before checking for another embedded label
        body = re.sub(r"^\s*\(?([அஆஇஈ]|[a-dA-D])\)[\.\s]*", "", opt).strip()
        if not body:
            issues.append(f"Option {i + 1} has empty body.")
        if _MERGED_OPT_RE.search(body):
            issues.append(f"Option {i + 1} appears to contain merged option labels.")

    return q_txt, opts, issues


def validate_tamil_question(
    *,
    question_text: str,
    question_type: str = "",
    options: Optional[Sequence[str]] = None,
    question_number: Optional[str] = None,
    source_page: Optional[int] = None,
    source_document: str = "",
    medium: str = "Tamil",
    subject: str = "",
    base_verification_status: str = "OCR_EXTRACTED",
) -> TamilQuestionValidationResult:
    """
    Validate a Tamil-medium (or Tamil subject) academic question across Unicode integrity,
    Tesseract glyph corruption, reading order, MCQ option completeness, and source provenance.
    """
    issues: List[str] = []
    q_txt = (question_text or "").strip()
    opts = [str(o).strip() for o in (options or []) if str(o).strip()]
    qtype = (question_type or "").lower()
    is_tamil = medium == "Tamil" or subject == "Tamil"

    tam_chars = len(TAMIL_CHAR_RE.findall(q_txt))
    non_space = len(re.sub(r"\s+", "", q_txt))
    tam_ratio = round(tam_chars / max(1, non_space), 3)

    # 1. Basic existence & length check -> REJECTED if empty or tiny fragment
    if not q_txt or len(q_txt) < 8:
        issues.append("Question text is empty or severely truncated.")
        return TamilQuestionValidationResult(
            status="REJECTED",
            eligible_for_ai_answer=False,
            issues=issues,
            metrics={"tamil_chars": tam_chars, "tamil_ratio": tam_ratio, "options_count": len(opts)},
        )

    if is_tamil and tam_chars < 5:
        issues.append("Tamil question lacks valid Tamil Unicode characters.")
        return TamilQuestionValidationResult(
            status="REJECTED",
            eligible_for_ai_answer=False,
            issues=issues,
            metrics={"tamil_chars": tam_chars, "tamil_ratio": tam_ratio, "options_count": len(opts)},
        )

    # 2. Source page & numbering check
    if not source_page or int(source_page) < 1:
        issues.append("Missing valid original PDF source page reference.")
    if not question_number or not str(question_number).strip():
        issues.append("Missing question number.")

    # 3. Replacement chars / Private Use Area / Mojibake
    if "\ufffd" in q_txt or re.search(r"[\ue000-\uf8ff»«¢¤¦¨¬¯´¸ÂÃ]", q_txt):
        issues.append("Contains corrupted Unicode replacement or mojibake glyphs.")

    # 4. Known Tesseract Tamil glyph substitution checks
    combined_for_check = q_txt + " " + " ".join(opts)
    if is_tamil:
        for pname, pat in _TESSERACT_TAMIL_CORRUPTION_PATTERNS:
            if pat.search(combined_for_check):
                issues.append(f"Detected Tamil OCR glyph corruption ({pname}).")

    # 5. Reading-order / 2-column interleaving checks
    for pname, pat in _INTERLEAVING_PATTERNS:
        if pat.search(q_txt):
            issues.append(f"Detected reading-order / column interleaving ({pname}).")

    # 6. MCQ structural validation (strict: all 4 options must be present and cleanly separated)
    if qtype == "multiple_choice":
        _, recon_opts, opt_issues = reconstruct_mcq_structure(q_txt, opts)
        issues.extend(opt_issues)
        if len(recon_opts) < 4:
            issues.append(f"Incomplete MCQ options ({len(recon_opts)}/4 extracted).")
        elif len(recon_opts) > 4:
            issues.append(f"Unexpected MCQ option count ({len(recon_opts)}).")

    # 7. Fill-in-the-blanks / truncated stem starting mid-sentence
    if is_tamil and re.match(r"^(?:ஆம்\s+ஆண்டில்|ஆண்டில்|மற்றும்\s|என்பது\s*$)", q_txt):
        issues.append("Question stem appears truncated at the beginning (missing blank/subject).")

    # 8. Determine final 5-state quality status & AI eligibility
    base_up = (base_verification_status or "OCR_EXTRACTED").upper()
    if issues:
        final_status = "NEEDS_REVIEW"
        eligible = False
    elif base_up in ("HUMAN_APPROVED", "STRUCTURE_VERIFIED", "OCR_VERIFIED", "AUTO_VERIFIED", "VERIFIED"):
        final_status = "HUMAN_APPROVED" if base_up == "HUMAN_APPROVED" else ("STRUCTURE_VERIFIED" if base_up in ("STRUCTURE_VERIFIED", "OCR_VERIFIED") else base_up)
        eligible = True
    else:
        # Unverified raw/cleaned Tesseract OCR is NEVER auto-promoted to OCR_VERIFIED
        final_status = "OCR_EXTRACTED"
        eligible = not is_tamil  # Tamil OCR_EXTRACTED requires vision/human verification before AI answering

    return TamilQuestionValidationResult(
        status=final_status,
        eligible_for_ai_answer=eligible,
        issues=issues,
        metrics={
            "tamil_chars": tam_chars,
            "tamil_ratio": tam_ratio,
            "options_count": len(opts),
            "source_page": source_page,
            "source_document": source_document,
        },
    )
