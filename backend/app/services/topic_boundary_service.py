import re
from typing import List, Dict, Any, Optional, Tuple

class TopicBoundaryService:
    """
    Topic Boundary Engine:
    Detects where a syllabus topic begins and ends in course material.
    Ensures that content from preceding or subsequent topics does not leak
    into the selected topic's context.
    """

    GENERIC_SUBJECT_TERMS = {
        "ai", "artificial", "intelligence", "system", "systems", "technology", "technologies",
        "computer", "science", "engineering", "module", "unit", "chapter", "section", "lecture",
        "notes", "overview", "introduction", "basics", "concept", "concepts", "fundamentals",
        "dbms", "database", "data", "network", "networking", "operating", "os"
    }

    @staticmethod
    def extract_distinctive_tokens(text: str, subject_name: str = "") -> List[str]:
        """Extracts distinctive, non-generic search tokens from a topic title (Unicode/Tamil-aware)."""
        if not text:
            return []
        text_lower = text.lower()
        # Preserve Tamil Unicode (\u0B80-\u0BFF including vowel signs & pulli), English, numbers, and hyphens
        tokens = re.findall(r"[A-Za-z0-9\u0B80-\u0BFF][A-Za-z0-9\u0B80-\u0BFF\u2013\u2014-]{1,}", text_lower)
        # Also extract 4-digit years or year ranges like 1980, 1987, 1980-1987
        years = re.findall(r"\b(19\d\d|20\d\d)\b", text)

        subject_tokens = set(re.findall(r"[A-Za-z0-9\u0B80-\u0BFF]{2,}", (subject_name or "").lower()))
        filter_set = TopicBoundaryService.GENERIC_SUBJECT_TERMS.union(subject_tokens)

        distinctive = [t for t in tokens if t not in filter_set and len(t) > 1]
        for y in years:
            if y not in distinctive:
                distinctive.append(y)
        return distinctive

    @classmethod
    def segment_document(cls, extracted_text: str, file_name: str = "Course Document") -> List[Dict[str, Any]]:
        """
        Segments document into parsed paragraphs with tracked headings, page numbers,
        and heading boundary indicators.
        """
        if not extracted_text:
            return []

        raw_paras = [p.strip() for p in extracted_text.split("\n\n") if p.strip()]
        paragraphs = []
        current_heading = "Course Material"
        current_page = 1
        running_words = 0

        for idx, para in enumerate(raw_paras):
            # Page number tracking
            page_match = re.search(r"--- (?:Page|Slide) (\d+)", para)
            if page_match:
                current_page = int(page_match.group(1))
            else:
                running_words += len(para.split())
                current_page = max(1, (running_words // 350) + 1)

            # Clean raw tags
            clean_para = re.sub(r"^--- (?:Page|Slide|Document:).*?---\s*", "", para, flags=re.MULTILINE).strip()
            if not clean_para:
                continue

            lines = [l.strip() for l in clean_para.split("\n") if l.strip()]
            first_line = lines[0] if lines else ""
            is_heading = False
            heading_title = ""

            # Detect if paragraph starts with or is a structural heading
            if len(first_line) < 85:
                is_sentence = first_line.endswith(".") and not first_line.startswith("#")
                if not is_sentence and (
                    first_line.startswith("#")
                    or re.match(r"^(UNIT|CHAPTER|MODULE|SECTION|\d+\.|\d+\.\d+)\s+", first_line, re.IGNORECASE)
                    or (first_line.isupper() and len(first_line) > 3)
                    or first_line.endswith(":")
                    or any(re.search(rf"\b{pat}\b", first_line, re.IGNORECASE) for pat in [
                        r"boom of ai", r"history of", r"golden years", r"ai winter", r"emergence of",
                        r"types of", r"intelligent agents", r"problem-solving", r"search algorithm",
                        r"breadth-first", r"depth-first", r"depth-limited", r"uniform-cost",
                        r"advantages of", r"disadvantages of", r"what is", r"why artificial", r"goals of"
                    ])
                ):
                    is_heading = True
                    heading_title = re.sub(r"^[#\s\d.:]+", "", first_line).strip(" :.-?")
                    if heading_title:
                        current_heading = heading_title

            paragraphs.append({
                "para_idx": idx,
                "file_name": file_name,
                "page": current_page,
                "heading": current_heading,
                "is_heading": is_heading,
                "heading_title": heading_title if is_heading else "",
                "text": clean_para
            })

        return paragraphs

    @classmethod
    def find_topic_boundary(
        cls,
        paragraphs: List[Dict[str, Any]],
        topic_name: str,
        subject_name: str = "",
        unit_name: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """
        Finds the exact start and end paragraph indices and page bounds for a topic.
        Returns boundary metadata and the strictly bounded paragraphs.
        """
        if not paragraphs or not topic_name:
            return None

        from app.services.document_parser import DocumentParserService
        norm_topic = DocumentParserService.normalize_topic_name(topic_name).lower()
        raw_topic = topic_name.strip().lower()
        distinctive_tokens = cls.extract_distinctive_tokens(topic_name, subject_name)

        start_idx = -1
        matched_heading = ""
        best_score = 0.0

        for p in paragraphs:
            idx = p["para_idx"]
            txt_lower = p["text"].lower()
            h_title = p["heading_title"].lower() if p["is_heading"] else ""
            h_curr = p["heading"].lower()

            score = 0.0

            # 1. Exact match in heading title
            if norm_topic and h_title == norm_topic:
                score += 75.0
            elif norm_topic and (norm_topic in h_title or h_title in norm_topic):
                score += 50.0
            elif raw_topic and (raw_topic in h_title or h_title in raw_topic):
                score += 50.0

            # Penalize Unit wrapper headings and exam question headings when looking for actual topic content
            if h_title and re.match(r"^(?:unit|module)\s+[ivxl\d]+\b", h_title):
                score -= 30.0
            if any(marker in txt_lower for marker in ["possible questions", "april / may", "april/may", "november/december", "nov / dec"]):
                score -= 35.0

            # 2. Distinctive token matching on heading
            if distinctive_tokens and h_title:
                matches = sum(1 for tok in distinctive_tokens if tok in h_title)
                if matches == len(distinctive_tokens):
                    score += 45.0
                elif matches > 0:
                    score += matches * 15.0

            # 3. Match in current heading if not heading line
            if distinctive_tokens and h_curr:
                matches = sum(1 for tok in distinctive_tokens if tok in h_curr)
                if matches == len(distinctive_tokens):
                    score += 35.0

            # 4. Lead sentence match if no heading match
            if p["is_heading"] is False and distinctive_tokens:
                first_sentence = (txt_lower.split(".")[0] if "." in txt_lower else txt_lower[:80])
                matches = sum(1 for tok in distinctive_tokens if tok in first_sentence)
                if matches == len(distinctive_tokens):
                    score += 25.0

            if score > best_score and score >= 25.0:
                best_score = score
                start_idx = idx
                matched_heading = p["heading_title"] or p["heading"]

        if start_idx == -1:
            return None

        # Determine topic boundary terminus: find the NEXT distinct heading
        end_idx = len(paragraphs)

        for p in paragraphs[start_idx + 1:]:
            idx = p["para_idx"]
            if p["is_heading"]:
                h_candidate = p["heading_title"].lower()
                # If this is a different heading and not just a sub-bullet inside the same topic
                if h_candidate and h_candidate != matched_heading.lower():
                    # Check if the candidate heading contains all the distinctive tokens of the current topic
                    overlap = sum(1 for tok in distinctive_tokens if tok in h_candidate)
                    if not (distinctive_tokens and overlap == len(distinctive_tokens)):
                        end_idx = idx
                        break

        # Max bound window safety: a topic typically spans 1 to 12 paragraphs in slides/course notes
        if end_idx - start_idx > 15:
            end_idx = start_idx + 15

        bounded_paras = paragraphs[start_idx:end_idx]
        if not bounded_paras:
            return None

        start_page = bounded_paras[0]["page"]
        end_page = bounded_paras[-1]["page"]

        return {
            "topic_name": topic_name,
            "normalized_topic": norm_topic,
            "matched_heading": matched_heading,
            "start_para_idx": start_idx,
            "end_para_idx": end_idx,
            "start_page": start_page,
            "end_page": end_page,
            "paragraph_count": len(bounded_paras),
            "paragraphs": bounded_paras
        }

