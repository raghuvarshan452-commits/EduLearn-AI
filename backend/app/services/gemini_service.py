"""
EduFusion AI — Centralized Gemini AI Service
Official Google GenAI SDK integration with Structured Outputs & 2-Stage Synthesis.
"""
import re
import json
import logging
import random
import time
from typing import List, Dict, Any, Optional, Tuple
from app.core.config import settings, validate_ai_model
from app.schemas.exam_notes import (
    StructuredKnowledge,
    DefinitionItem,
    TwoMarkQuestion,
    ShortAnswer,
    LongAnswer,
    KeyConceptItem,
    FormulaOrRelationship,
    ComparisonItem,
    ProcessItem,
    QuickRecallPoint
)
from app.services.document_parser import DocumentParserService
from app.services import prompts

try:
    from google import genai
    from google.genai import types
    GENAI_AVAILABLE = True
except ImportError:
    GENAI_AVAILABLE = False

logger = logging.getLogger("GeminiAIService")

_SENSITIVE_KEY_RE = re.compile(r"(AIza[0-9A-Za-z\-_]{10,}|Bearer\s+[A-Za-z0-9\-_.]+|api[_-]?key\s*[=:]\s*\S+)", re.IGNORECASE)
_TRANSIENT_HTTP_CODES = {408, 429, 500, 502, 503, 504}
_PERMANENT_HTTP_CODES = {400, 401, 403, 404, 422}


def _sanitize_error_message(exc: Exception) -> str:
    """Return a concise, secret-redacted error summary safe for logs."""
    raw = f"{type(exc).__name__}: {exc}"
    redacted = _SENSITIVE_KEY_RE.sub("[REDACTED]", raw)
    return redacted[:300]


def _extract_status_code(exc: Exception) -> Optional[int]:
    for attr in ("status_code", "code", "http_status"):
        val = getattr(exc, attr, None)
        if isinstance(val, int) and 100 <= val <= 599:
            return val
    resp = getattr(exc, "response", None)
    if resp is not None:
        sc = getattr(resp, "status_code", None)
        if isinstance(sc, int):
            return sc
    m = re.search(r"\b(400|401|403|404|408|422|429|500|502|503|504)\b", str(exc))
    return int(m.group(1)) if m else None


def _extract_retry_after_seconds(exc: Exception) -> Optional[float]:
    headers = getattr(exc, "headers", None)
    if headers is None and getattr(exc, "response", None) is not None:
        headers = getattr(exc.response, "headers", None)
    if isinstance(headers, dict):
        for k, v in headers.items():
            if str(k).lower() == "retry-after":
                try:
                    return max(0.0, float(v))
                except (TypeError, ValueError):
                    pass
    m = re.search(r"retry[- ]after[:=\s]+(\d+(?:\.\d+)?)", str(exc), re.IGNORECASE)
    if m:
        try:
            return max(0.0, float(m.group(1)))
        except ValueError:
            pass
    return None


def _classify_gemini_error(exc: Exception) -> Tuple[str, bool]:
    """
    Classify a Gemini SDK / transport exception into (category, is_retryable).

    Categories:
      - 'timeout' (retryable)
      - 'rate_limit' (retryable)
      - 'transient_server' (retryable)
      - 'auth_error' (permanent, never retried)
      - 'invalid_request' (permanent, never retried)
      - 'model_unavailable' (permanent, never retried)
      - 'quota_exhausted' (permanent if billing/daily limit, else retryable)
      - 'unknown' (non-retryable by default to avoid blind retry loops)
    """
    if isinstance(exc, (TimeoutError, ConnectionError)):
        return ("timeout", True)

    msg = str(exc).lower()
    code = _extract_status_code(exc)

    if code in (401, 403) or any(tok in msg for tok in ("unauthenticated", "api key not valid", "invalid api key", "permission_denied", "permission denied")):
        return ("auth_error", False)
    if code == 404 or "model not found" in msg or "is not found for api version" in msg:
        return ("model_unavailable", False)
    if code in (400, 422) or "invalid_argument" in msg or "invalid argument" in msg:
        return ("invalid_request", False)
    if "quota" in msg and any(tok in msg for tok in ("billing", "exceeded your current quota", "daily limit", "free_tier")):
        return ("quota_exhausted", False)
    if code == 429 or "resource_exhausted" in msg or "rate limit" in msg or "too many requests" in msg:
        return ("rate_limit", True)
    if code in (408, 500, 502, 503, 504) or any(tok in msg for tok in ("timed out", "timeout", "temporarily unavailable", "service unavailable", "internal error", "overloaded")):
        return ("transient_server", True)
    if code in _PERMANENT_HTTP_CODES:
        return ("invalid_request", False)
    if code in _TRANSIENT_HTTP_CODES:
        return ("transient_server", True)
    return ("unknown", False)


class GeminiAIService:
    """
    Centralized Google Gemini intelligence service.
    All LLM interactions across summaries, questions, quizzes, flashcards,
    YouTube Studio, and School Mode pass through this service with consistent
    timeouts, bounded exponential backoff with jitter, and secret-safe logging.
    """

    last_error_info: Optional[Dict[str, Any]] = None

    @classmethod
    def get_client(cls) -> Optional[Any]:
        """Returns initialized GenAI client with configured HTTP timeout if API key is present."""
        if not settings.GEMINI_API_KEY or not GENAI_AVAILABLE:
            return None
        try:
            timeout_ms = max(1000, int(float(settings.GEMINI_TIMEOUT_SECONDS) * 1000))
            if hasattr(types, "HttpOptions"):
                try:
                    return genai.Client(
                        api_key=settings.GEMINI_API_KEY,
                        http_options=types.HttpOptions(timeout=timeout_ms),
                    )
                except TypeError:
                    pass
            return genai.Client(api_key=settings.GEMINI_API_KEY)
        except Exception as e:
            cls.last_error_info = {
                "category": "client_init_error",
                "retryable": False,
                "message": _sanitize_error_message(e),
            }
            logger.error("[GeminiAIService] Failed to initialize client: %s", _sanitize_error_message(e))
            return None

    @classmethod
    def _sleep_backoff(cls, attempt: int, retry_after: Optional[float] = None) -> None:
        base = max(0.05, float(settings.GEMINI_RETRY_BASE_DELAY_SECONDS))
        cap = max(base, float(settings.GEMINI_RETRY_MAX_DELAY_SECONDS))
        if retry_after is not None:
            delay = min(cap, max(0.0, retry_after))
        else:
            exp_delay = min(cap, base * (2 ** attempt))
            jitter = random.uniform(0.0, 0.25 * base)
            delay = min(cap, exp_delay + jitter)
        time.sleep(delay)

    @classmethod
    def _call_gemini_raw(
        cls,
        prompt: str,
        system_instruction: Optional[str] = None,
        thinking_level: Optional[str] = None,
        response_mime_type: Optional[str] = None,
        max_retries: Optional[int] = None,
    ) -> Optional[str]:
        """Low-level robust executor with timeout, bounded retries, and safe failure classification."""
        cls.last_error_info = None
        client = cls.get_client()
        if not client:
            cls.last_error_info = {
                "category": "unavailable",
                "retryable": False,
                "message": "Gemini client is not configured or SDK unavailable.",
            }
            return None

        try:
            model_name = validate_ai_model(settings.AI_MODEL)
        except ValueError as ve:
            cls.last_error_info = {
                "category": "invalid_model",
                "retryable": False,
                "message": _sanitize_error_message(ve),
            }
            logger.error("[GeminiAIService] Invalid AI_MODEL configuration: %s", _sanitize_error_message(ve))
            return None

        cfg_kwargs: Dict[str, Any] = {
            "temperature": 0.2,
        }
        if system_instruction:
            cfg_kwargs["system_instruction"] = system_instruction
        if response_mime_type:
            cfg_kwargs["response_mime_type"] = response_mime_type

        # Thinking config for supported Gemini models
        if thinking_level and hasattr(types, "ThinkingConfig"):
            try:
                level_enum = getattr(types.ThinkingLevel, thinking_level.upper(), None)
                if level_enum:
                    cfg_kwargs["thinking_config"] = types.ThinkingConfig(thinking_level=level_enum)
            except Exception:
                pass

        config = types.GenerateContentConfig(**cfg_kwargs)
        retries = max(0, int(settings.GEMINI_MAX_RETRIES if max_retries is None else max_retries))

        for attempt in range(retries + 1):
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=config,
                )
                text_out = (getattr(response, "text", None) or "").strip() if response else ""
                if not text_out:
                    cls.last_error_info = {
                        "category": "empty_response",
                        "retryable": False,
                        "message": f"Model {model_name} returned an empty response.",
                    }
                    logger.warning("[GeminiAIService] Model %s returned empty output.", model_name)
                    return None
                cls.last_error_info = None
                return text_out
            except Exception as e:
                category, retryable = _classify_gemini_error(e)
                retry_after = _extract_retry_after_seconds(e)
                sanitized = _sanitize_error_message(e)
                cls.last_error_info = {
                    "category": category,
                    "retryable": retryable,
                    "attempt": attempt + 1,
                    "message": sanitized,
                }
                if retryable and attempt < retries:
                    logger.warning(
                        "[GeminiAIService] Transient %s on %s (attempt %d/%d): %s. Retrying.",
                        category,
                        model_name,
                        attempt + 1,
                        retries + 1,
                        sanitized,
                    )
                    cls._sleep_backoff(attempt, retry_after=retry_after)
                    continue
                logger.error(
                    "[GeminiAIService] Call to %s failed (%s, attempt %d/%d): %s",
                    model_name,
                    category,
                    attempt + 1,
                    retries + 1,
                    sanitized,
                )
                return None
        return None

    @classmethod
    def _call_gemini_json(
        cls,
        prompt: str,
        system_instruction: str,
        thinking_level: str = "MEDIUM",
        max_retries: Optional[int] = None,
    ) -> Optional[Dict[str, Any]]:
        """Executes Gemini call expecting JSON object, with sanitization & repair."""
        raw_text = cls._call_gemini_raw(
            prompt=prompt,
            system_instruction=system_instruction,
            thinking_level=thinking_level,
            response_mime_type="application/json",
            max_retries=max_retries,
        )
        if not raw_text:
            return None

        # Clean JSON fences if model output wrapped in markdown
        cleaned = re.sub(r"^```(?:json)?\s*|```$", "", raw_text.strip(), flags=re.MULTILINE).strip()
        try:
            return json.loads(cleaned)
        except Exception as e:
            logger.warning("[GeminiAIService] JSON parse failed (%s). Attempting extraction.", type(e).__name__)
            # Extract first outer JSON object {...} or array [...]
            obj_match = re.search(r"(\{.*\}|\[.*\])", cleaned, re.DOTALL)
            if obj_match:
                try:
                    return json.loads(obj_match.group(1))
                except Exception:
                    pass
            cls.last_error_info = {
                "category": "malformed_json",
                "retryable": False,
                "message": "Model returned malformed JSON.",
            }
        return None

    # =========================================================================
    # 1. STAGE 1: MASTER STRUCTURED KNOWLEDGE EXTRACTION
    # =========================================================================
    @classmethod
    def generate_structured_knowledge(
        cls,
        subject: str,
        topic: str,
        raw_topic: Optional[str] = None,
        unit: Optional[str] = None,
        retrieved_chunks: Optional[List[Dict[str, Any]]] = None
    ) -> StructuredKnowledge:
        """
        Stage 1 of the 2-stage summary pipeline.
        Builds a Master Structured Knowledge Graph from course materials + AI enrichment.
        """
        clean_chunks = retrieved_chunks or []
        norm_topic = DocumentParserService.normalize_topic_name(topic)
        r_topic = raw_topic or topic

        # 1. Attempt Gemini Generation
        if settings.GEMINI_API_KEY and GENAI_AVAILABLE:
            prompt = prompts.build_stage1_knowledge_prompt(
                subject=subject,
                topic=norm_topic,
                raw_topic=r_topic,
                unit=unit,
                retrieved_chunks=clean_chunks
            )
            data = cls._call_gemini_json(
                prompt=prompt,
                system_instruction=prompts.STAGE1_KNOWLEDGE_SYSTEM_INSTRUCTION,
                thinking_level=settings.THINKING_LEVEL_DETAILED
            )
            if data and isinstance(data, dict):
                try:
                    # Validate against Pydantic schema
                    sk = StructuredKnowledge(**data)
                    # Quality check: ensure definitions and two-mark questions are populated
                    if len(sk.definitions) > 0 and len(sk.two_mark_questions) > 0:
                        setattr(sk, "_used_gemini", True)
                        return sk
                except Exception as ve:
                    logger.warning(f"[GeminiAIService] StructuredKnowledge validation error: {ve}")

        # 2. Deterministic Academic Synthesis Fallback (when API key is absent or call fails)
        from app.services.exam_note_generator import ExamNoteGeneratorService
        sk_fallback = ExamNoteGeneratorService._generate_deterministic_academic_model(
            subject_name=subject,
            norm_topic=norm_topic,
            raw_topic=r_topic,
            unit_name=unit,
            retrieved_chunks=clean_chunks
        )
        setattr(sk_fallback, "_used_gemini", False)
        return sk_fallback

    # =========================================================================
    # 2. STAGE 2: PROGRESSIVE PRESENTATION RENDERING (DETAILED, EXAM, QUICK)
    # =========================================================================
    @classmethod
    def generateDetailedSummary(cls, knowledge: StructuredKnowledge) -> str:
        """
        Stage 2 - Detailed Master Mode.
        Renders complete, textbook-quality learning materials.
        """
        # Try Gemini text synthesis from structured knowledge
        k_json = json.dumps(knowledge.model_dump(), indent=2)
        prompt = prompts.build_detailed_notes_prompt(k_json)
        detailed_text = cls._call_gemini_raw(
            prompt=prompt,
            system_instruction=prompts.DETAILED_NOTES_SYSTEM_INSTRUCTION,
            thinking_level=settings.THINKING_LEVEL_DETAILED
        )
        if detailed_text and len(detailed_text.strip()) > 500:
            return cls._sanitize_output(detailed_text)

        # High-fidelity deterministic Markdown renderer
        from app.services.exam_note_generator import ExamNoteGeneratorService
        return ExamNoteGeneratorService.render_detailed_markdown(knowledge)

    @classmethod
    def generateExamNotes(cls, knowledge: StructuredKnowledge) -> str:
        """
        Stage 2 - Exam Notes Mode.
        Condensed directly from Master Knowledge with exam-scoring focus.
        """
        k_json = json.dumps(knowledge.model_dump(), indent=2)
        prompt = prompts.build_exam_notes_prompt(k_json)
        exam_text = cls._call_gemini_raw(
            prompt=prompt,
            system_instruction=prompts.EXAM_NOTES_SYSTEM_INSTRUCTION,
            thinking_level=settings.THINKING_LEVEL_EXAM_NOTES
        )
        if exam_text and len(exam_text.strip()) > 350:
            return cls._sanitize_output(exam_text)

        from app.services.exam_note_generator import ExamNoteGeneratorService
        return ExamNoteGeneratorService.render_exam_notes_markdown(knowledge)

    @classmethod
    def generateQuickSummary(cls, knowledge: StructuredKnowledge) -> str:
        """
        Stage 2 - Quick Revision Mode.
        5-minute rapid recall with arrow flows and memory bullets.
        """
        k_json = json.dumps(knowledge.model_dump(), indent=2)
        prompt = prompts.build_quick_revision_prompt(k_json)
        quick_text = cls._call_gemini_raw(
            prompt=prompt,
            system_instruction=prompts.QUICK_REVISION_SYSTEM_INSTRUCTION,
            thinking_level=settings.THINKING_LEVEL_QUICK
        )
        if quick_text and len(quick_text.strip()) > 200:
            return cls._sanitize_output(quick_text)

        from app.services.exam_note_generator import ExamNoteGeneratorService
        return ExamNoteGeneratorService.render_quick_markdown(knowledge)

    # =========================================================================
    # 3. GRANULAR EXAM KNOWLEDGE COMPONENTS
    # =========================================================================
    @classmethod
    def generateDefinitions(
        cls,
        subject: str,
        topic: str,
        chunks: Optional[List[Dict[str, Any]]] = None
    ) -> List[DefinitionItem]:
        """Generates formal, exam-ready definitions."""
        sk = cls.generate_structured_knowledge(subject, topic, retrieved_chunks=chunks or [])
        return sk.definitions

    @classmethod
    def generateTwoMarkQuestions(
        cls,
        subject: str,
        topic: str,
        chunks: Optional[List[Dict[str, Any]]] = None
    ) -> List[TwoMarkQuestion]:
        """Generates realistic 2-mark questions with 2-3 sentence answers."""
        sk = cls.generate_structured_knowledge(subject, topic, retrieved_chunks=chunks or [])
        return sk.two_mark_questions

    @classmethod
    def generateShortAnswers(
        cls,
        subject: str,
        topic: str,
        chunks: Optional[List[Dict[str, Any]]] = None
    ) -> List[ShortAnswer]:
        """Generates 3-5 mark short answers with structured bullet points."""
        sk = cls.generate_structured_knowledge(subject, topic, retrieved_chunks=chunks or [])
        return sk.short_answers

    @classmethod
    def generateLongAnswers(
        cls,
        subject: str,
        topic: str,
        chunks: Optional[List[Dict[str, Any]]] = None
    ) -> List[LongAnswer]:
        """Generates comprehensive 10-15 mark university question blueprints."""
        sk = cls.generate_structured_knowledge(subject, topic, retrieved_chunks=chunks or [])
        return sk.long_answers

    # =========================================================================
    # 4. ACTIVE RECALL & ASSESSMENT (QUIZ & FLASHCARDS)
    # =========================================================================
    @classmethod
    def generateQuiz(
        cls,
        subject: str,
        topic: str,
        chunks: List[Dict[str, Any]],
        count: int = 5,
        difficulty: str = "medium"
    ) -> List[Dict[str, Any]]:
        """Generates grounded MCQs with exactly 4 options and Bloom's Taxonomy categorization."""
        clean_text = "\n\n".join([c.get("text", "") for c in chunks])[:6000]
        if not clean_text.strip():
            clean_text = f"Subject: {subject}, Topic: {topic}"

        if settings.GEMINI_API_KEY and GENAI_AVAILABLE:
            prompt = prompts.build_quiz_generation_prompt(
                subject=subject,
                topic=topic,
                count=count,
                difficulty=difficulty,
                source_text=clean_text
            )
            raw_data = cls._call_gemini_json(
                prompt=prompt,
                system_instruction=prompts.QUIZ_GENERATION_SYSTEM_INSTRUCTION,
                thinking_level=settings.THINKING_LEVEL_ASSESSMENT
            )
            if raw_data and isinstance(raw_data, list):
                valid = []
                for q in raw_data:
                    opts = q.get("options", [])
                    ans = q.get("correct_answer", "")
                    if q.get("question_text") and len(opts) == 4 and ans in opts:
                        valid.append({
                            "question_text": q["question_text"],
                            "question_type": "mcq",
                            "options": opts,
                            "correct_answer": ans,
                            "explanation": q.get("explanation", f"Verified according to {subject} syllabus standards."),
                            "cognitive_level": q.get("cognitive_level", "understanding"),
                            "difficulty": q.get("difficulty", difficulty),
                            "topic_name": topic,
                            "source_reference": q.get("source_reference", f"{subject} Course Notes")
                        })
                if valid:
                    return valid[:count]

        # Extractive fallback
        from app.services.ai_service import AIService
        return AIService._extractive_quiz_fallback(subject, topic, count, difficulty, clean_text)

    @classmethod
    def generateFlashcards(
        cls,
        subject: str,
        topic: str,
        chunks: List[Dict[str, Any]],
        unit: Optional[str] = None,
        count: int = 8,
        existing_questions: Optional[List[str]] = None
    ) -> List[Dict[str, Any]]:
        """Generates active recall flashcards strictly grounded in course materials."""
        clean_text = "\n\n".join([c.get("text", "") for c in chunks])[:8000]
        if not clean_text.strip():
            clean_text = f"Subject: {subject}, Topic: {topic}"

        from app.services.prompts import flashcard_generation as fc_prompts

        if settings.GEMINI_API_KEY and GENAI_AVAILABLE:
            prompt = fc_prompts.build_flashcard_generation_prompt(
                subject=subject,
                topic=topic,
                unit=unit,
                count=count,
                source_text=clean_text,
                existing_questions=existing_questions
            )
            raw_data = cls._call_gemini_json(
                prompt=prompt,
                system_instruction=fc_prompts.FLASHCARD_GENERATION_SYSTEM_INSTRUCTION,
                thinking_level=settings.THINKING_LEVEL_ASSESSMENT
            )
            if raw_data and isinstance(raw_data, list):
                valid = []
                for c in raw_data:
                    q = str(c.get("question", "")).strip()
                    a = str(c.get("answer", "")).strip()
                    if q and a and len(q) >= 10 and not q.lower().startswith("in artificial") and not "what is stated regarding" in q.lower():
                        valid.append({
                            "question": q,
                            "answer": a,
                            "card_type": c.get("card_type", "concept"),
                            "cognitive_level": c.get("cognitive_level", "understanding"),
                            "difficulty": c.get("difficulty", "medium"),
                            "source_reference": c.get("source_reference", f"{subject} Study Notes — {topic}")
                        })
                if valid:
                    return valid[:count]

        # Extractive fallback
        from app.services.ai_service import AIService
        return AIService.generate_flashcards(
            subject_name=subject,
            topic_name=topic,
            count=count,
            source_text=clean_text,
            unit_name=unit,
            existing_questions=existing_questions
        )

    # =========================================================================
    # 5. ADAPTIVE AI STUDY COACH
    # =========================================================================
    @classmethod
    def generateStudyCoachRecommendation(
        cls,
        student_profile: Dict[str, Any],
        subject_priorities: List[Dict[str, Any]],
        weak_topics: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Generates explainable, encouraging study coach interventions."""
        if settings.GEMINI_API_KEY and GENAI_AVAILABLE:
            prompt = prompts.build_study_coach_prompt(
                student_profile=student_profile,
                subject_priorities=subject_priorities,
                weak_topics=weak_topics
            )
            data = cls._call_gemini_json(
                prompt=prompt,
                system_instruction=prompts.STUDY_COACH_SYSTEM_INSTRUCTION,
                thinking_level="MEDIUM"
            )
            if data and isinstance(data, dict) and data.get("title"):
                return data

        # Deterministic explainable recommendation
        top_sub = subject_priorities[0] if subject_priorities else {"subject_name": "Core Studies", "days_remaining": 7}
        return {
            "title": f"Priority Focus: {top_sub.get('subject_name')}",
            "primary_recommendation": f"Dedicate 45 minutes to high-yield revision in {top_sub.get('subject_name')}.",
            "action_type": "learn",
            "estimated_duration_min": 45,
            "factors": [
                {"factor": "Exam Proximity", "weight": "40%", "detail": f"Exam scheduled in {top_sub.get('days_remaining', 7)} days."},
                {"factor": "Topic Weakness", "weight": "25%", "detail": "Prioritizing topics with lowest mastery scores."},
                {"factor": "Daily Workload Cap", "weight": "25%", "detail": "Optimized within configured daily study capacity."},
                {"factor": "Spaced Retention", "weight": "10%", "detail": "Scheduled using active spaced repetition intervals."}
            ],
            "encouragement": "Consistent, focused study sessions will maximize your retention and exam confidence."
        }

    # =========================================================================
    # 6. UNIFIED 3-TIER GENERATION & PERSISTENCE WRAPPER
    # =========================================================================
    @classmethod
    def generate_all_tiers(
        cls,
        subject_name: str,
        topic_name: Optional[str],
        unit_name: Optional[str],
        retrieved_chunks: List[Dict[str, Any]],
        source_headings: Optional[List[Dict[str, Any]]] = None
    ) -> Dict[str, Any]:
        """
        Master orchestrator:
        1. Stage 1: Builds Master Structured Knowledge.
        2. Stage 2: Renders Detailed Master, Exam Notes, and Quick 5-Min Recall.
        3. Formats clean source references.
        4. Returns complete dataset ready for database storage and instant tab switching.
        """
        norm_topic = DocumentParserService.normalize_topic_name(topic_name or f"{subject_name} Core Overview")
        raw_topic = topic_name or norm_topic

        # Stage 1: Generate Master Structured Knowledge
        knowledge = cls.generate_structured_knowledge(
            subject=subject_name,
            topic=norm_topic,
            raw_topic=raw_topic,
            unit=unit_name,
            retrieved_chunks=retrieved_chunks
        )

        # Stage 2: Generate 3 Progressive Presentation Tiers
        detailed_md = cls.generateDetailedSummary(knowledge)
        exam_notes_md = cls.generateExamNotes(knowledge)
        quick_md = cls.generateQuickSummary(knowledge)

        # Clean source references without metadata leaks
        clean_source_refs = []
        for c in (retrieved_chunks or []):
            clean_source_refs.append({
                "file_name": c.get("file_name", "Course Document"),
                "page": c.get("page", 1),
                "section": c.get("section", "Course Section"),
                "relevance": f"Score: {c.get('relevance_score', 10.0):.1f}",
                "excerpt": c.get("excerpt", c.get("text", "")[:180])
            })

        used_gemini = bool(getattr(knowledge, "_used_gemini", False))
        structured_payload = knowledge.model_dump()
        structured_payload["_generation_meta"] = (
            {
                "provider": "google_gemini",
                "model": settings.AI_MODEL,
                "is_fallback": False,
            }
            if used_gemini
            else {
                "provider": "deterministic_fallback",
                "model": "deterministic-extractor",
                "is_fallback": True,
            }
        )

        return {
            "structured_data": structured_payload,
            "generation_meta": structured_payload["_generation_meta"],
            "detailed": {
                "title": f"{subject_name} — {norm_topic} (Detailed Master)",
                "content_markdown": detailed_md,
                "key_definitions": [{"term": d.term, "definition": d.definition, "source": d.source_ref or d.source_status} for d in knowledge.definitions],
                "formulas": [{"name": f.name, "formula": f.formula, "source": f.source_status} for f in knowledge.formulas],
                "source_references": clean_source_refs
            },
            "exam_notes": {
                "title": f"{subject_name} — {norm_topic} (Exam Notes)",
                "content_markdown": exam_notes_md,
                "key_definitions": [{"term": d.term, "definition": d.definition, "source": d.source_ref or d.source_status} for d in knowledge.definitions[:4]],
                "formulas": [{"name": f.name, "formula": f.formula, "source": f.source_status} for f in knowledge.formulas],
                "source_references": clean_source_refs
            },
            "quick": {
                "title": f"{subject_name} — {norm_topic} (Quick 5-Min Revision)",
                "content_markdown": quick_md,
                "key_definitions": [{"term": d.term, "definition": d.definition, "source": d.source_ref or d.source_status} for d in knowledge.definitions[:3]],
                "formulas": [{"name": f.name, "formula": f.formula, "source": f.source_status} for f in knowledge.formulas],
                "source_references": clean_source_refs
            }
        }

    @staticmethod
    def _sanitize_output(text: str) -> str:
        """Removes internal extraction tags like --- Page X --- and fences."""
        cleaned = re.sub(r"^--- (?:Page|Slide|Document:).*?---\s*", "", text, flags=re.MULTILINE)
        cleaned = re.sub(r"^```(?:markdown)?\s*|```$", "", cleaned.strip(), flags=re.MULTILINE)
        return cleaned.strip()
