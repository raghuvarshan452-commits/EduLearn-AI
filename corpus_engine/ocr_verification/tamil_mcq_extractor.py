"""
Phase 3: Dedicated Tamil MCQ Structure Recognition Service.

Extracts structured Tamil multiple-choice questions strictly from verified or layout-cleaned
text without merging options, without moving words across options, and without inventing
missing options.

If ANY of the 4 options (அ, ஆ, இ, ஈ) is missing or unreadable, the entire MCQ is marked
`NEEDS_REVIEW`.
"""
from dataclasses import asdict, dataclass, field
import re
from typing import Any, Dict, List, Optional

from ocr_verification.tamil_question_validator import validate_tamil_question

TAMIL_CHAR_RE = re.compile(r"[\u0B80-\u0BFF]")

# Matches numbered MCQ start ("1. ...", "2) ...")
_MCQ_START_RE = re.compile(r"^\s*(\d{1,2})\s*[\.\)]\s+(.+)$")

# Matches Tamil option labels (அ), ஆ), இ), ஈ) — preferred whenever Tamil options are present
_TAMIL_OPT_TOKEN_RE = re.compile(r"(?:^|\s)\(?([அஆஇஈ])\)[\.\s:]*")

# Fallback: Tamil or English (a), (b), (c), (d) option labels
_OPT_TOKEN_RE = re.compile(
    r"(?:^|\s)\(?([அஆஇஈ]|[a-dA-D])\)[\.\s:]*"
)

_MATH_SPAN_RE = re.compile(r"\$\$.*?\$\$|\$[^$\n]+\$", re.DOTALL)

_LABEL_TO_SLOT = {
    "அ": "option_a", "a": "option_a", "A": "option_a",
    "ஆ": "option_b", "b": "option_b", "B": "option_b",
    "இ": "option_c", "c": "option_c", "C": "option_c",
    "ஈ": "option_d", "d": "option_d", "D": "option_d",
}

_SLOT_DISPLAY_PREFIX = {
    "option_a": "(அ)",
    "option_b": "(ஆ)",
    "option_c": "(இ)",
    "option_d": "(ஈ)",
}


@dataclass
class ExtractedTamilMCQ:
    question_number: str
    question_statement: str
    option_a: Optional[str] = None
    option_b: Optional[str] = None
    option_c: Optional[str] = None
    option_d: Optional[str] = None
    marks: int = 1
    source_page: Optional[int] = None
    source_document: str = ""
    validation_status: str = "NEEDS_REVIEW"  # STRUCTURE_VERIFIED | OCR_EXTRACTED | NEEDS_REVIEW | REJECTED
    issues: List[str] = field(default_factory=list)

    def options_list(self) -> List[str]:
        out: List[str] = []
        for slot in ("option_a", "option_b", "option_c", "option_d"):
            val = getattr(self, slot)
            if val:
                out.append(f"{_SLOT_DISPLAY_PREFIX[slot]} {val}")
        return out

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["options"] = self.options_list()
        return d


class TamilMCQExtractor:
    """Dedicated extractor for Tamil Class 10 MCQs with strict 4-option boundary validation."""

    @classmethod
    def extract_mcqs_from_text(
        cls,
        text: str,
        *,
        source_document: str = "",
        source_page: Optional[int] = None,
        subject: str = "",
        base_verification_status: str = "OCR_EXTRACTED",
    ) -> List[ExtractedTamilMCQ]:
        if not text or not text.strip():
            return []

        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        mcqs: List[ExtractedTamilMCQ] = []

        # Group text into candidate question blocks starting with "1. ", "2. ", etc.
        blocks: List[Dict[str, Any]] = []
        cur_num: Optional[str] = None
        cur_lines: List[str] = []

        for ln in lines:
            # Stop MCQ parsing if we enter Fill-in-the-blanks / Short Answer / Match sections
            if re.search(
                r"(?:கோடிட்ட\s*இடங்களை|பொருத்துக|சரியா\s*[?,\s]*தவறா|குறுவினா|சிறுவினா|நெடுவினா|சுருக்கமாக\s*விடையளி|விரிவாக\s*விடையளி)",
                ln,
            ):
                if cur_num and cur_lines:
                    blocks.append({"num": cur_num, "text": "\n".join(cur_lines)})
                    cur_num, cur_lines = None, []
                break

            m_start = _MCQ_START_RE.match(ln)
            if m_start and int(m_start.group(1)) <= 25:
                if cur_num and cur_lines:
                    blocks.append({"num": cur_num, "text": "\n".join(cur_lines)})
                cur_num = m_start.group(1)
                cur_lines = [m_start.group(2).strip()]
            elif cur_num is not None:
                cur_lines.append(ln)

        if cur_num and cur_lines:
            blocks.append({"num": cur_num, "text": "\n".join(cur_lines)})

        for blk in blocks:
            mcq = cls.parse_single_mcq_block(
                question_number=blk["num"],
                block_text=blk["text"],
                source_document=source_document,
                source_page=source_page,
                subject=subject,
                base_verification_status=base_verification_status,
            )
            if mcq is not None:
                mcqs.append(mcq)

        return mcqs

    @classmethod
    def parse_single_mcq_block(
        cls,
        *,
        question_number: str,
        block_text: str,
        source_document: str = "",
        source_page: Optional[int] = None,
        subject: str = "",
        base_verification_status: str = "OCR_EXTRACTED",
    ) -> Optional[ExtractedTamilMCQ]:
        raw = re.sub(r"\s+", " ", (block_text or "").strip())
        # Compute LaTeX math spans so math variables like `(5, 2a + b)` or `(a, b)` are never misparsed as option labels
        math_spans = [(ms.start(), ms.end()) for ms in _MATH_SPAN_RE.finditer(raw)]

        def _in_math_span(pos: int) -> bool:
            return any(s <= pos < e for s, e in math_spans)

        # Prefer strictly Tamil option labels (அ, ஆ, இ, ஈ) whenever present in the block
        tamil_matches = [m for m in _TAMIL_OPT_TOKEN_RE.finditer(raw) if not _in_math_span(m.start(1))]
        if tamil_matches:
            matches = tamil_matches
        else:
            matches = [m for m in _OPT_TOKEN_RE.finditer(raw) if not _in_math_span(m.start(1))]
        if not matches:
            return None

        stem = raw[: matches[0].start()].strip()
        slots: Dict[str, Optional[str]] = {
            "option_a": None,
            "option_b": None,
            "option_c": None,
            "option_d": None,
        }
        issues: List[str] = []

        for idx, m in enumerate(matches):
            lbl = m.group(1)
            slot = _LABEL_TO_SLOT.get(lbl)
            if not slot:
                continue
            start = m.end()
            end = matches[idx + 1].start() if idx + 1 < len(matches) else len(raw)
            opt_val = raw[start:end].strip(" ;,.")
            if slots[slot] is not None:
                issues.append(f"Duplicate option label detected for {slot}.")
                continue
            if not opt_val:
                issues.append(f"Empty option text for {slot}.")
                continue
            slots[slot] = opt_val

        # Strict completeness: ALL 4 options must be present & non-empty
        missing = [s for s in ("option_a", "option_b", "option_c", "option_d") if not slots[s]]
        if missing:
            issues.append(f"Missing required MCQ options: {', '.join(missing)}.")

        if len(stem) < 8 or len(TAMIL_CHAR_RE.findall(stem)) < 4:
            issues.append("Question statement is empty or incomplete.")

        mcq = ExtractedTamilMCQ(
            question_number=str(question_number),
            question_statement=stem,
            option_a=slots["option_a"],
            option_b=slots["option_b"],
            option_c=slots["option_c"],
            option_d=slots["option_d"],
            marks=1,
            source_page=source_page,
            source_document=source_document,
        )

        # Cross-check with Tamil academic content validator
        val = validate_tamil_question(
            question_text=stem,
            question_type="multiple_choice",
            options=mcq.options_list(),
            question_number=question_number,
            source_page=source_page,
            source_document=source_document,
            medium="Tamil",
            subject=subject,
            base_verification_status=base_verification_status,
        )
        all_issues = list(dict.fromkeys(issues + val.issues))
        mcq.issues = all_issues
        if all_issues:
            mcq.validation_status = "REJECTED" if val.status == "REJECTED" else "NEEDS_REVIEW"
        else:
            mcq.validation_status = val.status
        return mcq
