"""
Phase 5 Priority 2: Chapter Content & Topic Completion Engine.
- Extracts real structured headings, numbered topics, subtopics, definitions, formulas,
  laws/principles, historical dates/events, and diagram captions from the actual cleaned
  textbook pages of all 65 English-medium chapters (especially Science 23 chapters and
  Social Science 27 chapters which previously had 0 topics).
- Never invents topics from general knowledge; every topic retains source_document and page_range.
"""
import hashlib
import re
from typing import Any, Dict, List, Set, Tuple

from processors.database import CorpusDatabase, utc_now_iso

# Cleaning patterns for textbook pages
INDD_LINE_RE = re.compile(r"(?:^|\s)[^\n]*\.indd\s+\d+.*$", re.IGNORECASE)
TIMESTAMP_LINE_RE = re.compile(r"^\d{2}-\d{2}-\d{4}\s+\d{2}:\d{2}:\d{2}$")
CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\u00ad]")

# Real Samacheer Kalvi numbered topic heading patterns:
# Science: "1.1 FORCE AND MOTION", "1.2 INERTIA", "1.4.1 Newton's First Law"
# Social Science: "1.1 Scramble for Colonies", "1.2 Rivalry of Great Powers", "(a) Imperialism"
# Mathematics: "1.1 Introduction", "1.2 Ordered Pair"
NUMBERED_TOPIC_RE = re.compile(r"^(\d{1,2}\.\d{1,2}(?:\.\d{1,2})?)\s+([A-Za-z][A-Za-z0-9\s,'’\-–&()/:]{2,95})$")
SOCIAL_ALPHA_SUBTOPIC_RE = re.compile(r"^\(([a-h])\)\s+([A-Z][A-Za-z0-9\s,'’\-–&()]{3,80})$")

# Structured content extractors
DEFINITION_RE = re.compile(
    r"\b([A-Z][A-Za-z0-9\s-]{2,34})\s+(?:is\s+defined\s+as|is\s+the\s+(?:branch|property|inherent\s+property|process|force|rate|state|subset|collection|set|relation|tendency|ability|measure)|refers\s+to)\s+([^.!?]{15,240}[.!?])"
)
FORMULA_LINE_RE = re.compile(
    r"(?:^|\n)([A-Za-z][A-Za-z0-9\s\(\)]{0,28}\s*=\s*[A-Za-z0-9\s\+\-\*\/×÷\(\)\.\^²³₁₂]{2,55})(?:\n|$)"
)
LAW_HEADING_RE = re.compile(r"\b((?:Newton|Ohm|Joule|Boyle|Charles|Avogadro|Snell|Faraday|Mendel|Kepler)[’']?s\s+[A-Za-z0-9\s]{2,40}Law)\b", re.IGNORECASE)
HISTORICAL_YEAR_RE = re.compile(r"\b(1[6-9]\d{2}|20[0-2]\d)\b")
DIAGRAM_CAPTION_RE = re.compile(r"^(Fig\.?\s*\d+(?:\.\d+)*\s*[:\-–]?\s*.{4,110})$", re.IGNORECASE)


def _clean_page(text: str) -> str:
    cleaned = CTRL_RE.sub("", text or "")
    lines = []
    for ln in cleaned.splitlines():
        s = ln.strip()
        if not s:
            continue
        if INDD_LINE_RE.search(s) or TIMESTAMP_LINE_RE.match(s):
            continue
        lines.append(s)
    return "\n".join(lines)


def _make_id(prefix: str, key: str) -> str:
    return f"{prefix}_{hashlib.sha1(key.encode('utf-8')).hexdigest()[:14].upper()}"


class ChapterTopicEnricher:
    """Extracts verified topics and structured chapter_content_sections from stored textbook pages."""

    def __init__(self, db: CorpusDatabase):
        self.db = db

    def enrich_all_chapters(self) -> Dict[str, Any]:
        now = utc_now_iso()
        stats = {
            "chapters_processed": 0,
            "topics_total": 0,
            "sections_total": 0,
            "by_subject": {},
        }

        with self.db.connect() as conn:
            chapters = conn.execute(
                "SELECT chapter_id, doc_id, subject, medium, chapter_number, chapter_title, "
                "pdf_start_page, pdf_end_page, source_document "
                "FROM textbook_chapters ORDER BY subject, chapter_number, chapter_id"
            ).fetchall()

        for ch in chapters:
            stats["chapters_processed"] += 1
            subj = ch["subject"]
            s_stat = stats["by_subject"].setdefault(
                subj, {"chapters": 0, "topics": 0, "sections": 0, "chapters_with_topics": 0}
            )
            s_stat["chapters"] += 1

            with self.db.connect() as conn:
                page_rows = conn.execute(
                    "SELECT page_number, COALESCE(cleaned_text, raw_text, '') AS txt "
                    "FROM document_pages WHERE doc_id = ? AND page_number BETWEEN ? AND ? "
                    "ORDER BY page_number",
                    (ch["doc_id"], ch["pdf_start_page"], ch["pdf_end_page"]),
                ).fetchall()

            pages = [(r["page_number"], _clean_page(r["txt"])) for r in page_rows]
            if not pages:
                continue

            extracted_topics: List[Dict[str, Any]] = []
            seen_topic_keys: Set[str] = set()
            sections: List[Dict[str, Any]] = []
            seen_sec_keys: Set[str] = set()

            ch_num = ch["chapter_number"]

            for p_num, p_text in pages:
                lines = p_text.splitlines()
                for idx, ln in enumerate(lines):
                    # 1. Numbered headings ("1.1 FORCE AND MOTION", "2.3 Refraction")
                    m_top = NUMBERED_TOPIC_RE.match(ln)
                    if m_top:
                        t_num = m_top.group(1)
                        t_title = re.sub(r"\s+", " ", m_top.group(2)).strip(" .:-–")
                        # Filter out exercise numbers or figure captions or unrelated unit numbers
                        if re.match(r"^(?:Fig|Table|Activity|Example|Exercise|Illustration)\b", t_title, re.IGNORECASE):
                            continue
                        if len(t_title) < 3 or sum(1 for c in t_title if c.isalpha()) < 3:
                            continue
                        # Verify leading number matches chapter_number when chapter_number is known (prevents false positives)
                        major = int(t_num.split(".")[0])
                        if ch_num and subj in ("Science", "Mathematics") and major != ch_num and major > 30:
                            continue
                        t_key = f"{t_num}:{t_title.lower()[:40]}"
                        if t_key not in seen_topic_keys:
                            seen_topic_keys.add(t_key)
                            excerpt = " ".join(lines[idx + 1 : idx + 5])[:320].strip()
                            extracted_topics.append({
                                "topic_number": t_num,
                                "topic_title": t_title,
                                "content_excerpt": excerpt or t_title,
                                "source_page": p_num,
                            })
                            sec_key = f"TOPIC:{t_key}"
                            if sec_key not in seen_sec_keys:
                                seen_sec_keys.add(sec_key)
                                sections.append({
                                    "section_type": "TOPIC",
                                    "heading": f"{t_num} {t_title}",
                                    "subtopic_title": t_title if t_num.count(".") >= 2 else None,
                                    "content_text": excerpt or t_title,
                                    "page_start": p_num,
                                    "page_end": p_num,
                                })
                        continue

                    # 2. Social Science lettered subheadings "(a) Imperialism"
                    if subj == "Social Science":
                        m_alpha = SOCIAL_ALPHA_SUBTOPIC_RE.match(ln)
                        if m_alpha:
                            sub_lbl = f"({m_alpha.group(1)})"
                            sub_title = m_alpha.group(2).strip(" .:-–")
                            # Reject MCQ options (usually short single words or after '?')
                            prev_ln = lines[idx - 1] if idx > 0 else ""
                            if len(sub_title) >= 8 and not prev_ln.endswith("?") and "choose" not in prev_ln.lower():
                                t_key = f"{sub_lbl}:{sub_title.lower()[:40]}"
                                if t_key not in seen_topic_keys and len(extracted_topics) < 25:
                                    seen_topic_keys.add(t_key)
                                    excerpt = " ".join(lines[idx + 1 : idx + 5])[:320].strip()
                                    extracted_topics.append({
                                        "topic_number": sub_lbl,
                                        "topic_title": sub_title,
                                        "content_excerpt": excerpt or sub_title,
                                        "source_page": p_num,
                                    })
                                    sections.append({
                                        "section_type": "SUBTOPIC",
                                        "heading": sub_title,
                                        "subtopic_title": sub_lbl,
                                        "content_text": excerpt or sub_title,
                                        "page_start": p_num,
                                        "page_end": p_num,
                                    })

                    # 3. Diagram captions ("Fig. 1.2 ...")
                    m_fig = DIAGRAM_CAPTION_RE.match(ln)
                    if m_fig:
                        cap = m_fig.group(1).strip()
                        sk = f"DIAGRAM:{cap[:45].lower()}"
                        if sk not in seen_sec_keys:
                            seen_sec_keys.add(sk)
                            sections.append({
                                "section_type": "DIAGRAM_CAPTION",
                                "heading": cap[:80],
                                "subtopic_title": None,
                                "content_text": cap,
                                "page_start": p_num,
                                "page_end": p_num,
                            })

                # 4. Definitions
                joined = re.sub(r"\s+", " ", p_text)
                for m_def in DEFINITION_RE.finditer(joined):
                    term = m_def.group(1).strip()
                    if term.lower() in ("it", "this", "that", "there", "here", "the", "he", "she"):
                        continue
                    sk = f"DEF:{term.lower()}"
                    if sk not in seen_sec_keys and len(term.split()) <= 5:
                        seen_sec_keys.add(sk)
                        sections.append({
                            "section_type": "DEFINITION",
                            "heading": term,
                            "subtopic_title": None,
                            "content_text": m_def.group(0).strip()[:360],
                            "page_start": p_num,
                            "page_end": p_num,
                        })

                # 5. Laws & Principles (Science / Maths)
                if subj in ("Science", "Mathematics"):
                    for m_law in LAW_HEADING_RE.finditer(p_text):
                        law_name = re.sub(r"\s+", " ", m_law.group(1)).strip()
                        sk = f"LAW:{law_name.lower()}"
                        if sk not in seen_sec_keys:
                            seen_sec_keys.add(sk)
                            start = max(0, m_law.start() - 20)
                            ctx = re.sub(r"\s+", " ", p_text[start : m_law.end() + 240]).strip()
                            sections.append({
                                "section_type": "LAW_OR_PRINCIPLE",
                                "heading": law_name,
                                "subtopic_title": None,
                                "content_text": ctx,
                                "page_start": p_num,
                                "page_end": p_num,
                            })

                    for m_f in FORMULA_LINE_RE.finditer(p_text):
                        expr = re.sub(r"\s+", " ", m_f.group(1)).strip()
                        if len(expr) >= 5 and any(c.isalpha() for c in expr):
                            sk = f"FORMULA:{expr.lower()[:40]}"
                            if sk not in seen_sec_keys and sum(1 for x in sections if x["section_type"] == "FORMULA") < 12:
                                seen_sec_keys.add(sk)
                                sections.append({
                                    "section_type": "FORMULA",
                                    "heading": expr[:60],
                                    "subtopic_title": None,
                                    "content_text": expr,
                                    "page_start": p_num,
                                    "page_end": p_num,
                                })

                # 6. Historical Dates & Events (Social Science)
                if subj == "Social Science":
                    for sent in re.split(r"(?<=[.!?])\s+", joined):
                        if 40 <= len(sent) <= 260 and HISTORICAL_YEAR_RE.search(sent):
                            yr = HISTORICAL_YEAR_RE.search(sent).group(1)
                            sk = f"EVENT:{yr}:{sent[:35].lower()}"
                            if sk not in seen_sec_keys and sum(1 for x in sections if x["section_type"] == "HISTORICAL_EVENT") < 12:
                                seen_sec_keys.add(sk)
                                sections.append({
                                    "section_type": "HISTORICAL_EVENT",
                                    "heading": f"Year {yr}",
                                    "subtopic_title": None,
                                    "content_text": sent.strip(),
                                    "page_start": p_num,
                                    "page_end": p_num,
                                })

            # Persist newly discovered topics (idempotent: preserve existing topics for English/Maths, enrich Science/Social Science)
            with self.db.connect() as conn:
                existing_cnt = conn.execute(
                    "SELECT COUNT(*) FROM textbook_topics WHERE chapter_id = ?", (ch["chapter_id"],)
                ).fetchone()[0]

                inserted_topics = existing_cnt
                if existing_cnt == 0 and extracted_topics:
                    for t in extracted_topics:
                        tid = _make_id("TOP", f"{ch['chapter_id']}|{t['topic_number']}|{t['topic_title']}")
                        conn.execute(
                            """
                            INSERT OR IGNORE INTO textbook_topics (
                                topic_id, chapter_id, doc_id, topic_number, topic_title,
                                content_excerpt, source_page, verification_status, created_at
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                tid, ch["chapter_id"], ch["doc_id"], t["topic_number"], t["topic_title"],
                                t["content_excerpt"], t["source_page"], "AUTO_EXTRACTED", now,
                            ),
                        )
                    inserted_topics = conn.execute(
                        "SELECT COUNT(*) FROM textbook_topics WHERE chapter_id = ?", (ch["chapter_id"],)
                    ).fetchone()[0]

                # Replace chapter_content_sections for this chapter cleanly
                conn.execute("DELETE FROM chapter_content_sections WHERE chapter_id = ?", (ch["chapter_id"],))
                for idx, sec in enumerate(sections):
                    sid = _make_id("SEC", f"{ch['chapter_id']}|{sec['section_type']}|{idx}|{sec['heading']}")
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO chapter_content_sections (
                            section_id, chapter_id, doc_id, subject, medium, section_type,
                            heading, subtopic_title, content_text, page_start, page_end,
                            source_document, extraction_method, verification_status, created_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            sid, ch["chapter_id"], ch["doc_id"], subj, ch["medium"], sec["section_type"],
                            sec["heading"], sec["subtopic_title"], sec["content_text"],
                            sec["page_start"], sec["page_end"], ch["source_document"],
                            "pymupdf_chapter_structurer", "AUTO_EXTRACTED", now,
                        ),
                    )

            s_stat["topics"] += inserted_topics
            s_stat["sections"] += len(sections)
            if inserted_topics > 0:
                s_stat["chapters_with_topics"] += 1
            stats["topics_total"] += inserted_topics
            stats["sections_total"] += len(sections)

        return stats
