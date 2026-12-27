"""
Ask Your Lecture — AI Doubt Clarification Service for YouTube Learning Studio.
Answers student questions strictly grounded in the lecture transcript and Smart Notes,
supporting follow-up questions, simpler explanations, and 5-mark exam-ready answers.
"""
import re
from typing import List, Dict, Any, Optional

from app.core.config import settings
from app.services.gemini_service import GeminiAIService


def _parse_timestamp_query(question: str) -> Optional[int]:
    """Detects an explicit MM:SS timestamp reference in the student's question."""
    match = re.search(r"\b(\d{1,2}):(\d{2})\b", question or "")
    if not match:
        return None
    mins, secs = int(match.group(1)), int(match.group(2))
    return mins * 60 + secs


def _retrieve_relevant_segments(
    question: str,
    segments: List[Dict[str, Any]],
    limit: int = 8,
) -> List[Dict[str, Any]]:
    """Retrieves transcript segments around a mentioned timestamp or matching keywords."""
    if not segments:
        return []

    target_sec = _parse_timestamp_query(question)
    if target_sec is not None:
        window = [
            s for s in segments
            if abs(float(s.get("start", 0)) - target_sec) <= 90
        ]
        if window:
            return window[:limit]

    stop_words = {"what", "when", "where", "which", "explain", "give", "this", "that", "with", "from", "about", "does", "mark", "simple", "example"}
    tokens = [
        w.lower()
        for w in re.findall(r"[a-zA-Z0-9]+", question or "")
        if len(w) > 2 and w.lower() not in stop_words
    ]
    if not tokens:
        return segments[:limit]

    scored = []
    for seg in segments:
        text_low = (seg.get("text") or "").lower()
        score = sum(1 for tok in tokens if tok in text_low)
        if score > 0:
            scored.append((score, seg))

    scored.sort(key=lambda x: x[0], reverse=True)
    if scored:
        return [s for _, s in scored[:limit]]
    return segments[:min(4, len(segments))]


def answer_lecture_doubt(
    title: str,
    question: str,
    smart_notes: Dict[str, Any],
    segments: List[Dict[str, Any]],
    mode: str = "standard",
    history: Optional[List[Dict[str, str]]] = None,
) -> Dict[str, Any]:
    """
    Answers a student's doubt about the processed lecture.
    mode: 'standard' | 'simple' | 'exam_5mark'
    """
    relevant_segs = _retrieve_relevant_segments(question, segments, limit=10)
    citations = [
        {
            "timestamp": s.get("timestamp", "00:00"),
            "start_seconds": int(s.get("start", 0)),
            "excerpt": (s.get("text") or "")[:180],
        }
        for s in relevant_segs[:4]
        if s.get("text")
    ]

    transcript_context = "\n".join(
        f"[{s.get('timestamp', '00:00')}] {s.get('text', '')}"
        for s in relevant_segs
    )
    notes_overview = (smart_notes or {}).get("overview", "")
    definitions = "\n".join(
        f"- {d.get('term', '')}: {d.get('definition', '')}"
        for d in ((smart_notes or {}).get("important_definitions") or [])[:10]
    )
    concepts = "\n".join(
        f"- {c.get('title', '')}: {c.get('explanation', '')}"
        for c in ((smart_notes or {}).get("core_concepts") or [])[:8]
    )

    history_text = ""
    if history:
        history_text = "\n".join(
            f"{h.get('role', 'student').upper()}: {h.get('content', '')}"
            for h in history[-6:]
        )

    mode_instruction = {
        "simple": "Explain in clear, beginner-friendly language with an intuitive analogy or concrete example.",
        "exam_5mark": "Structure the answer as a complete 5-mark university examination answer (Definition, Core Principles/Working, Example/Application, Key Points).",
    }.get(mode, "Provide a clear, accurate, university-level academic answer.")

    if settings.GEMINI_API_KEY and GeminiAIService.get_client():
        sys_inst = (
            "You are an honest AI Lecture Teaching Assistant in EduLearn AI. "
            "Use the provided lecture transcript excerpts and Smart Notes as your primary knowledge source. "
            "Never claim the lecturer said something that is not in the transcript. "
            "If you add helpful external academic clarification, place it clearly under 'ai_enriched_note'. "
            "If the question is completely outside the lecture's scope, set 'covered_in_lecture' to false and explain honestly."
        )
        prompt = f"""LECTURE TITLE: {title}
MODE INSTRUCTION: {mode_instruction}

LECTURE OVERVIEW:
{notes_overview}

KEY DEFINITIONS & CONCEPTS FROM NOTES:
{definitions}
{concepts}

RELEVANT TRANSCRIPT SEGMENTS (with [MM:SS] timestamps):
<<<
{transcript_context[:8000]}
>>>

RECENT CONVERSATION:
{history_text or 'None'}

STUDENT QUESTION:
{question}

Return strictly valid JSON:
{{
  "answer": "Clear Markdown-formatted answer grounded in the lecture.",
  "covered_in_lecture": true,
  "grounding": "Transcript Grounded",
  "ai_enriched_note": "Optional brief supplementary academic context not explicitly stated by the lecturer, or empty string."
}}"""
        parsed = GeminiAIService._call_gemini_json(
            prompt=prompt,
            system_instruction=sys_inst,
            thinking_level="LOW",
        )
        if isinstance(parsed, dict) and parsed.get("answer"):
            covered = bool(parsed.get("covered_in_lecture", True))
            return {
                "answer": parsed["answer"],
                "covered_in_lecture": covered,
                "grounding": parsed.get("grounding") or ("Transcript Grounded" if covered else "Not Covered in Lecture"),
                "ai_enriched_note": (parsed.get("ai_enriched_note") or "").strip(),
                "citations": citations if covered else [],
            }

    # Deterministic transcript-grounded fallback when Gemini is unavailable
    if not relevant_segs:
        return {
            "answer": "This question does not appear to be covered in the extracted lecture transcript.",
            "covered_in_lecture": False,
            "grounding": "Not Covered in Lecture",
            "ai_enriched_note": "",
            "citations": [],
        }

    excerpt_block = "\n".join(
        f"- **[{s.get('timestamp', '00:00')}]** {s.get('text', '')}"
        for s in relevant_segs[:4]
    )
    prefix = "### 5-Mark Exam Structure\n" if mode == "exam_5mark" else "### Simple Lecture Explanation\n" if mode == "simple" else ""
    return {
        "answer": f"{prefix}Based on the lecture **{title}**, here are the most relevant transcript sections:\n\n{excerpt_block}",
        "covered_in_lecture": True,
        "grounding": "Transcript Grounded",
        "ai_enriched_note": "",
        "citations": citations,
    }
