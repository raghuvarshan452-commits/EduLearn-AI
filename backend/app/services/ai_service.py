import json
import logging
import re
from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta
from app.core.config import settings, validate_ai_model
from app.utils.date_utils import get_now, parse_date, calculate_days_remaining

logger = logging.getLogger(__name__)

try:
    from google import genai
    from google.genai import types
    GENAI_AVAILABLE = True
except ImportError:
    GENAI_AVAILABLE = False

class AIService:
    @staticmethod
    def _call_gemini(prompt: str, system_instruction: Optional[str] = None) -> Optional[str]:
        """Delegate all Gemini requests through the centralized GeminiAIService."""
        from app.services.gemini_service import GeminiAIService
        return GeminiAIService._call_gemini_raw(
            prompt=prompt,
            system_instruction=system_instruction,
        )

    # MODULE 2: Timetable Extraction
    @staticmethod
    def parse_timetable(raw_text: str) -> List[Dict[str, Any]]:
        """
        Extracts subjects, exam dates, order, and confidence score from timetable text.
        Returns empty list if no valid exams can be extracted. Never injects hardcoded mocks.
        """
        if not raw_text or not raw_text.strip():
            return []

        system_instruction = (
            "You are an expert academic timetable parser. Extract all examinations from the text as a structured JSON array. "
            "Each item must have: 'subject_name', 'subject_code' (or null), 'exam_date' (YYYY-MM-DD), 'day' (e.g. Tuesday), "
            "'start_time' (e.g. 10:00 AM or null), 'end_time' (e.g. 1:00 PM or null), 'session' (e.g. Morning/FN/AN or null), "
            "'exam_order' (int starting at 1), 'notes' (e.g. Session/Time or null), "
            "'syllabus_workload' (estimated float hours, default 12.0), and 'confidence' (float 0.0 to 1.0)."
        )
        prompt = f"""Extract examination timetable into JSON:
Content:
{raw_text}

Return STRICTLY a JSON array of objects, e.g.:
[{{"subject_name": "Mathematics", "subject_code": "MA2301", "exam_date": "2026-11-24", "day": "Tuesday", "start_time": "10:00 AM", "end_time": "1:00 PM", "session": "FN", "exam_order": 1, "notes": "10 AM - 1 PM", "syllabus_workload": 12.0, "confidence": 0.95}}]
"""
        gemini_res = AIService._call_gemini(prompt, system_instruction)
        if gemini_res:
            try:
                clean_json = re.sub(r"^```json\s*|\s*```$", "", gemini_res.strip(), flags=re.MULTILINE)
                data = json.loads(clean_json)
                if isinstance(data, list) and len(data) > 0:
                    valid_items = []
                    seen_keys = set()
                    for idx, item in enumerate(data):
                        if item.get("subject_name") and item.get("exam_date"):
                            norm_dt = parse_date(item["exam_date"])
                            if norm_dt:
                                s_name = str(item["subject_name"]).strip()
                                key = (s_name.lower(), norm_dt.strftime("%Y-%m-%d"))
                                if key in seen_keys:
                                    continue
                                seen_keys.add(key)
                                conf = float(item.get("confidence", 0.90))
                                valid_items.append({
                                    "subject_name": s_name,
                                    "subject_code": item.get("subject_code"),
                                    "exam_date": norm_dt.strftime("%Y-%m-%d"),
                                    "day": item.get("day") or norm_dt.strftime("%A"),
                                    "start_time": item.get("start_time"),
                                    "end_time": item.get("end_time"),
                                    "session": item.get("session"),
                                    "exam_order": int(item.get("exam_order", idx + 1)),
                                    "notes": item.get("notes"),
                                    "syllabus_workload": float(item.get("syllabus_workload", 12.0)),
                                    "confidence": conf,
                                    "is_uncertain": conf < 0.85
                                })
                    if valid_items:
                        valid_items.sort(key=lambda x: x["exam_date"])
                        for i, it in enumerate(valid_items):
                            it["exam_order"] = i + 1
                        return valid_items
            except Exception as e:
                print(f"[AIService] Timetable JSON parse error: {e}")

        # Deterministic table & line parser supporting PDF space-separated tables and delimited rows
        extracted = []
        seen_keys = set()
        lines = [l.strip() for l in raw_text.split("\n") if l.strip()]
        date_re = re.compile(r"\b(\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[-/]\d{1,2}[-/]\d{4}|\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4})\b")
        code_re = re.compile(r"\b([A-Z]{2,6}\d{3,5}[A-Z]?)\b")
        time_re = re.compile(r"(\d{1,2}(?::\d{2})?\s*(?:AM|PM))\s*[-–to]+\s*(\d{1,2}(?::\d{2})?\s*(?:AM|PM))", re.IGNORECASE)
        day_re = re.compile(r"\b(Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)\b", re.IGNORECASE)

        for line in lines:
            low = line.lower()
            if any(h in low for h in ["subject name", "exam date", "examination timetable", "date sheet", "s.no"]):
                continue

            date_match = date_re.search(line)
            if not date_match:
                continue

            dt = parse_date(date_match.group(1))
            if not dt:
                continue

            code_match = code_re.search(line)
            sub_code = code_match.group(1) if code_match else None

            time_match = time_re.search(line)
            start_time = time_match.group(1).upper() if time_match else None
            end_time = time_match.group(2).upper() if time_match else None

            day_match = day_re.search(line)
            day_str = day_match.group(1).capitalize() if day_match else dt.strftime("%A")

            name_candidate = line
            for pattern in (date_re, code_re, time_re, day_re):
                name_candidate = pattern.sub(" ", name_candidate)
            name_candidate = re.sub(r"[|\t,;]+", " ", name_candidate)
            name_candidate = re.sub(r"^\s*\d+[\.\)]\s*", "", name_candidate)
            name_candidate = re.sub(r"\s{2,}", " ", name_candidate).strip(" -–:|")

            if not name_candidate or len(name_candidate) < 2:
                continue

            date_iso = dt.strftime("%Y-%m-%d")
            key = (name_candidate.lower(), date_iso)
            if key in seen_keys:
                continue
            seen_keys.add(key)

            time_note = f"{start_time} - {end_time}" if start_time and end_time else None
            extracted.append({
                "subject_name": name_candidate,
                "subject_code": sub_code,
                "exam_date": date_iso,
                "day": day_str,
                "start_time": start_time,
                "end_time": end_time,
                "session": "Morning" if start_time and "AM" in start_time else ("Afternoon" if start_time and "PM" in start_time else None),
                "exam_order": len(extracted) + 1,
                "notes": time_note or "Extracted from timetable",
                "syllabus_workload": 12.0,
                "confidence": 0.90,
                "is_uncertain": False
            })

        extracted.sort(key=lambda x: x["exam_date"])
        for idx, it in enumerate(extracted):
            it["exam_order"] = idx + 1
        return extracted

    # MODULE 6: Smart Summarizer 2.0 (AI Exam-Note Engine)
    @staticmethod
    def generate_summary(
        subject_name: str,
        topic_name: Optional[str],
        mode: str,
        source_text: str = "",
        source_headings: Optional[List[Dict[str, Any]]] = None,
        retrieved_chunks: Optional[List[Dict[str, Any]]] = None,
        unit_name: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Smart Summaries 2.0: AI Exam-Note Generator.
        Synthesizes university exam notes with Progressive 3-Tier Compression:
        Detailed (Master) -> Exam Notes (Compressed) -> Quick (5-Minute Recall).
        """
        from app.services.gemini_service import GeminiAIService

        chunks = retrieved_chunks or []
        combined_text = (source_text or "").strip()
        if not chunks and combined_text:
            words = combined_text.split()
            if len(words) >= 20:
                chunks = [{
                    "file_name": "Course Material",
                    "page": 1,
                    "section": topic_name or "Topic Overview",
                    "relevance_score": 10.0,
                    "text": combined_text,
                    "excerpt": combined_text[:180]
                }]

        if not chunks:
            topic_label = topic_name or "Topic"
            return {
                "title": f"{subject_name} — {topic_label} (Insufficient Information)",
                "content_markdown": (
                    f"# {subject_name} — {topic_label}\n\n"
                    "**Notice**: Insufficient information in the uploaded material to generate a reliable summary for this topic.\n\n"
                    "Please ensure course notes covering this specific topic are uploaded to the subject."
                ),
                "key_definitions": [],
                "formulas": [],
                "source_references": []
            }

        # Prefer Google Gemini when configured with a valid model; fall back cleanly to deterministic extractor.
        tiers_result = None
        if settings.GEMINI_API_KEY and GENAI_AVAILABLE and settings.is_valid_ai_model():
            try:
                gemini_tiers = GeminiAIService.generate_all_tiers(
                    subject_name=subject_name,
                    topic_name=topic_name,
                    unit_name=unit_name,
                    retrieved_chunks=chunks,
                    source_headings=source_headings,
                )
                gen_meta = gemini_tiers.get("generation_meta") or {}
                if gen_meta.get("provider") == "google_gemini":
                    tiers_result = gemini_tiers
            except Exception as exc:
                logger.warning("[AIService] Gemini summary generation failed: %s. Falling back to deterministic extractor.", exc)

        if tiers_result is None:
            from app.services.claude_service import ClaudeSummaryService

            tiers_result = ClaudeSummaryService.generate_all_tiers(
                subject_name=subject_name,
                topic_name=topic_name,
                unit_name=unit_name,
                retrieved_chunks=chunks
            )
            s_data = tiers_result.get("structured_data")
            if isinstance(s_data, dict):
                s_data["_generation_meta"] = {
                    "provider": "deterministic_fallback",
                    "model": "deterministic-extractor",
                    "is_fallback": True,
                }

        norm_mode = mode.lower()
        if norm_mode not in ["detailed", "exam_notes", "quick"]:
            norm_mode = "exam_notes"

        active_tier_data = tiers_result[norm_mode]
        return {
            **active_tier_data,
            "mode": norm_mode,
            "all_tiers": tiers_result,
            "structured_data": tiers_result.get("structured_data")
        }

    # MODULE 7: Grounded AI Flashcard Builder
    @staticmethod
    def generate_flashcards(
        subject_name: str,
        topic_name: Optional[str],
        count: int,
        source_text: str,
        unit_name: Optional[str] = None,
        existing_questions: Optional[List[str]] = None
    ) -> List[Dict[str, Any]]:
        """Generates active recall flashcards strictly grounded in uploaded source text."""
        clean_text = (source_text or "").strip()
        topic_label = topic_name or "Core Principles"

        if len(clean_text.split()) < 20:
            return []

        from app.services.prompts import flashcard_generation as fc_prompts
        prompt = fc_prompts.build_flashcard_generation_prompt(
            subject=subject_name,
            topic=topic_label,
            unit=unit_name,
            count=count,
            source_text=clean_text[:8000],
            existing_questions=existing_questions
        )
        gemini_res = AIService._call_gemini(prompt, fc_prompts.FLASHCARD_GENERATION_SYSTEM_INSTRUCTION)
        if gemini_res:
            try:
                clean_json = re.sub(r"^```json\s*|\s*```$", "", gemini_res.strip(), flags=re.MULTILINE)
                data = json.loads(clean_json)
                if isinstance(data, list) and len(data) > 0:
                    valid_cards = []
                    for item in data:
                        q = str(item.get("question", "")).strip()
                        a = str(item.get("answer", "")).strip()
                        if q and a and len(q) >= 10 and not q.lower().startswith("in artificial") and not "what is stated regarding" in q.lower():
                            valid_cards.append({
                                "question": q,
                                "answer": a,
                                "card_type": item.get("card_type", "concept"),
                                "cognitive_level": item.get("cognitive_level", "understanding"),
                                "difficulty": item.get("difficulty", "medium"),
                                "source_reference": item.get("source_reference", f"{subject_name} Notes — {topic_label}")
                            })
                    if valid_cards:
                        return valid_cards[:count]
            except Exception as e:
                print(f"[AIService] Flashcard JSON parse error: {e}")

        # Deterministic academic extractive fallback (never mechanical sentence truncation)
        return AIService._extractive_flashcard_fallback(subject_name, topic_label, count, clean_text)

    @staticmethod
    def _extractive_flashcard_fallback(
        subject_name: str,
        topic_name: str,
        count: int,
        source_text: str
    ) -> List[Dict[str, Any]]:
        """Extracts meaningful academic flashcards via FlashcardEngine when LLM generation is unavailable."""
        from app.services.flashcard_engine import FlashcardEngine
        cleaned = FlashcardEngine.clean_source_chunks([{"text": source_text, "page": 1, "file_name": f"{subject_name} Notes"}])
        return FlashcardEngine.extract_academic_cards(
            subject=subject_name,
            topic=topic_name,
            cleaned_chunks=cleaned,
            count=count,
        )

    # MODULE 8: Grounded Adaptive Quiz Generator & Quality Validator
    @staticmethod
    def generate_quiz_questions(
        subject_name: str,
        topic_name: Optional[str],
        num_questions: int,
        difficulty: str,
        source_text: str
    ) -> List[Dict[str, Any]]:
        """
        Generates grounded MCQs with 4 distinct options, exactly 1 correct answer,
        and source citations. Validates question quality before returning.
        """
        clean_text = (source_text or "").strip()
        topic_label = topic_name or "Core Principles"

        if len(clean_text.split()) < 30:
            return []

        system_instruction = (
            "You are an expert examination assessment writer. Generate rigorous, grounded Multiple Choice Questions (MCQs) "
            "based STRICTLY on the source text. Every question must have: exactly 4 distinct options, exactly 1 unambiguous correct answer, "
            "a thorough explanation citing source facts, difficulty level, cognitive level, and source reference. "
            "Return strictly a JSON array of objects."
        )

        prompt = f"""Generate {num_questions} Multiple Choice Questions (MCQs) for Subject: {subject_name}, Topic: {topic_label}.
Target Difficulty: {difficulty}.
Source Text:
{clean_text[:6000]}

Return JSON array format:
[
  {{
    "question_text": "Precise conceptual question based on the text?",
    "question_type": "mcq",
    "options": ["Option A", "Option B", "Option C", "Option D"],
    "correct_answer": "Option A",
    "explanation": "Detailed rationale grounded in the source text.",
    "cognitive_level": "understanding",
    "difficulty": "{difficulty}",
    "topic_name": "{topic_label}",
    "source_reference": "{subject_name} Notes, Page 1"
  }}
]
"""
        gemini_res = AIService._call_gemini(prompt, system_instruction)
        if gemini_res:
            try:
                clean_json = re.sub(r"^```json\s*|\s*```$", "", gemini_res.strip(), flags=re.MULTILINE)
                data = json.loads(clean_json)
                if isinstance(data, list) and len(data) > 0:
                    validated = AIService._validate_quiz_questions(data, subject_name, topic_label)
                    if validated:
                        return validated[:num_questions]
            except Exception as e:
                print(f"[AIService] Quiz questions JSON parse error: {e}")

        # Deterministic extractive quiz questions fallback from source text
        return AIService._extractive_quiz_fallback(subject_name, topic_label, num_questions, difficulty, clean_text)

    @staticmethod
    def _validate_quiz_questions(questions: List[Dict[str, Any]], subject_name: str, topic_label: str) -> List[Dict[str, Any]]:
        """Validates that each question has 4 distinct options, a valid correct answer, and an explanation."""
        valid = []
        for q in questions:
            opts = q.get("options", [])
            correct = q.get("correct_answer", "")
            q_text = q.get("question_text", "")
            if not q_text or len(opts) != 4 or not correct:
                continue
            # Ensure unique options
            if len(set(opts)) != 4:
                continue
            # Ensure correct answer is one of the options
            if correct not in opts:
                continue
            valid.append({
                "question_text": q_text,
                "question_type": "mcq",
                "options": opts,
                "correct_answer": correct,
                "explanation": q.get("explanation", f"Correct answer derived from {subject_name} source notes."),
                "cognitive_level": q.get("cognitive_level", "understanding"),
                "difficulty": q.get("difficulty", "medium"),
                "topic_name": topic_label,
                "source_reference": q.get("source_reference", f"{subject_name} Notes")
            })
        return valid

    @staticmethod
    def _extractive_quiz_fallback(
        subject_name: str,
        topic_label: str,
        num_questions: int,
        difficulty: str,
        clean_text: str
    ) -> List[Dict[str, Any]]:
        """Extractive fallback via QuizEngine (no Non-/Pre-/Sub- artifacts)."""
        from app.services.quiz_engine import QuizEngine
        cleaned = QuizEngine.clean_chunks([{"text": clean_text, "page": 1, "file_name": f"{subject_name} Notes"}])
        return QuizEngine.extract_academic_questions(
            subject=subject_name,
            topic=topic_label,
            cleaned_chunks=cleaned,
            num_questions=num_questions,
            difficulty=difficulty,
            question_format="mixed",
        )
