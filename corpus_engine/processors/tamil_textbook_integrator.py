"""
Tamil Medium Textbook Structure, Cleaning, and Book-Back Integration Pipeline.

Operates strictly on already-extracted OCR pages in `tamil_ocr_pages` (never reruns OCR,
never modifies PDFs, never deletes raw OCR outputs, never modifies English-medium records).

Capabilities:
  - Phase 2: Deterministic Tamil textbook chapter & topic extraction across all 4 subjects
             (Tamil, Mathematics TM, Science TM, Social Science TM).
  - Phase 3: Academic Tamil Unicode cleaning + corrupted glyph / formula hazard detection.
  - Phase 4: Additive, idempotent integration into `document_pages`, `textbook_chapters`,
             `textbook_topics`, and `documents`.
  - Phase 5: Textbook-faithful Tamil book-back question extraction with section-based type
             classification and non-destructive matching against Tamil `extracted_guide_answers`.
"""
import argparse
import hashlib
import json
import re
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

_CORPUS_ROOT = Path(__file__).resolve().parents[1]
if str(_CORPUS_ROOT) not in sys.path:
    sys.path.insert(0, str(_CORPUS_ROOT))

from ocr_cleaning.ocr_artifact_cleaner import (
    DocumentArtifactProfile,
    OCRArtifactCleaner,
    clean_academic_text,
)

DEFAULT_DB_PATH = (
    Path(__file__).resolve().parents[1] / "data" / "database" / "tn_class10_corpus.db"
)

TAMIL_CHAR_RE = re.compile(r"[\u0B80-\u0BFF]")
CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u00ad\u200c\u200d]")
INDD_LINE_RE = re.compile(r"^.*\.[Ii][Nn][Dd][Dd]\b.*$", re.MULTILINE)
DATETIME_LINE_RE = re.compile(
    r"^\s*(?:\d{1,2}[-/]\d{1,2}[-/]\d{2,4}\s+\d{1,2}:\d{2}(?::\d{2})?(?:\s*[AP]M)?)\s*$",
    re.IGNORECASE | re.MULTILINE,
)
WATERMARK_RE = re.compile(
    r"(?:www\.tntextbooks\.net|tnkalvi\.online|tamilaruvi|kaninikkalvi|tnpsnote|"
    r"www\.surabooks\.com|Share your study materials|Source:\s*DGE\s*TN|download-pdf|https?://\S+)",
    re.IGNORECASE,
)
NOISE_ONLY_LINE_RE = re.compile(r"^[\s|®©°•*_\-–—~`^\\/\[\]{}()<>:;,.\"'!@#$%&+=?]+$")
INDD_CAPTURE_RE = re.compile(r"([A-Za-z0-9_ \-]+?\.indd)\s+\d+", re.IGNORECASE)

# Tamil Book-Back section headers (ordered by specificity)
TAMIL_BB_SECTIONS: List[Tuple[re.Pattern, str]] = [
    (re.compile(r"(?:பலவுள்\s*தெரிக|சரியான\s*விடையைத்\s*தேர்|பொருத்தமான\s*விடையைத்\s*தேர்)"), "multiple_choice"),
    (re.compile(r"கோடிட்ட\s*இடங்களை\s*நிரப்பு"), "fill_in_the_blanks"),
    (re.compile(r"(?:சரியா\s*[?,\s]*தவறா|சரியா\s*அல்லது\s*தவறா|தவறெனில்\s*திருத்து)"), "true_or_false"),
    (re.compile(r"பொருத்துக"), "match_the_following"),
    (re.compile(r"(?:கூற்று\s*(?:மற்றும்|&)\s*காரணம்|சரியான\s*கூற்றைத்\s*தேர்)"), "assertion_reasoning"),
    (re.compile(r"(?:கணக்கீடுகள்|தீர்க்க|பயிற்சி\s*\d+\.\d+|அலகுப்\s*பயிற்சி)"), "mathematical_problem"),
    (re.compile(r"(?:நெடுவினா|விரிவாக\s*விடையளி|விரிவான\s*விடையளி|கட்டுரை\s*வினா)"), "long_answer"),
    (re.compile(r"(?:சிறுவினா|குறுவினா|சுருக்கமாக\s*விடையளி|ஓரிரு\s*வரிகளில்|காரணம்\s*கூறு|வேறுபடுத்து)"), "short_answer"),
]

TAMIL_EVAL_START_RE = re.compile(
    r"(?:^\s*மதிப்பீடு\s*$|பலவுள்\s*தெரிக|சரியான\s*விடையைத்\s*தேர்|"
    r"குறுவினா|சிறுவினா|நெடுவினா|பயிற்சி\s*\d+\.\d+|அலகுப்\s*பயிற்சி)"
)

TAMIL_Q_NUM_RE = re.compile(r"^\s*(\d{1,2})\s*[\.\)]\s+(.+)$")
TAMIL_OPT_RE = re.compile(r"(?:^|\s)\(?([அஆஇஈ]|a|b|c|d)\)\s*")


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def make_tm_id(prefix: str, key: str) -> str:
    return f"{prefix}_TM_" + hashlib.sha1(key.encode("utf-8")).hexdigest()[:12].upper()


def clean_tamil_academic_text(raw_text: str) -> Tuple[str, bool, List[str]]:
    """
    Phase 3: Clean OCR text via the centralized OCRArtifactCleaner while preserving valid
    Tamil Unicode, question numbering, paragraphs, and mathematical/scientific symbols.

    Returns: (cleaned_text, needs_review, issues)
    """
    if not raw_text:
        return "", True, ["empty_text"]

    res = clean_academic_text(raw_text, medium="Tamil", content_kind="page")
    cleaned = res.cleaned_text
    issues: List[str] = []
    if res.review_status == "NEEDS_REVIEW":
        issues.append("cleaner_flagged_review")

    tam_count = len(TAMIL_CHAR_RE.findall(cleaned))
    total_chars = len(re.sub(r"\s+", "", cleaned))
    if tam_count < 25 and total_chars < 40:
        issues.append("low_tamil_content")

    # Detect corrupted ASCII/glyph noise clusters (e.g. "ISqucsg", "wing rImgueee")
    gibberish_tokens = re.findall(r"\b[A-Za-z]{4,}[@£€¥§¶¤][A-Za-z]*\b|\b[bcdfghjklmnpqrstvwxzBCDFGHJKLMNPQRSTVWXZ]{5,}\b", cleaned)
    if len(gibberish_tokens) >= 4:
        issues.append("corrupted_glyph_sequence")

    return cleaned, len(issues) > 0, issues


def clean_heading_text(raw: str) -> str:
    """Clean leading/trailing OCR artefacts from a heading without rewriting Tamil words."""
    s = re.sub(r"[®©|[\]{}_~`]+", " ", raw or "")
    s = re.sub(r"\s+", " ", s).strip(" .-–—:,;")
    return s


# ---------------------------------------------------------------------------
# Phase 2: Canonical Chapter Boundary & Title Extractors (verified from OCR)
# ---------------------------------------------------------------------------

def _extract_indd_ranges(
    conn: sqlite3.Connection, doc_id: int
) -> List[Tuple[str, int, int]]:
    """Use intact ASCII InDesign footers in document_pages + tamil_ocr_pages to get exact PDF page ranges."""
    dp_rows = conn.execute(
        "SELECT page_number, raw_text FROM document_pages WHERE doc_id = ? ORDER BY page_number",
        (doc_id,),
    ).fetchall()
    ocr_map = {
        r["page_number"]: (r["cleaned_text"] or "")
        for r in conn.execute(
            "SELECT page_number, cleaned_text FROM tamil_ocr_pages WHERE doc_id = ? AND stage = 'textbook'",
            (doc_id,),
        ).fetchall()
    }
    by_indd: Dict[str, List[int]] = {}
    for r in dp_rows:
        p = int(r["page_number"])
        combined = (r["raw_text"] or "") + "\n" + ocr_map.get(p, "")
        for ln in combined.splitlines():
            m = INDD_CAPTURE_RE.search(ln)
            if m:
                fname = re.sub(r"\s+", " ", m.group(1)).strip()
                if len(fname) > 6:
                    if fname not in by_indd:
                        by_indd[fname] = [p, p]
                    else:
                        by_indd[fname][1] = p
                    break
    return sorted([(k, v[0], v[1]) for k, v in by_indd.items()], key=lambda x: x[1])


def _extract_title_from_opening_page(text: str, fallback: str) -> str:
    """Extract the chapter title lines appearing before 'கற்றல் நோக்கங்கள்' / 'கற்றலின் நோக்கங்கள்'."""
    lines = [clean_heading_text(ln) for ln in (text or "").splitlines()]
    lines = [ln for ln in lines if ln and len(TAMIL_CHAR_RE.findall(ln)) >= 3]
    title_parts: List[str] = []
    for ln in lines[:10]:
        if re.search(r"கற்ற(?:ல்|லின்)\s*நோக்க", ln):
            break
        if re.match(r"^(?:அலகு|இயல்|பாடம்|வரலாறு|புவியியல்|குடிமையியல்|பொருளியல்)\s*\d*$", ln):
            continue
        # Strip stray short Latin OCR noise tokens
        cleaned_ln = re.sub(r"\b[A-Za-z]{1,4}\b", "", ln).strip(" .-–—:,;")
        cleaned_ln = re.sub(r"\s+", " ", cleaned_ln)
        if len(TAMIL_CHAR_RE.findall(cleaned_ln)) >= 3 and len(cleaned_ln) <= 75:
            title_parts.append(cleaned_ln)
        if len(title_parts) >= 3:
            break
    candidate = " ".join(title_parts).strip()
    if len(TAMIL_CHAR_RE.findall(candidate)) >= 4 and len(candidate) <= 130:
        return candidate
    return fallback


def _extract_science_tm_chapters(
    conn: sqlite3.Connection, doc: Dict[str, Any], ocr_pages: Dict[int, Dict[str, Any]]
) -> List[Dict[str, Any]]:
    """Extract all 23 Science (Tamil Medium) units using TOC (pp. 6-7) + exact .indd boundaries."""
    indd_ranges = _extract_indd_ranges(conn, doc["doc_id"])
    unit_ranges: Dict[int, Tuple[int, int]] = {}
    for fname, s_p, e_p in indd_ranges:
        m = re.search(r"Unit[-_ ]?(\d{1,2})\.indd", fname, re.IGNORECASE)
        if m:
            u_num = int(m.group(1))
            unit_ranges[u_num] = (s_p, e_p)

    # Parse titles directly from TOC pages 6 & 7
    toc_text = "\n".join((ocr_pages.get(p, {}).get("cleaned_text") or "") for p in (6, 7))
    toc_titles: Dict[int, str] = {}
    toc_months = r"(?:ஜூன்|ஜூலை|ஆகஸ்ட்|ஆகஸ்டு|செப்டம்பர்|அக்டோபர்|நவம்பர்|டிசம்பர்|Ig\.|FLOLIT)"
    toc_lines = [clean_heading_text(ln) for ln in toc_text.splitlines() if ln.strip()]

    # Handle single-line and wrapped TOC rows
    i = 0
    while i < len(toc_lines):
        ln = toc_lines[i]
        m = re.match(rf"^(\d{{1,2}})\.?\s+(.+?)\s+(\d{{1,3}})\s+{toc_months}", ln)
        if m:
            u_num = int(m.group(1))
            if 1 <= u_num <= 23:
                toc_titles[u_num] = clean_heading_text(m.group(2))
        else:
            # Handle unit 14 where OCR read "14" as "A" before "தாவரங்களின் கடத்துதல்..."
            if "தாவரங்களின் கடத்துதல்" in ln:
                next_ln = toc_lines[i + 1] if i + 1 < len(toc_lines) else ""
                combined = re.sub(r"^[A-Za-z0-9.]+\s+", "", ln)
                combined = re.sub(rf"\s+\d{{1,3}}\s+{toc_months}.*$", "", combined).strip()
                if next_ln and not re.match(r"^\d", next_ln) and len(next_ln) < 35:
                    combined = f"{combined} {next_ln}".strip()
                toc_titles[14] = clean_heading_text(combined)
        i += 1

    chapters: List[Dict[str, Any]] = []
    for u_num in sorted(unit_ranges.keys()):
        pdf_start, pdf_end = unit_ranges[u_num]
        subdiv = "Physics" if u_num <= 6 else ("Chemistry" if u_num <= 11 else "Biology")
        title = toc_titles.get(u_num) or _extract_title_from_opening_page(
            ocr_pages.get(pdf_start, {}).get("cleaned_text", ""),
            f"அலகு {u_num}",
        )
        chapters.append({
            "chapter_number": u_num,
            "chapter_title": title,
            "subdivision": subdiv,
            "book_start_page": max(1, pdf_start - 8),
            "book_end_page": max(1, pdf_end - 8),
            "pdf_start_page": pdf_start,
            "pdf_end_page": pdf_end,
        })
    return chapters


def _extract_maths_tm_chapters(
    conn: sqlite3.Connection, doc: Dict[str, Any], ocr_pages: Dict[int, Dict[str, Any]]
) -> List[Dict[str, Any]]:
    """Extract all 8 Mathematics (Tamil Medium) chapters using exact .indd boundaries + TOC/opening pages."""
    indd_ranges = _extract_indd_ranges(conn, doc["doc_id"])
    ch_ranges: Dict[int, Tuple[int, int]] = {}
    for fname, s_p, e_p in indd_ranges:
        m = re.search(r"Chapter\s*(\d)_Tamil\.indd", fname, re.IGNORECASE)
        if m:
            ch_ranges[int(m.group(1))] = (s_p, e_p)

    # Extract titles directly from TOC (pp. 5-6) and opening pages, verified against chapter headers
    # In Maths TM, opening pages 7, 216, 253, 283, 315 have the title on line 1;
    # for chapters 2, 3, 4 (where line 1 is a quote), inspect the running header on page start+1.
    chapters: List[Dict[str, Any]] = []
    for c_num in sorted(ch_ranges.keys()):
        pdf_start, pdf_end = ch_ranges[c_num]
        # Check opening page line 1 first
        open_txt = ocr_pages.get(pdf_start, {}).get("cleaned_text", "")
        first_line = clean_heading_text((open_txt.splitlines() or [""])[0])
        # Check running header on pages start+1..start+6 if opening line is a long quote
        title = ""
        if len(first_line) <= 45 and len(TAMIL_CHAR_RE.findall(first_line)) >= 4 and "-" not in first_line and not re.search(r"[A-Za-z]", first_line):
            title = first_line
        else:
            # Look at running page header (pure Tamil line near top/bottom of chapter interior pages)
            for probe_p in range(pdf_start + 1, min(pdf_start + 8, pdf_end + 1)):
                p_lines = [clean_heading_text(l) for l in (ocr_pages.get(probe_p, {}).get("cleaned_text", "")).splitlines() if l.strip()]
                for cand in p_lines[:2] + p_lines[-3:]:
                    tam_cnt = len(TAMIL_CHAR_RE.findall(cand))
                    eng_cnt = len(re.findall(r"[A-Za-z]", cand))
                    if (
                        eng_cnt == 0
                        and tam_cnt >= 6
                        and len(cand) <= 45
                        and not re.search(r"\d|பயிற்சி|எடுத்துக்காட்டு|தீர்வு|குறிப்பு|முன்னேற்ற|செயல்பாடு", cand)
                    ):
                        title = cand
                        break
                if title:
                    break
        if not title:
            title = f"அலகு {c_num}"
        chapters.append({
            "chapter_number": c_num,
            "chapter_title": title,
            "subdivision": None,
            "book_start_page": max(1, pdf_start - 6),
            "book_end_page": max(1, pdf_end - 6),
            "pdf_start_page": pdf_start,
            "pdf_end_page": pdf_end,
        })
    return chapters


def _extract_social_tm_chapters(
    conn: sqlite3.Connection, doc: Dict[str, Any], ocr_pages: Dict[int, Dict[str, Any]]
) -> List[Dict[str, Any]]:
    """Extract all 27 Social Science (Tamil Medium) units using exact .indd boundaries + TOC/opening pages."""
    indd_ranges = _extract_indd_ranges(conn, doc["doc_id"])
    # Also parse TOC page 4 & 5 as secondary fallback when opening page starts directly with objectives
    toc_text = "\n".join((ocr_pages.get(p, {}).get("cleaned_text") or "") for p in (4, 5))
    toc_by_sub_num: Dict[Tuple[str, int], str] = {}
    cur_sub = "History"
    for raw_ln in toc_text.splitlines():
        ln = clean_heading_text(raw_ln)
        if "புவியியல்" in ln and len(ln) < 20:
            cur_sub = "Geography"
            continue
        if "குடிமையியல்" in ln and len(ln) < 20:
            cur_sub = "Civics"
            continue
        if "பொருளியல்" in ln and len(ln) < 20:
            cur_sub = "Economics"
            continue
        m = re.match(r"^(\d{1,2})\s+(.+?)\s+\d{1,3}(?:\s|$)", ln)
        if m:
            u_no = int(m.group(1))
            t_txt = clean_heading_text(m.group(2))
            if len(TAMIL_CHAR_RE.findall(t_txt)) >= 4:
                toc_by_sub_num[(cur_sub, u_no)] = t_txt

    chapters: List[Dict[str, Any]] = []
    seq = 0
    sub_counters: Dict[str, int] = {}
    for fname, pdf_start, pdf_end in indd_ranges:
        subdiv = None
        if re.search(r"History_Unit", fname, re.IGNORECASE):
            subdiv = "History"
        elif re.search(r"Geography_Unit", fname, re.IGNORECASE):
            subdiv = "Geography"
        elif re.search(r"Civics_Unit", fname, re.IGNORECASE):
            subdiv = "Civics"
        elif re.search(r"Economics_TM_Unit", fname, re.IGNORECASE):
            subdiv = "Economics"
        if not subdiv:
            continue
        seq += 1
        sub_counters[subdiv] = sub_counters.get(subdiv, 0) + 1
        sub_no = sub_counters[subdiv]

        open_txt = ocr_pages.get(pdf_start, {}).get("cleaned_text", "")
        if len(TAMIL_CHAR_RE.findall(open_txt)) < 40 and (pdf_start + 1) <= pdf_end:
            open_txt = ocr_pages.get(pdf_start + 1, {}).get("cleaned_text", "")
        title = _extract_title_from_opening_page(open_txt, "")
        if not title or len(TAMIL_CHAR_RE.findall(title)) < 5:
            title = toc_by_sub_num.get((subdiv, sub_no)) or f"{subdiv} அலகு {sub_no}"
        chapters.append({
            "chapter_number": seq,
            "chapter_title": title,
            "subdivision": subdiv,
            "book_start_page": max(1, pdf_start - 6),
            "book_end_page": max(1, pdf_end - 6),
            "pdf_start_page": pdf_start,
            "pdf_end_page": pdf_end,
        })
    return chapters


def _extract_tamil_lang_chapters(
    conn: sqlite3.Connection, doc: Dict[str, Any], ocr_pages: Dict[int, Dict[str, Any]]
) -> Tuple[List[Dict[str, Any]], Dict[int, List[Dict[str, Any]]]]:
    """
    Extract all 7 Tamil Language textbook chapters (இயல் 1–7) and their TOC lesson topics
    from verified TOC pages 8-9 and chapter opening pages ('கற்றல் நோக்கங்கள்').
    """
    # Find exact opening pages containing "கற்றல் நோக்கங்கள்" after page 10
    start_pages: List[int] = []
    for p in sorted(ocr_pages.keys()):
        if p < 11 or p > 175:
            continue
        txt = ocr_pages[p].get("cleaned_text") or ""
        if "கற்றல் நோக்கங்கள்" in txt:
            # Avoid duplicates within 5 pages
            if not start_pages or (p - start_pages[-1]) >= 10:
                start_pages.append(p)

    # Parse TOC pages 8-9 for exact chapter themes + lesson topics with book page numbers
    toc_text = "\n".join((ocr_pages.get(p, {}).get("cleaned_text") or "") for p in (8, 9))
    toc_lines = [clean_heading_text(ln) for ln in toc_text.splitlines() if ln.strip()]

    # Extract chapter entries from TOC lines starting with 1..7
    toc_ch_titles: Dict[int, str] = {}
    toc_topics_by_ch: Dict[int, List[Dict[str, Any]]] = {i: [] for i in range(1, 8)}
    cur_ch = 0
    skip_words = {"ஜூன்", "ஜூலை", "ஆகஸ்டு", "செப்டம்பர்", "செப்டம்பற்", "அக்டோபர்", "நவம்பர்", "டிசம்பர்", "வ.எண்", "பொருளடக்கம்", "VIII", "VIll"}

    for ln in toc_lines:
        if any(ln == sw for sw in skip_words) or "பொருண்மை/இயல்" in ln or "மனப்பாடப் பகுதிகள்" in ln:
            continue
        m_ch = re.match(r"^([1-7])\s+(.+)$", ln)
        if m_ch:
            cur_ch = int(m_ch.group(1))
            rest = m_ch.group(2).strip()
            # If the first lesson title + page number is on the same line, split it cleanly
            m_pg = re.search(r"\s+(\d{1,3})\s*$", rest)
            if m_pg:
                before = rest[:m_pg.start()].strip()
                pg_num = int(m_pg.group(1))
                # Theme is typically the first 2-3 words, lesson is the rest
                toc_ch_titles[cur_ch] = f"இயல் {cur_ch}: {before[:65].strip()}"
                toc_topics_by_ch[cur_ch].append({
                    "topic_number": f"{cur_ch}.1",
                    "topic_title": before,
                    "source_page": pg_num + 10,
                })
            else:
                toc_ch_titles[cur_ch] = f"இயல் {cur_ch}: {rest[:65].strip()}"
            continue

        if cur_ch in toc_topics_by_ch:
            m_pg = re.search(r"^(.+?)\s+(\d{1,3})(?:\s+(?:ஜூன்|ஜூலை|ஆகஸ்டு|செப்டம்பர்|அக்டோபர்|நவம்பர்|டிசம்பர்))?$", ln)
            if m_pg:
                t_title = clean_heading_text(m_pg.group(1)).rstrip('* "”')
                pg_num = int(m_pg.group(2))
                if len(TAMIL_CHAR_RE.findall(t_title)) >= 3 and 1 <= pg_num <= 175:
                    idx = len(toc_topics_by_ch[cur_ch]) + 1
                    toc_topics_by_ch[cur_ch].append({
                        "topic_number": f"{cur_ch}.{idx}",
                        "topic_title": t_title,
                        "source_page": pg_num + 10,
                    })

    # Extract chapter themes from each chapter's opening page (cleaner than merged TOC column)
    chapters: List[Dict[str, Any]] = []
    max_body_page = 179
    for idx, pdf_start in enumerate(start_pages[:7], start=1):
        pdf_end = (start_pages[idx] - 1) if idx < len(start_pages[:7]) else max_body_page
        open_txt = ocr_pages.get(pdf_start, {}).get("cleaned_text", "")
        open_lines = [
            re.sub(r"\b[A-Za-z]{2,}\b", "", clean_heading_text(ln)).strip(" .-–—:,;*\"”")
            for ln in open_txt.splitlines()
        ]
        open_lines = [ln for ln in open_lines if len(TAMIL_CHAR_RE.findall(ln)) >= 4]
        theme = ""
        for ln in open_lines[:4]:
            if "கற்றல் நோக்கங்கள்" in ln or "நூற்றாண்டு" in ln or "பண்டைய" in ln or "சுவரோவியம்" in ln:
                break
            if len(ln) <= 45:
                theme = ln
                break
        if not theme:
            raw_toc = re.sub(r"\b[A-Za-z]{2,}\b", "", toc_ch_titles.get(idx, "")).strip(" .-–—:,;*\"”")
            theme = raw_toc.replace(f"இயல் {idx}:", "").strip()
        title = f"இயல் {idx}: {theme}" if theme else f"இயல் {idx}"
        chapters.append({
            "chapter_number": idx,
            "chapter_title": title,
            "subdivision": None,
            "book_start_page": max(1, pdf_start - 10),
            "book_end_page": max(1, pdf_end - 10),
            "pdf_start_page": pdf_start,
            "pdf_end_page": pdf_end,
        })
    return chapters, toc_topics_by_ch


# ---------------------------------------------------------------------------
# Topic Extraction (Numbered Subheadings X.Y inside Chapter Pages)
# ---------------------------------------------------------------------------

def _extract_numbered_topics(
    chapter: Dict[str, Any],
    ocr_pages: Dict[int, Dict[str, Any]],
    subject: str,
) -> List[Dict[str, Any]]:
    """Extract numbered section headings (e.g. '1.2 ...', '14.3 ...') from chapter pages."""
    topics: List[Dict[str, Any]] = []
    seen_nums = set()
    seen_titles = set()
    c_num = chapter["chapter_number"]
    # For Social Science, unit numbers reset per subdivision (History 1-10, Geo 1-7, Civics 1-5, Econ 1-5)
    topic_re = re.compile(r"^\s*(\d{1,2}\.\d{1,2})\.?\s+(.{4,110})$")

    for p in range(chapter["pdf_start_page"], chapter["pdf_end_page"] + 1):
        txt = ocr_pages.get(p, {}).get("cleaned_text") or ""
        for ln in txt.splitlines():
            s = clean_heading_text(ln)
            m = topic_re.match(s)
            if not m:
                continue
            t_num = m.group(1)
            t_title = clean_heading_text(m.group(2))
            # Filter out exercise numbers or decimals in math problems
            if re.search(r"(?:பயிற்சி|எடுத்துக்காட்டு|படம்|அட்டவணை|செயல்பாடு|கணக்கு)", t_title):
                continue
            if len(TAMIL_CHAR_RE.findall(t_title)) < 4 or len(t_title) > 95:
                continue
            if subject in ("Mathematics", "Science"):
                major = int(t_num.split(".")[0])
                if major != c_num:
                    continue
            norm = re.sub(r"\s+", "", t_title)
            if t_num in seen_nums or norm in seen_titles:
                continue
            seen_nums.add(t_num)
            seen_titles.add(norm)
            topics.append({
                "topic_number": t_num,
                "topic_title": t_title,
                "source_page": p,
                "verification_status": (
                    "NEEDS_REVIEW"
                    if ocr_pages.get(p, {}).get("processing_status") == "NEEDS_REVIEW"
                    else "OCR_EXTRACTED"
                ),
            })
            if len(topics) >= 25:
                return topics
    return topics


# ---------------------------------------------------------------------------
# Phase 5: Tamil Book-Back Question Extraction & Guide Answer Matching
# ---------------------------------------------------------------------------

def _classify_tamil_section(line: str) -> Optional[str]:
    for pat, qtype in TAMIL_BB_SECTIONS:
        if pat.search(line):
            return qtype
    return None


def _extract_tamil_options(q_text: str) -> List[str]:
    matches = list(TAMIL_OPT_RE.finditer(q_text))
    if len(matches) < 2:
        return []
    opts: List[str] = []
    for i, m in enumerate(matches):
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(q_text)
        val = q_text[start:end].strip(" ;,.")
        if val:
            opts.append(f"({m.group(1)}) {val}")
    return opts[:4]


def _extract_chapter_book_back_questions(
    chapter: Dict[str, Any],
    doc: Dict[str, Any],
    ocr_pages: Dict[int, Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """
    Extract book-back questions from a Tamil-medium chapter's evaluation/exercise pages.
    Preserves exact original Tamil wording from cleaned OCR without AI rewriting.
    """
    subject = doc["subject"]
    in_eval = False
    cur_type = "mathematical_problem" if subject == "Mathematics" else "short_answer"
    questions: List[Dict[str, Any]] = []
    seen_hashes = set()

    cur_qnum: Optional[str] = None
    cur_lines: List[str] = []
    cur_page = chapter["pdf_start_page"]
    cur_page_needs_review = False

    def flush():
        nonlocal cur_qnum, cur_lines, cur_page_needs_review
        if not cur_qnum or not cur_lines:
            cur_qnum = None
            cur_lines = []
            return
        full_text = re.sub(r"\s+", " ", " ".join(cur_lines)).strip()
        # Basic fidelity filters: must contain meaningful Tamil text and reasonable length
        tam_chars = len(TAMIL_CHAR_RE.findall(full_text))
        if tam_chars < 6 or len(full_text) < 12 or len(full_text) > 1200:
            cur_qnum = None
            cur_lines = []
            return
        # Skip non-question structural boilerplate
        if re.match(r"^(?:பொருளடக்கம்|கற்றல்\s*நோக்க|செயல்பாடு|நினைவில்\s*கொள்க)", full_text):
            cur_qnum = None
            cur_lines = []
            return

        opts = _extract_tamil_options(full_text) if cur_type == "multiple_choice" else []
        q_hash = hashlib.sha1(re.sub(r"\s+", "", full_text).encode("utf-8")).hexdigest()[:16]
        if q_hash not in seen_hashes:
            seen_hashes.add(q_hash)
            # Infer marks conservatively only where TN Class 10 pattern is unambiguous
            marks = 1 if cur_type in ("multiple_choice", "fill_in_the_blanks", "true_or_false") else None
            # Check for OCR artefacts in the question text itself
            _, q_has_issues, _ = clean_tamil_academic_text(full_text)
            v_status = "NEEDS_REVIEW" if (cur_page_needs_review or q_has_issues) else "OCR_EXTRACTED"
            questions.append({
                "question_number": cur_qnum,
                "question_text": full_text,
                "question_type": cur_type,
                "marks": marks,
                "options": opts,
                "source_page": cur_page,
                "verification_status": v_status,
                "normalized_hash": q_hash,
            })
        cur_qnum = None
        cur_lines = []

    # For Science, Social Science, Tamil: evaluation is typically in the second half of the chapter.
    # For Mathematics: exercises appear throughout the chapter.
    start_p = chapter["pdf_start_page"]
    end_p = chapter["pdf_end_page"]
    eval_floor = start_p if subject == "Mathematics" else max(start_p, end_p - 6)

    for p in range(eval_floor, end_p + 1):
        p_info = ocr_pages.get(p)
        if not p_info:
            continue
        cleaned, p_issues, _ = clean_tamil_academic_text(p_info.get("cleaned_text") or "")
        p_needs_rev = (p_info.get("processing_status") == "NEEDS_REVIEW") or p_issues

        for ln in cleaned.splitlines():
            s = ln.strip()
            if not s:
                continue
            # Stop at glossary / reference / ICT corner sections
            if re.search(r"(?:இணையச்\s*செயல்பாடு|மேற்கோள்\s*நூல்கள்|கலைச்சொற்கள்|அறிவோம்\s*தெளிவோம்)", s):
                flush()
                in_eval = False
                continue

            sec_type = _classify_tamil_section(s)
            if sec_type:
                flush()
                in_eval = True
                cur_type = sec_type
                continue
            elif TAMIL_EVAL_START_RE.search(s):
                flush()
                in_eval = True
                continue

            if not in_eval:
                continue

            m_q = TAMIL_Q_NUM_RE.match(s)
            if m_q:
                q_num = m_q.group(1)
                q_body = m_q.group(2).strip()
                if int(q_num) <= 30 and len(TAMIL_CHAR_RE.findall(q_body)) >= 3:
                    flush()
                    cur_qnum = q_num
                    cur_lines = [q_body]
                    cur_page = p
                    cur_page_needs_review = p_needs_rev
                    continue

            if cur_qnum and len(cur_lines) < 5:
                cur_lines.append(s)

    flush()
    return questions


def _load_tamil_guide_answers(conn: sqlite3.Connection, subject: str) -> List[Dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT guide_answer_id, question_number, question_text, answer_text,
               source_document, source_page, verification_status
        FROM extracted_guide_answers
        WHERE subject = ? AND medium = 'Tamil'
        """,
        (subject,),
    ).fetchall()
    result = []
    for r in rows:
        d = dict(r)
        d["_tokens"] = set(re.findall(r"[\u0B80-\u0BFF]{3,}", d["question_text"] or ""))
        result.append(d)
    return result


def _match_guide_answer(
    q: Dict[str, Any], guide_answers: List[Dict[str, Any]]
) -> Optional[Tuple[Dict[str, Any], float]]:
    if not guide_answers:
        return None
    q_tokens = set(re.findall(r"[\u0B80-\u0BFF]{3,}", q["question_text"] or ""))
    if len(q_tokens) < 2:
        return None
    best = None
    best_score = 0.0
    for ga in guide_answers:
        g_tokens = ga["_tokens"]
        if not g_tokens:
            continue
        inter = len(q_tokens & g_tokens)
        if inter < 2:
            continue
        score = inter / max(1, min(len(q_tokens), len(g_tokens)))
        if str(ga.get("question_number")) == str(q.get("question_number")):
            score += 0.12
        if score > best_score:
            best_score = score
            best = ga
    if best and best_score >= 0.55:
        return best, round(min(0.95, best_score), 3)
    return None


# ---------------------------------------------------------------------------
# Main Integration Orchestrator
# ---------------------------------------------------------------------------

def run_tamil_integration(
    db_path: Path = DEFAULT_DB_PATH,
    dry_run: bool = False,
) -> Dict[str, Any]:
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    now = utc_now_iso()

    target_docs = conn.execute(
        """
        SELECT doc_id, relative_path, file_name, subject, medium, textbook_edition, num_pages
        FROM documents
        WHERE document_type = 'Textbook' AND medium = 'Tamil'
        ORDER BY subject
        """
    ).fetchall()

    report: Dict[str, Any] = {
        "run_at": now,
        "dry_run": dry_run,
        "subjects": {},
        "totals": {
            "pages_synced": 0,
            "pages_needs_review": 0,
            "chapters_extracted": 0,
            "chapters_ocr_validated": 0,
            "chapters_needs_review": 0,
            "topics_extracted": 0,
            "book_back_extracted": 0,
            "book_back_guide_matched": 0,
            "book_back_needs_review": 0,
        },
    }

    for doc_row in target_docs:
        doc = dict(doc_row)
        doc_id = doc["doc_id"]
        subject = doc["subject"]

        ocr_rows = conn.execute(
            """
            SELECT page_number, raw_text, cleaned_text, tamil_char_count, english_char_count,
                   confidence, formula_review_required, processing_status
            FROM tamil_ocr_pages
            WHERE doc_id = ? AND stage = 'textbook'
            ORDER BY page_number ASC
            """,
            (doc_id,),
        ).fetchall()
        ocr_pages = {int(r["page_number"]): dict(r) for r in ocr_rows}

        if not ocr_pages:
            continue

        # 1. Phase 3: Clean & sync OCR pages into document_pages (raw OCR remains untouched in tamil_ocr_pages)
        pages_synced = 0
        pages_review = 0
        for p_num, p_row in ocr_pages.items():
            cleaned, has_issues, _ = clean_tamil_academic_text(p_row.get("cleaned_text") or p_row.get("raw_text") or "")
            tam_cnt = len(TAMIL_CHAR_RE.findall(cleaned))
            is_review = (p_row.get("processing_status") == "NEEDS_REVIEW") or has_issues
            if is_review:
                pages_review += 1
            ocr_req = 0 if tam_cnt >= 25 else 1
            enc_issue = 1 if is_review else 0
            if not dry_run:
                conn.execute(
                    """
                    UPDATE document_pages
                    SET cleaned_text = ?,
                        char_count = ?,
                        tamil_char_count = ?,
                        ocr_required = ?,
                        encoding_issue = ?,
                        extraction_method = 'tesseract_tam_eng_ocr',
                        confidence = ?
                    WHERE doc_id = ? AND page_number = ?
                    """,
                    (
                        cleaned,
                        len(cleaned),
                        tam_cnt,
                        ocr_req,
                        enc_issue,
                        float(p_row.get("confidence") or 0.8),
                        doc_id,
                        p_num,
                    ),
                )
            pages_synced += 1

        # 2. Phase 2: Extract chapters & topics
        toc_topics_map: Dict[int, List[Dict[str, Any]]] = {}
        if subject == "Science":
            chapters = _extract_science_tm_chapters(conn, doc, ocr_pages)
        elif subject == "Mathematics":
            chapters = _extract_maths_tm_chapters(conn, doc, ocr_pages)
        elif subject == "Social Science":
            chapters = _extract_social_tm_chapters(conn, doc, ocr_pages)
        elif subject == "Tamil":
            chapters, toc_topics_map = _extract_tamil_lang_chapters(conn, doc, ocr_pages)
        else:
            chapters = []

        guide_answers = _load_tamil_guide_answers(conn, subject)

        subj_chapters_ok = 0
        subj_chapters_rev = 0
        subj_topics = 0
        subj_bb = 0
        subj_bb_matched = 0
        subj_bb_rev = 0

        # Idempotent cleanup strictly scoped to this Tamil textbook doc_id (never touches English!)
        if not dry_run:
            conn.execute("DELETE FROM textbook_topics WHERE doc_id = ?", (doc_id,))
            conn.execute("DELETE FROM book_back_questions WHERE doc_id = ? AND medium = 'Tamil'", (doc_id,))
            conn.execute("DELETE FROM textbook_chapters WHERE doc_id = ? AND medium = 'Tamil'", (doc_id,))

        for ch in chapters:
            ch_id = make_tm_id("CH", f"{doc_id}:{subject}:{ch['chapter_number']}")
            ch_pages = [
                ocr_pages[p]
                for p in range(ch["pdf_start_page"], ch["pdf_end_page"] + 1)
                if p in ocr_pages
            ]
            rev_in_ch = sum(1 for pr in ch_pages if pr.get("processing_status") == "NEEDS_REVIEW")
            ch_v_status = (
                "NEEDS_REVIEW"
                if (ch_pages and (rev_in_ch / len(ch_pages)) > 0.25)
                else "OCR_VALIDATED"
            )
            if ch_v_status == "OCR_VALIDATED":
                subj_chapters_ok += 1
            else:
                subj_chapters_rev += 1

            if not dry_run:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO textbook_chapters (
                        chapter_id, doc_id, board, class_level, subject, medium,
                        subdivision, edition, chapter_number, chapter_title,
                        book_start_page, book_end_page, pdf_start_page, pdf_end_page,
                        source_document, source_pages_json, verification_status, created_at
                    ) VALUES (?, ?, 'Tamil Nadu State Board', 'Class 10', ?, 'Tamil',
                              ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        ch_id,
                        doc_id,
                        subject,
                        ch.get("subdivision"),
                        doc.get("textbook_edition") or "UNKNOWN",
                        ch["chapter_number"],
                        ch["chapter_title"],
                        ch["book_start_page"],
                        ch["book_end_page"],
                        ch["pdf_start_page"],
                        ch["pdf_end_page"],
                        doc["relative_path"],
                        json.dumps(list(range(ch["pdf_start_page"], ch["pdf_end_page"] + 1))),
                        ch_v_status,
                        now,
                    ),
                )

            # Topics
            ch_topics = (
                toc_topics_map.get(ch["chapter_number"], [])
                if subject == "Tamil"
                else _extract_numbered_topics(ch, ocr_pages, subject)
            )
            for idx_t, tp in enumerate(ch_topics, start=1):
                tp_id = make_tm_id("TP", f"{ch_id}:{tp['topic_number']}:{idx_t}")
                subj_topics += 1
                if not dry_run:
                    conn.execute(
                        """
                        INSERT OR REPLACE INTO textbook_topics (
                            topic_id, chapter_id, doc_id, topic_number, topic_title,
                            content_excerpt, source_page, verification_status, created_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            tp_id,
                            ch_id,
                            doc_id,
                            tp.get("topic_number"),
                            tp["topic_title"],
                            None,
                            tp.get("source_page") or ch["pdf_start_page"],
                            tp.get("verification_status") or ch_v_status,
                            now,
                        ),
                    )

            # Book-back questions
            bb_qs = _extract_chapter_book_back_questions(ch, doc, ocr_pages)
            for idx_q, q in enumerate(bb_qs, start=1):
                q_id = make_tm_id("BB", f"{ch_id}:{q['source_page']}:{q['question_number']}:{idx_q}")
                match = _match_guide_answer(q, guide_answers)
                if match:
                    ga, m_score = match
                    ans_text = (ga.get("answer_text") or "").strip()
                    # Never auto-mark OCR guide match as ANSWER_GUIDE_VERIFIED; keep NEEDS_REVIEW for human/AI validation
                    ans_prov = "NEEDS_REVIEW"
                    ans_doc = ga.get("source_document")
                    ans_page = ga.get("source_page")
                    ans_conf = m_score
                    subj_bb_matched += 1
                else:
                    ans_text = None
                    ans_prov = "ANSWER_UNAVAILABLE"
                    ans_doc = None
                    ans_page = None
                    ans_conf = None

                if q["verification_status"] == "NEEDS_REVIEW":
                    subj_bb_rev += 1
                subj_bb += 1

                if not dry_run:
                    conn.execute(
                        """
                        INSERT OR REPLACE INTO book_back_questions (
                            question_id, doc_id, board, class_level, subject, medium, edition,
                            chapter_id, chapter_title, topic_id, question_number, question_text,
                            question_type, marks, options_json, correct_answer, answer_explanation,
                            answer_provenance, answer_source_document, answer_source_page,
                            answer_confidence, source_document, source_page, extraction_method,
                            confidence, verification_status, normalized_hash, created_at
                        ) VALUES (?, ?, 'Tamil Nadu State Board', 'Class 10', ?, 'Tamil', ?,
                                  ?, ?, NULL, ?, ?, ?, ?, ?, ?, NULL, ?, ?, ?, ?, ?, ?,
                                  'tamil_ocr_structure_extractor', 0.8, ?, ?, ?)
                        """,
                        (
                            q_id,
                            doc_id,
                            subject,
                            doc.get("textbook_edition") or "UNKNOWN",
                            ch_id,
                            ch["chapter_title"],
                            q["question_number"],
                            q["question_text"],
                            q["question_type"],
                            q["marks"],
                            json.dumps(q["options"], ensure_ascii=False),
                            ans_text,
                            ans_prov,
                            ans_doc,
                            ans_page,
                            ans_conf,
                            doc["relative_path"],
                            q["source_page"],
                            q["verification_status"],
                            q["normalized_hash"],
                            now,
                        ),
                    )

        # 3. Update documents status accurately based on actual validated coverage
        if chapters:
            if subj_chapters_rev == 0:
                doc_proc_status = "COMPLETED"
                doc_ver_status = "OCR_VALIDATED"
                doc_err = None
            elif subj_chapters_ok > 0:
                doc_proc_status = "COMPLETED"
                doc_ver_status = "PARTIALLY_VALIDATED"
                doc_err = (
                    f"Tamil OCR chapter structure extracted ({len(chapters)} chapters). "
                    f"{subj_chapters_rev} formula/OCR-flagged chapter(s) require review."
                )
            else:
                doc_proc_status = "COMPLETED"
                doc_ver_status = "NEEDS_REVIEW"
                doc_err = (
                    f"Tamil OCR prose and {len(chapters)} chapters extracted; "
                    f"mathematical/scientific notation pages are flagged for review."
                )

            if not dry_run:
                conn.execute(
                    """
                    UPDATE documents
                    SET processing_status = ?,
                        verification_status = ?,
                        extraction_method = 'tesseract_tam_eng_ocr',
                        error_message = ?,
                        updated_at = ?
                    WHERE doc_id = ?
                    """,
                    (doc_proc_status, doc_ver_status, doc_err, now, doc_id),
                )

        report["subjects"][subject] = {
            "doc_id": doc_id,
            "pages_synced": pages_synced,
            "pages_needs_review": pages_review,
            "chapters_extracted": len(chapters),
            "chapters_ocr_validated": subj_chapters_ok,
            "chapters_needs_review": subj_chapters_rev,
            "topics_extracted": subj_topics,
            "book_back_extracted": subj_bb,
            "book_back_guide_matched": subj_bb_matched,
            "book_back_needs_review": subj_bb_rev,
            "sample_chapters": [
                {
                    "num": c["chapter_number"],
                    "title": c["chapter_title"],
                    "subdivision": c.get("subdivision"),
                    "pages": f"{c['pdf_start_page']}-{c['pdf_end_page']}",
                }
                for c in chapters[:3]
            ],
        }

        report["totals"]["pages_synced"] += pages_synced
        report["totals"]["pages_needs_review"] += pages_review
        report["totals"]["chapters_extracted"] += len(chapters)
        report["totals"]["chapters_ocr_validated"] += subj_chapters_ok
        report["totals"]["chapters_needs_review"] += subj_chapters_rev
        report["totals"]["topics_extracted"] += subj_topics
        report["totals"]["book_back_extracted"] += subj_bb
        report["totals"]["book_back_guide_matched"] += subj_bb_matched
        report["totals"]["book_back_needs_review"] += subj_bb_rev

    if not dry_run:
        conn.commit()
    conn.close()
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Integrate completed Tamil OCR pages into corpus structure.")
    parser.add_argument("--dry-run", action="store_true", help="Inspect extraction without writing to SQLite.")
    args = parser.parse_args()
    res = run_tamil_integration(dry_run=args.dry_run)
    print(json.dumps(res, indent=2, ensure_ascii=False))
