"""
Structured Question Extractor for TN Class 10 / SSLC Examination Papers & Textbooks.
Strict zero-fabrication policy:
- Never invents chapters, topics, marks, or answers (leaves null / UNKNOWN when absent).
- Preserves source_document, source_page, extraction_method, confidence, verification_status.
- Supports English, Tamil Unicode, and Bilingual TN DGE Public Exam papers.
"""
import hashlib
import re
from typing import Any, Dict, List, Optional

from deduplication.deduplicator import question_text_hash

# Section marks pattern: e.g. "14 × 1 = 14", "10 x 2 = 20", "10x5=50", "2 × 8 = 16"
SECTION_MARKS_RE = re.compile(r"(\d{1,2})\s*[×xX*]\s*(\d{1,2})\s*=\s*(\d{1,3})")
MARKS_IN_NOTE_RE = re.compile(r"\b(?:each\s+question\s+carries|carries)\s+(\d{1,2})\s+marks?\b", re.IGNORECASE)

# Question start patterns:
# 1. Inline: "1. Find the value..." or "14) ..."
Q_INLINE_RE = re.compile(r"^\s*(\d{1,2})\s*[\.\)]\s+(.+)$")
# 2. Standalone number on its own line (standard PyMuPDF layout for TN DGE Public Exam PDFs): "1."
Q_STANDALONE_RE = re.compile(r"^\s*(\d{1,2})\s*\.\s*$")

# Boilerplate/header/footer lines to skip in TN DGE papers
SKIP_LINE_RE = re.compile(
    r"^(?:\[\s*Turn\s+over|Turn\s+over|No\.\s*of\s*Printed\s*Pages|Time\s+Allowed|Maximum\s+Marks|"
    r"Instructions\s*:|PART\s*[-–]|SECTION\s*[-–]|Note\s*:|\*\s*\*\s*\*|\d{4,6}\s*$|"
    r"Register\s+Number|Language\s*[—–-]|Part\s*[-–]\s*III|www\.|http|"
    r"TN\s+Kalvi\s+Online|Share\s+your\s+study\s+materials|Source:\s*DGE)",
    re.IGNORECASE,
)

# Standalone page number line (1-2 digits with no dot, e.g. "2" at top of page)
PAGE_NUM_ONLY_RE = re.compile(r"^\s*\d{1,2}\s*$")

# Legacy Tamil uppercase option prefixes like "(A) ...", "(B) ...", "(-D) ..." in bilingual papers
TAMIL_UPPER_OPT_RE = re.compile(r"^\s*\((?:A|B|C|-?D)\)\s*")


def _is_legacy_tamil_garbled_line(line: str) -> bool:
    """
    Detect legacy non-Unicode Tamil font lines (Vanavil/STMZH/Bamini) in bilingual TN DGE papers
    so they do not pollute clean English question text.
    """
    if not line:
        return False
    tamil = sum(1 for c in line if 0x0B80 <= ord(c) <= 0x0BFF)
    if tamil >= 3:
        return False  # Genuine Tamil Unicode
    non_ascii = sum(1 for c in line if ord(c) > 127 and c not in "×÷–—‘’“”°±≤≥≠²³√π")
    weird_sym = sum(1 for c in line if c in "õøö÷£¤¥¦§¨©ª«¬®¯°±µ¶·¸¹º»¼½¾¿ÀÁÂÃÄÅÆÇÈÉÊËÌÍÎÏÐÑÒÓÔÕÖØÙÚÛÜÝÞß")
    return non_ascii >= 3 or weird_sym >= 3


def _infer_question_type(q_text: str, marks: Optional[int]) -> Optional[str]:
    low = q_text.lower()
    if re.search(r"\([aA]\).+\([bB]\).+\([cC]\)", q_text, re.DOTALL) or re.search(r"\(அ\).+\(ஆ\)", q_text, re.DOTALL):
        return "multiple_choice"
    if "____" in q_text or "fill in the blank" in low or "கோடிட்ட இடங்களை" in q_text:
        return "fill_in_the_blanks"
    if "match the following" in low or "பொருத்துக" in q_text:
        return "match_the_following"
    if "assertion" in low and "reason" in low:
        return "assertion_reasoning"
    if any(k in low for k in ("draw a", "label the parts", "diagram", "outline map", "mark the following places", "sketch")):
        return "diagram_based"
    if any(k in low for k in ("find the value", "calculate", "solve", "prove that", "evaluate", "simplify", "construct a")):
        return "problem_solving"
    if marks == 1:
        return "very_short_answer"
    if marks == 2:
        return "short_answer"
    if marks is not None and marks >= 5:
        return "long_answer"
    return None


def _make_question_id(doc_id: int, page: int, q_num: str, idx: int) -> str:
    raw = f"{doc_id}:{page}:{q_num}:{idx}"
    return "Q_" + hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16].upper()


def extract_questions_from_exam_pages(
    doc_meta: Dict[str, Any],
    pages: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """
    Extract structured questions from a processed examination paper's pages.
    Skips OCR-required / garbled pages rather than emitting corrupted questions.
    """
    doc_id = doc_meta["doc_id"]
    source_doc = doc_meta["relative_path"]
    subject = doc_meta["subject"]
    medium = doc_meta["medium"]
    academic_year = doc_meta.get("academic_year")
    exam_year = doc_meta.get("exam_year")
    exam_type = doc_meta.get("exam_type", "UNKNOWN")
    syllabus_scope = doc_meta.get("syllabus_scope", "UNKNOWN")
    is_bilingual = medium == "Bilingual"

    current_marks: Optional[int] = None
    questions: List[Dict[str, Any]] = []
    active_q: Optional[Dict[str, Any]] = None

    def _flush_active():
        nonlocal active_q
        if not active_q:
            return
        text = re.sub(r"\s+", " ", " ".join(active_q["lines"])).strip()
        if len(text) >= 12:
            q_type = _infer_question_type(text, active_q["marks"])
            q_num = active_q["question_number"]
            q_id = _make_question_id(doc_id, active_q["source_page"], q_num, len(questions))
            # For bilingual papers with legacy Tamil, English side was extracted cleanly
            out_medium = "English" if (is_bilingual and not any(0x0B80 <= ord(c) <= 0x0BFF for c in text)) else medium
            questions.append({
                "question_id": q_id,
                "doc_id": doc_id,
                "source_document": source_doc,
                "source_page": active_q["source_page"],
                "subject": subject,
                "medium": out_medium,
                "chapter": None,  # Never guessed
                "topic": None,    # Never guessed
                "question_number": q_num,
                "question_text": text,
                "marks": active_q["marks"],
                "question_type": q_type,
                "academic_year": None if academic_year == "UNKNOWN" else academic_year,
                "exam_year": None if exam_year == "UNKNOWN" else exam_year,
                "exam_type": exam_type,
                "syllabus_scope": syllabus_scope,
                "extraction_method": active_q["extraction_method"],
                "confidence": active_q["confidence"],
                "verification_status": "PENDING",
                "normalized_hash": question_text_hash(text),
            })
        active_q = None

    for page in pages:
        if page.get("ocr_required"):
            continue
        cleaned = page.get("cleaned_text") or ""
        if not cleaned.strip():
            continue

        page_num = page["page_number"]
        page_method = page.get("extraction_method") or "pymupdf_digital"
        page_conf = float(page.get("confidence", 0.85))

        for raw_line in cleaned.splitlines():
            line = raw_line.strip()
            if not line:
                continue

            # Check for explicit section marks declaration (e.g., "14 × 1 = 14")
            m_sec = SECTION_MARKS_RE.search(line)
            if m_sec:
                cand_marks = int(m_sec.group(2))
                if 1 <= cand_marks <= 15:
                    _flush_active()
                    current_marks = cand_marks
                    continue

            m_note = MARKS_IN_NOTE_RE.search(line)
            if m_note:
                cand_marks = int(m_note.group(1))
                if 1 <= cand_marks <= 15:
                    current_marks = cand_marks
                    continue

            if SKIP_LINE_RE.match(line) or PAGE_NUM_ONLY_RE.match(line):
                if re.match(r"^(?:PART|SECTION)\s*[-–]", line, re.IGNORECASE):
                    _flush_active()
                continue

            if is_bilingual and (_is_legacy_tamil_garbled_line(line) or TAMIL_UPPER_OPT_RE.match(line)):
                # Do not mix garbled legacy Tamil font lines or Tamil-side (A)/(B)/(C)/(-D) options into clean English
                continue

            m_standalone = Q_STANDALONE_RE.match(line)
            if m_standalone:
                q_num = m_standalone.group(1)
                if 1 <= int(q_num) <= 60:
                    _flush_active()
                    active_q = {
                        "question_number": q_num,
                        "source_page": page_num,
                        "marks": current_marks,
                        "lines": [],
                        "extraction_method": page_method,
                        "confidence": page_conf,
                    }
                    continue

            m_q = Q_INLINE_RE.match(line)
            if m_q:
                q_num = m_q.group(1)
                q_body = m_q.group(2).strip()
                # Guard against false-positive numbered instruction lines ("1. Check the question paper...")
                if 1 <= int(q_num) <= 60 and not re.match(r"^(?:Check the question|Use Blue|Answer all|Blue or Black)", q_body, re.IGNORECASE):
                    if is_bilingual and _is_legacy_tamil_garbled_line(q_body):
                        continue
                    _flush_active()
                    active_q = {
                        "question_number": q_num,
                        "source_page": page_num,
                        "marks": current_marks,
                        "lines": [q_body],
                        "extraction_method": page_method,
                        "confidence": page_conf,
                    }
                    continue

            # Append continuation line (options, subparts, OR clause) to active question
            if active_q is not None and len(active_q["lines"]) < 24:
                active_q["lines"].append(line)

    _flush_active()
    return questions
