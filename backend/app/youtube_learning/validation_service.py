"""
Content Grounding & Quality Validation Service for YouTube Learning Studio.
"""
import re
from typing import Dict, Any, List, Tuple
from app.youtube_learning.transcript_filter import is_conversational_noise, extract_clean_topic_title


def _norm_q(q: str) -> str:
    return re.sub(r"[^\w\s]", "", (q or "").lower()).strip()


def validate_youtube_study_output(
    smart_notes: Dict[str, Any],
    exam_questions: Dict[str, Any],
    segments: List[Dict[str, Any]],
) -> Tuple[Dict[str, Any], Dict[str, Any], List[str]]:
    """
    Validates Smart Notes and 2/5/10-Mark Exam Questions:
      - Ensures overview and detailed notes are non-empty.
      - Removes empty/incomplete/duplicate questions across categories.
      - Ensures timestamps do not exceed the actual transcript duration.
    Returns (validated_notes, validated_questions, warnings).
    """
    warnings: List[str] = []

    if not smart_notes.get("overview"):
        smart_notes["overview"] = "Overview synthesized from the lecture transcript."
        warnings.append("Overview fallback applied.")

    if not smart_notes.get("detailed_notes_markdown"):
        smart_notes["detailed_notes_markdown"] = smart_notes.get("overview", "")

    # Clean conversational headings from core_concepts
    cleaned_concepts = []
    for idx, c in enumerate(smart_notes.get("core_concepts", []), 1):
        title = str(c.get("title", "")).strip()
        if not title or is_conversational_noise(title):
            title = extract_clean_topic_title(c.get("explanation", ""), f"Core Concept {idx}")
        c["title"] = title
        cleaned_concepts.append(c)
    if cleaned_concepts:
        smart_notes["core_concepts"] = cleaned_concepts

    # Timestamp bounds check
    max_sec = int(segments[-1].get("start", 0)) + 60 if segments else 86400
    valid_refs = []
    for ref in smart_notes.get("video_references", []):
        sec = int(ref.get("start_seconds", 0))
        topic = str(ref.get("topic", "")).strip()
        if topic and is_conversational_noise(topic):
            topic = extract_clean_topic_title(topic, "Lecture Topic")
            ref["topic"] = topic
        if 0 <= sec <= max_sec and ref.get("timestamp"):
            valid_refs.append(ref)
    smart_notes["video_references"] = valid_refs

    # Deduplicate and validate questions across 2m, 5m, 10m (rejecting conversational noise)
    seen_questions = set()
    for cat in ("two_marks", "five_marks", "ten_marks"):
        cleaned_list = []
        for item in exam_questions.get(cat, []):
            q = str(item.get("question", "")).strip()
            a = str(item.get("answer", "")).strip()
            if len(q) < 8 or len(a.split()) < 4 or is_conversational_noise(q):
                continue
            nq = _norm_q(q)
            if nq in seen_questions:
                continue
            seen_questions.add(nq)
            cleaned_list.append(item)
        exam_questions[cat] = cleaned_list

    return smart_notes, exam_questions, warnings

