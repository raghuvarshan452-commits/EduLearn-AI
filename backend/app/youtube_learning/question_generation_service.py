"""
University Examination Question Generation Service for YouTube Lectures.
Generates distinct 2-Mark, 5-Mark, and 10-Mark exam-oriented practice questions
grounded strictly in the processed lecture transcript.
"""
import re
from typing import List, Dict, Any

from app.core.config import settings
from app.services.gemini_service import GeminiAIService
from app.youtube_learning.schemas import VideoMetadata


def generate_exam_questions(
    metadata: VideoMetadata,
    smart_notes: Dict[str, Any],
    transcript_text: str,
) -> Dict[str, Any]:
    """Generates mark-tiered university examination questions grounded in the lecture."""
    word_count = len((transcript_text or "").split())

    if settings.GEMINI_API_KEY and GeminiAIService.get_client():
        sys_inst = (
            "You are a university examination paper setter. Generate exam-oriented practice questions "
            "strictly from the supplied lecture notes and transcript. Never repeat the same question across "
            "2-mark, 5-mark, and 10-mark categories. Match answer depth strictly to mark allocation: "
            "2-mark = concise definition/concept (2-3 sentences); "
            "5-mark = structured explanation with key points & example; "
            "10-mark = comprehensive essay with Introduction, Detailed Analysis, Examples/Applications, and Conclusion. "
            "Return strictly valid JSON."
        )
        prompt = f"""Generate university exam-oriented practice questions for: {metadata.title}

ACADEMICALLY PROCESSED LECTURE NOTES (Generate strictly from these academic concepts, never from greetings or conversational filler):
Overview: {smart_notes.get('overview', '')}
Core Concepts: {smart_notes.get('core_concepts', [])}
Definitions: {smart_notes.get('important_definitions', [])}
Formulas & Procedures: {smart_notes.get('formulas_and_procedures', [])}
Detailed Notes: {str(smart_notes.get('detailed_notes_markdown', ''))[:7000]}

Return strictly JSON:
{{
  "two_marks": [
    {{"question": "Direct 2-mark question?", "answer": "Concise 2-3 sentence exam answer.", "marks": 2, "key_points": [], "timestamp": "MM:SS", "grounding": "Transcript Grounded"}}
  ],
  "five_marks": [
    {{"question": "Explanatory or comparison 5-mark question?", "answer": "Structured markdown answer with **headings** and bullet points.", "marks": 5, "key_points": ["Point 1", "Point 2"], "timestamp": "MM:SS", "grounding": "Transcript Grounded"}}
  ],
  "ten_marks": [
    {{"question": "Comprehensive 10-mark essay question?", "answer": "### Introduction\\n...\\n\\n### Detailed Explanation\\n...\\n\\n### Example & Application\\n...\\n\\n### Conclusion\\n...", "marks": 10, "key_points": ["Introduction", "Core Mechanism", "Applications", "Conclusion"], "timestamp": "MM:SS", "grounding": "Transcript Grounded"}}
  ]
}}"""

        raw = GeminiAIService._call_gemini_json(
            prompt=prompt,
            system_instruction=sys_inst,
            thinking_level=settings.THINKING_LEVEL_ASSESSMENT,
        )
        if isinstance(raw, dict) and (raw.get("two_marks") or raw.get("five_marks") or raw.get("ten_marks")):
            from app.services.ai_output_validator import validate_and_deduplicate_questions

            two_m, _ = validate_and_deduplicate_questions(raw.get("two_marks", []), source_corpus=transcript_text)
            five_m, _ = validate_and_deduplicate_questions(raw.get("five_marks", []), source_corpus=transcript_text)
            ten_m, _ = validate_and_deduplicate_questions(raw.get("ten_marks", []), source_corpus=transcript_text)

            insufficient = {}
            if not two_m:
                insufficient["two_marks"] = "Insufficient lecture content for 2-mark questions."
            if not five_m:
                insufficient["five_marks"] = "Insufficient lecture content for 5-mark questions."
            if not ten_m:
                insufficient["ten_marks"] = "Insufficient lecture content for 10-mark questions."
            return {
                "disclaimer": "AI-generated exam-oriented practice questions based on the lecture transcript.",
                "two_marks": two_m[:5],
                "five_marks": five_m[:4],
                "ten_marks": ten_m[:2],
                "insufficient_notes": insufficient,
            }

    return _deterministic_exam_questions(metadata, smart_notes, word_count)


def _deterministic_exam_questions(
    metadata: VideoMetadata,
    smart_notes: Dict[str, Any],
    word_count: int,
) -> Dict[str, Any]:
    """Builds non-overlapping, mark-appropriate exam questions strictly from Smart Notes."""
    two_marks: List[Dict[str, Any]] = []
    five_marks: List[Dict[str, Any]] = []
    ten_marks: List[Dict[str, Any]] = []
    insufficient: Dict[str, str] = {}

    defs = smart_notes.get("important_definitions", [])
    concepts = smart_notes.get("core_concepts", [])
    refs = smart_notes.get("video_references", [])

    # 2-Mark Questions from definitions & concise concept points
    for d in defs[:4]:
        two_marks.append({
            "question": f"Define {d['term']}.",
            "answer": d["definition"],
            "marks": 2,
            "key_points": [],
            "timestamp": refs[0]["timestamp"] if refs else None,
            "grounding": "Transcript Grounded",
        })

    if len(two_marks) < 2 and concepts:
        for idx, c in enumerate(concepts[:3]):
            two_marks.append({
                "question": f"What is meant by {c['title'].split(':', 1)[-1].strip()}?",
                "answer": c["explanation"],
                "marks": 2,
                "key_points": [],
                "timestamp": refs[idx]["timestamp"] if idx < len(refs) else None,
                "grounding": "Transcript Grounded",
            })

    # 5-Mark Questions from core concepts (skipping concepts used exclusively for 2m if possible)
    start_idx = 1 if len(concepts) > 2 and len(defs) == 0 else 0
    for idx, c in enumerate(concepts[start_idx : start_idx + 3]):
        pts = c.get("points") or []
        ans_lines = [c["explanation"]]
        if pts:
            ans_lines.append("\n**Key Points:**")
            ans_lines.extend([f"- {p}" for p in pts])
        five_marks.append({
            "question": f"Explain {c['title'].split(':', 1)[-1].strip()} with its key points.",
            "answer": "\n".join(ans_lines),
            "marks": 5,
            "key_points": pts[:3],
            "timestamp": refs[idx]["timestamp"] if idx < len(refs) else None,
            "grounding": "Transcript Grounded",
        })

    # 10-Mark Comprehensive Question if lecture has sufficient depth (>= 120 words)
    if word_count >= 120 and concepts:
        overview = smart_notes.get("overview", "")
        detailed = smart_notes.get("detailed_notes_markdown", "")
        takeaways = smart_notes.get("key_takeaways", [])
        conclusion = " ".join(takeaways[:2]) if takeaways else "These principles form the foundation of the topic discussed in the lecture."

        essay_answer = (
            f"### Introduction\n{overview}\n\n"
            f"### Detailed Explanation\n{detailed[:2500]}\n\n"
            f"### Conclusion\n{conclusion}"
        )
        ten_marks.append({
            "question": f"Discuss in detail the core concepts and principles covered in '{metadata.title}'.",
            "answer": essay_answer,
            "marks": 10,
            "key_points": ["Introduction", "Core Mechanisms & Concepts", "Examples", "Conclusion"],
            "timestamp": refs[0]["timestamp"] if refs else None,
            "grounding": "Transcript Grounded",
        })
    else:
        insufficient["ten_marks"] = "The lecture transcript is too brief to support a full 10-mark essay question without inventing external content."

    if not two_marks:
        insufficient["two_marks"] = "Insufficient explicit definitions or concise concepts found in the transcript."
    if not five_marks:
        insufficient["five_marks"] = "Insufficient multi-point explanations found in the transcript."

    return {
        "disclaimer": "AI-generated exam-oriented practice questions based on the lecture transcript.",
        "two_marks": two_marks,
        "five_marks": five_marks,
        "ten_marks": ten_marks,
        "insufficient_notes": insufficient,
    }

