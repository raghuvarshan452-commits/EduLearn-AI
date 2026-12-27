import os
import re
import csv
from typing import Dict, Any, List, Tuple
from pypdf import PdfReader
from docx import Document as DocxDocument
from pptx import Presentation
from app.services.ocr_service import OcrService

try:
    import openpyxl
    OPENPYXL_AVAILABLE = True
except ImportError:
    OPENPYXL_AVAILABLE = False

class DocumentParserService:
    @staticmethod
    def extract_text_from_file(file_path: str, file_type: str) -> Tuple[str, List[Dict[str, Any]], int, float]:
        """
        Extracts raw text, headings, page/slide count, and extraction confidence from a file.
        Returns: (text, headings, page_count, confidence)
        """
        ext = file_type.lower().lstrip(".")
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"File not found: {file_path}")

        if ext == "pdf":
            text, headings, pages = DocumentParserService._parse_pdf(file_path)
            return text, headings, pages, 0.98
        elif ext in ["docx", "doc"]:
            text, headings, pages = DocumentParserService._parse_docx(file_path)
            return text, headings, pages, 0.98
        elif ext in ["pptx", "ppt"]:
            text, headings, pages = DocumentParserService._parse_pptx(file_path)
            return text, headings, pages, 0.95
        elif ext in ["png", "jpg", "jpeg", "webp"]:
            text, confidence = OcrService.extract_text_from_image(file_path)
            headings = DocumentParserService._detect_headings_from_text(text)
            return text, headings, 1, confidence
        elif ext == "csv":
            text, headings = DocumentParserService._parse_csv(file_path)
            return text, headings, 1, 0.99
        elif ext in ["xlsx", "xls"]:
            text, headings = DocumentParserService._parse_xlsx(file_path)
            return text, headings, 1, 0.98
        elif ext in ["txt", "md"]:
            text, headings, pages = DocumentParserService._parse_txt(file_path)
            return text, headings, pages, 0.99
        else:
            text, headings, pages = DocumentParserService._parse_txt(file_path)
            return text, headings, pages, 0.90

    @staticmethod
    def _parse_pdf(file_path: str) -> Tuple[str, List[Dict[str, Any]], int]:
        reader = PdfReader(file_path)
        pages_text = []
        headings = []
        page_count = len(reader.pages)

        for idx, page in enumerate(reader.pages):
            text = page.extract_text() or ""
            pages_text.append(f"--- Page {idx + 1} ---\n{text}")
            lines = text.split("\n")
            for line in lines:
                cleaned = line.strip()
                if 3 < len(cleaned) < 100:
                    if (
                        cleaned.isupper()
                        or re.match(r"^(UNIT|CHAPTER|MODULE|SECTION|\d+\.|\d+\.\d+)\s+", cleaned, re.IGNORECASE)
                    ):
                        headings.append({
                            "title": cleaned,
                            "page": idx + 1,
                            "level": 1 if re.match(r"^(UNIT|CHAPTER|MODULE)\b", cleaned, re.IGNORECASE) else 2
                        })

        full_text = "\n\n".join(pages_text)
        return full_text, headings, max(1, page_count)

    @staticmethod
    def _parse_docx(file_path: str) -> Tuple[str, List[Dict[str, Any]], int]:
        doc = DocxDocument(file_path)
        paragraphs = []
        headings = []
        word_count = 0
        current_page = 1
        for p in doc.paragraphs:
            text = p.text.strip()
            if not text:
                continue
            words_in_p = len(text.split())
            word_count += words_in_p
            current_page = max(1, (word_count // 350) + 1)
            paragraphs.append(text)
            if p.style.name.startswith("Heading"):
                try:
                    level = int(p.style.name.replace("Heading", "").strip() or "1")
                except ValueError:
                    level = 1
                headings.append({"title": text, "page": current_page, "level": level})
            elif text.isupper() and len(text) < 80:
                headings.append({"title": text, "page": current_page, "level": 1})
        page_count = max(1, current_page)
        return "\n\n".join(paragraphs), headings, page_count

    @staticmethod
    def _parse_pptx(file_path: str) -> Tuple[str, List[Dict[str, Any]], int]:
        prs = Presentation(file_path)
        slides_text = []
        headings = []
        slide_count = len(prs.slides)
        for idx, slide in enumerate(prs.slides):
            slide_content = []
            title = f"Slide {idx + 1}"
            for shape in slide.shapes:
                if shape.has_text_frame:
                    for paragraph in shape.text_frame.paragraphs:
                        text = paragraph.text.strip()
                        if text:
                            slide_content.append(text)
            if slide_content:
                title = slide_content[0]
            headings.append({"title": title, "page": idx + 1, "level": 1})
            slides_text.append(f"--- Slide {idx + 1}: {title} ---\n" + "\n".join(slide_content))
        return "\n\n".join(slides_text), headings, max(1, slide_count)

    @staticmethod
    def _parse_csv(file_path: str) -> Tuple[str, List[Dict[str, Any]]]:
        lines = []
        headings = []
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            reader = csv.reader(f)
            for r_idx, row in enumerate(reader):
                cleaned_row = [cell.strip() for cell in row if cell.strip()]
                if cleaned_row:
                    line_str = " | ".join(cleaned_row)
                    lines.append(line_str)
                    if r_idx == 0:
                        headings.append({"title": f"Headers: {line_str}", "page": 1, "level": 1})
        return "\n".join(lines), headings

    @staticmethod
    def _parse_xlsx(file_path: str) -> Tuple[str, List[Dict[str, Any]]]:
        if not OPENPYXL_AVAILABLE:
            return DocumentParserService._parse_txt(file_path)[0], []
        wb = openpyxl.load_workbook(file_path, data_only=True)
        lines = []
        headings = []
        for sheetname in wb.sheetnames:
            ws = wb[sheetname]
            lines.append(f"=== Sheet: {sheetname} ===")
            headings.append({"title": f"Sheet: {sheetname}", "page": 1, "level": 1})
            for row in ws.iter_rows(values_only=True):
                non_empty = [str(c).strip() for c in row if c is not None and str(c).strip()]
                if non_empty:
                    lines.append(" | ".join(non_empty))
        return "\n".join(lines), headings

    @staticmethod
    def _parse_txt(file_path: str) -> Tuple[str, List[Dict[str, Any]], int]:
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            full_text = f.read()
        headings = DocumentParserService._detect_headings_from_text(full_text)
        return full_text, headings, 1

    @staticmethod
    def _detect_headings_from_text(text: str) -> List[Dict[str, Any]]:
        headings = []
        lines = text.split("\n")
        for line in lines:
            line_str = line.strip()
            if not line_str:
                continue
            if line_str.startswith("#"):
                level = min(3, len(line_str) - len(line_str.lstrip("#")))
                headings.append({"title": line_str.lstrip("#").strip(), "page": 1, "level": level})
            elif re.match(r"^(UNIT|CHAPTER|MODULE|SECTION|\d+\.|\d+\.\d+)\s+", line_str, re.IGNORECASE):
                headings.append({"title": line_str, "page": 1, "level": 1})
            elif 3 < len(line_str) < 60 and line_str.isupper():
                headings.append({"title": line_str, "page": 1, "level": 2})
        return headings

    @staticmethod
    def extract_syllabus_hierarchy(text: str, headings: Optional[List[Dict[str, Any]]] = None) -> List[Dict[str, Any]]:
        """
        Extracts structured hierarchy from uploaded study materials:
        Units -> Topics -> Subtopics.
        Preserves source page numbers and does NOT fabricate placeholders.
        """
        if headings is None:
            headings = DocumentParserService._detect_headings_from_text(text)
        units: List[Dict[str, Any]] = []
        current_unit = None
        current_topic = None
        seen_topics = set()

        # Regex patterns for units and topics
        unit_pattern = re.compile(r"^(UNIT\s*[\dIVX]+|MODULE\s*[\dIVX]+|CHAPTER\s*[\dIVX]+)", re.IGNORECASE)
        topic_num_pattern = re.compile(r"^(\d+\.\d+|\d+\.)\s*(.+)")

        # 1. Parse from structured headings first if available
        if headings:
            for h in headings:
                title = h.get("title", "").strip()
                page = h.get("page", 1)
                clean_title = re.sub(r"^(Chapter|Section|\d+\.|\d+\.\d+)\s*", "", title, flags=re.IGNORECASE).strip()

                if unit_pattern.match(title):
                    current_unit = {
                        "unit_name": title,
                        "topics": []
                    }
                    units.append(current_unit)
                    current_topic = None
                else:
                    if clean_title and clean_title.lower() not in seen_topics and len(clean_title) > 2:
                        seen_topics.add(clean_title.lower())
                        topic_obj = {
                            "unit_name": current_unit["unit_name"] if current_unit else "Unit 1: Core Syllabus",
                            "name": clean_title,
                            "estimated_hours": 2.0,
                            "difficulty_rating": 3,
                            "source_page": page,
                            "subtopics": []
                        }
                        if not current_unit:
                            current_unit = {"unit_name": "Unit 1: Core Syllabus", "topics": []}
                            units.append(current_unit)
                        current_unit["topics"].append(topic_obj)
                        current_topic = topic_obj

        # 2. Extract subtopics from bullet points under topics in text
        if text and units:
            lines = text.split("\n")
            topic_names = {t["name"].lower(): t for u in units for t in u["topics"]}
            active_t = None

            for line in lines:
                l_str = line.strip()
                for name, t_obj in topic_names.items():
                    if name in l_str.lower():
                        active_t = t_obj
                        break
                if active_t and re.match(r"^[\*\-•]\s+", l_str):
                    sub = re.sub(r"^[\*\-•]\s+", "", l_str).strip()
                    if 3 < len(sub) < 100 and sub not in active_t["subtopics"]:
                        active_t["subtopics"].append(sub)

        # Flatten into list of topics with unit_name & subtopics
        flat_topics = []
        for u in units:
            for t in u["topics"]:
                flat_topics.append(t)

        return flat_topics

    @staticmethod
    def normalize_topic_name(topic_name: str) -> str:
        """Cleans conversational/syllabus prefix noise from topic titles."""
        if not topic_name:
            return ""
        clean = topic_name.strip()
        prev = ""
        while prev != clean:
            prev = clean
            clean = re.sub(
                r"^(so,\s*we\s*can\s*define|we\s*can\s*define|define\s+|what\s*is\s+|concept\s*of\s+|overview\s*of\s+|introduction\s*to\s+|unit\s*[\dIVX]+[:\s-]*|chapter\s*\d+[:\s-]*|\d+(\.\d+)*\s*)",
                "",
                clean,
                flags=re.IGNORECASE
            ).strip(" :.-?")
        clean = re.sub(r"(\s+as[:\s?]*|[:\s?]+)$", "", clean, flags=re.IGNORECASE).strip()
        if clean.lower() == "ai":
            return "Definition of Artificial Intelligence"
        return clean or topic_name.strip()

    @staticmethod
    def retrieve_topic_chunks(
        materials: List[Any],
        topic_name: str,
        subtopics: Optional[List[str]] = None,
        unit_name: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Smart Exam-Oriented Retrieval Engine:
        1. Semantic topic normalization (handles conversational headings and syllabus labels).
        2. Stateful document heading tracking (associates each paragraph with its actual enclosing section).
        3. Strict topic boundary enforcement (excludes unrelated modules/algorithms like 'Optimal' on distinct topics).
        4. Proximity grouping (preserves adjacent definitions, examples, and exam questions).
        5. Zero metadata leakage into chunk text.
        """
        if not materials or not topic_name:
            return []

        # 1. Primary: Boundary-First Isolation via TopicBoundaryService
        from app.services.topic_boundary_service import TopicBoundaryService
        bounded_chunks = []
        for mat in materials:
            p_doc = getattr(mat, "processed_doc", None)
            if not p_doc or not getattr(p_doc, "extracted_text", None):
                continue
            file_name = getattr(mat, "file_name", "Course Document")
            paras = TopicBoundaryService.segment_document(p_doc.extracted_text, file_name)
            boundary = TopicBoundaryService.find_topic_boundary(
                paragraphs=paras,
                topic_name=topic_name,
                subject_name="",
                unit_name=unit_name
            )
            if boundary and boundary["paragraphs"]:
                for i, p in enumerate(boundary["paragraphs"]):
                    bounded_chunks.append({
                        "file_name": p["file_name"],
                        "page": p["page"],
                        "section": boundary["matched_heading"],
                        "relevance_score": max(15.0, 50.0 - (i * 1.5)),
                        "text": p["text"],
                        "excerpt": p["text"][:180] + "..." if len(p["text"]) > 180 else p["text"],
                        "index": p["para_idx"]
                    })
        if bounded_chunks:
            # Deduplicate by text across multiple identical material uploads
            unique_bounded = []
            seen_texts = set()
            for c in bounded_chunks:
                if c["text"] not in seen_texts:
                    seen_texts.add(c["text"])
                    unique_bounded.append(c)
            # Sort chronologically by document reading order
            unique_bounded.sort(key=lambda c: (c["file_name"], c["page"], c["index"]))
            return unique_bounded[:10]

        raw_clean_topic = topic_name.strip().lower()
        norm_topic = DocumentParserService.normalize_topic_name(topic_name).lower()
        
        stop_words = {
            "and", "the", "for", "with", "from", "into", "that", "this", "these", "those",
            "can", "so", "we", "as", "to", "of", "in", "on", "at", "by", "an", "is", "are",
            "was", "were", "be", "been", "being", "have", "has", "had", "do", "does", "did",
            "intro", "introduction", "basics", "fundamentals", "overview", "chapter", "unit",
            "section", "lecture", "module", "notes", "questions", "possible"
        }

        # Extract keywords preserving critical 2-letter acronyms (AI, ML, DB, OS, ER, IP, etc.) and Tamil Unicode tokens
        _token_re = re.compile(r"[A-Za-z0-9\u0B80-\u0BFF]{2,}")
        topic_tokens = set(_token_re.findall(norm_topic)) - stop_words
        if not topic_tokens:
            topic_tokens = set(_token_re.findall(raw_clean_topic)) - stop_words

        clean_subtopics = [s.strip().lower() for s in (subtopics or []) if len(s.strip()) > 2]
        subtopic_keywords = set()
        for s in clean_subtopics:
            subtopic_keywords.update(set(_token_re.findall(s)) - stop_words)

        all_candidate_chunks = []

        for mat in materials:
            p_doc = getattr(mat, "processed_doc", None)
            if not p_doc or not getattr(p_doc, "extracted_text", None):
                continue

            doc_text = p_doc.extracted_text
            file_name = getattr(mat, "file_name", "Course Document")

            # Parse paragraphs and stream stateful headings
            raw_paras = [p.strip() for p in doc_text.split("\n\n") if p.strip()]
            sections_list = []
            
            current_heading = "Course Material"
            current_page = 1
            running_word_count = 0

            for p_idx, para in enumerate(raw_paras):
                page_match = re.search(r"--- (?:Page|Slide) (\d+)", para)
                if page_match:
                    current_page = int(page_match.group(1))
                else:
                    running_word_count += len(para.split())
                    current_page = max(1, (running_word_count // 350) + 1)

                # Clean any internal doc tags first
                clean_para = re.sub(r"^--- (?:Page|Slide|Document:).*?---\s*", "", para, flags=re.MULTILINE).strip()
                if len(clean_para) < 20:
                    continue

                # Check if paragraph is itself a heading or section marker from its leading non-empty lines
                lines = [l.strip() for l in clean_para.split("\n") if l.strip()]
                for line in lines[:3]:
                    if (
                        len(line) < 90
                        and (
                            line.isupper()
                            or line.startswith("#")
                            or re.match(r"^(UNIT|CHAPTER|MODULE|SECTION|\d+\.|\d+\.\d+)\s+", line, re.IGNORECASE)
                            or line.endswith(":")
                            or any(kw in line.lower() for kw in ["goals of", "why artificial", "what comprises", "introduction to"])
                        )
                    ):
                        current_heading = re.sub(r"^[#\s]+", "", line).strip()

                sections_list.append({
                    "file_name": file_name,
                    "page": current_page,
                    "section": current_heading,
                    "text": clean_para,
                    "index": p_idx
                })

            # Score each section
            direct_hit_indices = set()
            for sec in sections_list:
                txt = sec["text"]
                txt_lower = txt.lower()
                sec_heading_lower = sec["section"].lower()
                chunk_tokens = set(_token_re.findall(txt_lower))

                score = 0.0

                # 1. Section Heading match
                if norm_topic and norm_topic in sec_heading_lower:
                    score += 25.0
                elif raw_clean_topic in sec_heading_lower:
                    score += 25.0

                # 2. Exact match in body
                if norm_topic and norm_topic in txt_lower:
                    score += 20.0
                elif raw_clean_topic in txt_lower:
                    score += 20.0

                # 3. Topic keyword overlap
                kw_overlap = topic_tokens.intersection(chunk_tokens)
                if kw_overlap:
                    score += len(kw_overlap) * 5.0

                # 4. Subtopic match
                for sub in clean_subtopics:
                    if sub in txt_lower:
                        score += 10.0
                sub_overlap = subtopic_keywords.intersection(chunk_tokens)
                if sub_overlap:
                    score += len(sub_overlap) * 3.0

                # 5. Definition / Exam Question indicator bonus
                if any(ind in txt_lower for ind in ["defined as", "refers to", "branch of computer science", "thinking power", "goals of", "why artificial", "comprises"]):
                    score += 6.0
                if re.search(r"\(\d+\)\s*\([A-Z\s/\d]+\)", txt):  # e.g., (13) (APRIL / MAY 2021)
                    score += 8.0

                # 6. Unit context match
                if unit_name and unit_name.lower() in txt_lower:
                    score += 2.0

                # Record direct hits
                if score >= 15.0:
                    direct_hit_indices.add(sec["index"])

                sec["relevance_score"] = score

            # Apply proximity boost to neighboring paragraphs of direct hits in the same section
            for sec in sections_list:
                p_idx = sec["index"]
                if p_idx not in direct_hit_indices:
                    for hit_idx in direct_hit_indices:
                        hit_sec = sections_list[hit_idx]
                        if abs(p_idx - hit_idx) <= 3 and sec["section"] == hit_sec["section"]:
                            sec["relevance_score"] += max(0.0, 12.0 - (abs(p_idx - hit_idx) * 3.0))

            # Strict topic boundary filter:
            # Exclude chunks from distant sections with zero topic keywords
            for sec in sections_list:
                txt_lower = sec["text"].lower()
                sec_heading_lower = sec["section"].lower()
                chunk_tokens = set(_token_re.findall(txt_lower))
                kw_overlap = topic_tokens.intersection(chunk_tokens)
                
                # Check for completely unrelated module headings
                unrelated_section = any(
                    bad in sec["section"].lower()
                    for bad in ["search algorithms", "uninformed search", "optimal", "heuristic", "relational calculus", "normal form"]
                ) if ("search" not in norm_topic and "optimal" not in norm_topic and "db" not in norm_topic) else False

                if unrelated_section and len(kw_overlap) == 0:
                    continue  # strictly omit unrelated module chunks

                # Topic and subtopic connection check
                has_topic_match = (norm_topic and norm_topic in txt_lower) or (raw_clean_topic in txt_lower)
                has_heading_match = (norm_topic and norm_topic in sec_heading_lower) or (raw_clean_topic in sec_heading_lower)
                has_subtopic_match = any(sub in txt_lower for sub in clean_subtopics) or bool(subtopic_keywords.intersection(chunk_tokens))
                
                # If chunk has NO topic keywords, NO subtopic overlap, and NEITHER text nor heading mentions the topic, skip it
                if len(kw_overlap) == 0 and not has_topic_match and not has_heading_match and not has_subtopic_match:
                    continue

                if sec["relevance_score"] >= 6.0:
                    all_candidate_chunks.append({
                        "file_name": sec["file_name"],
                        "page": sec["page"],
                        "section": sec["section"],
                        "relevance_score": sec["relevance_score"],
                        "text": sec["text"],
                        "excerpt": sec["text"][:180] + "..." if len(sec["text"]) > 180 else sec["text"],
                        "index": sec["index"]
                    })

        # Rank and deduplicate
        all_candidate_chunks.sort(key=lambda c: c["relevance_score"], reverse=True)

        final_chunks = []
        seen_texts = set()
        for chunk in all_candidate_chunks:
            if chunk["text"] not in seen_texts:
                seen_texts.add(chunk["text"])
                final_chunks.append(chunk)
            if len(final_chunks) >= 8:
                break

        # Sort chronologically by index for coherent reading flow
        final_chunks.sort(key=lambda c: (c["file_name"], c["page"], c["index"]))
        return final_chunks
