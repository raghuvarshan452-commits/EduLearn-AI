"""
Centralized OCR Artefact Detection & Cleaning Engine for EduLearn AI.

Works across Tamil, English, and mixed Tamil-English content for Mathematics, Science,
Social Science, Tamil, English, Public Examination papers, Answer Guides, and Textbooks.

Core Safety Principles:
  - Raw OCR text is immutable and always preserved alongside cleaned_text and display_text.
  - Only HIGH_CONFIDENCE extraction/scanning artefacts are automatically removed.
  - Legitimate academic/historical dates, Tamil Unicode, mathematical variables, set-builder
    pipes ({x | ...}), absolute value pipes (|x|), scientific notation, and answer options
    are strictly preserved.
  - Ambiguous/corrupted content is preserved and flagged NEEDS_REVIEW.
  - Every cleaning action is auditable and idempotent.
"""
from collections import Counter
from dataclasses import asdict, dataclass, field
import re
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple


# ---------------------------------------------------------------------------
# High-Confidence Extraction / Scanner Artefact Patterns
# ---------------------------------------------------------------------------

# Non-printable ASCII control chars (keep \t, \n, \r) + soft hyphen + zero-width noise
_CTRL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u00ad]")

# Adobe InDesign export footers (e.g. "10th English_Unit_1.indd 26", "10th_Science_TM_Unit-01.indd 20")
_INDD_FOOTER_RE = re.compile(
    r"(?:^|\s)\|?\s*[A-Za-z0-9_\- ]{2,55}\.indd\b(?:\s+\d{1,4})?(?:\s*[|®©])?",
    re.IGNORECASE,
)

# Combined scanner/PDF date + time timestamps including OCR-garbled AM/PM ("pu", "au", "p.m.", "a.m.")
# and trailing pipe / border artefacts ("12/3/2022 12:25:41 pu |", "23-11-2022 2.28.48 PM | i")
_COMBINED_DATETIME_RE = re.compile(
    r"(?:\|\s*)?"
    r"(?:\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\b\d{4}[/-]\d{1,2}[/-]\d{1,2})"
    r"\s+"
    r"\d{1,2}[:.]\d{2}(?:[:.]\d{2})?"
    r"(?:\s*(?:AM|PM|am|pm|A\.M\.|P\.M\.|pu|au|p\.u\.|a\.u\.))?"
    r"(?:\s*[|®©](?:\s*[|iI®©])*)?",
    re.IGNORECASE,
)

# Standalone HH:MM:SS timestamps (with optional AM/PM/pu/au and trailing pipe)
_STANDALONE_HMS_RE = re.compile(
    r"(?:\|\s*)?\b\d{1,2}:\d{2}:\d{2}(?:\s*(?:AM|PM|am|pm|pu|au|A\.M\.|P\.M\.))?(?:\s*[|®©](?:\s*[|iI®©])*)?",
    re.IGNORECASE,
)

# Publisher watermarks, URLs, emails, and phone footers unrelated to academic content
_PUBLISHER_WATERMARK_RE = re.compile(
    r"(?:"
    r"enquiry@surabooks\.com(?:\s*Ph\s*:?\s*[\d\s\-+,/]{6,25})?|"
    r"(?:www\.)?(?:surabooks\.com|tntextbooks\.net|tnkalvi\.online|tamilaruvi\.in|kaninikkalvi\.com|tnpsnote\.com)\S*|"
    r"Share\s+your\s+study\s+materials[^\n]{0,60}|"
    r"Source\s*:\s*DGE\s*TN\b|"
    r"download-pdf\b|"
    r"Sura['’]?s\s+\d*(?:th)?\s*(?:Std|Guide|Science|Maths|Mathematics|Social|English|Tamil)?(?:\s*Guide)?\b|"
    r"Surya\s+(?:Guide|Publications)\b"
    r")",
    re.IGNORECASE,
)

# Repeated TN Class 10 Tamil textbook running footer + OCR border garbage
# e.g. "10 ஆம் வகுப்பு - கணிதம் ¢ தா || ® Lis", "10 ஆம் வகுப்பு - அறிவியல்"
_TAMIL_RUNNING_FOOTER_RE = re.compile(
    r"(?:(?:ro\s+த|நன\s+ல்|இ)\s+)?"
    r"10\s*ஆம்\s*வகுப்பு\s*[-–—]\s*(?:கணிதம்|அறிவியல்|சமூக\s*அறிவியல்|தமிழ்)"
    r"(?:\s*(?:¢|தா|\|\||®|Lis|©|\|)){0,6}",
    re.IGNORECASE,
)

# Trailing OCR pipe / border clusters at end of line or string (never inside {...} or |x|)
_TRAILING_PIPE_RE = re.compile(r"\s+\|(?:\s*[|iI®©])*\s*$", re.MULTILINE)
_LEADING_PIPE_RE = re.compile(r"^\s*[|®©]+(?:\s*[|®©]+)*\s+", re.MULTILINE)
_DOUBLE_PIPE_BORDER_RE = re.compile(r"\s*\|\s*\|\s*(?:®\s*(?:Lis)?)?")

# Standalone separator lines (e.g. "---------", "========", "| i TT |")
_SEPARATOR_LINE_RE = re.compile(r"^\s*(?:[-–—=_~*]{4,}|\|\s*i\s*TT\s*\||[|®©°•*]{2,})\s*$", re.MULTILINE)

# Duplicate consecutive question number prefix (e.g. "1. 1. " -> "1. ")
_DUP_QNUM_RE = re.compile(r"^(\s*\d{1,2}\.)\s+\1\s+")

# Legitimate academic/historical date patterns (for explicit audit tracking & protection)
_ACADEMIC_DATE_RE = re.compile(
    r"(?:"
    r"\b(?:1[4-9]\d{2}|20[0-2]\d)(?:\s*[-–]\s*(?:1[4-9]\d{2}|20[0-2]\d))?\b|"
    r"\b\d{1,2}\s+(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{4}\b|"
    r"\b(?:1[4-9]\d{2}|20[0-2]\d)\s*(?:ஆம்\s*ஆண்[டுட]|இல்)\b|"
    r"(?:கி\.பி\.|கி\.மு\.|பொ\.ஆ\.)\s*\d{1,4}"
    r")",
    re.IGNORECASE,
)

# Ambiguous standalone slash/dash date (without time) — NEVER auto-removed unless proven document metadata
_STANDALONE_DATE_RE = re.compile(r"\b\d{1,2}[/-]\d{1,2}[/-](?:19|20)\d{2}\b")

# OCR/Markdown image placeholders that must NOT appear in academic question text
_IMAGE_PLACEHOLDER_RE = re.compile(
    r"(?:!?\s*\[\s*(?:image|img|diagram|figure|picture)\s*\]\s*\(\s*[^)]{0,80}\s*\)|"
    r"\[\s*(?:image|img|picture)\s*\])",
    re.IGNORECASE,
)

# Genuine academic diagram references to preserve separately (never deleted from question prose)
_DIAGRAM_REF_RE = re.compile(
    r"(?:"
    r"படம்\s*\d+(?:\.\d+)?(?:\s*\([ivx]+\))?|"
    r"கொடுக்கப்பட்டுள்ள\s+படத்தில்|"
    r"கீழே\s+கொடுக்கப்பட்டுள்ள\s+(?:படத்தில்|மின்சுற்றில்)|"
    r"Figure\s*\d+(?:\.\d+)?|"
    r"Fig\.\s*\d+(?:\.\d+)?"
    r")",
    re.IGNORECASE,
)

# Corrupted character / mojibake / replacement character indicators (preserve & flag NEEDS_REVIEW)
_REPLACEMENT_OR_PUA_RE = re.compile(r"[\ufffd\ue000-\uf8ff]")
_MOJIBAKE_RE = re.compile(r"[A-Za-z0-9][»«¢¤¦¨¬¯´¸ÂÃ][A-Za-z0-9]|[»«]{1,}")


@dataclass
class CleaningAction:
    action: str
    pattern: str
    matched_text: str
    confidence: str  # HIGH_CONFIDENCE | MEDIUM_CONFIDENCE | LOW_CONFIDENCE
    reason: str
    applied: bool = True


@dataclass
class CleaningResult:
    raw_ocr_text: str
    cleaned_text: str
    display_text: str
    cleaning_actions: List[Dict[str, Any]] = field(default_factory=list)
    cleaning_confidence: str = "UNCHANGED"  # HIGH_CONFIDENCE | MEDIUM_CONFIDENCE | LOW_CONFIDENCE | UNCHANGED
    review_status: str = "CLEAN"  # CLEAN | NEEDS_REVIEW
    source_document: str = ""
    source_page: Optional[int] = None
    preserved_dates: List[str] = field(default_factory=list)
    diagram_references: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class DocumentArtifactProfile:
    """
    Document-level repeated header/footer/timestamp/watermark detector.
    Inspects top/bottom lines across all pages of a document to identify
    repeated non-academic metadata lines without relying solely on regexes.
    """

    def __init__(
        self,
        source_document: str = "",
        repeated_headers: Optional[Set[str]] = None,
        repeated_footers: Optional[Set[str]] = None,
        repeated_timestamps: Optional[Set[str]] = None,
    ):
        self.source_document = source_document
        self.repeated_headers: Set[str] = repeated_headers or set()
        self.repeated_footers: Set[str] = repeated_footers or set()
        self.repeated_timestamps: Set[str] = repeated_timestamps or set()

    @staticmethod
    def _norm_line(line: str) -> str:
        s = re.sub(r"\s+", " ", (line or "").strip())
        # Normalize trailing page digits ONLY for InDesign/page-number metadata lines
        if re.search(r"\.indd\s+\d+$", s, re.IGNORECASE):
            s = re.sub(r"\s+\d{1,4}$", "", s).strip()
        return s

    @classmethod
    def from_pages(
        cls,
        pages: Sequence[Tuple[int, str]],
        source_document: str = "",
        min_occurrences: int = 3,
    ) -> "DocumentArtifactProfile":
        if not pages:
            return cls(source_document=source_document)

        header_counts: Counter = Counter()
        footer_counts: Counter = Counter()
        ts_counts: Counter = Counter()

        threshold = min_occurrences if len(pages) >= 10 else max(2, len(pages) // 3)

        for _, text in pages:
            lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
            if not lines:
                continue
            top_lines = lines[:1] if len(lines) <= 4 else lines[:2]
            bottom_lines = lines[-1:] if len(lines) <= 4 else lines[-3:]

            for ln in top_lines:
                norm = cls._norm_line(ln)
                if 4 <= len(norm) <= 80:
                    header_counts[norm] += 1

            for ln in bottom_lines:
                norm = cls._norm_line(ln)
                if 4 <= len(norm) <= 80:
                    footer_counts[norm] += 1
                for m in _STANDALONE_DATE_RE.findall(ln):
                    ts_counts[m] += 1

        # Never classify lines that look like numbered questions or academic content as headers/footers
        def _is_safe_metadata_candidate(s: str) -> bool:
            if re.match(r"^\d+[\.\)]\s+", s):
                return False
            if len(s) > 75:
                return False
            return True

        rep_headers = {
            k for k, v in header_counts.items() if v >= threshold and _is_safe_metadata_candidate(k)
        }
        rep_footers = {
            k for k, v in footer_counts.items() if v >= threshold and _is_safe_metadata_candidate(k)
        }
        rep_ts = {k for k, v in ts_counts.items() if v >= threshold}

        return cls(
            source_document=source_document,
            repeated_headers=rep_headers,
            repeated_footers=rep_footers,
            repeated_timestamps=rep_ts,
        )


class OCRArtifactCleaner:
    """
    Centralized, context-aware OCR artefact cleaner.
    Applies ONLY HIGH_CONFIDENCE removals automatically; preserves MEDIUM/LOW
    confidence items and flags them for human review.
    """

    def __init__(self, doc_profile: Optional[DocumentArtifactProfile] = None):
        self.doc_profile = doc_profile

    @staticmethod
    def _strip_trailing_pipes_safely(text: str, actions: List[CleaningAction]) -> str:
        """
        Remove trailing/leading/border OCR pipe characters while strictly preserving
        mathematical set-builder notation ({x | x > 0}) and absolute values (|x|, |a - b|).
        """
        out_lines: List[str] = []
        for ln in text.split("\n"):
            orig_ln = ln
            # Remove leading border pipes unless part of an absolute value like "|x|"
            if re.match(r"^\s*\|(?!\s*[A-Za-z0-9\-+\s]{1,12}\|)", ln):
                m = _LEADING_PIPE_RE.match(ln)
                if m:
                    actions.append(
                        CleaningAction(
                            action="remove_leading_pipe",
                            pattern="leading_pipe",
                            matched_text=m.group(0).strip(),
                            confidence="HIGH_CONFIDENCE",
                            reason="OCR margin/table border pipe at line start",
                        )
                    )
                    ln = ln[m.end():]

            # Remove trailing pipe(s) at end of line unless closing an absolute value "|expr|"
            m_end = _TRAILING_PIPE_RE.search(ln)
            if m_end:
                before = ln[:m_end.start()]
                # Ignore set-builder pipes inside {...} when checking for unclosed |expr|
                before_no_sets = re.sub(r"\{[^}]*\}", "", before)
                if before_no_sets.count("|") % 2 == 0:
                    actions.append(
                        CleaningAction(
                            action="remove_trailing_pipe",
                            pattern="trailing_pipe",
                            matched_text=m_end.group(0).strip(),
                            confidence="HIGH_CONFIDENCE",
                            reason="Trailing OCR border pipe at end of line",
                        )
                    )
                    ln = before

            # Remove double-pipe OCR border artefacts "||" or "|| ® Lis" (not logical OR in code)
            if _DOUBLE_PIPE_BORDER_RE.search(ln) and "if (" not in ln and "while (" not in ln:
                for m_dp in _DOUBLE_PIPE_BORDER_RE.finditer(ln):
                    actions.append(
                        CleaningAction(
                            action="remove_double_pipe_border",
                            pattern="double_pipe_border",
                            matched_text=m_dp.group(0).strip(),
                            confidence="HIGH_CONFIDENCE",
                            reason="OCR double-pipe border artefact",
                        )
                    )
                ln = _DOUBLE_PIPE_BORDER_RE.sub(" ", ln)

            out_lines.append(ln if ln != orig_ln else orig_ln)
        return "\n".join(out_lines)

    def clean(
        self,
        raw_text: str,
        *,
        source_document: str = "",
        source_page: Optional[int] = None,
        subject: str = "",
        medium: str = "",
        content_kind: str = "question",  # page | question | answer | option
    ) -> CleaningResult:
        raw = raw_text or ""
        if not raw.strip():
            return CleaningResult(
                raw_ocr_text=raw,
                cleaned_text="",
                display_text="",
                source_document=source_document,
                source_page=source_page,
            )

        actions: List[CleaningAction] = []
        txt = raw.replace("\r\n", "\n").replace("\r", "\n")

        # 1. Control characters (HIGH_CONFIDENCE)
        if _CTRL_CHAR_RE.search(txt):
            ctrl_count = len(_CTRL_CHAR_RE.findall(txt))
            actions.append(
                CleaningAction(
                    action="remove_control_chars",
                    pattern="ascii_control_chars",
                    matched_text=f"{ctrl_count} control char(s)",
                    confidence="HIGH_CONFIDENCE",
                    reason="Non-printable PDF/OCR control characters",
                )
            )
            txt = _CTRL_CHAR_RE.sub(" ", txt)

        # 2. Adobe InDesign export footers (HIGH_CONFIDENCE)
        for m in _INDD_FOOTER_RE.finditer(txt):
            actions.append(
                CleaningAction(
                    action="remove_indd_footer",
                    pattern="indd_filename",
                    matched_text=m.group(0).strip(),
                    confidence="HIGH_CONFIDENCE",
                    reason="Adobe InDesign layout export filename metadata",
                )
            )
        txt = _INDD_FOOTER_RE.sub(" ", txt)

        # 3. Combined PDF/scanner date+time timestamps (HIGH_CONFIDENCE)
        for m in _COMBINED_DATETIME_RE.finditer(txt):
            actions.append(
                CleaningAction(
                    action="remove_datetime_timestamp",
                    pattern="combined_datetime_stamp",
                    matched_text=m.group(0).strip(),
                    confidence="HIGH_CONFIDENCE",
                    reason="PDF/scanner export date-time timestamp metadata",
                )
            )
        txt = _COMBINED_DATETIME_RE.sub(" ", txt)

        # 4. Standalone HH:MM:SS timestamps (HIGH_CONFIDENCE)
        for m in _STANDALONE_HMS_RE.finditer(txt):
            actions.append(
                CleaningAction(
                    action="remove_time_stamp",
                    pattern="standalone_hms",
                    matched_text=m.group(0).strip(),
                    confidence="HIGH_CONFIDENCE",
                    reason="Scanner/PDF HH:MM:SS export timestamp",
                )
            )
        txt = _STANDALONE_HMS_RE.sub(" ", txt)

        # 5. Publisher watermarks, URLs, emails, phone footers (HIGH_CONFIDENCE)
        for m in _PUBLISHER_WATERMARK_RE.finditer(txt):
            actions.append(
                CleaningAction(
                    action="remove_publisher_watermark",
                    pattern="publisher_watermark",
                    matched_text=m.group(0).strip(),
                    confidence="HIGH_CONFIDENCE",
                    reason="Third-party publisher watermark/contact metadata",
                )
            )
        txt = _PUBLISHER_WATERMARK_RE.sub(" ", txt)

        # 6. Repeated Tamil textbook running footers (HIGH_CONFIDENCE)
        for m in _TAMIL_RUNNING_FOOTER_RE.finditer(txt):
            actions.append(
                CleaningAction(
                    action="remove_running_footer",
                    pattern="tamil_running_footer",
                    matched_text=m.group(0).strip(),
                    confidence="HIGH_CONFIDENCE",
                    reason="Repeated Class 10 Tamil textbook running page footer",
                )
            )
        txt = _TAMIL_RUNNING_FOOTER_RE.sub(" ", txt)

        # 7. Document-level repeated headers/footers/timestamps (only when profile is supplied)
        if self.doc_profile:
            lines = txt.split("\n")
            if content_kind == "page":
                # Strip contiguous repeated headers from top (bounded to avoid touching body)
                start_idx = 0
                while start_idx < min(3, len(lines)):
                    ln = lines[start_idx]
                    if not ln.strip():
                        start_idx += 1
                        continue
                    norm = DocumentArtifactProfile._norm_line(ln)
                    if norm in self.doc_profile.repeated_headers:
                        actions.append(
                            CleaningAction(
                                action="remove_repeated_doc_header",
                                pattern="doc_repeated_header",
                                matched_text=ln.strip(),
                                confidence="HIGH_CONFIDENCE",
                                reason="Document-level repeated page header",
                            )
                        )
                        start_idx += 1
                    else:
                        break
                lines = lines[start_idx:]

                # Strip contiguous repeated footers from bottom
                end_idx = len(lines)
                removed_bottom = 0
                while end_idx > 0 and removed_bottom < 4:
                    ln = lines[end_idx - 1]
                    if not ln.strip():
                        end_idx -= 1
                        continue
                    norm = DocumentArtifactProfile._norm_line(ln)
                    if norm in self.doc_profile.repeated_footers:
                        actions.append(
                            CleaningAction(
                                action="remove_repeated_doc_footer",
                                pattern="doc_repeated_footer",
                                matched_text=ln.strip(),
                                confidence="HIGH_CONFIDENCE",
                                reason="Document-level repeated page footer",
                            )
                        )
                        end_idx -= 1
                        removed_bottom += 1
                    else:
                        break
                lines = lines[:end_idx]

            kept_lines: List[str] = []
            for idx, ln in enumerate(lines):
                is_footer_zone = idx >= max(0, len(lines) - 3)
                # Repeated scan date appearing in footer zone
                if (is_footer_zone or content_kind != "page") and self.doc_profile.repeated_timestamps:
                    for ts in self.doc_profile.repeated_timestamps:
                        if ts in ln and re.search(rf"{re.escape(ts)}\s*(?:\||$)", ln):
                            actions.append(
                                CleaningAction(
                                    action="remove_repeated_doc_date",
                                    pattern="doc_repeated_date",
                                    matched_text=ts,
                                    confidence="HIGH_CONFIDENCE",
                                    reason="Document-level repeated scan date metadata",
                                )
                            )
                            ln = ln.replace(ts, " ")
                kept_lines.append(ln)
            txt = "\n".join(kept_lines)

        # 8. Standalone separator lines (HIGH_CONFIDENCE)
        for m in _SEPARATOR_LINE_RE.finditer(txt):
            actions.append(
                CleaningAction(
                    action="remove_separator_line",
                    pattern="separator_line",
                    matched_text=m.group(0).strip(),
                    confidence="HIGH_CONFIDENCE",
                    reason="Standalone OCR separator/border noise line",
                )
            )
        txt = _SEPARATOR_LINE_RE.sub("", txt)

        # 9. Trailing / leading / double pipe OCR border artefacts (preserving math |x| and {x | ...})
        txt = self._strip_trailing_pipes_safely(txt, actions)

        # 10. Duplicate consecutive question numbers ("1. 1. ")
        m_dup = _DUP_QNUM_RE.match(txt)
        if m_dup:
            actions.append(
                CleaningAction(
                    action="deduplicate_question_number",
                    pattern="duplicate_qnum",
                    matched_text=m_dup.group(0).strip(),
                    confidence="HIGH_CONFIDENCE",
                    reason="Duplicate consecutive question number prefix",
                )
            )
            txt = _DUP_QNUM_RE.sub(r"\1 ", txt)

        # 10b. Remove OCR-generated image placeholders like "[image](image)" or "![image](image)"
        for m_img in _IMAGE_PLACEHOLDER_RE.finditer(txt):
            actions.append(
                CleaningAction(
                    action="remove_image_placeholder",
                    pattern="ocr_image_placeholder",
                    matched_text=m_img.group(0).strip(),
                    confidence="HIGH_CONFIDENCE",
                    reason="OCR-generated image placeholder removed from academic text",
                )
            )
        txt = _IMAGE_PLACEHOLDER_RE.sub(" ", txt)

        # Normalize whitespace cleanly per line without altering words/symbols
        clean_lines: List[str] = []
        blank_run = 0
        for ln in txt.split("\n"):
            s = re.sub(r"[ \t]{2,}", " ", ln).strip()
            if not s:
                blank_run += 1
                if blank_run <= 1 and clean_lines:
                    clean_lines.append("")
            else:
                blank_run = 0
                clean_lines.append(s)
        cleaned = "\n".join(clean_lines).strip()

        # 11. Audit legitimate academic dates & genuine diagram references explicitly preserved
        preserved_dates = sorted(set(m.group(0).strip() for m in _ACADEMIC_DATE_RE.finditer(cleaned)))
        diagram_refs = sorted(set(m.group(0).strip() for m in _DIAGRAM_REF_RE.finditer(cleaned)))

        # 12. Flag MEDIUM / LOW confidence issues without deleting text
        review_status = "CLEAN"
        if _REPLACEMENT_OR_PUA_RE.search(cleaned):
            review_status = "NEEDS_REVIEW"
            actions.append(
                CleaningAction(
                    action="flag_replacement_glyph",
                    pattern="ufffd_or_pua",
                    matched_text="U+FFFD / Private Use glyph",
                    confidence="MEDIUM_CONFIDENCE",
                    reason="Corrupted Unicode replacement or Private Use glyph preserved for review",
                    applied=False,
                )
            )
        if _MOJIBAKE_RE.search(cleaned):
            review_status = "NEEDS_REVIEW"
            actions.append(
                CleaningAction(
                    action="flag_mojibake_artefact",
                    pattern="legacy_mojibake",
                    matched_text=_MOJIBAKE_RE.search(cleaned).group(0),
                    confidence="MEDIUM_CONFIDENCE",
                    reason="Legacy font/mojibake artefact preserved for review",
                    applied=False,
                )
            )

        # Check for ambiguous standalone DD/MM/YYYY dates at the very end of non-Social-Science questions
        if subject != "Social Science":
            for m_sd in _STANDALONE_DATE_RE.finditer(cleaned):
                # Only flag if near the end of the text and not preceded by academic date words
                if m_sd.end() >= len(cleaned) - 6:
                    review_status = "NEEDS_REVIEW"
                    actions.append(
                        CleaningAction(
                            action="flag_ambiguous_trailing_date",
                            pattern="standalone_trailing_date",
                            matched_text=m_sd.group(0),
                            confidence="MEDIUM_CONFIDENCE",
                            reason="Standalone trailing date preserved (ambiguous whether scan metadata or academic)",
                            applied=False,
                        )
                    )

        applied_actions = [a for a in actions if a.applied]
        unapplied_actions = [a for a in actions if not a.applied]
        if unapplied_actions:
            overall_conf = "MEDIUM_CONFIDENCE"
        elif applied_actions:
            overall_conf = "HIGH_CONFIDENCE"
        else:
            overall_conf = "UNCHANGED"

        return CleaningResult(
            raw_ocr_text=raw,
            cleaned_text=cleaned,
            display_text=cleaned,
            cleaning_actions=[asdict(a) for a in actions],
            cleaning_confidence=overall_conf,
            review_status=review_status,
            source_document=source_document,
            source_page=source_page,
            preserved_dates=preserved_dates,
            diagram_references=diagram_refs,
        )


def clean_academic_text(
    raw_text: str,
    *,
    source_document: str = "",
    source_page: Optional[int] = None,
    subject: str = "",
    medium: str = "",
    content_kind: str = "question",
    doc_profile: Optional[DocumentArtifactProfile] = None,
) -> CleaningResult:
    """Convenience wrapper for single-call centralized OCR artefact cleaning."""
    cleaner = OCRArtifactCleaner(doc_profile=doc_profile)
    return cleaner.clean(
        raw_text,
        source_document=source_document,
        source_page=source_page,
        subject=subject,
        medium=medium,
        content_kind=content_kind,
    )


def clean_question_and_options(
    question_text: str,
    options: Optional[Sequence[str]] = None,
    *,
    source_document: str = "",
    source_page: Optional[int] = None,
    subject: str = "",
    medium: str = "",
    doc_profile: Optional[DocumentArtifactProfile] = None,
) -> Tuple[CleaningResult, List[CleaningResult]]:
    """Clean a question and all of its answer options using the centralized cleaner."""
    cleaner = OCRArtifactCleaner(doc_profile=doc_profile)
    q_res = cleaner.clean(
        question_text,
        source_document=source_document,
        source_page=source_page,
        subject=subject,
        medium=medium,
        content_kind="question",
    )
    opt_results = [
        cleaner.clean(
            str(opt),
            source_document=source_document,
            source_page=source_page,
            subject=subject,
            medium=medium,
            content_kind="option",
        )
        for opt in (options or [])
    ]
    return q_res, opt_results
