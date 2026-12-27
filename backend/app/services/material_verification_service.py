"""
AI-Powered Study Material Verification Service.

Verifies that an uploaded academic document actually corresponds to the subject /
unit / topic the student selected, BEFORE it is persisted and used by Smart
Summaries, Flashcards, and Quizzes.

Pipeline (each stage is a small, independently testable unit):
  1. extract_document      -> reuses DocumentParserService (pypdf / docx / pptx / OCR)
  2. analyze_filename      -> supporting signal only (never decisive)
  3. analyze_content       -> deterministic unit / heading / subject evidence from text
  4. classify_with_ai      -> Gemini JSON classification, validated with Pydantic and
                              grounded against the extracted text (no invented units)
  5. decide                -> combines evidence into MATCH / MISMATCH / UNCERTAIN
"""
import hashlib
import logging
import re
import concurrent.futures
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import jwt
from pydantic import ValidationError

from app.core.config import settings
from app.schemas.material_verification import (
    AIClassification,
    ContentSignals,
    FilenameSignals,
    MaterialVerificationResult,
    VerificationStatus,
)
from app.services.document_parser import DocumentParserService

logger = logging.getLogger(__name__)

MIN_WORDS_FOR_VERIFICATION = 40
AI_TIMEOUT_SECONDS = 25
AI_CONTENT_CHAR_LIMIT = 12000
TOKEN_TTL_MINUTES = 60
TOKEN_PURPOSE = "material_verification"

_ROMAN = {"i": 1, "v": 5, "x": 10, "l": 50}
_UNIT_WORD = r"(?:unit|module)"
_NUM_TOKEN = r"(\d{1,2}|[ivxl]{1,6})"
_STOPWORDS = {"and", "of", "the", "in", "for", "to", "a", "an", "with", "on"}
_FULL_SYLLABUS_WORDS = ("complete", "syllabus", "all units", "all_units", "full notes", "entire", "units 1")


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def _roman_to_int(s: str) -> Optional[int]:
    s = s.lower()
    if not s or any(c not in _ROMAN for c in s):
        return None
    total, prev = 0, 0
    for ch in reversed(s):
        val = _ROMAN[ch]
        total = total - val if val < prev else total + val
        prev = max(prev, val)
    return total if 0 < total < 50 else None


def parse_unit_number(value: Optional[str]) -> Optional[int]:
    """'Unit 3', '3', 'unit-III', 'Module 2: Search' -> int; returns None if not parseable."""
    if value is None:
        return None
    v = str(value).strip().lower()
    if not v:
        return None
    m = re.search(rf"{_UNIT_WORD}\s*[-_:.]?\s*{_NUM_TOKEN}\b", v)
    token = m.group(1) if m else v.split()[0].strip(":.-")
    if token.isdigit():
        n = int(token)
        return n if 0 < n < 50 else None
    return _roman_to_int(token)


# Unicode-aware word/token patterns preserving Tamil (\u0B80-\u0BFF), English, and numbers.
_UNICODE_WORD_RE = re.compile(r"[A-Za-z\u0B80-\u0BFF]{2,}")
_UNICODE_TOKEN_RE = re.compile(r"[A-Za-z0-9\u0B80-\u0BFF]+")


def _subject_tokens(subject: str) -> Tuple[List[str], Optional[str]]:
    words = [w for w in _UNICODE_TOKEN_RE.findall((subject or "").lower()) if w not in _STOPWORDS]
    ascii_words = [w for w in words if w.isascii()]
    acronym = "".join(w[0] for w in ascii_words) if len(ascii_words) >= 2 else None
    return words, acronym


def file_sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


class MaterialVerificationService:
    # -----------------------------------------------------------------------
    # 1. EXTRACTION (reuses the existing document-processing pipeline)
    # -----------------------------------------------------------------------
    @staticmethod
    def extract_document(file_path: str, ext: str) -> Tuple[str, List[Dict[str, Any]], int, Optional[str]]:
        """Returns (text, headings, page_count, extraction_issue)."""
        try:
            text, headings, pages, _conf = DocumentParserService.extract_text_from_file(file_path, ext)
        except Exception as e:  # never log document contents, only the error class
            msg = str(e).lower()
            logger.info(f"[Verification] extraction failed ({type(e).__name__})")
            if "decrypt" in msg or "encrypt" in msg or "password" in msg:
                return "", [], 0, "password_protected"
            return "", [], 0, "corrupted_or_unreadable"

        clean = re.sub(r"--- (?:Page|Slide) \d+ ---", " ", text or "")
        words = len(_UNICODE_WORD_RE.findall(clean))
        issue = None
        if words == 0:
            issue = "scanned_or_image_only" if ext == "pdf" and pages > 0 else "empty_document"
        elif words < MIN_WORDS_FOR_VERIFICATION:
            issue = "scanned_or_image_only" if ext == "pdf" and words < pages * 5 else "insufficient_text"
        return text or "", headings or [], pages, issue

    # -----------------------------------------------------------------------
    # 2. FILENAME ANALYSIS (supporting signal only)
    # -----------------------------------------------------------------------
    @staticmethod
    def analyze_filename(file_name: str, subject_name: str) -> FilenameSignals:
        stem = re.sub(r"\.[a-z0-9]{2,5}$", "", file_name.lower())
        norm = re.sub(r"[_\-.()]+", " ", stem)
        units = set()
        for m in re.finditer(rf"\b(?:unit|module|u)\s*{_NUM_TOKEN}\b", norm):
            n = int(m.group(1)) if m.group(1).isdigit() else _roman_to_int(m.group(1))
            if n:
                units.add(n)
        chapters = {int(m.group(1)) for m in re.finditer(r"\b(?:chapter|ch)\s*(\d{1,2})\b", norm)}

        words, acronym = _subject_tokens(subject_name)
        tokens = set(_UNICODE_TOKEN_RE.findall(norm))
        subject_hint = bool(
            (words and all(w in tokens for w in words)) or (acronym and acronym in tokens)
        )
        full = any(w in norm for w in _FULL_SYLLABUS_WORDS)
        return FilenameSignals(
            units=sorted(units), chapters=sorted(chapters),
            subject_hint=subject_hint, is_full_syllabus_hint=full,
        )

    # -----------------------------------------------------------------------
    # 3. CONTENT ANALYSIS (deterministic evidence from the actual text)
    # -----------------------------------------------------------------------
    @staticmethod
    def analyze_content(text: str, headings: List[Dict[str, Any]], subject_name: str,
                        extraction_issue: Optional[str]) -> ContentSignals:
        clean = re.sub(r"--- (?:Page|Slide) \d+ ---", " ", text or "")
        word_count = len(_UNICODE_WORD_RE.findall(clean))

        # Unit declarations must appear at the START of a line (a heading), so passing
        # references such as "as discussed in Unit 2" are not counted as evidence.
        units = set()
        unit_line_re = re.compile(rf"^\s*{_UNIT_WORD}\s*[-–:.]?\s*{_NUM_TOKEN}\b", re.IGNORECASE)
        for line in clean.splitlines():
            m = unit_line_re.match(line)
            if m:
                tok = m.group(1)
                n = int(tok) if tok.isdigit() else _roman_to_int(tok)
                if n:
                    units.add(n)
        chapters = set()
        for line in clean.splitlines():
            m = re.match(r"^\s*chapter\s*[-–:.]?\s*(\d{1,2})\b", line, re.IGNORECASE)
            if m:
                chapters.add(int(m.group(1)))

        subject_mentioned = None
        if word_count:
            words, acronym = _subject_tokens(subject_name)
            low = clean.lower()
            phrase_hit = subject_name.lower() in low
            acro_hit = bool(acronym and re.search(rf"\b{re.escape(acronym)}\b", low))
            subject_mentioned = phrase_hit or acro_hit

        heading_titles = [str(h.get("title", ""))[:90] for h in (headings or [])][:40]
        low_head = " ".join(heading_titles).lower() + " " + clean[:600].lower()
        is_full = len(units) >= 3 or any(w in low_head for w in ("syllabus", "all units", "complete notes"))

        return ContentSignals(
            word_count=word_count, units=sorted(units), chapters=sorted(chapters),
            headings=heading_titles, subject_mentioned=subject_mentioned,
            is_full_syllabus=is_full, extraction_issue=extraction_issue,
        )

    # -----------------------------------------------------------------------
    # 4. AI CLASSIFICATION (existing Gemini integration, JSON + Pydantic)
    # -----------------------------------------------------------------------
    SYSTEM_INSTRUCTION = (
        "You are an academic document classifier for a university study platform. "
        "You determine which subject and unit an uploaded study document covers, based ONLY on "
        "the extracted document text supplied. Never guess a unit number from general syllabus "
        "knowledge: report a unit only if the text explicitly labels it (e.g. a heading 'UNIT III'). "
        "For every unit you report, quote the exact supporting line from the text in unit_evidence. "
        "If evidence is insufficient, set evidence_sufficient=false. Return strictly valid JSON."
    )

    @classmethod
    def _build_prompt(cls, subject: str, unit: Optional[str], topic: Optional[str],
                      file_name: str, text: str, headings: List[str]) -> str:
        excerpt = re.sub(r"\n{3,}", "\n\n", text)[:AI_CONTENT_CHAR_LIMIT]
        return (
            f"STUDENT SELECTION\n- Subject: {subject}\n- Unit: {unit or 'not specified'}\n"
            f"- Topic: {topic or 'not specified'}\n- Uploaded filename: {file_name}\n"
            "(The filename is only a hint and may be wrong.)\n\n"
            f"DETECTED HEADINGS\n{chr(10).join(headings[:40]) or '(none)'}\n\n"
            f"EXTRACTED DOCUMENT TEXT (may be truncated)\n<<<\n{excerpt}\n>>>\n\n"
            "Return a JSON object with exactly these keys:\n"
            '{"detected_subject": string|null, "subject_matches_selection": true|false|null, '
            '"detected_units": [int], "unit_evidence": [string], "detected_topics": [string], '
            '"evidence_sufficient": bool, "confidence": number 0-1, "explanation": string}\n'
            "detected_topics: up to 8 major academic topics actually covered in the text."
        )

    @classmethod
    def classify_with_ai(cls, subject: str, unit: Optional[str], topic: Optional[str],
                         file_name: str, text: str, headings: List[str]) -> Tuple[Optional[AIClassification], Optional[str]]:
        """Returns (classification, failure_reason). Bounded by a hard timeout."""
        from app.services.gemini_service import GeminiAIService

        if not GeminiAIService.get_client():
            return None, "ai_unavailable"
        prompt = cls._build_prompt(subject, unit, topic, file_name, text, headings)
        pool = concurrent.futures.ThreadPoolExecutor(max_workers=1)
        try:
            fut = pool.submit(GeminiAIService._call_gemini_json, prompt, cls.SYSTEM_INSTRUCTION, "LOW")
            raw = fut.result(timeout=AI_TIMEOUT_SECONDS)
        except concurrent.futures.TimeoutError:
            return None, "ai_timeout"
        except Exception as e:
            logger.warning(f"[Verification] AI classification error ({type(e).__name__})")
            return None, "ai_error"
        finally:
            pool.shutdown(wait=False, cancel_futures=True)

        if not isinstance(raw, dict):
            return None, "ai_invalid_response"
        try:
            ai = AIClassification(**raw)
        except ValidationError:
            return None, "ai_invalid_response"

        # Grounding check: keep an AI-reported unit only if one of its evidence quotes
        # actually occurs in the extracted text AND names that unit.
        norm_text = re.sub(r"\s+", " ", text.lower())
        grounded = []
        for n in ai.detected_units:
            for quote in ai.unit_evidence:
                q = re.sub(r"\s+", " ", (quote or "").lower()).strip()
                if len(q) >= 4 and q in norm_text and parse_unit_number(q) == n:
                    grounded.append(n)
                    break
        ai.detected_units = sorted(set(grounded))
        ai.detected_topics = [t.strip()[:80] for t in ai.detected_topics if t and t.strip()][:8]
        return ai, None

    # -----------------------------------------------------------------------
    # 5. DECISION LOGIC
    # -----------------------------------------------------------------------
    @staticmethod
    def decide(
        subject_name: str, selected_unit: Optional[str], selected_topic: Optional[str],
        file_name: str, fn: FilenameSignals, content: ContentSignals,
        ai: Optional[AIClassification], ai_failure: Optional[str], text: str,
    ) -> MaterialVerificationResult:
        sel_unit = parse_unit_number(selected_unit)
        sel_unit_label = f"Unit {sel_unit}" if sel_unit else (selected_unit or None)
        reasons: List[str] = []

        filename_match = (sel_unit in fn.units) if (sel_unit and fn.units) else None
        detected_topics = (ai.detected_topics if ai else []) or content.headings[:6]
        method = "ai+content" if ai else "content_heuristics"
        if ai_failure:
            reasons.append({
                "ai_unavailable": "AI classification is not configured; verified using document-content analysis only.",
                "ai_timeout": "AI classification timed out; verified using document-content analysis only.",
            }.get(ai_failure, "AI classification failed; verified using document-content analysis only."))

        def build(status, detected_units, detected_subject, content_match, conf, explanation):
            return MaterialVerificationResult(
                verification_status=status, selected_subject=subject_name,
                selected_unit=sel_unit_label, selected_topic=selected_topic or None,
                detected_subject=detected_subject,
                detected_unit=(", ".join(f"Unit {u}" for u in detected_units) if detected_units else None),
                detected_units=detected_units, detected_topics=detected_topics,
                filename_match=filename_match, content_match=content_match,
                covers_multiple_units=len(detected_units) > 1,
                confidence=round(conf, 2), explanation=explanation, reasons=reasons,
                analysis_method=method, file_name=file_name,
            )

        # (a) Extraction problems -> never claim verification.
        if content.extraction_issue:
            msg = {
                "scanned_or_image_only": "The document appears to be scanned or image-based; no readable text could be extracted with the PDF text extractor.",
                "password_protected": "The document is password-protected and could not be read.",
                "corrupted_or_unreadable": "The document appears to be corrupted or in an unreadable format.",
                "empty_document": "The document contains no extractable text.",
                "insufficient_text": "Too little text could be extracted to identify its subject or unit.",
            }[content.extraction_issue]
            reasons.append(msg)
            if fn.units:
                reasons.append(f"The filename suggests Unit {', '.join(map(str, fn.units))}, but filenames alone are not treated as proof.")
            return build(VerificationStatus.UNCERTAIN, [], None, None, 0.1,
                         "Unable to verify this document. " + msg)

        # (b) Subject evidence.
        detected_subject = (ai.detected_subject if ai and ai.detected_subject else None)
        ai_subject_mismatch = bool(ai and ai.evidence_sufficient and ai.subject_matches_selection is False)
        subject_supported = bool(
            (ai and ai.subject_matches_selection) or content.subject_mentioned or fn.subject_hint
        )
        if detected_subject is None and subject_supported:
            detected_subject = subject_name

        if ai_subject_mismatch:
            reasons.append(f"The content appears to cover {ai.detected_subject or 'a different subject'}, not {subject_name}.")
            return build(VerificationStatus.MISMATCH, ai.detected_units, ai.detected_subject, False,
                         min(0.9, 0.5 + ai.confidence * 0.4),
                         f"The uploaded document appears to belong to {ai.detected_subject or 'a different subject'} rather than {subject_name}.")

        # (c) Unit evidence = explicit unit headings in the text, plus AI units that
        #     passed the grounding check (both are content-based, never filename-based).
        units = sorted(set(content.units) | set(ai.detected_units if ai else []))

        if selected_topic:
            if selected_topic.lower() in text.lower():
                reasons.append(f"The selected topic '{selected_topic}' appears in the document.")
            else:
                reasons.append(f"The selected topic '{selected_topic}' was not found verbatim in the document.")

        if sel_unit is None:
            if subject_supported:
                return build(VerificationStatus.MATCH, units, detected_subject, True, 0.7,
                             f"The document content is consistent with {subject_name}. No unit was selected, so only the subject was verified.")
            reasons.append("The subject name was not found in the document content.")
            return build(VerificationStatus.UNCERTAIN, units, detected_subject, None, 0.3,
                         f"Could not confirm that this document covers {subject_name}.")

        if units:
            if fn.units and filename_match is False and sel_unit in units:
                reasons.append(f"The filename suggests Unit {', '.join(map(str, fn.units))}, but the content contains Unit {sel_unit}; the content was trusted.")
            if sel_unit in units:
                conf = 0.8 + (0.05 if filename_match else 0) + (0.05 if ai else 0)
                if len(units) > 1:
                    reasons.append(f"The document covers multiple units ({', '.join(f'Unit {u}' for u in units)}), including the selected Unit {sel_unit}.")
                    expl = f"The document covers {len(units)} units, including the selected Unit {sel_unit}. Only Unit {sel_unit} material is relevant to your selection."
                else:
                    expl = f"The document content explicitly covers Unit {sel_unit}, matching your selection."
                return build(VerificationStatus.MATCH, units, detected_subject, True, min(conf, 0.95), expl)

            if filename_match:
                reasons.append(f"The filename indicates Unit {sel_unit}, but the document content is labelled {', '.join(f'Unit {u}' for u in units)}.")
            conf = 0.8 + (0.05 if ai else 0) + (0.05 if filename_match is False else 0)
            return build(VerificationStatus.MISMATCH, units, detected_subject, False, min(conf, 0.92),
                         f"The uploaded document appears to contain {', '.join(f'Unit {u}' for u in units)} material, whereas Unit {sel_unit} was selected.")

        # (d) No explicit unit labels in the content.
        if fn.units:
            reasons.append(f"The filename suggests Unit {', '.join(map(str, fn.units))}, but the document content has no explicit unit labels to confirm it.")
        if content.is_full_syllabus or fn.is_full_syllabus_hint:
            reasons.append("The document looks like full-syllabus material without clearly labelled units.")
        reasons.append("No explicit unit heading (e.g. 'UNIT 3') was found in the extracted text.")
        return build(VerificationStatus.UNCERTAIN, [], detected_subject, None, 0.3,
                     f"The system could not confirm from the document content whether it covers Unit {sel_unit}.")

    # -----------------------------------------------------------------------
    # ORCHESTRATION
    # -----------------------------------------------------------------------
    @classmethod
    def verify(cls, file_path: str, ext: str, file_name: str, subject_name: str,
               selected_unit: Optional[str], selected_topic: Optional[str],
               use_ai: bool = True) -> MaterialVerificationResult:
        text, headings, _pages, issue = cls.extract_document(file_path, ext)
        fn = cls.analyze_filename(file_name, subject_name)
        content = cls.analyze_content(text, headings, subject_name, issue)

        ai, ai_failure = None, None
        if not issue and use_ai:
            ai, ai_failure = cls.classify_with_ai(subject_name, selected_unit, selected_topic,
                                                  file_name, text, content.headings)
        return cls.decide(subject_name, selected_unit, selected_topic, file_name,
                          fn, content, ai, ai_failure, text)

    # -----------------------------------------------------------------------
    # SIGNED VERIFICATION TOKEN (binds result to user + subject + exact file bytes)
    # -----------------------------------------------------------------------
    @staticmethod
    def issue_token(user_id: int, subject_id: int, sha256: str, result: MaterialVerificationResult) -> str:
        payload = {
            "purpose": TOKEN_PURPOSE, "uid": user_id, "sid": subject_id, "sha": sha256,
            "status": result.verification_status.value,
            "unit": result.selected_unit, "topic": result.selected_topic,
            "detected_unit": result.detected_unit,
            "exp": datetime.now(timezone.utc) + timedelta(minutes=TOKEN_TTL_MINUTES),
        }
        return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)

    @staticmethod
    def read_token(token: str, user_id: int, subject_id: int, sha256: str) -> Dict[str, Any]:
        """Raises ValueError if the token is invalid, expired, or does not match this upload."""
        try:
            data = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        except jwt.ExpiredSignatureError:
            raise ValueError("Verification expired. Please verify the document again.")
        except jwt.PyJWTError:
            raise ValueError("Invalid verification token.")
        if data.get("purpose") != TOKEN_PURPOSE or data.get("uid") != user_id or data.get("sid") != subject_id:
            raise ValueError("Verification token does not belong to this user or subject.")
        if data.get("sha") != sha256:
            raise ValueError("The uploaded file differs from the verified file. Please verify again.")
        return data

