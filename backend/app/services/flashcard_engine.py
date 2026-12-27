"""
Source-Grounded Academic Flashcard Generation & Validation Engine.

Pipeline:
  1. clean_topic_label    -> normalizes raw syllabus headings into clean academic topic names
  2. clean_source_chunks  -> removes exam-paper headers, page noise, and question-bank clutter
  3. generate_deck        -> synthesizes via Gemini (when configured) or structured academic
                             knowledge extraction, followed by strict quality & duplicate checks
"""
import json
import re
import logging
from typing import List, Dict, Any, Optional

from app.core.config import settings

logger = logging.getLogger("FlashcardEngine")

_FORBIDDEN_Q_PATTERNS = (
    "what is stated regarding",
    "what is mentioned about",
    "what is included under",
    "what does the document say",
    "explain the significance of",
    "definition of year ",
)

_EXAM_NOISE_RE = re.compile(
    r"(?:\(\s*(?:april|november|may|dec|nov|jan|feb|mar|jun|jul|aug|sep|oct)[\s/]*(?:may|dec|20\d\d|19\d\d)?[^)]*\)|"
    r"\bpossible questions\b|\(\s*\d{1,2}\s*\)\s*$)",
    re.IGNORECASE,
)

_STOPWORDS = {
    "what", "is", "are", "the", "in", "of", "and", "a", "an", "to", "how",
    "does", "do", "define", "explain", "why", "which", "primary", "core",
    "main", "key", "following", "about", "context", "between", "differentiate",
}


def clean_topic_label(topic_name: Optional[str]) -> str:
    """Turn raw PDF headings like 'Intelligent Agents:' or 'So, we can define AI as:' into clean titles."""
    if not topic_name:
        return "Core Concepts"
    t = topic_name.strip()
    t = re.sub(r"^(?:so,\s*we\s*can\s*define|we\s*can\s*define|following\s*are\s*the|introduction\s*to)\s+", "", t, flags=re.IGNORECASE)
    t = re.sub(r"\bpossible questions\b", "", t, flags=re.IGNORECASE)
    t = re.sub(r"\s+as\s*:\s*$", "", t, flags=re.IGNORECASE)
    t = t.strip(" :.-–—?")
    return t or topic_name.strip(" :.-–—")


def normalize_question(q: str) -> str:
    q_clean = re.sub(r"[^\w\s]", "", q.lower()).strip()
    words = [w.rstrip("s") for w in q_clean.split() if w not in _STOPWORDS]
    return " ".join(words)


def is_duplicate_question(q1: str, q2: str) -> bool:
    n1_str = normalize_question(q1)
    n2_str = normalize_question(q2)
    if not n1_str or not n2_str:
        return False
    if n1_str == n2_str:
        return True
    n1, n2 = set(n1_str.split()), set(n2_str.split())
    jaccard = len(n1 & n2) / len(n1 | n2)
    return jaccard > 0.55


def is_legacy_broken_card(question: str, answer: str) -> bool:
    """Identifies legacy low-quality cards that should be purged rather than served."""
    ql = (question or "").lower()
    al = (answer or "").strip().lower()
    if any(pat in ql for pat in _FORBIDDEN_Q_PATTERNS):
        return True
    if ql.startswith("in ") and "what is stated" in ql:
        return True
    if len(al.split()) < 4 or al == ql:
        return True
    return False


class FlashcardEngine:
    # -----------------------------------------------------------------------
    # 1. SOURCE CLEANING (strip exam paper headers & noise, keep pages)
    # -----------------------------------------------------------------------
    @staticmethod
    def clean_source_chunks(chunks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        cleaned: List[Dict[str, Any]] = []
        seen_texts = set()

        for c in chunks or []:
            raw = (c.get("text") or "").strip()
            if not raw:
                continue

            # Split multi-line chunk and clean each line
            good_lines = []
            for line in raw.splitlines():
                ln = re.sub(r"\s+", " ", line).strip()
                if not ln:
                    continue
                # Skip pure exam-question prompts or syllabus index lines
                if re.search(r"\b(?:APRIL\s*/\s*MAY|NOVEMBER\s*/\s*DECEMBER)\s*\d{4}\b", ln, re.IGNORECASE):
                    continue
                if re.match(r"^(?:possible questions|list down|define\s+.+\(\d+\)|explain\s+.+\(\d+\))$", ln, re.IGNORECASE):
                    continue
                if re.match(r"^(?:UNIT\s+[IVXL\d]+|DEPARTMENT OF)\b", ln, re.IGNORECASE):
                    continue
                # Strip inline exam tags like (APRIL/MAY 2021)
                ln = _EXAM_NOISE_RE.sub("", ln).strip(" -")
                if len(ln.split()) >= 3:
                    good_lines.append(ln)

            joined = "\n".join(good_lines).strip()
            if not joined or joined.lower() in seen_texts:
                continue
            seen_texts.add(joined.lower())
            cleaned.append({
                "text": joined,
                "page": c.get("page", 1),
                "file_name": c.get("file_name", "Course Notes"),
                "section": c.get("section", ""),
            })

        return cleaned

    # -----------------------------------------------------------------------
    # 2. CARD VALIDATION ENGINE
    # -----------------------------------------------------------------------
    @staticmethod
    def validate_card(card: Dict[str, Any], topic_label: str) -> bool:
        q = str(card.get("question", "")).strip()
        a = str(card.get("answer", "")).strip()
        if len(q) < 12 or len(a.split()) < 6:
            return False

        ql = q.lower()
        al = a.lower()
        if any(pat in ql for pat in _FORBIDDEN_Q_PATTERNS):
            return False
        if ql.rstrip("?").strip() == topic_label.lower() and not ql.startswith(("what ", "why ", "how ", "when ", "which ")):
            return False
        if al == ql or al == topic_label.lower():
            return False
        # Reject truncated ellipsis in question
        if "..." in q:
            return False
        return True

    # -----------------------------------------------------------------------
    # 3. STRUCTURED ACADEMIC EXTRACTION (when LLM is unavailable)
    # -----------------------------------------------------------------------
    @classmethod
    def extract_academic_cards(
        cls,
        subject: str,
        topic: str,
        cleaned_chunks: List[Dict[str, Any]],
        count: int,
        existing_questions: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        topic_label = clean_topic_label(topic)
        cards: List[Dict[str, Any]] = []
        seen_q: List[str] = list(existing_questions or [])

        def try_add(q: str, a: str, card_type: str, cog: str, diff: str, page: int, fname: str):
            item = {
                "question": q.strip(),
                "answer": a.strip(),
                "card_type": card_type,
                "cognitive_level": cog,
                "difficulty": diff,
                "source_reference": f"{fname} (p. {page}) — {topic_label}",
            }
            if not cls.validate_card(item, topic_label):
                return
            if any(is_duplicate_question(item["question"], eq) for eq in seen_q):
                return
            seen_q.append(item["question"])
            cards.append(item)

        # Collect structured elements across chunks with their page provenance
        bullets_by_page: List[tuple] = []
        paragraphs: List[tuple] = []
        expect_list_items = False

        for ch in cleaned_chunks:
            page = ch.get("page", 1)
            fname = ch.get("file_name", f"{subject} Notes")
            for raw_line in ch["text"].splitlines():
                ln = raw_line.strip()
                if not ln:
                    continue

                # A. Historical Year Milestones (e.g. "Year 1943: Warren McCulloch...")
                ym = re.match(r"^(?:Year\s+)?(19\d{2}|20\d{2})\s*[:–—\-]\s*(.+)$", ln, re.IGNORECASE)
                if ym:
                    expect_list_items = False
                    year, event = ym.group(1), ym.group(2).strip()
                    if len(event.split()) >= 6:
                        try_add(
                            q=f"What key milestone in {topic_label} occurred in {year}?",
                            a=f"In **{year}**, {event}",
                            card_type="concept",
                            cog="recall",
                            diff="easy",
                            page=page,
                            fname=fname,
                        )
                    continue

                # Lead-in line ending with ":" (e.g. "Following are the main goals of AI:")
                if ln.endswith(":") and len(ln.split()) <= 14:
                    expect_list_items = True
                    continue

                # B. Bullet points / list items (or unbulleted short items following a lead-in)
                if re.match(r"^[●•\-*]\s+", ln) or re.match(r"^\d+[.)]\s+", ln) or (
                    expect_list_items and 2 <= len(ln.split()) <= 14 and not ln.endswith(".")
                ):
                    clean_b = re.sub(r"^[●•\-*\d.)]+\s*", "", ln).strip()
                    if len(clean_b.split()) >= 2:
                        bullets_by_page.append((clean_b, page, fname))
                    continue
                else:
                    expect_list_items = False

                # C. Definition / Term-Colon patterns
                dm = re.match(r"^([A-Z][A-Za-z0-9\s\-]{2,40})\s*[:–—]\s*(.{25,})$", ln)
                im = re.match(
                    r"^((?:An?\s+)?[A-Z][A-Za-z0-9\s\-]{2,40}?)\s+(?:is defined as|refers to|means|is an?|are)\s+(.{25,})$",
                    ln,
                )
                if dm and not dm.group(1).lower().startswith("year"):
                    term, body = dm.group(1).strip(), dm.group(2).strip()
                    if 1 <= len(term.split()) <= 5:
                        tl = topic_label.lower()
                        if "disadvantage" in tl or "limitation" in tl:
                            q_term = f"Why is {term} considered a limitation or disadvantage in {subject}?"
                            c_type = "technical"
                        elif "advantage" in tl or "benefit" in tl:
                            q_term = f"How does {term} serve as an advantage of {subject}?"
                            c_type = "technical"
                        else:
                            q_term = f"What is {term} in {subject}?"
                            c_type = "definition"
                        try_add(
                            q=q_term,
                            a=f"**{term}**: {body}",
                            card_type=c_type,
                            cog="understanding" if c_type == "technical" else "recall",
                            diff="easy" if c_type == "definition" else "medium",
                            page=page,
                            fname=fname,
                        )
                        continue
                elif im:
                    term = re.sub(r"^(?:An?\s+)", "", im.group(1).strip(), flags=re.IGNORECASE)
                    body = im.group(2).strip()
                    excluded_terms = {"it", "this", "they", "here", "there", "following", "below", "these", "some", "every", "various"}
                    if 1 <= len(term.split()) <= 5 and term.lower() not in excluded_terms:
                        try_add(
                            q=f"What is {term}?",
                            a=f"**{term}** {body}" if body[0].islower() else f"**{term}**: {body}",
                            card_type="definition",
                            cog="recall",
                            diff="easy",
                            page=page,
                            fname=fname,
                        )
                        continue

                if len(ln.split()) >= 10:
                    paragraphs.append((ln, page, fname))

                if len(cards) >= count:
                    break
            if len(cards) >= count:
                break

        # D. Grouped Bullet Points -> Technical / Process / Characteristics card
        if len(bullets_by_page) >= 2 and len(cards) < count:
            sample_bullets = bullets_by_page[:5]
            b_page = sample_bullets[0][1]
            b_fname = sample_bullets[0][2]
            bullet_md = "\n".join([f"• {b[0]}" for b in sample_bullets])

            tl = topic_label.lower()
            if any(w in tl for w in ["step", "process", "algorithm", "search", "procedure", "working"]):
                q_text = f"What are the key steps or principles of {topic_label}?"
                c_type = "process"
            elif any(w in tl for w in ["advantage", "benefit", "merit"]):
                q_text = f"What are the main advantages of {topic_label.replace('Advantages of ', '').replace('advantages of ', '')}?"
                c_type = "technical"
            elif any(w in tl for w in ["disadvantage", "limitation", "drawback"]):
                q_text = f"What are the key disadvantages or limitations of {topic_label.replace('Disadvantages of ', '').replace('disadvantages of ', '')}?"
                c_type = "technical"
            elif any(w in tl for w in ["goal", "objective"]):
                q_text = f"What are the primary {topic_label.lower()}?"
                c_type = "concept"
            else:
                q_text = f"What are the key components or characteristics of {topic_label}?"
                c_type = "technical"

            try_add(
                q=q_text,
                a=bullet_md,
                card_type=c_type,
                cog="understanding",
                diff="medium",
                page=b_page,
                fname=b_fname,
            )

        # E. Explanatory Paragraphs -> Conceptual Understanding cards
        for para_text, page, fname in paragraphs:
            if len(cards) >= count:
                break
            # Skip generic filler
            if re.match(r"^(?:in today's world|here, one of|let us|we will)", para_text, re.IGNORECASE):
                continue

            tl = topic_label.lower()
            if tl.startswith(("why ", "how ", "what ")):
                q_text = f"{topic_label}?" if not topic_label.endswith("?") else topic_label
            else:
                q_text = f"Explain the core concept of {topic_label}."

            # If we already have a general concept card for this topic, form a specific question from the paragraph's subject
            if any(is_duplicate_question(q_text, eq) for eq in seen_q):
                # Look for a capitalized phrase or key noun in the paragraph
                subj_m = re.match(r"^([A-Z][A-Za-z0-9\s\-]{3,35}?)\s+(?:can|helps|uses|allows|involves|requires|consists)\b", para_text)
                if subj_m:
                    q_text = f"How does {subj_m.group(1).strip()} operate in {topic_label}?"
                else:
                    continue

            try_add(
                q=q_text,
                a=para_text,
                card_type="concept",
                cog="understanding",
                diff="medium",
                page=page,
                fname=fname,
            )

        return cards[:count]

    # -----------------------------------------------------------------------
    # 4. MASTER ORCHESTRATOR (LLM + Validation + Fallback)
    # -----------------------------------------------------------------------
    @classmethod
    def generate_deck(
        cls,
        subject: str,
        topic: str,
        unit: Optional[str],
        chunks: List[Dict[str, Any]],
        count: int = 8,
        existing_questions: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        cleaned_chunks = cls.clean_source_chunks(chunks)
        if not cleaned_chunks:
            return []

        topic_label = clean_topic_label(topic)
        source_text = "\n\n".join([f"[Page {c['page']}] {c['text']}" for c in cleaned_chunks])[:8000]

        if len(source_text.split()) < 15:
            return []

        # Try Gemini when API key is configured
        if settings.GEMINI_API_KEY:
            from app.services.gemini_service import GeminiAIService
            from app.services.prompts import flashcard_generation as fc_prompts

            if GeminiAIService.get_client():
                prompt = fc_prompts.build_flashcard_generation_prompt(
                    subject=subject,
                    topic=topic_label,
                    unit=unit,
                    count=count,
                    source_text=source_text,
                    existing_questions=existing_questions,
                )
                raw_data = GeminiAIService._call_gemini_json(
                    prompt=prompt,
                    system_instruction=fc_prompts.FLASHCARD_GENERATION_SYSTEM_INSTRUCTION,
                    thinking_level=settings.THINKING_LEVEL_ASSESSMENT,
                )
                if isinstance(raw_data, dict) and "cards" in raw_data:
                    raw_data = raw_data["cards"]
                if isinstance(raw_data, list) and raw_data:
                    validated: List[Dict[str, Any]] = []
                    seen_q = list(existing_questions or [])
                    for item in raw_data:
                        card = {
                            "question": str(item.get("question", "")).strip(),
                            "answer": str(item.get("answer", "")).strip(),
                            "card_type": str(item.get("card_type") or item.get("question_type") or "concept").lower(),
                            "cognitive_level": str(item.get("cognitive_level", "understanding")).lower(),
                            "difficulty": str(item.get("difficulty", "medium")).lower(),
                            "source_reference": str(item.get("source_reference") or f"{subject} Notes — {topic_label}"),
                        }
                        if cls.validate_card(card, topic_label) and not any(
                            is_duplicate_question(card["question"], eq) for eq in seen_q
                        ):
                            seen_q.append(card["question"])
                            validated.append(card)
                    if validated:
                        return validated[:count]

        # Deterministic academic knowledge extraction fallback
        return cls.extract_academic_cards(
            subject=subject,
            topic=topic,
            cleaned_chunks=cleaned_chunks,
            count=count,
            existing_questions=existing_questions,
        )
