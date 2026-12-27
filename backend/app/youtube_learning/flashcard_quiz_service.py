"""
YouTube Studio Integration Service for Flashcards and Adaptive Quizzes.
Generates validated flashcards and exam-style quiz questions grounded in
the lecture transcript and Smart Notes, with timestamp alignment.
"""
from typing import List, Dict, Any, Optional

from app.core.config import settings
from app.services.gemini_service import GeminiAIService
from app.services.flashcard_engine import is_legacy_broken_card, is_duplicate_question
from app.services.quiz_engine import QuizEngine


def _find_timestamp_for_text(
    query_text: str,
    video_refs: List[Dict[str, Any]],
    segments: List[Dict[str, Any]],
) -> Dict[str, Any]:
    low = (query_text or "").lower()
    words = [w for w in low.replace("-", " ").split() if len(w) > 3][:6]

    for ref in video_refs or []:
        rt = (ref.get("topic") or "").lower()
        if rt and (rt in low or any(w in rt for w in words)):
            return {
                "timestamp_start": ref.get("start_seconds"),
                "timestamp_label": ref.get("timestamp"),
            }

    best_seg = None
    best_hits = 0
    for seg in segments or []:
        st = (seg.get("text") or "").lower()
        hits = sum(1 for w in words if w in st)
        if hits > best_hits:
            best_hits = hits
            best_seg = seg

    if best_seg and best_hits > 0:
        return {
            "timestamp_start": int(best_seg.get("start", 0)),
            "timestamp_label": best_seg.get("timestamp"),
        }
    return {"timestamp_start": None, "timestamp_label": None}


def generate_youtube_flashcard_items(
    title: str,
    smart_notes: Dict[str, Any],
    segments: List[Dict[str, Any]],
    count: int = 8,
    difficulty: str = "medium",
    topic_filter: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Generates validated Q&A flashcards grounded in the YouTube lecture."""
    video_refs = (smart_notes or {}).get("video_references") or []
    definitions = (smart_notes or {}).get("important_definitions") or []
    core_concepts = (smart_notes or {}).get("core_concepts") or []
    takeaways = (smart_notes or {}).get("key_takeaways") or []

    if topic_filter:
        tf_low = topic_filter.lower()
        filtered_concepts = [c for c in core_concepts if tf_low in (c.get("title") or "").lower()]
        if filtered_concepts:
            core_concepts = filtered_concepts

    cards: List[Dict[str, Any]] = []

    if settings.GEMINI_API_KEY and GeminiAIService.get_client():
        notes_ctx = (
            f"Overview: {(smart_notes or {}).get('overview', '')}\n"
            f"Definitions: {definitions[:10]}\n"
            f"Core Concepts: {core_concepts[:8]}\n"
            f"Formulas/Procedures: {(smart_notes or {}).get('formulas_and_procedures', [])[:6]}\n"
            f"Takeaways: {takeaways[:6]}"
        )
        prompt = f"""Create {count} university-level active-recall flashcards for this YouTube lecture.
LECTURE: {title}
TOPIC FOCUS: {topic_filter or 'Entire Lecture'}
DIFFICULTY: {difficulty}

LECTURE KNOWLEDGE:
{notes_ctx[:10000]}

Return strictly a JSON array of objects:
[
  {{
    "question": "Clear, complete conceptual question (never fill-in-the-blank fragments)",
    "answer": "Accurate, concise 2-4 sentence explanation grounded in the lecture.",
    "topic_name": "Relevant topic name",
    "card_type": "qa",
    "cognitive_level": "understanding",
    "difficulty": "{difficulty}"
  }}
]"""
        parsed = GeminiAIService._call_gemini_json(
            prompt=prompt,
            system_instruction="You are an academic flashcard author. Produce clear, exam-focused Q&A cards.",
            thinking_level="LOW",
        )
        if isinstance(parsed, list):
            for item in parsed:
                if not isinstance(item, dict):
                    continue
                q = (item.get("question") or "").strip()
                a = (item.get("answer") or "").strip()
                if not q or not a or is_legacy_broken_card(q, a):
                    continue
                if any(is_duplicate_question(q, c["question"]) for c in cards):
                    continue
                ts = _find_timestamp_for_text(f"{item.get('topic_name', '')} {q}", video_refs, segments)
                cards.append({
                    "question": q,
                    "answer": a,
                    "topic_name": (item.get("topic_name") or topic_filter or title)[:120],
                    "card_type": item.get("card_type") or "qa",
                    "cognitive_level": item.get("cognitive_level") or "understanding",
                    "difficulty": difficulty,
                    **ts,
                })
                if len(cards) >= count:
                    break

    # Deterministic fallback from definitions and core concepts
    if len(cards) < count:
        for d in definitions:
            term = (d.get("term") or "").strip()
            defn = (d.get("definition") or "").strip()
            if not term or not defn:
                continue
            q = f"Define {term} in the context of {title}."
            if is_legacy_broken_card(q, defn) or any(is_duplicate_question(q, c["question"]) for c in cards):
                continue
            ts = _find_timestamp_for_text(term, video_refs, segments)
            cards.append({
                "question": q,
                "answer": defn,
                "topic_name": topic_filter or term,
                "card_type": "qa",
                "cognitive_level": "recall",
                "difficulty": difficulty,
                **ts,
            })
            if len(cards) >= count:
                break

    if len(cards) < count:
        for c in core_concepts:
            c_title = (c.get("title") or "").strip()
            expl = (c.get("explanation") or "").strip()
            pts = c.get("points") or []
            if not c_title or not expl:
                continue
            q = f"Explain the core principles of {c_title}."
            ans = expl + ((" Key points: " + "; ".join(str(p) for p in pts[:3])) if pts else "")
            if is_legacy_broken_card(q, ans) or any(is_duplicate_question(q, existing["question"]) for existing in cards):
                continue
            ts = _find_timestamp_for_text(c_title, video_refs, segments)
            cards.append({
                "question": q,
                "answer": ans,
                "topic_name": c_title,
                "card_type": "qa",
                "cognitive_level": "understanding",
                "difficulty": difficulty,
                **ts,
            })
            if len(cards) >= count:
                break

    return cards[:count]


def generate_youtube_quiz_items(
    title: str,
    smart_notes: Dict[str, Any],
    segments: List[Dict[str, Any]],
    selected_topics: Optional[List[str]] = None,
    num_questions: int = 5,
    difficulty: str = "medium",
    question_format: str = "mixed",
) -> List[Dict[str, Any]]:
    """
    Generates validated, exam-grade quiz questions from a YouTube lecture,
    reusing QuizEngine.validate_question and attaching timestamp metadata.
    """
    video_refs = (smart_notes or {}).get("video_references") or []
    core_concepts = (smart_notes or {}).get("core_concepts") or []
    definitions = (smart_notes or {}).get("important_definitions") or []

    if selected_topics:
        sel_low = [s.lower() for s in selected_topics]
        matched_concepts = [
            c for c in core_concepts
            if any(s in (c.get("title") or "").lower() for s in sel_low)
        ]
        if matched_concepts:
            core_concepts = matched_concepts

    scope_label = ", ".join(selected_topics) if selected_topics else title
    validated: List[Dict[str, Any]] = []

    if settings.GEMINI_API_KEY and GeminiAIService.get_client():
        transcript_excerpt = "\n".join(
            f"[{s.get('timestamp', '00:00')}] {s.get('text', '')}"
            for s in segments[:45]
        )
        prompt = f"""Generate {num_questions} university examination-grade quiz questions grounded in this lecture.

LECTURE: {title}
TOPIC SCOPE: {scope_label}
DIFFICULTY: {difficulty}
FORMAT: {question_format} (supported: mcq, multiple_correct, true_false, assertion_reason)

SMART NOTES SUMMARY:
Overview: {(smart_notes or {}).get('overview', '')}
Core Concepts: {core_concepts[:8]}
Definitions: {definitions[:10]}

TRANSCRIPT EXCERPT:
{transcript_excerpt[:8000]}

STRICT RULES:
- No incomplete sentences or broken fill-in-the-blank fragments.
- For mcq / assertion_reason: provide exactly 4 meaningful options and 1 unambiguous correct_answer.
- For multiple_correct: provide 4 options and join all correct options with " || ".
- For true_false: options must be ["True", "False"] and correct_answer must be "True" or "False".

Return strictly a JSON array:
[
  {{
    "question_text": "...",
    "question_type": "mcq",
    "options": ["Option A", "Option B", "Option C", "Option D"],
    "correct_answer": "Option A",
    "explanation": "Clear explanation grounded in the lecture.",
    "cognitive_level": "understanding",
    "difficulty": "{difficulty}",
    "topic_name": "Topic Name"
  }}
]"""
        parsed = GeminiAIService._call_gemini_json(
            prompt=prompt,
            system_instruction="You are a university professor writing rigorous assessment questions.",
            thinking_level="LOW",
        )
        if isinstance(parsed, list):
            for raw_q in parsed:
                if not isinstance(raw_q, dict):
                    continue
                t_name = (raw_q.get("topic_name") or scope_label)[:120]
                clean_q = QuizEngine.validate_question(raw_q, t_name)
                if not clean_q:
                    continue
                if any(is_duplicate_question(clean_q["question_text"], v["question_text"]) for v in validated):
                    continue
                ts = _find_timestamp_for_text(f"{t_name} {clean_q['question_text']}", video_refs, segments)
                clean_q["source_reference"] = f"YouTube: {title}"
                clean_q["timestamp_start"] = ts["timestamp_start"]
                clean_q["timestamp_label"] = ts["timestamp_label"]
                validated.append(clean_q)
                if len(validated) >= num_questions:
                    break

    # Deterministic grounded fallback using QuizEngine on synthesized lecture chunks
    if len(validated) < num_questions:
        fallback_chunks = []
        for idx, seg in enumerate(segments[:25], 1):
            if seg.get("text"):
                fallback_chunks.append({
                    "page": idx,
                    "file_name": f"YouTube ({seg.get('timestamp', '00:00')})",
                    "text": seg["text"],
                })
        if not fallback_chunks and (smart_notes or {}).get("detailed_notes_markdown"):
            fallback_chunks.append({
                "page": 1,
                "file_name": title,
                "text": smart_notes["detailed_notes_markdown"],
            })

        if fallback_chunks:
            fallback_qs = QuizEngine.generate_quiz(
                subject_name=(smart_notes or {}).get("subject_area") or title,
                topic_name=scope_label,
                chunks=fallback_chunks,
                num_questions=num_questions - len(validated),
                difficulty=difficulty,
                question_format=question_format,
            )
            for fq in fallback_qs:
                if any(is_duplicate_question(fq["question_text"], v["question_text"]) for v in validated):
                    continue
                ts = _find_timestamp_for_text(fq.get("question_text", ""), video_refs, segments)
                fq["source_reference"] = f"YouTube: {title}"
                fq["timestamp_start"] = ts["timestamp_start"]
                fq["timestamp_label"] = ts["timestamp_label"]
                validated.append(fq)
                if len(validated) >= num_questions:
                    break

    return validated[:num_questions]
