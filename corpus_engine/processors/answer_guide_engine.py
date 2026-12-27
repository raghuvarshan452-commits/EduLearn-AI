"""
Phase 5 Priority 1: Answer Guide Intelligence Engine.
- Inspects all 8 answer guides in tn_class10_corpus.db using PyMuPDF (never modifies original PDFs).
- Strips tamilaruvi / download-pdf URL spam cleanly before parsing.
- Extracts structured Q&A items from digital English guides (Mathematics EM, Science EM, Social Science EM)
  while honestly classifying scanned & legacy-encoded guides (English Way to Success, Tamil guides) as OCR_REQUIRED.
- Matches extracted guide answers to the 2,363 book_back_questions using multi-stage exact + chapter-aware
  fuzzy/token matching, enforcing strict provenance:
    TEXTBOOK_VERIFIED | ANSWER_GUIDE_VERIFIED | AI_ENRICHED | NEEDS_REVIEW | ANSWER_UNAVAILABLE
"""
import hashlib
import re
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

import pymupdf as fitz

from processors.database import CorpusDatabase, utc_now_iso

# Strips repetitive website watermark spam lines injected into Sura & Way to Success PDFs
GUIDE_WATERMARK_RE = re.compile(
    r"(?:https?://|www\.|t\.me/|tamilaruvi|amilaru|milaruvi|kaninikkalvi|tnpsnote|kalvikadal|"
    r"padasalai|kalvisolai|new-revised-edition|download-p|2022-2023-downlo|"
    r"\d+(?:st|nd|rd|th)-\d+(?:st|nd|rd|th)|^http|^/t\s*me|^//t\.me|^amil|^/t$|^/tami)",
    re.IGNORECASE,
)

# Running Sura Guide header detection (captures chapter/unit context)
SURA_CHAPTER_RE = re.compile(
    r"(?:Chapter\s+\d+\s*[➠:\-–]?\s*[^\n]+|Unit\s*[\-–]?\s*\d+\s*[\-–:]?\s*[^\n]*|"
    r"(?:PHYSICS|CHEMISTRY|BIOLOGY|HISTORY|GEOGRAPHY|CIVICS|ECONOMICS)\s+Unit\s*\d+[^\n]*)",
    re.IGNORECASE,
)
SURA_RUNNING_HEADER_RE = re.compile(r"^Sura[’']s\s*➠.*$", re.IGNORECASE)
SECTION_HEADER_RE = re.compile(
    r"^(?:[IVX]+\.\s+[A-Za-z].{3,80}|EXERCISE\s+\d+\.\d+|PART\s*[\-–]\s*[IVX]+.*)$"
)

# Question start pattern: "1. Question text..." or "1.\nQuestion text..."
Q_NUM_INLINE_RE = re.compile(r"^(\d{1,3})\.\s+(.+)$")
Q_NUM_ALONE_RE = re.compile(r"^(\d{1,3})\.$")

# Answer markers used in Sura Guides
INLINE_BRACKET_ANS_RE = re.compile(r"\[Ans\.?\s*(.+?)\]", re.IGNORECASE)
ANS_START_RE = re.compile(r"^(?:Ans\.?|Answer\s*:?|Sol\.?|Solution\s*:?|Given\b|Proof\s*:?)\s*(.*)$", re.IGNORECASE)

# Completeness / diagram indicators
DIAGRAM_REF_RE = re.compile(r"\b(?:diagram|figure|fig\.|graph|arrow\s+diagram|neat\s+label|sketch|map)\b", re.IGNORECASE)
MATH_STEP_RE = re.compile(r"(?:=|⇒|∴|Given|To\s+find|Solution|Sol\.|Step)", re.IGNORECASE)

_STOPWORDS = {
    "the", "and", "for", "that", "this", "with", "from", "are", "was", "were", "what",
    "which", "when", "where", "how", "why", "into", "your", "have", "has", "been",
    "following", "choose", "correct", "answer", "write", "explain", "briefly", "give",
    "state", "define", "find", "show", "prove", "using", "about", "between", "called",
}


_FAST_SKIP_SUBSTRS = (
    "tamilaruvi", "amilaru", "milaruvi", "2022-2023-downlo", "download-p",
    "new-revised-edition", "1st-2nd-3rd", "7th-8th-9th", "http://", "https://",
    "www.", "t.me/", "kaninikkalvi", "tnpsnote",
)


def strip_guide_watermarks(raw_text: str) -> str:
    kept: List[str] = []
    for ln in (raw_text or "").splitlines():
        low = ln.lower()
        if any(sub in low for sub in _FAST_SKIP_SUBSTRS):
            continue
        s = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\u00ad]", "", ln).strip()
        if not s:
            continue
        if GUIDE_WATERMARK_RE.search(s):
            continue
        kept.append(s)
    return "\n".join(kept)


def normalize_question_text(text: str) -> str:
    if not text:
        return ""
    s = re.sub(r"[\x00-\x1f\u00ad]", " ", text.lower())
    # Remove MCQ option tails like "(a) ... (b) ..." or "a) ... b) ..." for cleaner stem comparison
    s = re.sub(r"\s*\(?[a-d]\)\s+.*", " ", s)
    # Remove exam tags like [Govt. MQP - 2019] or [PTA-1]
    s = re.sub(r"\[[^\]]{2,40}\]", " ", s)
    s = re.sub(r"[^a-z0-9\u0B80-\u0BFF\s]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def question_tokens(text: str) -> Set[str]:
    norm = normalize_question_text(text)
    return {w for w in norm.split() if len(w) >= 3 and w not in _STOPWORDS}


def normalize_hash(text: str) -> str:
    return hashlib.sha1(normalize_question_text(text).encode("utf-8")).hexdigest()[:16]


def detect_completeness(subject: str, answer_text: str) -> str:
    ans = (answer_text or "").strip()
    if not ans or len(ans) < 3:
        return "MISSING"
    if DIAGRAM_REF_RE.search(ans) and len(ans) < 120:
        return "REFERS_TO_DIAGRAM"
    if subject == "Mathematics":
        if len(ans) < 15:
            return "INCOMPLETE_SHORT"
        if not MATH_STEP_RE.search(ans) and len(ans) < 40:
            return "MATH_MISSING_STEPS"
    elif subject in ("Science", "Social Science"):
        # Short answers for MCQs/fill-in-blanks like "(b) Japan" are complete; check if truncated mid-sentence
        if len(ans) > 40 and ans.endswith((",", "and", "the", "of", "to", "in")):
            return "INCOMPLETE_TRUNCATED"
    return "COMPLETE"


def parse_sura_pages(
    pages_clean: List[Tuple[int, str]],
    subject: str,
) -> List[Dict[str, Any]]:
    """
    Parse structured (question_number, question_text, answer_text, chapter_heading, section_heading, page)
    items from cleaned Sura Guide pages (Mathematics EM, Science EM, Social Science EM).
    """
    items: List[Dict[str, Any]] = []
    current_chapter = "UNKNOWN"
    current_section = ""

    # Track ongoing multi-line Q&A across lines within each page
    cur_qnum: Optional[str] = None
    cur_q_lines: List[str] = []
    cur_a_lines: List[str] = []
    cur_page: int = 1
    in_answer = False

    def flush_current():
        nonlocal cur_qnum, cur_q_lines, cur_a_lines, in_answer
        if cur_qnum and cur_q_lines and cur_a_lines:
            q_text = re.sub(r"\s+", " ", " ".join(cur_q_lines)).strip()
            a_text = "\n".join(cur_a_lines).strip()
            # Filter out tiny noise artifacts
            if len(q_text) >= 10 and len(a_text) >= 2:
                # Cap runaway parses at reasonable length
                q_text = q_text[:1200]
                a_text = a_text[:3500]
                items.append({
                    "chapter_heading": current_chapter[:140],
                    "section_heading": current_section[:120] or None,
                    "question_number": cur_qnum,
                    "question_text": q_text,
                    "answer_text": a_text,
                    "source_page": cur_page,
                })
        cur_qnum = None
        cur_q_lines = []
        cur_a_lines = []
        in_answer = False

    for page_num, text in pages_clean:
        lines = text.splitlines()
        i = 0
        while i < len(lines):
            ln = lines[i].strip()
            i += 1
            if not ln:
                continue

            # Update chapter heading from Sura running header
            if SURA_RUNNING_HEADER_RE.match(ln):
                m_ch = SURA_CHAPTER_RE.search(ln)
                if m_ch:
                    current_chapter = m_ch.group(0).strip()
                continue

            m_ch_standalone = SURA_CHAPTER_RE.match(ln)
            if m_ch_standalone and len(ln) < 110 and not ln[0].isdigit():
                current_chapter = ln
                continue

            if SECTION_HEADER_RE.match(ln) and len(ln) < 100:
                flush_current()
                current_section = ln
                continue

            # Ignore bare page numbers
            if ln.isdigit() and int(ln) <= 600:
                continue

            # Check for inline bracket answer "[Ans. (b) Japan]"
            m_br = INLINE_BRACKET_ANS_RE.search(ln)
            if m_br and cur_qnum:
                before = ln[:m_br.start()].strip()
                if before and not in_answer:
                    cur_q_lines.append(before)
                cur_a_lines.append(m_br.group(1).strip())
                flush_current()
                continue

            # Check for explicit Answer / Solution start
            m_ans = ANS_START_RE.match(ln)
            if m_ans and cur_qnum:
                in_answer = True
                rest = m_ans.group(1).strip()
                if rest:
                    cur_a_lines.append(rest)
                continue

            # Check for new question number ("1. Text..." or standalone "1.")
            m_q_inline = Q_NUM_INLINE_RE.match(ln)
            m_q_alone = Q_NUM_ALONE_RE.match(ln)
            if m_q_inline or m_q_alone:
                q_num_cand = (m_q_inline or m_q_alone).group(1)
                # Avoid splitting on numbered answer steps like "1." inside an ongoing short answer unless clearly a new Q
                if in_answer and len(cur_a_lines) >= 1:
                    flush_current()
                elif cur_qnum and not in_answer:
                    # Previous question had no answer -> discard and start fresh
                    flush_current()

                cur_qnum = q_num_cand
                cur_page = page_num
                in_answer = False
                if m_q_inline:
                    first_q_line = m_q_inline.group(2).strip()
                    # Check if inline bracket answer is on the very same line
                    m_same = INLINE_BRACKET_ANS_RE.search(first_q_line)
                    if m_same:
                        cur_q_lines.append(first_q_line[:m_same.start()].strip())
                        cur_a_lines.append(m_same.group(1).strip())
                        flush_current()
                    else:
                        cur_q_lines.append(first_q_line)
                continue

            # Append to active question or answer
            if cur_qnum:
                if in_answer:
                    cur_a_lines.append(ln)
                else:
                    cur_q_lines.append(ln)

    flush_current()
    return items


class AnswerGuideEngine:
    """Phase 5 Priority 1: Extract all 8 answer guides and match answers to book-back questions."""

    def __init__(self, db: CorpusDatabase, dataset_root: Path):
        self.db = db
        self.dataset_root = Path(dataset_root)

    def _classify_guide_encoding(self, doc: fitz.Document, medium: str) -> Tuple[str, str, int]:
        """Inspect sample pages to distinguish digital English, legacy Tamil font, and scanned PDFs."""
        sample_indices = sorted({min(i, len(doc) - 1) for i in (4, 14, 29, 59, 99)})
        total_clean = 0
        tamil_unicode_chars = 0
        non_ascii_legacy = 0
        for idx in sample_indices:
            cleaned = strip_guide_watermarks(doc[idx].get_text("text"))
            total_clean += len(cleaned)
            tamil_unicode_chars += sum(1 for c in cleaned if "\u0B80" <= c <= "\u0BFF")
            non_ascii_legacy += sum(1 for c in cleaned if ord(c) > 127 and not ("\u0B80" <= c <= "\u0BFF"))

        avg_clean = total_clean // max(1, len(sample_indices))
        if avg_clean < 60:
            return "SCANNED_IMAGE_ONLY", "OCR_REQUIRED", avg_clean
        if medium == "Tamil" and tamil_unicode_chars < 30:
            return "LEGACY_TAMIL_NON_UNICODE", "OCR_REQUIRED", avg_clean
        return "DIGITAL_UNICODE", "EXTRACTABLE", avg_clean

    def extract_all_guides(self) -> Dict[str, Any]:
        """Inspect and extract all 8 Priority-2 answer guides into SQLite."""
        now = utc_now_iso()
        summary: Dict[str, Any] = {"guides_inspected": 0, "guides_extracted": 0, "guides_ocr_required": 0, "total_answers_extracted": 0, "guides": []}

        with self.db.connect() as conn:
            guide_rows = conn.execute(
                "SELECT doc_id, subject, medium, file_name, relative_path, textbook_edition, publisher_or_source "
                "FROM documents WHERE priority_tier = 2 ORDER BY subject, medium"
            ).fetchall()

        for g in guide_rows:
            summary["guides_inspected"] += 1
            pdf_path = self.dataset_root / g["relative_path"]
            if not pdf_path.exists():
                continue

            publisher = "Sura" if "sura" in g["file_name"].lower() else (
                "Way to Success" if "way to success" in g["file_name"].lower() else (
                    "Surya" if "surya" in g["file_name"].lower() else g["publisher_or_source"]
                )
            )
            yr_m = re.search(r"(20\d{2}\s*[-–]\s*20\d{2}|20\d{2})", g["file_name"])
            edition_year = yr_m.group(1) if yr_m else "UNKNOWN"

            with fitz.open(str(pdf_path)) as doc:
                n_pages = len(doc)
                enc_type, status_hint, avg_clean = self._classify_guide_encoding(doc, g["medium"])

                extracted_items: List[Dict[str, Any]] = []
                if status_hint == "EXTRACTABLE":
                    pages_clean: List[Tuple[int, str]] = []
                    for p_idx in range(n_pages):
                        cleaned = strip_guide_watermarks(doc[p_idx].get_text("text"))
                        if len(cleaned) >= 40:
                            pages_clean.append((p_idx + 1, cleaned))
                    extracted_items = parse_sura_pages(pages_clean, g["subject"])
                    extraction_status = "EXTRACTED"
                    extraction_method = "pymupdf_sura_parser"
                    notes = f"Cleaned {len(pages_clean)}/{n_pages} digital pages (avg {avg_clean} chars/sample page after watermark removal)."
                    summary["guides_extracted"] += 1
                else:
                    extraction_status = "OCR_REQUIRED"
                    extraction_method = "pymupdf_inspection_only"
                    notes = (
                        f"Encoding={enc_type} (avg {avg_clean} clean chars/sample page). "
                        "Requires OCR or verified legacy-font decoder before answer extraction."
                    )
                    summary["guides_ocr_required"] += 1

            # Store guide record & extracted answers atomically
            with self.db.connect() as conn:
                conn.execute(
                    """
                    INSERT INTO answer_guide_documents (
                        doc_id, subject, medium, guide_title, publisher, edition_year,
                        relative_path, num_pages, encoding_type, extraction_method,
                        extraction_status, answers_extracted_count, notes, processed_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(doc_id) DO UPDATE SET
                        num_pages = excluded.num_pages,
                        encoding_type = excluded.encoding_type,
                        extraction_method = excluded.extraction_method,
                        extraction_status = excluded.extraction_status,
                        answers_extracted_count = excluded.answers_extracted_count,
                        notes = excluded.notes,
                        processed_at = excluded.processed_at
                    """,
                    (
                        g["doc_id"], g["subject"], g["medium"], g["file_name"], publisher, edition_year,
                        g["relative_path"], n_pages, enc_type, extraction_method,
                        extraction_status, len(extracted_items), notes, now,
                    ),
                )
                guide_id = conn.execute(
                    "SELECT guide_id FROM answer_guide_documents WHERE doc_id = ?", (g["doc_id"],)
                ).fetchone()["guide_id"]

                # Clear previous extracted answers for idempotent re-runs
                conn.execute("DELETE FROM extracted_guide_answers WHERE guide_id = ?", (guide_id,))

                seen_hashes: Set[str] = set()
                for idx, item in enumerate(extracted_items):
                    q_hash = normalize_hash(item["question_text"])
                    is_dup = 1 if q_hash in seen_hashes else 0
                    seen_hashes.add(q_hash)
                    comp_flag = detect_completeness(g["subject"], item["answer_text"])
                    ga_id = f"GA_{g['doc_id']}_{item['source_page']}_{idx}"
                    conn.execute(
                        """
                        INSERT INTO extracted_guide_answers (
                            guide_answer_id, guide_id, doc_id, subject, medium, guide_title,
                            edition_year, chapter_heading, section_heading, question_number,
                            question_text, answer_text, explanation_text, marks,
                            source_document, source_page, extraction_method,
                            completeness_flag, is_duplicate, normalized_q_hash,
                            verification_status, created_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            ga_id, guide_id, g["doc_id"], g["subject"], g["medium"], g["file_name"],
                            edition_year, item["chapter_heading"], item["section_heading"], item["question_number"],
                            item["question_text"], item["answer_text"], None, None,
                            g["relative_path"], item["source_page"], extraction_method,
                            comp_flag, is_dup, q_hash, "AUTO_EXTRACTED", now,
                        ),
                    )

            summary["total_answers_extracted"] += len(extracted_items)
            summary["guides"].append({
                "doc_id": g["doc_id"],
                "subject": g["subject"],
                "medium": g["medium"],
                "guide_title": g["file_name"],
                "pages": n_pages,
                "encoding_type": enc_type,
                "status": extraction_status,
                "answers_extracted": len(extracted_items),
            })

        return summary

    def match_answers_to_book_back(self) -> Dict[str, Any]:
        """
        Match extracted guide answers to all 2,363 book_back_questions.
        Uses exact normalized match, chapter-constrained fuzzy match, and token-Jaccard + SequenceMatcher.
        Never matches solely on question number.
        """
        now = utc_now_iso()
        stats = {
            "total_book_back": 0,
            "exact_matches": 0,
            "fuzzy_verified_matches": 0,
            "uncertain_needs_review": 0,
            "answer_unavailable": 0,
            "by_subject": {},
        }

        with self.db.connect() as conn:
            bb_rows = conn.execute(
                "SELECT question_id, subject, medium, chapter_id, chapter_title, question_number, question_text "
                "FROM book_back_questions ORDER BY subject, chapter_id, question_id"
            ).fetchall()

            ga_rows = conn.execute(
                "SELECT guide_answer_id, subject, medium, chapter_heading, question_number, question_text, "
                "answer_text, source_document, source_page, completeness_flag "
                "FROM extracted_guide_answers WHERE is_duplicate = 0"
            ).fetchall()

        # Index guide answers by (subject, medium) for fast, chapter-safe matching
        ga_by_sm: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
        ga_by_hash: Dict[Tuple[str, str, str], Dict[str, Any]] = {}

        for r in ga_rows:
            d = dict(r)
            norm_q = normalize_question_text(d["question_text"])
            d["_norm"] = norm_q
            d["_toks"] = question_tokens(d["question_text"])
            d["_ch_toks"] = question_tokens(d["chapter_heading"])
            key_sm = (d["subject"], d["medium"])
            ga_by_sm.setdefault(key_sm, []).append(d)
            if len(norm_q) >= 12:
                ga_by_hash.setdefault((d["subject"], d["medium"], norm_q), d)

        match_records: List[Tuple] = []
        bb_updates: List[Tuple] = []

        for bb in bb_rows:
            stats["total_book_back"] += 1
            subj = bb["subject"]
            med = bb["medium"]
            subj_stat = stats["by_subject"].setdefault(
                subj, {"total": 0, "exact": 0, "fuzzy_verified": 0, "needs_review": 0, "unavailable": 0}
            )
            subj_stat["total"] += 1

            bb_norm = normalize_question_text(bb["question_text"])
            bb_toks = question_tokens(bb["question_text"])
            bb_ch_toks = question_tokens(bb["chapter_title"])
            candidates = ga_by_sm.get((subj, med), [])

            matched_ga: Optional[Dict[str, Any]] = None
            match_method = "NONE"
            best_score = 0.0

            # 1. Exact normalized text match
            if len(bb_norm) >= 12 and (subj, med, bb_norm) in ga_by_hash:
                matched_ga = ga_by_hash[(subj, med, bb_norm)]
                match_method = "EXACT_NORMALIZED"
                best_score = 1.0
            elif candidates and len(bb_toks) >= 2:
                # 2. Pre-filter candidates sharing >= 2 content tokens (fast inverted-like filter)
                best_cand = None
                for ga in candidates:
                    ga_toks = ga["_toks"]
                    if not ga_toks:
                        continue
                    shared = len(bb_toks & ga_toks)
                    if shared < 2:
                        continue
                    # Token Jaccard + SequenceMatcher blend
                    union_n = len(bb_toks | ga_toks)
                    jacc = shared / union_n if union_n else 0.0
                    # Quick upper-bound check before expensive SequenceMatcher
                    if jacc < 0.25:
                        continue
                    seq = SequenceMatcher(None, bb_norm[:220], ga["_norm"][:220]).ratio()
                    score = 0.55 * jacc + 0.45 * seq

                    # Small chapter-consistency bonus (never sole criterion)
                    ch_overlap = bool(bb_ch_toks and ga["_ch_toks"] and (bb_ch_toks & ga["_ch_toks"]))
                    if ch_overlap:
                        score = min(1.0, score + 0.06)
                        if bb["question_number"] and ga["question_number"] == bb["question_number"]:
                            score = min(1.0, score + 0.04)

                    if score > best_score:
                        best_score = score
                        best_cand = (ga, ch_overlap)

                if best_cand:
                    cand_ga, ch_overlap = best_cand
                    if best_score >= 0.72:
                        matched_ga = cand_ga
                        match_method = "CHAPTER_FUZZY" if ch_overlap else "FUZZY_HIGH"
                    elif best_score >= 0.55:
                        matched_ga = cand_ga
                        match_method = "UNCERTAIN_REVIEW"

            # Assign strict Phase 5 provenance
            if matched_ga and match_method == "EXACT_NORMALIZED":
                prov = "ANSWER_GUIDE_VERIFIED"
                review_flag = 0
                comp_status = matched_ga["completeness_flag"]
                stats["exact_matches"] += 1
                subj_stat["exact"] += 1
                notes = f"Exact normalized match to {matched_ga['source_document']} p.{matched_ga['source_page']}."
            elif matched_ga and match_method in ("CHAPTER_FUZZY", "FUZZY_HIGH"):
                prov = "ANSWER_GUIDE_VERIFIED"
                review_flag = 0
                comp_status = matched_ga["completeness_flag"]
                stats["fuzzy_verified_matches"] += 1
                subj_stat["fuzzy_verified"] += 1
                notes = f"{match_method} match (score={best_score:.2f}) to {matched_ga['source_document']} p.{matched_ga['source_page']}."
            elif matched_ga and match_method == "UNCERTAIN_REVIEW":
                prov = "NEEDS_REVIEW"
                review_flag = 1
                comp_status = matched_ga["completeness_flag"]
                stats["uncertain_needs_review"] += 1
                subj_stat["needs_review"] += 1
                notes = f"Uncertain fuzzy match (score={best_score:.2f}); requires human verification before marking verified."
            else:
                prov = "ANSWER_UNAVAILABLE"
                review_flag = 0
                comp_status = "MISSING"
                stats["answer_unavailable"] += 1
                subj_stat["unavailable"] += 1
                notes = "No digital answer-guide match found."

            match_records.append((
                bb["question_id"],
                matched_ga["guide_answer_id"] if matched_ga else None,
                subj,
                med,
                bb["chapter_id"],
                match_method,
                round(best_score, 3),
                prov,
                comp_status,
                review_flag,
                matched_ga["source_document"] if matched_ga else None,
                matched_ga["source_page"] if matched_ga else None,
                notes,
                now,
            ))

            # Update book_back_questions with matched answer & strict provenance
            ans_text = matched_ga["answer_text"] if matched_ga else None
            bb_updates.append((
                ans_text,
                notes if matched_ga else None,
                prov,
                matched_ga["source_document"] if matched_ga else None,
                matched_ga["source_page"] if matched_ga else None,
                round(best_score, 3),
                "AUTO_EXTRACTED" if prov == "ANSWER_GUIDE_VERIFIED" else ("NEEDS_REVIEW" if prov == "NEEDS_REVIEW" else "PENDING"),
                bb["question_id"],
            ))

        with self.db.connect() as conn:
            conn.executemany(
                """
                INSERT INTO question_answer_matches (
                    question_id, guide_answer_id, subject, medium, chapter_id,
                    match_method, match_score, answer_provenance, completeness_status,
                    review_flag, source_guide_document, source_guide_page, notes, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(question_id) DO UPDATE SET
                    guide_answer_id = excluded.guide_answer_id,
                    match_method = excluded.match_method,
                    match_score = excluded.match_score,
                    answer_provenance = excluded.answer_provenance,
                    completeness_status = excluded.completeness_status,
                    review_flag = excluded.review_flag,
                    source_guide_document = excluded.source_guide_document,
                    source_guide_page = excluded.source_guide_page,
                    notes = excluded.notes,
                    created_at = excluded.created_at
                """,
                match_records,
            )
            conn.executemany(
                """
                UPDATE book_back_questions SET
                    correct_answer = ?,
                    answer_explanation = ?,
                    answer_provenance = ?,
                    answer_source_document = ?,
                    answer_source_page = ?,
                    answer_confidence = ?,
                    verification_status = ?
                WHERE question_id = ?
                """,
                bb_updates,
            )

        return stats
