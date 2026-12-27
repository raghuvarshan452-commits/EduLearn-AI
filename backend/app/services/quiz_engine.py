"""
EduLearn AI — Intelligent, Source-Grounded Adaptive Quiz Engine.

Pipeline:
  1. Source Material Extraction & Noise Cleaning (filters exam headers, page artifacts)
  2. Academic Content Understanding (definitions, characteristics, processes, comparisons)
  3. Multi-Format Question Generation (Single MCQ, Multiple-Correct, True/False, Assertion-Reason, Application)
  4. Strict Quality Validation Engine (blocks 'Non-/Pre-/Sub-' distractors, random blanks, duplicates)
"""
import hashlib
import json
import re
import logging
from typing import List, Dict, Any, Optional, Tuple

from app.core.config import settings
from app.services.ai_output_validator import (
    classify_source_status,
    is_near_duplicate,
    normalize_text_for_dedup,
)
from app.services.flashcard_engine import clean_topic_label

logger = logging.getLogger("QuizEngine")

_ARTIFACT_PATTERNS = (
    "non-",
    "pre-",
    "sub-",
    "fill in the blank according to",
    "what is stated regarding",
    "april / may",
    "april/may",
    "november/december",
    "possible questions",
)

_ASSERTION_REASON_OPTIONS = [
    "Both A and R are true, and R is the correct explanation of A",
    "Both A and R are true, but R is NOT the correct explanation of A",
    "A is true, but R is false",
    "A is false, but R is true",
]

# Phase 2C: Hardcoded CS/BIOS domain distractors removed to prevent cross-subject contamination
# (e.g., BIOS/networking distractors appearing in Biology or History quizzes).
# Distractors must come strictly from source-material definitions, facts, or sibling topics.


def _shuffle_options_preserving_correct(options: List[str], seed_text: str) -> List[str]:
    """
    Deterministically shuffle option order based on question text so the correct
    answer is not biased to index 0, while preserving exact option text strings.
    """
    if len(options) <= 1:
        return list(options)
    digest = hashlib.sha256((seed_text or "").encode("utf-8")).digest()
    indexed = list(enumerate(options))
    indexed.sort(key=lambda pair: hashlib.sha256(digest + str(pair[0]).encode("utf-8") + pair[1].encode("utf-8")).digest())
    return [opt for _, opt in indexed]


def _trim_option(text: str, max_len: int = 180) -> str:
    """Trims option text cleanly at a word boundary without cutting mid-word."""
    t = re.sub(r"\s+", " ", (text or "")).strip()
    if len(t) <= max_len:
        return t
    cut = t[:max_len].rsplit(" ", 1)[0].rstrip(" ,;:-")
    return cut + "." if cut and not cut.endswith(".") else cut


def is_legacy_broken_quiz_question(q_text: str, options: List[str]) -> bool:
    """Detects legacy broken fill-in-the-blank / Non-/Pre-/Sub- questions."""
    ql = (q_text or "").lower()
    if any(p in ql for p in ("fill in the blank according to", "what is stated regarding")):
        return True
    for opt in options or []:
        ol = str(opt).lower().strip()
        if ol.startswith(("non-", "pre-", "sub-")):
            return True
    return False


class QuizEngine:
    # -----------------------------------------------------------------------
    # 1. SOURCE MATERIAL CLEANING
    # -----------------------------------------------------------------------
    @staticmethod
    def clean_chunks(chunks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        cleaned: List[Dict[str, Any]] = []
        seen = set()
        for ch in chunks or []:
            raw = (ch.get("text") or "").strip()
            if not raw:
                continue
            good_lines = []
            for line in raw.splitlines():
                ln = re.sub(r"\s+", " ", line).strip()
                if not ln:
                    continue
                if re.search(r"\b(?:APRIL\s*/\s*MAY|NOVEMBER\s*/\s*DECEMBER)\s*\d{4}\b", ln, re.IGNORECASE):
                    continue
                if re.match(r"^(?:possible questions|list down|define\s+.+\(\d+\)|explain\s+.+\(\d+\)|UNIT\s+[IVXL\d]+|DEPARTMENT OF)\b", ln, re.IGNORECASE):
                    continue
                ln = re.sub(r"\(\s*\d{1,2}\s*\)\s*$", "", ln).strip(" -")
                if len(ln.split()) >= 2:
                    good_lines.append(ln)
            joined = "\n".join(good_lines).strip()
            if joined and joined.lower() not in seen:
                seen.add(joined.lower())
                cleaned.append({
                    "text": joined,
                    "page": ch.get("page", 1),
                    "file_name": ch.get("file_name", "Course Notes"),
                    "topic_name": ch.get("topic_name"),
                })
        return cleaned

    # -----------------------------------------------------------------------
    # 2. QUESTION QUALITY VALIDATION ENGINE
    # -----------------------------------------------------------------------
    @staticmethod
    def validate_question(q: Dict[str, Any], topic_label: str) -> Optional[Dict[str, Any]]:
        q_text = str(q.get("question_text", "")).strip()
        q_type = str(q.get("question_type", "mcq")).lower().strip()
        options = [str(o).strip() for o in (q.get("options") or []) if str(o).strip()]
        correct = str(q.get("correct_answer", "")).strip()
        explanation = str(q.get("explanation", "")).strip()

        if len(q_text) < 15 or "..." in q_text or not explanation:
            return None

        ql = q_text.lower()
        if any(pat in ql for pat in _ARTIFACT_PATTERNS):
            return None

        if q_type == "true_false":
            options = ["True", "False"]
            if correct not in options:
                return None
        elif q_type == "multiple_correct":
            # Deduplicate preserving order
            uniq_opts = list(dict.fromkeys(options))
            if len(uniq_opts) != 4:
                return None
            options = uniq_opts
            # correct_answer stored as ' || '-separated items
            corr_parts = [p.strip() for p in correct.split("||") if p.strip()]
            if len(corr_parts) < 2 or not all(p in options for p in corr_parts):
                return None
            correct = " || ".join(sorted(corr_parts))
        else:
            # mcq or assertion_reason -> strictly 4 distinct options, 1 valid correct answer
            uniq_opts = list(dict.fromkeys(options))
            if len(uniq_opts) != 4:
                return None
            options = uniq_opts
            if correct not in options:
                return None
            if any(o.lower().startswith(("non-", "pre-", "sub-")) for o in options):
                return None
            if q_type == "mcq":
                options = _shuffle_options_preserving_correct(options, q_text)

        return {
            "question_text": q_text,
            "question_type": q_type,
            "options": options,
            "correct_answer": correct,
            "explanation": explanation,
            "cognitive_level": str(q.get("cognitive_level", "understanding")).lower(),
            "difficulty": str(q.get("difficulty", "medium")).lower(),
            "topic_name": str(q.get("topic_name") or topic_label),
            "source_reference": str(q.get("source_reference") or f"{topic_label} Notes"),
            "source_status": str(q.get("source_status") or "SOURCE_VERIFIED"),
        }

    # -----------------------------------------------------------------------
    # 3. STRUCTURED ACADEMIC ASSESSMENT GENERATOR (when LLM unavailable)
    # -----------------------------------------------------------------------
    @classmethod
    def extract_academic_questions(
        cls,
        subject: str,
        topic: str,
        cleaned_chunks: List[Dict[str, Any]],
        num_questions: int,
        difficulty: str,
        question_format: str,
        sibling_facts: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        topic_label = clean_topic_label(topic)
        questions: List[Dict[str, Any]] = []
        seen_q_texts = set()

        # Parse structured elements from cleaned chunks
        definitions: List[Tuple[str, str, int, str]] = []
        bullets: List[Tuple[str, int, str]] = []
        facts: List[Tuple[str, int, str]] = []
        milestones: List[Tuple[str, str, int, str]] = []
        expect_list = False

        for ch in cleaned_chunks:
            page = ch.get("page", 1)
            fname = ch.get("file_name", f"{subject} Notes")
            for ln in ch["text"].splitlines():
                ln = ln.strip()
                if not ln:
                    continue

                ym = re.match(r"^(?:Year\s+)?(19\d{2}|20\d{2})\s*[:–—\-]\s*(.+)$", ln, re.IGNORECASE)
                if ym:
                    expect_list = False
                    if len(ym.group(2).split()) >= 5:
                        milestones.append((ym.group(1), ym.group(2).strip(), page, fname))
                    continue

                if ln.endswith(":") and len(ln.split()) <= 14:
                    expect_list = True
                    continue

                if re.match(r"^[●•\-*]\s+", ln) or re.match(r"^\d+[.)]\s+", ln) or (
                    expect_list and 2 <= len(ln.split()) <= 14 and not ln.endswith(".")
                ):
                    b_clean = re.sub(r"^[●•\-*\d.)]+\s*", "", ln).strip()
                    if len(b_clean.split()) >= 2:
                        bullets.append((b_clean, page, fname))
                    continue
                else:
                    expect_list = False

                dm = re.match(r"^([A-Z][A-Za-z0-9\s\-]{2,40})\s*[:–—]\s*(.{20,})$", ln)
                im = re.match(
                    r"^((?:An?\s+)?[A-Z][A-Za-z0-9\s\-]{2,40}?)\s+(?:is defined as|refers to|means|is an?)\s+(.{20,})$",
                    ln,
                )
                if dm and not dm.group(1).lower().startswith("year"):
                    term, body = dm.group(1).strip(), dm.group(2).strip()
                    if 1 <= len(term.split()) <= 5:
                        definitions.append((term, body, page, fname))
                        continue
                elif im:
                    term = re.sub(r"^(?:An?\s+)", "", im.group(1).strip(), flags=re.IGNORECASE)
                    body = im.group(2).strip()
                    if 1 <= len(term.split()) <= 5 and term.lower() not in {"it", "this", "they", "here", "following"}:
                        definitions.append((term, body, page, fname))
                        continue

                if len(ln.split()) >= 10 and not re.match(r"^(?:in today's world|here, one of)", ln, re.IGNORECASE):
                    facts.append((ln, page, fname))

        # Helper to build 3 plausible distractors strictly from source definitions, facts, bullets, or sibling topics
        def pick_distractors(correct_text: str, category: str = "general") -> List[str]:
            pool: List[str] = []
            for _t, b, _p, _f in definitions:
                if b != correct_text and len(b) > 20:
                    pool.append(_trim_option(b, 130))
            for f_txt, _p, _f in facts:
                if f_txt != correct_text and len(f_txt) > 20:
                    pool.append(_trim_option(f_txt, 130))
            for b_txt, _p, _f in bullets:
                if b_txt != correct_text and len(b_txt) > 12:
                    pool.append(_trim_option(b_txt, 130))
            for sf in (sibling_facts or []):
                if sf != correct_text and len(sf) > 20:
                    pool.append(_trim_option(sf, 130))
            out = []
            corr_norm = normalize_text_for_dedup(correct_text)
            for p in pool:
                p_norm = normalize_text_for_dedup(p)
                if p_norm and p_norm != corr_norm and not any(normalize_text_for_dedup(x) == p_norm for x in out):
                    out.append(p)
                if len(out) == 3:
                    break
            return out

        seen_norm_list: List[str] = []

        def add_validated(q_obj: Dict[str, Any]):
            val = cls.validate_question(q_obj, topic_label)
            if val and not is_near_duplicate(val["question_text"], seen_norm_list):
                seen_norm_list.append(normalize_text_for_dedup(val["question_text"]))
                seen_q_texts.add(val["question_text"].lower())
                questions.append(val)

        want_mcq = question_format in ("mixed", "mcq")
        want_tf = question_format in ("mixed", "true_false")
        want_multi = question_format in ("mixed", "multiple_correct")

        # A. Definition / Concept Single-Correct MCQs
        if want_mcq:
            for term, body, page, fname in definitions:
                if len(questions) >= num_questions:
                    break
                distractors = pick_distractors(body, "limitation" if "disadvantage" in topic_label.lower() else "general")
                if len(distractors) < 3:
                    continue
                if difficulty == "hard":
                    q_txt = f"In the context of {subject} ({topic_label}), which statement accurately characterizes the role or impact of {term}?"
                    cog = "analysis"
                elif difficulty == "medium":
                    q_txt = f"Which description best represents {term} within {topic_label}?"
                    cog = "understanding"
                else:
                    q_txt = f"What is {term} in {subject}?"
                    cog = "recall"

                opts = [body[:130]] + distractors[:3]
                # Rotate position deterministically so correct answer isn't always index 0
                shift = len(questions) % 4
                opts = opts[shift:] + opts[:shift]
                add_validated({
                    "question_text": q_txt,
                    "question_type": "mcq",
                    "options": opts,
                    "correct_answer": body[:130],
                    "explanation": f"In the {subject} notes (p. {page}), {term} is described as: {body}",
                    "cognitive_level": cog,
                    "difficulty": difficulty,
                    "source_reference": f"{fname} (p. {page}) — {topic_label}",
                })

        # B. Bullet-Point Characteristics / Goals MCQs & Multiple-Correct
        if bullets:
            if want_mcq and len(questions) < num_questions:
                for idx, (b_text, page, fname) in enumerate(bullets[:3]):
                    if len(questions) >= num_questions:
                        break
                    cat = "goal" if "goal" in topic_label.lower() else "general"
                    distractors = pick_distractors(b_text, cat)
                    if len(distractors) < 3:
                        continue
                    if difficulty == "hard":
                        q_txt = f"A system is being evaluated against {topic_label}. Which capability directly satisfies the requirements described in the course material?"
                        cog = "application"
                    else:
                        q_txt = f"Which of the following is explicitly identified under {topic_label} in {subject}?"
                        cog = "understanding"

                    opts = [b_text] + distractors[:3]
                    shift = (len(questions) + idx) % 4
                    opts = opts[shift:] + opts[:shift]
                    add_validated({
                        "question_text": q_txt,
                        "question_type": "mcq",
                        "options": opts,
                        "correct_answer": b_text,
                        "explanation": f"The uploaded {subject} notes (p. {page}) explicitly list '{b_text}' under {topic_label}.",
                        "cognitive_level": cog,
                        "difficulty": difficulty,
                        "source_reference": f"{fname} (p. {page}) — {topic_label}",
                    })

            if want_multi and len(bullets) >= 2 and len(questions) < num_questions:
                corr_items = [b[0] for b in bullets[:2]]
                false_items = pick_distractors(corr_items[0], "goal")[:2]
                if len(false_items) == 2:
                    opts = [corr_items[0], false_items[0], corr_items[1], false_items[1]]
                    add_validated({
                        "question_text": f"Which of the following are valid aspects of {topic_label}? (Select all that apply)",
                        "question_type": "multiple_correct",
                        "options": opts,
                        "correct_answer": " || ".join(sorted(corr_items)),
                        "explanation": f"Both '{corr_items[0]}' and '{corr_items[1]}' are stated in {bullets[0][2]} (p. {bullets[0][1]}).",
                        "cognitive_level": "understanding",
                        "difficulty": difficulty,
                        "source_reference": f"{bullets[0][2]} (p. {bullets[0][1]}) — {topic_label}",
                    })

        # C. Historical Milestones MCQs
        if want_mcq:
            for year, event, page, fname in milestones:
                if len(questions) >= num_questions:
                    break
                distractors = pick_distractors(event, "general")
                if len(distractors) < 3:
                    continue
                opts = [event[:130]] + distractors[:3]
                shift = len(questions) % 4
                opts = opts[shift:] + opts[:shift]
                add_validated({
                    "question_text": f"Which milestone in {topic_label} occurred in the year {year}?",
                    "question_type": "mcq",
                    "options": opts,
                    "correct_answer": event[:130],
                    "explanation": f"According to the course notes (p. {page}), in {year}: {event}",
                    "cognitive_level": "recall" if difficulty == "easy" else "understanding",
                    "difficulty": difficulty,
                    "source_reference": f"{fname} (p. {page}) — {topic_label}",
                })

        # D. True / False Conceptual Statements
        if want_tf:
            for idx, (fact_text, page, fname) in enumerate(facts[:4]):
                if len(questions) >= num_questions:
                    break
                add_validated({
                    "question_text": f"True or False: {fact_text}",
                    "question_type": "true_false",
                    "options": ["True", "False"],
                    "correct_answer": "True",
                    "explanation": f"This statement is directly supported by the {subject} notes (p. {page}).",
                    "cognitive_level": "understanding",
                    "difficulty": difficulty,
                    "source_reference": f"{fname} (p. {page}) — {topic_label}",
                })

            for term, body, page, fname in definitions[:2]:
                if len(questions) >= num_questions:
                    break
                add_validated({
                    "question_text": f"True or False: In {subject}, {term} is characterized by: {body}",
                    "question_type": "true_false",
                    "options": ["True", "False"],
                    "correct_answer": "True",
                    "explanation": f"Confirmed in {fname} (p. {page}).",
                    "cognitive_level": "recall",
                    "difficulty": difficulty,
                    "source_reference": f"{fname} (p. {page}) — {topic_label}",
                })

        # E. Explanatory Facts -> Application / Conceptual MCQs + Assertion-Reason
        if want_mcq and facts:
            for fact_text, page, fname in facts:
                if len(questions) >= num_questions:
                    break
                distractors = pick_distractors(fact_text, "general")
                if len(distractors) < 3:
                    continue
                q_txt = (
                    f"Which statement accurately reflects a core principle of {topic_label}?"
                    if difficulty != "hard"
                    else f"When analyzing {topic_label} in {subject}, which conclusion is supported by the technical material?"
                )
                opts = [fact_text[:130]] + distractors[:3]
                shift = len(questions) % 4
                opts = opts[shift:] + opts[:shift]
                add_validated({
                    "question_text": q_txt,
                    "question_type": "mcq",
                    "options": opts,
                    "correct_answer": fact_text[:130],
                    "explanation": f"Supported by {fname} (p. {page}): {fact_text}",
                    "cognitive_level": "analysis" if difficulty == "hard" else "understanding",
                    "difficulty": difficulty,
                    "source_reference": f"{fname} (p. {page}) — {topic_label}",
                })

        if question_format == "mixed" and difficulty == "hard" and len(facts) >= 2 and len(questions) < num_questions:
            add_validated({
                "question_text": f"Assertion (A): {facts[0][0]}\nReason (R): {facts[1][0]}",
                "question_type": "assertion_reason",
                "options": _ASSERTION_REASON_OPTIONS,
                "correct_answer": _ASSERTION_REASON_OPTIONS[1],
                "explanation": f"Both statements appear in the {subject} course notes (p. {facts[0][1]}), representing distinct facts within {topic_label}.",
                "cognitive_level": "analysis",
                "difficulty": "hard",
                "source_reference": f"{facts[0][2]} (p. {facts[0][1]}) — {topic_label}",
            })

        return questions[:num_questions]

    # -----------------------------------------------------------------------
    # 4. MASTER ORCHESTRATOR (Gemini + Validation + Structured Fallback)
    # -----------------------------------------------------------------------
    @classmethod
    def generate_quiz(
        cls,
        subject_name: str,
        topic_name: str,
        chunks: List[Dict[str, Any]],
        num_questions: int = 5,
        difficulty: str = "medium",
        question_format: str = "mixed",
        sibling_facts: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        cleaned = cls.clean_chunks(chunks)
        if not cleaned:
            return []

        topic_label = clean_topic_label(topic_name)
        source_text = "\n\n".join([f"[Page {c['page']}] {c['text']}" for c in cleaned])[:9000]
        if len(source_text.split()) < 15:
            return []

        if settings.GEMINI_API_KEY:
            from app.services.gemini_service import GeminiAIService
            if GeminiAIService.get_client():
                diff_guide = {
                    "easy": "Test formal definitions, basic concepts, and direct conceptual understanding.",
                    "medium": "Test conceptual relationships, comparisons, interpretation, and basic applications.",
                    "hard": "Test analytical reasoning, technical scenarios, application-based problem solving, and assertion-reason.",
                }.get(difficulty, "Test conceptual understanding and application.")

                fmt_guide = {
                    "mixed": "Mix single-correct MCQs (majority), True/False, Multiple-Correct (where 2+ options apply), and Assertion-Reason (if hard).",
                    "mcq": "Generate ONLY single-correct 4-option MCQs ('mcq').",
                    "true_false": "Generate ONLY True/False statements ('true_false') with options ['True', 'False'].",
                    "multiple_correct": "Generate ONLY multiple-correct 4-option MCQs ('multiple_correct') where 2+ options are correct, separated by ' || ' in correct_answer.",
                }.get(question_format, "Generate single-correct MCQs.")

                sys_inst = (
                    "You are a university professor designing a rigorous academic examination. "
                    "First understand the subject concepts internally, then craft original, grammatically sound questions "
                    "strictly grounded in the provided course material. "
                    "NEVER use fill-in-the-blank sentence fragments or nonsensical distractors like 'Non-X', 'Pre-X', 'Sub-X'. "
                    "Return strictly a valid JSON array."
                )
                prompt = f"""Generate up to {num_questions} university-level assessment questions for:
Subject: {subject_name}
Topic: {topic_label}
Difficulty: {difficulty} ({diff_guide})
Format Rule: {fmt_guide}

COURSE MATERIAL:
<<<
{source_text}
>>>

Return a JSON array of objects:
[
  {{
    "question_text": "Clear, grammatically complete academic question?",
    "question_type": "mcq | multiple_correct | true_false | assertion_reason",
    "options": ["Option 1", "Option 2", "Option 3", "Option 4"],
    "correct_answer": "Exact matching option string (or 'Opt 1 || Opt 3' for multiple_correct)",
    "explanation": "Thorough academic explanation grounded in the source.",
    "cognitive_level": "recall | understanding | application | analysis",
    "difficulty": "{difficulty}",
    "source_reference": "{subject_name} Notes (p. X)"
  }}
]"""
                raw = GeminiAIService._call_gemini_json(
                    prompt=prompt,
                    system_instruction=sys_inst,
                    thinking_level=settings.THINKING_LEVEL_ASSESSMENT,
                )
                if isinstance(raw, list) and raw:
                    validated = []
                    seen_norm: List[str] = []
                    for item in raw:
                        v = cls.validate_question(item, topic_label)
                        if v and not is_near_duplicate(v["question_text"], seen_norm):
                            v["source_status"] = classify_source_status(
                                item.get("source_status"),
                                f"{v['question_text']} {v['correct_answer']} {v['explanation']}",
                                source_text,
                            )
                            seen_norm.append(normalize_text_for_dedup(v["question_text"]))
                            validated.append(v)
                    if validated:
                        return validated[:num_questions]

        return cls.extract_academic_questions(
            subject=subject_name,
            topic=topic_name,
            cleaned_chunks=cleaned,
            num_questions=num_questions,
            difficulty=difficulty,
            question_format=question_format,
            sibling_facts=sibling_facts,
        )
