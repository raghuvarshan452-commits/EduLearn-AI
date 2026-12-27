import re
from typing import List, Dict, Any, Optional, Set, Tuple

class QuestionDeduplicator:
    """
    Maintains subject-level question fingerprints to prevent identical
    or generic questions (e.g. 'Define AI') from repeating across multiple topics.
    """
    _seen_fingerprints: Dict[str, Set[str]] = {}

    @staticmethod
    def fingerprint(question_text: str) -> str:
        """Computes a normalized fingerprint of a question."""
        if not question_text:
            return ""
        q_clean = question_text.lower().strip()
        # Strip question marks, punctuation, and leading numbers
        q_clean = re.sub(r"^[0-9.)\s]+", "", q_clean)
        q_clean = re.sub(r"[^\w\s]", "", q_clean)
        words = [w for w in q_clean.split() if len(w) > 2]
        return " ".join(sorted(words))

    @classmethod
    def register_question(cls, subject_name: str, question_text: str):
        sub_key = (subject_name or "default").lower().strip()
        if sub_key not in cls._seen_fingerprints:
            cls._seen_fingerprints[sub_key] = set()
        cls._seen_fingerprints[sub_key].add(cls.fingerprint(question_text))

    @classmethod
    def is_duplicate_across_subject(cls, subject_name: str, question_text: str) -> bool:
        sub_key = (subject_name or "default").lower().strip()
        if sub_key not in cls._seen_fingerprints:
            return False
        fp = cls.fingerprint(question_text)
        return fp in cls._seen_fingerprints[sub_key]

    @classmethod
    def clear_cache(cls, subject_name: Optional[str] = None):
        if subject_name:
            sub_key = subject_name.lower().strip()
            cls._seen_fingerprints.pop(sub_key, None)
        else:
            cls._seen_fingerprints.clear()


class SemanticQualityValidator:
    """
    Validates generated study material before saving:
    1. Topic relevance: rejects generic subject-level questions.
    2. Topic boundary compliance: ensures questions specifically address the selected topic.
    3. Artifact cleansing: asserts zero internal metadata leaks (--- Page, --- Document).
    4. Information density: Detailed > Exam Notes > Quick.
    """

    GENERIC_SUBJECT_PATTERNS = [
        r"^define\s+(artificial\s+intelligence|ai|dbms|database|computer\s+network)",
        r"^what\s+is\s+(artificial\s+intelligence|ai|dbms|database|computer\s+network)",
        r"^what\s+are\s+the\s+(two|three|four)?\s*(primary\s+)?goals\s+of\s+(ai|artificial\s+intelligence)",
        r"^what\s+are\s+the\s+four\s+core\s+cognitive\s+capabilities",
        r"^list\s+four\s+major\s+real-world\s+applications\s+of\s+(ai|artificial\s+intelligence)",
        r"^what\s+disciplines\s+contribute\s+to\s+the\s+foundation\s+of\s+ai"
    ]

    @classmethod
    def calculate_topic_relevance(
        cls,
        text: str,
        topic_name: str,
        distinctive_tokens: List[str],
        source_evidence: str = ""
    ) -> float:
        """
        Scores how specifically a question or answer targets the selected topic.
        Returns a score between 0.0 and 1.0.
        """
        if not text:
            return 0.0

        text_lower = text.lower()
        topic_lower = topic_name.lower().strip()

        # Check if text is a known generic pattern
        for pat in cls.GENERIC_SUBJECT_PATTERNS:
            if re.search(pat, text_lower):
                # If the topic itself is NOT the definition topic, generic pattern is heavily penalized
                if "define" not in topic_lower and "what is" not in topic_lower:
                    return 0.15

        score = 0.40  # base validity

        # 1. Exact topic or normalized topic mention
        if topic_lower in text_lower:
            score += 0.45

        # 2. Distinctive tokens presence (e.g. 1980, 1987, boom, expert system)
        if distinctive_tokens:
            matches = sum(1 for tok in distinctive_tokens if tok.lower() in text_lower)
            token_ratio = matches / len(distinctive_tokens)
            score += min(0.40, token_ratio * 0.40)

        # 3. Source evidence corroboration
        if source_evidence:
            ev_lower = source_evidence.lower()
            ev_words = set(re.findall(r"\b\w{3,}\b", ev_lower))
            text_words = set(re.findall(r"\b\w{3,}\b", text_lower))
            overlap = len(text_words.intersection(ev_words))
            if overlap >= 3:
                score += 0.15

        return min(1.0, score)

    @classmethod
    def validate_two_mark_question(
        cls,
        question: str,
        answer: str,
        topic_name: str,
        distinctive_tokens: List[str],
        subject_name: str,
        source_evidence: str = "",
        min_relevance: float = 0.60
    ) -> Tuple[bool, float, str]:
        """
        Validates an individual 2-mark question.
        Returns (is_valid, relevance_score, reason).
        """
        q_lower = question.lower().strip()
        topic_lower = topic_name.lower().strip()

        # Rule 1: Check against generic subject questions for non-definition topics
        is_definition_topic = any(k in topic_lower for k in ["define", "definition", "what is ai", "so, we can define"])
        if not is_definition_topic:
            for pat in cls.GENERIC_SUBJECT_PATTERNS:
                if re.search(pat, q_lower):
                    return False, 0.10, f"Generic subject-level question rejected on specific topic '{topic_name}'"

        # Rule 2: Compute relevance score
        rel_score = cls.calculate_topic_relevance(
            text=f"{question} {answer}",
            topic_name=topic_name,
            distinctive_tokens=distinctive_tokens,
            source_evidence=source_evidence
        )

        if rel_score < min_relevance:
            return False, rel_score, f"Question relevance {rel_score:.2f} below threshold {min_relevance:.2f}"

        # Rule 3: Check cross-topic duplicate
        if QuestionDeduplicator.is_duplicate_across_subject(subject_name, question):
            return False, rel_score, "Question is a duplicate of another question in the subject"

        return True, rel_score, "Valid topic-specific question"

    @classmethod
    def validate_answer_completeness(
        cls,
        question: str,
        answer: str,
        marks: str = "2 Marks",
        topic_name: str = "",
        distinctive_tokens: Optional[List[str]] = None
    ) -> Tuple[bool, float, str]:
        """
        Validates whether an answer actually answers the question and satisfies
        the expected substance/length for the allocated marks:
        - 2 Marks: 2–4 concise, meaningful points/sentences.
        - 3–5 Marks: 4–7 substantive points with an explanation.
        - 10+ Marks: full university structure with sections.
        Returns (is_valid, completeness_score, reason).
        """
        if not answer or len(answer.strip()) < 15:
            return False, 0.0, "Answer is empty or trivial."

        ans_clean = answer.strip()
        words = ans_clean.split()
        num_words = len(words)

        # Check against evasive / non-answer placeholders
        evasive_patterns = [
            r"^ai experienced challenges",
            r"^information not available",
            r"^refer to source notes",
            r"^as mentioned above"
        ]
        for pat in evasive_patterns:
            if re.search(pat, ans_clean, re.IGNORECASE):
                return False, 0.1, f"Evasive or placeholder answer rejected: '{ans_clean[:60]}'"

        points = [p.strip() for p in re.split(r"(?:\n+[*•-]?|\d+\.\s*|[.!?]\s+)", ans_clean) if len(p.strip()) > 8]
        score = 0.50

        if "2" in marks:
            if num_words < 12:
                return False, 0.30, f"2-mark answer is too brief ({num_words} words); requires 2-4 complete points."
            if len(points) >= 2:
                score += 0.30
            else:
                score += 0.15
            if num_words >= 20:
                score += 0.20
        elif "3" in marks or "5" in marks:
            if num_words < 30:
                return False, 0.35, f"3-5 mark answer is too brief ({num_words} words); requires 4-7 points."
            if len(points) >= 4:
                score += 0.30
            else:
                score += 0.15
            if num_words >= 50:
                score += 0.20
        else:
            if num_words < 70:
                return False, 0.30, f"Long answer is too brief ({num_words} words) for university exam structure."
            score += 0.40

        q_words = set(re.findall(r"\b\w{3,}\b", question.lower())) - {
            "what", "when", "where", "which", "explain", "state", "list", "describe", "discuss", "define", "why", "how"
        }
        ans_words = set(re.findall(r"\b\w{3,}\b", ans_clean.lower()))
        if q_words:
            overlap = len(q_words.intersection(ans_words))
            if overlap >= 1:
                score += 0.10

        completeness_score = min(1.0, round(score, 2))
        return (completeness_score >= 0.65), completeness_score, "Answer meets completeness standards."

    @classmethod
    def sanitize_markdown(cls, markdown_text: str) -> str:
        """Strips internal retrieval artifacts from markdown."""
        """Strips internal retrieval artifacts and raw provenance tags from student markdown."""
        if not markdown_text:
            return ""
        cleaned = re.sub(r"^--- (?:Page|Slide|Document:).*?---\s*", "", markdown_text, flags=re.MULTILINE)
        cleaned = re.sub(r"^```(?:markdown)?\s*|```$", "", cleaned.strip(), flags=re.MULTILINE)
        # Strip raw provenance tags like `[SOURCE_VERIFIED]` or [AI_ENRICHED]
        cleaned = re.sub(r"`?\[(?:SOURCE_VERIFIED|AI_ENRICHED)\]`?", "", cleaned)
        cleaned = re.sub(r"\*Status\*:\s*`?[A-Z_]+`?\s*\|?", "", cleaned)
        # Clean double spaces caused by stripped tags
        cleaned = re.sub(r"[ \t]+", " ", cleaned)
        return cleaned.strip()

    @classmethod
    def validate_three_tiers(
        cls,
        detailed_md: str,
        exam_notes_md: str,
        quick_md: str
    ) -> Tuple[bool, str]:
        """Ensures progressive information pyramid: Detailed > Exam Notes > Quick."""
        len_d = len(detailed_md.strip())
        len_e = len(exam_notes_md.strip())
        len_q = len(quick_md.strip())

        if not (len_d > len_e > len_q):
            return False, f"Information density violation: Detailed ({len_d}) > Exam Notes ({len_e}) > Quick ({len_q}) must hold."

        # Check for leaked artifacts
        for label, text in [("Detailed", detailed_md), ("Exam Notes", exam_notes_md), ("Quick", quick_md)]:
            if "--- Page" in text or "--- Document" in text or "--- Slide" in text:
                return False, f"Internal extraction artifact leaked into {label} markdown."

        return True, "All three presentation tiers satisfy quality standards."

