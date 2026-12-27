"""
Phase 2 Textbook Intelligence Parser:
Extracts canonical Chapters, Topics, and Book-Back Exercises directly from the
verified Samacheer Kalvi Class 10 textbook pages stored in tn_class10_corpus.db.
Never invents chapter titles, topics, marks, or answers.
"""
import hashlib
import json
import re
from typing import Any, Dict, List, Optional, Tuple

from deduplication.deduplicator import question_text_hash
from processors.database import CorpusDatabase, utc_now_iso

# Section headers inside textbook book-back exercises
BB_SECTION_RE = re.compile(
    r"^\s*(?:[IVX]+\.\s*)?(Choose\s+the\s+(?:best|correct|most\s+appropriate)\s+answer|"
    r"Multiple\s+Choice\s+Questions|Fill\s+in\s+the\s+blanks?|Match\s+the\s+following|"
    r"State\s+whether\s+(?:True|the\s+following\s+statements\s+are\s+true)\s+or\s+false|"
    r"True\s+or\s+False|Assertion\s+and\s+Reason|"
    r"Answer\s+(?:briefly|in\s+a\s+word|in\s+one\s+or\s+two|the\s+following\s+in\s+brief|in\s+detail|"
    r"each\s+of\s+the\s+following\s+questions\s+in\s+a\s+paragraph)|"
    r"Short\s+Answer\s+Questions?|Long\s+Answer\s+Questions?|Higher\s+Order\s+Thinking|"
    r"Numerical\s+Problems?|Solve\s+the\s+following|Give\s+reasons?\s+for|"
    r"Distinguish\s+between|Exercise\s+\d+\.\d+|Unit\s+Exercise\s*[-–]?\s*\d*)",
    re.IGNORECASE,
)

EVAL_START_RE = re.compile(
    r"^\s*(?:EVALUATION|TEXTBOOK\s+EVALUATION|EXERCISE\s*$|Exercise\s+\d+\.\d+|"
    r"Unit\s+Exercise\s*[-–]?\s*\d*|Multiple\s+Choice\s+Questions|"
    r"[A-E]\.\s*Answer\s+(?:the\s+following|each\s+of\s+the\s+following))",
    re.IGNORECASE,
)

Q_NUM_INLINE_RE = re.compile(r"^\s*(\d{1,2})\s*[\.\)]\s+(.+)$")
Q_NUM_ONLY_RE = re.compile(r"^\s*(\d{1,2})\s*\.\s*$")
OPT_SPLIT_RE = re.compile(r"\(([a-dA-D]|[1-4])\)\s*")


def _make_id(prefix: str, key: str) -> str:
    return f"{prefix}_" + hashlib.sha1(key.encode("utf-8")).hexdigest()[:14].upper()


def _infer_bb_type(section_label: str, q_text: str, subject: str) -> str:
    sec = (section_label or "").lower()
    low = (q_text or "").lower()
    if "choose" in sec or "multiple choice" in sec or re.search(r"\([a-d]\).+\([b-d]\)", q_text, re.IGNORECASE):
        return "multiple_choice"
    if "fill in the blank" in sec or "____" in q_text:
        return "fill_in_the_blanks"
    if "match" in sec:
        return "match_the_following"
    if "true or false" in sec or "true or" in sec:
        return "true_or_false"
    if "assertion" in sec:
        return "assertion_reasoning"
    if "numerical" in sec or "exercise" in sec or subject == "Mathematics":
        if any(k in low for k in ("draw", "diagram", "graph", "construct", "sketch")):
            return "diagram_based"
        return "mathematical_problem"
    if any(k in low for k in ("draw", "label the parts", "neat diagram", "outline map", "mark the following")):
        return "diagram_based"
    if "higher order" in sec or "hots" in sec or "application" in sec or "give reason" in sec:
        return "application_based"
    if "detail" in sec or "long" in sec or "paragraph" in sec:
        return "long_answer"
    if "one or two" in sec or "in a word" in sec:
        return "one_mark"
    return "short_answer"


def _extract_options(q_text: str) -> List[str]:
    matches = list(OPT_SPLIT_RE.finditer(q_text))
    if len(matches) < 2:
        return []
    opts = []
    for i, m in enumerate(matches):
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(q_text)
        val = q_text[start:end].strip(" ;,.")
        if val:
            opts.append(f"({m.group(1).lower()}) {val}")
    return opts[:4]


def _parse_science_em_toc(pages_by_num: Dict[int, str], doc: Dict[str, Any]) -> Tuple[List[Dict], List[Dict]]:
    """Parse Science EM TOC (PDF pages 6-7 -> 23 Units, book page offset = +8)."""
    toc_text = "\n".join(pages_by_num.get(p, "") for p in (6, 7))
    # Lines like: "1 Laws of Motion 1 June" or "1\nLaws of Motion\n1\nJune"
    lines = [ln.strip() for ln in toc_text.splitlines() if ln.strip()]
    chapters: List[Dict] = []
    # Match unit entries cleanly across single-line or multi-line PyMuPDF TOC layout
    joined = "\n".join(lines)
    # Pattern: unit_no (1..23) + title + book_page (1..340) + month
    months = r"(?:June|July|August|September|October|November|December|January|February|March)"
    pat = re.compile(
        rf"(?:^|\n)(\d{{1,2}})\s+([A-Za-z][A-Za-z0-9\s,&:\-–()']+?)\s+(\d{{1,3}})\s+{months}",
        re.IGNORECASE,
    )
    seen = set()
    for m in pat.finditer(joined):
        u_num = int(m.group(1))
        if not (1 <= u_num <= 23) or u_num in seen:
            continue
        seen.add(u_num)
        title = re.sub(r"\s+", " ", m.group(2)).strip(" .-")
        b_page = int(m.group(3))
        subdiv = "Physics" if u_num <= 6 else ("Chemistry" if u_num <= 11 else "Biology")
        chapters.append({
            "chapter_number": u_num,
            "chapter_title": title,
            "subdivision": subdiv,
            "book_start_page": b_page,
            "pdf_start_page": b_page + 8,
        })
    chapters.sort(key=lambda c: c["chapter_number"])
    return chapters, []


def _parse_maths_em_toc(pages_by_num: Dict[int, str], doc: Dict[str, Any]) -> Tuple[List[Dict], List[Dict]]:
    """Parse Mathematics EM TOC (PDF pages 5-6 -> 8 Chapters + numbered topics X.Y, book page offset = +6)."""
    toc_text = "\n".join(pages_by_num.get(p, "") for p in (5, 6))
    chapters: List[Dict] = []
    topics: List[Dict] = []
    # Chapter headers like "1 Relations and Functions 1-34" or "4 Geometry 161-202"
    ch_pat = re.compile(r"(?:^|\n)(\d)\s+([A-Za-z][A-Za-z\s&\-]+?)\s+(\d{1,3})\s*[-–]\s*(\d{1,3})")
    seen_ch = set()
    for m in ch_pat.finditer(toc_text):
        c_num = int(m.group(1))
        if not (1 <= c_num <= 8) or c_num in seen_ch:
            continue
        seen_ch.add(c_num)
        title = re.sub(r"\s+", " ", m.group(2)).strip()
        b_start, b_end = int(m.group(3)), int(m.group(4))
        chapters.append({
            "chapter_number": c_num,
            "chapter_title": title,
            "subdivision": None,
            "book_start_page": b_start,
            "book_end_page": b_end,
            "pdf_start_page": b_start + 6,
            "pdf_end_page": b_end + 6,
        })
    # Topic entries like "4.2 Similarity 162"
    tp_pat = re.compile(r"(\d\.\d{1,2})\s+([A-Za-z][A-Za-z0-9\s,&'()\-–]+?)\s+(\d{1,3})(?:\s|$)")
    seen_tp = set()
    for m in tp_pat.finditer(toc_text):
        t_num = m.group(1)
        if t_num in seen_tp:
            continue
        seen_tp.add(t_num)
        t_title = re.sub(r"\s+", " ", m.group(2)).strip()
        b_page = int(m.group(3))
        topics.append({
            "chapter_number": int(t_num.split(".")[0]),
            "topic_number": t_num,
            "topic_title": t_title,
            "source_page": b_page + 6,
        })
    chapters.sort(key=lambda c: c["chapter_number"])
    return chapters, topics


def _parse_social_em_toc(pages_by_num: Dict[int, str], doc: Dict[str, Any]) -> Tuple[List[Dict], List[Dict]]:
    """Parse Social Science EM TOC (PDF pages 4-5 -> History, Geography, Civics, Economics, offset = +6)."""
    toc_text = "\n".join(pages_by_num.get(p, "") for p in (4, 5))
    lines = [ln.strip() for ln in toc_text.splitlines() if ln.strip()]
    chapters: List[Dict] = []
    subdiv = "History"
    months = {"june", "july", "august", "september", "october", "november", "december", "january", "february", "august &", "october &"}

    i = 0
    global_idx = 0
    while i < len(lines):
        ln = lines[i]
        low = ln.lower()
        if low in ("history", "geography", "civics", "economics"):
            subdiv = ln.capitalize()
            i += 1
            continue
        if re.fullmatch(r"\d{1,2}", ln) and 1 <= int(ln) <= 10:
            u_num = int(ln)
            # Collect title lines until a 2-3 digit book page number
            title_parts = []
            j = i + 1
            b_page = None
            while j < len(lines) and j < i + 6:
                if re.fullmatch(r"\d{2,3}", lines[j]):
                    b_page = int(lines[j])
                    j += 1
                    break
                if lines[j].lower() in ("history", "geography", "civics", "economics"):
                    break
                title_parts.append(lines[j].replace("\xad", ""))
                j += 1
            if b_page is not None and title_parts:
                global_idx += 1
                title = re.sub(r"\s+", " ", " ".join(title_parts)).strip()
                chapters.append({
                    "chapter_number": global_idx,
                    "chapter_title": f"{subdiv} Unit {u_num}: {title}",
                    "subdivision": subdiv,
                    "book_start_page": b_page,
                    "pdf_start_page": b_page + 6,
                })
                i = j
                continue
        i += 1
    return chapters, []


def _parse_english_toc(pages_by_num: Dict[int, str], doc: Dict[str, Any]) -> Tuple[List[Dict], List[Dict]]:
    """Parse English Textbook TOC (PDF page 4 -> 7 Units, each with Prose/Poem/Supplementary, offset = +4)."""
    toc_text = pages_by_num.get(4, "")
    lines = [ln.strip() for ln in toc_text.splitlines() if ln.strip()]
    chapters: List[Dict] = []
    topics: List[Dict] = []
    current_unit = None
    i = 0
    while i < len(lines):
        ln = lines[i]
        if re.fullmatch(r"[1-7]", ln):
            current_unit = int(ln)
            i += 1
            continue
        if ln.rstrip("*") in ("Prose", "Poem", "Supplementary") and current_unit is not None:
            kind = ln.rstrip("*")
            title_parts = []
            j = i + 1
            b_page = None
            while j < len(lines) and j < i + 5:
                if re.fullmatch(r"\d{2,3}", lines[j]):
                    b_page = int(lines[j])
                    j += 1
                    break
                title_parts.append(lines[j])
                j += 1
            if b_page is not None and title_parts:
                title = re.sub(r"\s+", " ", " ".join(title_parts)).strip()
                if kind == "Prose":
                    chapters.append({
                        "chapter_number": current_unit,
                        "chapter_title": f"Unit {current_unit}: {title}",
                        "subdivision": "Prose / Poem / Supplementary",
                        "book_start_page": b_page,
                        "pdf_start_page": b_page + 4,
                    })
                topics.append({
                    "chapter_number": current_unit,
                    "topic_number": f"{current_unit}.{kind}",
                    "topic_title": f"{kind}: {title}",
                    "source_page": b_page + 4,
                })
                i = j
                continue
        i += 1
    return chapters, topics


def _fill_chapter_end_pages(chapters: List[Dict], total_pdf_pages: int) -> None:
    for idx, ch in enumerate(chapters):
        if ch.get("pdf_end_page"):
            continue
        if idx + 1 < len(chapters):
            ch["pdf_end_page"] = max(ch["pdf_start_page"], chapters[idx + 1]["pdf_start_page"] - 1)
        else:
            ch["pdf_end_page"] = total_pdf_pages
        if not ch.get("book_end_page") and ch.get("book_start_page") is not None:
            ch["book_end_page"] = ch["book_start_page"] + (ch["pdf_end_page"] - ch["pdf_start_page"])


def _extract_book_back_for_chapter(
    doc: Dict[str, Any],
    chapter: Dict[str, Any],
    pages_by_num: Dict[int, str],
) -> List[Dict[str, Any]]:
    """Extract book-back exercise questions strictly within a chapter's PDF page range."""
    subject = doc["subject"]
    medium = doc["medium"]
    edition = doc.get("textbook_edition", "UNKNOWN")
    source_doc = doc["relative_path"]
    ch_id = chapter["chapter_id"]
    ch_title = chapter["chapter_title"]
    p_start = chapter["pdf_start_page"]
    p_end = chapter["pdf_end_page"]

    in_exercise = False
    section_label = ""
    questions: List[Dict[str, Any]] = []
    active: Optional[Dict[str, Any]] = None

    def _flush():
        nonlocal active
        if not active:
            return
        text = re.sub(r"\s+", " ", " ".join(active["lines"])).strip()
        if len(text) >= 12 and not text.lower().startswith(("activity", "points to remember", "ict corner", "glossary")):
            q_type = _infer_bb_type(active["section"], text, subject)
            options = _extract_options(text) if q_type == "multiple_choice" else []
            q_id = _make_id("BBQ", f"{ch_id}:{active['page']}:{active['q_num']}:{len(questions)}")
            needs_review = (subject == "Mathematics" and medium == "English") or (q_type == "multiple_choice" and len(options) < 2)
            questions.append({
                "question_id": q_id,
                "doc_id": doc["doc_id"],
                "board": "TN State Board",
                "class_level": "10",
                "subject": subject,
                "medium": medium,
                "edition": edition,
                "chapter_id": ch_id,
                "chapter_title": ch_title,
                "topic_id": None,
                "question_number": active["q_num"],
                "question_text": text,
                "question_type": q_type,
                "marks": None,  # Never guessed
                "options": options,
                "correct_answer": None,  # Never invented
                "answer_explanation": None,
                "answer_provenance": "NONE",
                "answer_source_document": None,
                "answer_source_page": None,
                "answer_confidence": 0.0,
                "source_document": source_doc,
                "source_page": active["page"],
                "extraction_method": "pymupdf_textbook_parser",
                "confidence": 0.78 if needs_review else 0.90,
                "verification_status": "NEEDS_REVIEW" if needs_review else "AUTO_EXTRACTED",
                "normalized_hash": question_text_hash(text),
            })
        active = None

    for p_num in range(p_start, p_end + 1):
        txt = pages_by_num.get(p_num, "")
        if not txt:
            continue
        for raw_ln in txt.splitlines():
            ln = raw_ln.strip()
            if not ln:
                continue
            # Stop exercise capture if a non-exercise end-of-chapter block begins
            if re.match(r"^(?:ICT\s+CORNER|REFERENCE\s+BOOKS|INTERNET\s+RESOURCES|GLOSSARY|POINTS\s+TO\s+REMEMBER|CONCEPT\s+MAP)\b", ln, re.IGNORECASE):
                _flush()
                if subject != "Mathematics":
                    in_exercise = False
                continue

            if EVAL_START_RE.match(ln):
                _flush()
                in_exercise = True
                section_label = ln
                continue

            if not in_exercise:
                continue

            if BB_SECTION_RE.match(ln):
                _flush()
                section_label = ln
                continue

            m_only = Q_NUM_ONLY_RE.match(ln)
            if m_only and 1 <= int(m_only.group(1)) <= 40:
                _flush()
                active = {"q_num": m_only.group(1), "page": p_num, "section": section_label, "lines": []}
                continue

            m_inl = Q_NUM_INLINE_RE.match(ln)
            if m_inl and 1 <= int(m_inl.group(1)) <= 40:
                _flush()
                active = {"q_num": m_inl.group(1), "page": p_num, "section": section_label, "lines": [m_inl.group(2).strip()]}
                continue

            if active is not None and len(active["lines"]) < 14:
                active["lines"].append(ln)

    _flush()
    return questions


def parse_all_textbooks(db: CorpusDatabase) -> Dict[str, Any]:
    """
    Priority A & B: Parse all 8 official textbooks in tn_class10_corpus.db.
    - Digitally extracted English textbooks -> Chapters, Topics, Book-Back Questions.
    - OCR_REQUIRED Tamil textbooks -> Honestly recorded as OCR_REQUIRED with 0 fabricated chapters/questions.
    """
    now = utc_now_iso()
    summary: Dict[str, Any] = {"textbooks": [], "total_chapters": 0, "total_topics": 0, "total_book_back_questions": 0}

    with db.connect() as conn:
        tbs = [dict(r) for r in conn.execute("SELECT * FROM documents WHERE document_type = 'Textbook' ORDER BY subject, medium").fetchall()]

    for doc in tbs:
        doc_id = doc["doc_id"]
        subj = doc["subject"]
        med = doc["medium"]
        if doc["processing_status"] != "COMPLETED":
            summary["textbooks"].append({
                "subject": subj, "medium": med, "relative_path": doc["relative_path"],
                "status": doc["processing_status"], "chapters": 0, "topics": 0, "book_back_questions": 0,
                "note": doc.get("error_message") or "OCR required before textbook chapter/question extraction.",
            })
            continue

        with db.connect() as conn:
            pages = conn.execute(
                "SELECT page_number, cleaned_text FROM document_pages WHERE doc_id = ? ORDER BY page_number",
                (doc_id,),
            ).fetchall()
        pages_by_num = {int(p["page_number"]): (p["cleaned_text"] or "") for p in pages}
        total_pages = max(pages_by_num.keys()) if pages_by_num else int(doc.get("num_pages") or 0)

        if subj == "Science" and med == "English":
            raw_chapters, raw_topics = _parse_science_em_toc(pages_by_num, doc)
        elif subj == "Mathematics" and med == "English":
            raw_chapters, raw_topics = _parse_maths_em_toc(pages_by_num, doc)
        elif subj == "Social Science" and med == "English":
            raw_chapters, raw_topics = _parse_social_em_toc(pages_by_num, doc)
        elif subj == "English":
            raw_chapters, raw_topics = _parse_english_toc(pages_by_num, doc)
        else:
            raw_chapters, raw_topics = [], []

        _fill_chapter_end_pages(raw_chapters, total_pages)

        # Assign deterministic chapter_ids and extract book-back questions per chapter
        ch_id_by_num: Dict[int, str] = {}
        all_bb_qs: List[Dict[str, Any]] = []
        for ch in raw_chapters:
            ch["chapter_id"] = _make_id("CH", f"{doc_id}:{ch['chapter_number']}:{ch['chapter_title']}")
            ch_id_by_num[ch["chapter_number"]] = ch["chapter_id"]
            ch_qs = _extract_book_back_for_chapter(doc, ch, pages_by_num)
            all_bb_qs.extend(ch_qs)

        # Persist chapters, topics, and book-back questions idempotently
        with db.connect() as conn:
            conn.execute("DELETE FROM book_back_questions WHERE doc_id = ?", (doc_id,))
            conn.execute("DELETE FROM textbook_topics WHERE doc_id = ?", (doc_id,))
            conn.execute("DELETE FROM textbook_chapters WHERE doc_id = ?", (doc_id,))

            for ch in raw_chapters:
                pages_list = list(range(ch["pdf_start_page"], min(ch["pdf_end_page"], total_pages) + 1))
                conn.execute(
                    """
                    INSERT INTO textbook_chapters (
                        chapter_id, doc_id, board, class_level, subject, medium, subdivision,
                        edition, chapter_number, chapter_title, book_start_page, book_end_page,
                        pdf_start_page, pdf_end_page, source_document, source_pages_json,
                        verification_status, created_at
                    ) VALUES (?, ?, 'TN State Board', '10', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        ch["chapter_id"], doc_id, subj, med, ch.get("subdivision"),
                        doc.get("textbook_edition", "UNKNOWN"), ch["chapter_number"], ch["chapter_title"],
                        ch.get("book_start_page"), ch.get("book_end_page"),
                        ch["pdf_start_page"], ch["pdf_end_page"],
                        doc["relative_path"], json.dumps(pages_list),
                        "AUTO_EXTRACTED", now,
                    ),
                )

            for idx_t, tp in enumerate(raw_topics):
                ch_id = ch_id_by_num.get(tp["chapter_number"])
                if not ch_id:
                    continue
                tp_id = _make_id("TP", f"{ch_id}:{tp['topic_number']}:{idx_t}")
                conn.execute(
                    """
                    INSERT INTO textbook_topics (
                        topic_id, chapter_id, doc_id, topic_number, topic_title,
                        content_excerpt, source_page, verification_status, created_at
                    ) VALUES (?, ?, ?, ?, ?, NULL, ?, 'AUTO_EXTRACTED', ?)
                    """,
                    (tp_id, ch_id, doc_id, tp["topic_number"], tp["topic_title"], tp["source_page"], now),
                )

            for q in all_bb_qs:
                conn.execute(
                    """
                    INSERT INTO book_back_questions (
                        question_id, doc_id, board, class_level, subject, medium, edition,
                        chapter_id, chapter_title, topic_id, question_number, question_text,
                        question_type, marks, options_json, correct_answer, answer_explanation,
                        answer_provenance, answer_source_document, answer_source_page,
                        answer_confidence, source_document, source_page, extraction_method,
                        confidence, verification_status, normalized_hash, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        q["question_id"], q["doc_id"], q["board"], q["class_level"], q["subject"],
                        q["medium"], q["edition"], q["chapter_id"], q["chapter_title"], q["topic_id"],
                        q["question_number"], q["question_text"], q["question_type"], q["marks"],
                        json.dumps(q["options"], ensure_ascii=False), q["correct_answer"],
                        q["answer_explanation"], q["answer_provenance"], q["answer_source_document"],
                        q["answer_source_page"], q["answer_confidence"], q["source_document"],
                        q["source_page"], q["extraction_method"], q["confidence"],
                        q["verification_status"], q["normalized_hash"], now,
                    ),
                )

        summary["total_chapters"] += len(raw_chapters)
        summary["total_topics"] += len(raw_topics)
        summary["total_book_back_questions"] += len(all_bb_qs)
        summary["textbooks"].append({
            "subject": subj, "medium": med, "relative_path": doc["relative_path"],
            "status": "AUTO_EXTRACTED", "chapters": len(raw_chapters),
            "topics": len(raw_topics), "book_back_questions": len(all_bb_qs),
        })

    return summary
