"""
Textbook-Grounded Class 10 School Mode Generation Service.
- Strictly grounds summaries, key concepts/definitions, short/long Q&A, and practice questions
  in the actual cleaned textbook chapter pages stored in tn_class10_corpus.db.
- When GEMINI_API_KEY is configured, sends the exact cleaned chapter pages to Gemini and
  validates every returned item against the retrieved textbook evidence.
- Never silently falls back to College Mode's CS-boilerplate ClaudeSummaryService or QuizEngine.
- Hard-gates OCR_REQUIRED Tamil content (never calls Gemini, never substitutes English content).
- Enforces explicit provenance on every item:
    SOURCE_VERIFIED | AI_ENRICHED | NEEDS_REVIEW
  Unsupported content is ALWAYS labelled NEEDS_REVIEW, NEVER SOURCE_VERIFIED.
"""
import logging
import re
from typing import Any, Dict, List, Optional, Set, Tuple

from app.core.config import settings
from app.services.gemini_service import GENAI_AVAILABLE, GeminiAIService
from app.services.school_corpus_service import SchoolCorpusService

logger = logging.getLogger("SchoolGroundingService")

# Sentence split preserving decimals and abbreviations
_SENT_SPLIT_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9‘“'\"])")

# Strict definition/concept patterns grounded in actual Samacheer Kalvi textbooks
_GLOSSARY_DEF_RE = re.compile(r"^([A-Za-z][A-Za-z\s-]{2,30})\s*\((?:n|v|adj|adv)\)\s*[-–:]\s*(.{15,240})$")
_ACADEMIC_DEF_RE = re.compile(
    r"\b([A-Z][A-Za-z0-9\s-]{2,32})\s+(?:is\s+defined\s+as|is\s+the\s+(?:branch|property|inherent\s+property|product|process|force|rate|state|subset|collection|set|relation|tendency|ability|measure)|refers\s+to)\s+([^.!?]{15,220}[.!?])"
)
_EXPLICIT_DEF_BLOCK_RE = re.compile(r"(?:^|\n)Definition\s*\n([^\n]{20,260})", re.MULTILINE)
_RUNNING_HEADER_RE = re.compile(
    r"^\d{1,3}\s+(?:10th\s+Standard\s+(?:Science|Social\s+Science|Mathematics|English)\s+)?",
    re.IGNORECASE,
)

# Noise filter for sentence quality (rejects exercise headers, dialogue labels, page numbers)
_NOISE_SENT_RE = re.compile(
    r"^(?:Exercise\s+\d|EVALUATION|ICT\s+CORNER|GLOSSARY|Student\s+\d|Activity\s+\d|Progress\s+Check|"
    r"Do\s+You\s+Know|Choose\s+the\s+best|Fill\s+in\s+the|Match\s+the\s+following|\d+\s*$)",
    re.IGNORECASE,
)

# College-Mode CS boilerplate signatures that must NEVER appear in Class 10 School Mode outputs
_FORBIDDEN_BOILERPLATE_PHRASES = (
    "resolving computational tasks",
    "governs state representation",
    "sequential flow of state transformations",
    "data structures",
    "bios initialization",
    "university curriculum problems",
    "history of artificial intelligence",
    "manual hardware jumper configuration",
)

_STOPWORDS = {
    "what", "when", "where", "which", "explain", "define", "state", "write", "briefly",
    "about", "following", "answer", "discuss", "describe", "know", "that", "this",
    "with", "from", "have", "were", "been", "their", "there", "these", "those", "into",
    "also", "they", "them", "will", "would", "could", "should", "unit", "chapter",
}


def _clean_q_text(text: str) -> str:
    if not text:
        return ""
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\u00ad]", "", text)
    return re.sub(r"\s+", " ", cleaned).strip()


def _content_tokens(text: str) -> Set[str]:
    return {
        w for w in re.findall(r"[a-z]{4,}", (text or "").lower())
        if w not in _STOPWORDS
    }


def _contains_forbidden_boilerplate(text: str) -> bool:
    low = (text or "").lower()
    return any(phrase in low for phrase in _FORBIDDEN_BOILERPLATE_PHRASES)


def _extract_clean_sentences(pages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    sents: List[Dict[str, Any]] = []
    for p in pages:
        p_num = p["page_number"]
        joined = re.sub(r"(?<!\n)\n(?!\n)", " ", p["text"])
        joined = re.sub(r"\s+", " ", joined).strip()
        for raw_s in _SENT_SPLIT_RE.split(joined):
            s = _RUNNING_HEADER_RE.sub("", raw_s.strip(" •-")).strip()
            if len(s) < 35 or len(s) > 360:
                continue
            if _NOISE_SENT_RE.match(s):
                continue
            if sum(1 for c in s if c.isalpha()) < 20:
                continue
            sents.append({"page": p_num, "text": s})
    return sents


def _extract_grounded_definitions(pages: List[Dict[str, Any]], source_doc: str) -> List[Dict[str, Any]]:
    defs: List[Dict[str, Any]] = []
    seen_terms = set()

    # 1. Glossary definitions (common in English textbook: "ledge (n)- a narrow shelf...")
    for p in pages:
        for ln in p["text"].splitlines():
            m = _GLOSSARY_DEF_RE.match(ln.strip())
            if m:
                term = m.group(1).strip()
                key = term.lower()
                if key not in seen_terms:
                    seen_terms.add(key)
                    defs.append({
                        "term": term,
                        "definition": m.group(2).strip(),
                        "provenance": "SOURCE_VERIFIED",
                        "source_document": source_doc,
                        "source_page": p["page_number"],
                    })

    # 2. Explicit textbook "Definition" callout blocks (common in Mathematics textbook)
    for p in pages:
        for m in _EXPLICIT_DEF_BLOCK_RE.finditer(p["text"]):
            body = re.sub(r"\s+", " ", m.group(1)).strip()
            key = body[:45].lower()
            if key not in seen_terms:
                seen_terms.add(key)
                defs.append({
                    "term": "Textbook Definition",
                    "definition": body,
                    "provenance": "SOURCE_VERIFIED",
                    "source_document": source_doc,
                    "source_page": p["page_number"],
                })
        if len(defs) >= 8:
            break

    # 3. Inline academic definitions ("Mechanics is the branch...", "Mass of a body is defined as...")
    sents = _extract_clean_sentences(pages)
    for item in sents:
        m = _ACADEMIC_DEF_RE.search(item["text"])
        if m:
            term = re.sub(r"\s+", " ", m.group(1)).strip()
            if term.lower() in ("it", "this", "that", "there", "here", "the", "a", "an", "he", "she", "they"):
                continue
            if "standard science" in term.lower() or "unit" in term.lower():
                continue
            key = term.lower()
            if key not in seen_terms and len(term.split()) <= 4:
                seen_terms.add(key)
                defs.append({
                    "term": term,
                    "definition": item["text"],
                    "provenance": "SOURCE_VERIFIED",
                    "source_document": source_doc,
                    "source_page": item["page"],
                })
        if len(defs) >= 8:
            break

    return defs[:8]


def _find_supporting_evidence(question_text: str, sents: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    q_toks = _content_tokens(question_text)
    if not q_toks:
        return None
    best = None
    best_overlap = 0
    for s in sents:
        txt = s["text"]
        if txt.endswith("?") or re.match(r"^(?:Discuss|Explain|Describe|State|Define|Write|What|Why|How)\b", txt):
            continue
        s_toks = _content_tokens(txt)
        ov = len(q_toks & s_toks)
        if ov > best_overlap:
            best_overlap = ov
            best = s
    if best and best_overlap >= 2:
        return best
    return None


def _build_chapter_context(pages: List[Dict[str, Any]], max_chars: int = 16000) -> str:
    """Format cleaned textbook pages with explicit [Page N] anchors for Gemini grounding."""
    chunks: List[str] = []
    used = 0
    for p in pages:
        block = f"[Page {p['page_number']}]\n{p['text'].strip()}\n"
        if used + len(block) > max_chars:
            remaining = max_chars - used
            if remaining > 200:
                chunks.append(block[:remaining] + "\n...[truncated]")
            break
        chunks.append(block)
        used += len(block)
    return "\n".join(chunks)


def _is_supported_by_pages(
    claim_text: str,
    cited_page: Optional[int],
    page_token_map: Dict[int, Set[str]],
    all_chapter_tokens: Set[str],
    min_overlap: int = 2,
    min_ratio: float = 0.25,
) -> Tuple[bool, Optional[int]]:
    """Verify whether a generated claim/answer/question is grounded in the retrieved chapter text."""
    if not claim_text or _contains_forbidden_boilerplate(claim_text):
        return False, None
    toks = _content_tokens(claim_text)
    if len(toks) < 2:
        return False, None

    # 1. Prefer verifying against the exact cited page if valid
    if isinstance(cited_page, int) and cited_page in page_token_map:
        p_toks = page_token_map[cited_page]
        ov = len(toks & p_toks)
        if ov >= min_overlap and (ov / len(toks)) >= min_ratio:
            return True, cited_page

    # 2. Check across all retrieved chapter pages
    best_page = None
    best_ov = 0
    for p_num, p_toks in page_token_map.items():
        ov = len(toks & p_toks)
        if ov > best_ov:
            best_ov = ov
            best_page = p_num

    total_ov = len(toks & all_chapter_tokens)
    if total_ov >= min_overlap and (total_ov / len(toks)) >= min_ratio:
        return True, best_page
    return False, None


class SchoolGroundingService:
    """Produces strictly textbook-grounded Class 10 chapter study packs with zero CS boilerplate."""

    @classmethod
    def _build_grounded_prompt(
        cls,
        ch: Dict[str, Any],
        pages: List[Dict[str, Any]],
        qa_questions: List[Dict[str, Any]],
    ) -> Tuple[str, str]:
        chapter_context = _build_chapter_context(pages)
        q_lines = "\n".join(
            f"- ({q['question_id']}) {q['question_text']}" for q in qa_questions[:6]
        )
        system_instruction = (
            "You are a Tamil Nadu State Board Class 10 academic assistant. "
            "You MUST ground every summary point, answer explanation, and practice question strictly in the "
            "provided cleaned textbook pages. Do NOT invent facts, do NOT reference other chapters or subjects, "
            "and do NOT output Computer Science or university boilerplate. "
            "Return ONLY valid JSON matching the requested schema."
        )
        prompt = (
            f"Board: Tamil Nadu State Board (Class 10)\n"
            f"Subject: {ch['subject']}\n"
            f"Medium: {ch['medium']}\n"
            f"Chapter Title: {ch['chapter_title']}\n"
            f"Source Document: {ch['source_document']}\n"
            f"Valid PDF Pages: {ch['pdf_start_page']} to {ch['pdf_end_page']}\n\n"
            f"TEXTBOOK CHAPTER CONTENT:\n{chapter_context}\n\n"
            f"CHAPTER QUESTIONS TO EXPLAIN (only if supported by the textbook text above):\n{q_lines}\n\n"
            "Return strict JSON with keys:\n"
            '{\n'
            '  "subject": "<subject>",\n'
            '  "chapter_title": "<chapter_title>",\n'
            '  "summary_points": [{"text": "...", "source_page": <int>}],\n'
            '  "qa_explanations": [{"question_id": "...", "answer": "...", "evidence_quote": "...", "source_page": <int>}],\n'
            '  "generated_questions": [{"question_text": "...", "question_type": "short_answer", "source_page": <int>}]\n'
            "}\n"
            "If a question cannot be answered from the provided textbook text, leave its answer empty."
        )
        return prompt, system_instruction

    @classmethod
    def _call_gemini_grounded(cls, prompt: str, system_instruction: str) -> Optional[Dict[str, Any]]:
        """Isolated Gemini JSON invocation wrapper for clean testing and timeout/error handling."""
        return GeminiAIService._call_gemini_json(
            prompt=prompt,
            system_instruction=system_instruction,
            thinking_level="LOW",
        )

    @classmethod
    def _validate_and_merge_gemini(
        cls,
        raw_ai: Any,
        ch: Dict[str, Any],
        pages: List[Dict[str, Any]],
        base_pack: Dict[str, Any],
    ) -> Dict[str, Any]:
        # 1. Malformed structure check
        if not isinstance(raw_ai, dict):
            base_pack["ai_status"] = "FALLBACK_GEMINI_MALFORMED"
            base_pack["generation_method"] = "deterministic_textbook_only"
            base_pack["ai_notice"] = (
                "AI returned a malformed response; returning explicitly labelled deterministic textbook-only study pack."
            )
            return base_pack

        required_any = ("summary_points", "qa_explanations", "generated_questions")
        if not any(isinstance(raw_ai.get(k), list) for k in required_any):
            base_pack["ai_status"] = "FALLBACK_GEMINI_MALFORMED"
            base_pack["generation_method"] = "deterministic_textbook_only"
            base_pack["ai_notice"] = (
                "AI response was missing expected study-pack fields; returning deterministic textbook-only study pack."
            )
            return base_pack

        # 2. Wrong-subject / wrong-chapter / CS-boilerplate rejection check
        ai_subj = str(raw_ai.get("subject") or "").strip().lower()
        if ai_subj and ai_subj != ch["subject"].strip().lower():
            base_pack["ai_status"] = "REJECTED_WRONG_CHAPTER"
            base_pack["generation_method"] = "deterministic_textbook_only"
            base_pack["ai_notice"] = (
                f"AI output targeted wrong subject ('{raw_ai.get('subject')}') instead of '{ch['subject']}' and was rejected; "
                "returning deterministic textbook-only study pack."
            )
            return base_pack

        ai_title = str(raw_ai.get("chapter_title") or "").strip()
        if ai_title:
            expected_title_toks = _content_tokens(ch["chapter_title"])
            returned_title_toks = _content_tokens(ai_title)
            if expected_title_toks and returned_title_toks and len(expected_title_toks & returned_title_toks) == 0:
                base_pack["ai_status"] = "REJECTED_WRONG_CHAPTER"
                base_pack["generation_method"] = "deterministic_textbook_only"
                base_pack["ai_notice"] = (
                    f"AI output targeted wrong chapter ('{ai_title}') instead of '{ch['chapter_title']}' and was rejected; "
                    "returning deterministic textbook-only study pack."
                )
                return base_pack

        serialized_ai = str(raw_ai)
        if _contains_forbidden_boilerplate(serialized_ai):
            base_pack["ai_status"] = "REJECTED_WRONG_CHAPTER"
            base_pack["generation_method"] = "deterministic_textbook_only"
            base_pack["ai_notice"] = (
                "AI output contained off-domain boilerplate and was rejected; returning deterministic textbook-only study pack."
            )
            return base_pack

        # Build chapter token index for evidence verification
        page_token_map: Dict[int, Set[str]] = {
            p["page_number"]: _content_tokens(p["text"]) for p in pages
        }
        all_chapter_tokens: Set[str] = set().union(*page_token_map.values()) if page_token_map else set()
        valid_pages = set(page_token_map.keys())
        source_doc = ch["source_document"]

        # 3. Validate AI summary points
        ai_summary_items: List[Dict[str, Any]] = []
        supported_items_count = 0
        total_ai_items = 0

        for item in (raw_ai.get("summary_points") or [])[:6]:
            if not isinstance(item, dict) or not isinstance(item.get("text"), str):
                continue
            txt = _clean_q_text(item["text"])
            if len(txt) < 15:
                continue
            total_ai_items += 1
            cited_page = item.get("source_page") if isinstance(item.get("source_page"), int) else None
            supported, matched_page = _is_supported_by_pages(txt, cited_page, page_token_map, all_chapter_tokens)
            if supported:
                supported_items_count += 1
            ai_summary_items.append({
                "text": txt,
                "provenance": "AI_ENRICHED" if supported else "NEEDS_REVIEW",
                "evidence_supported": supported,
                "source_document": source_doc,
                "source_page": matched_page if supported else (cited_page if cited_page in valid_pages else None),
                "note": None if supported else "Insufficient supporting evidence in retrieved textbook pages; requires review.",
            })

        # 4. Validate AI Q&A explanations
        ai_qa_map: Dict[str, Dict[str, Any]] = {}
        for qa in (raw_ai.get("qa_explanations") or []):
            if not isinstance(qa, dict) or not qa.get("question_id"):
                continue
            ans = _clean_q_text(str(qa.get("answer") or ""))
            quote = _clean_q_text(str(qa.get("evidence_quote") or ""))
            if not ans:
                continue
            total_ai_items += 1
            cited_page = qa.get("source_page") if isinstance(qa.get("source_page"), int) else None
            # Verify both the answer and any evidence quote against the chapter pages
            ans_ok, ans_page = _is_supported_by_pages(ans, cited_page, page_token_map, all_chapter_tokens)
            quote_ok, quote_page = (
                _is_supported_by_pages(quote, cited_page, page_token_map, all_chapter_tokens)
                if quote
                else (False, None)
            )
            supported = ans_ok or quote_ok
            if supported:
                supported_items_count += 1
            ai_qa_map[str(qa["question_id"])] = {
                "ai_answer": ans,
                "evidence_quote": quote or None,
                "provenance": "AI_ENRICHED" if supported else "NEEDS_REVIEW",
                "evidence_supported": supported,
                "evidence_page": ans_page or quote_page if supported else None,
                "note": None if supported else "AI answer lacks supporting evidence in the retrieved textbook pages.",
            }

        # 5. Validate AI generated practice questions for chapter relevance
        ai_generated_questions: List[Dict[str, Any]] = []
        rejected_irrelevant_questions = 0
        for gq in (raw_ai.get("generated_questions") or [])[:6]:
            if not isinstance(gq, dict) or not isinstance(gq.get("question_text"), str):
                continue
            q_txt = _clean_q_text(gq["question_text"])
            if len(q_txt) < 12:
                continue
            total_ai_items += 1
            cited_page = gq.get("source_page") if isinstance(gq.get("source_page"), int) else None
            relevant, matched_page = _is_supported_by_pages(
                q_txt, cited_page, page_token_map, all_chapter_tokens, min_overlap=2, min_ratio=0.25
            )
            if relevant:
                supported_items_count += 1
                ai_generated_questions.append({
                    "question_text": q_txt,
                    "question_type": str(gq.get("question_type") or "short_answer"),
                    "provenance": "AI_ENRICHED",
                    "chapter_relevant": True,
                    "source_document": source_doc,
                    "source_page": matched_page,
                })
            else:
                rejected_irrelevant_questions += 1

        # 6. Global wrong-chapter check: if AI produced items but NONE matched the chapter text at all
        if total_ai_items > 0 and supported_items_count == 0 and not ai_qa_map:
            base_pack["ai_status"] = "REJECTED_WRONG_CHAPTER"
            base_pack["generation_method"] = "deterministic_textbook_only"
            base_pack["ai_notice"] = (
                "AI output did not match the retrieved textbook chapter content and was rejected; "
                "returning deterministic textbook-only study pack."
            )
            return base_pack

        # Merge validated AI outputs onto the textbook-grounded base pack without overwriting SOURCE_VERIFIED items
        if ai_summary_items:
            base_pack["ai_summary_points"] = ai_summary_items

        for qa_list_key in ("short_answers", "long_answers"):
            for entry in base_pack.get(qa_list_key, []):
                match = ai_qa_map.get(entry["question_id"])
                if match:
                    entry["ai_explanation"] = match["ai_answer"]
                    entry["ai_explanation_provenance"] = match["provenance"]
                    entry["ai_evidence_supported"] = match["evidence_supported"]
                    if not match["evidence_supported"]:
                        entry["ai_note"] = match["note"]
                        # Never upgrade an unsupported item to SOURCE_VERIFIED
                        if entry["provenance"] != "SOURCE_VERIFIED":
                            entry["provenance"] = "NEEDS_REVIEW"
                    elif entry["provenance"] == "NEEDS_REVIEW":
                        entry["provenance"] = "AI_ENRICHED"
                        entry["evidence_page"] = match["evidence_page"]

        # Include any standalone AI Q&A explanations not already in base_pack lists
        known_qids = {
            e["question_id"] for e in (base_pack.get("short_answers", []) + base_pack.get("long_answers", []))
        }
        standalone_ai_answers = [
            {"question_id": qid, **info}
            for qid, info in ai_qa_map.items()
            if qid not in known_qids
        ]
        if standalone_ai_answers:
            base_pack["ai_qa_explanations"] = standalone_ai_answers

        if ai_generated_questions:
            base_pack["ai_generated_questions"] = ai_generated_questions

        base_pack["ai_status"] = "GEMINI_GROUNDED"
        base_pack["generation_method"] = "gemini_textbook_grounded"
        base_pack["ai_model"] = settings.AI_MODEL
        base_pack["ai_rejected_irrelevant_questions"] = rejected_irrelevant_questions
        base_pack["ai_notice"] = (
            "AI explanations were verified against cleaned textbook pages; unsupported items are flagged NEEDS_REVIEW."
        )
        return base_pack

    @classmethod
    def generate_chapter_study_pack(cls, chapter_id: str, use_ai: bool = True) -> Dict[str, Any]:
        payload = SchoolCorpusService.get_chapter_clean_pages(chapter_id)
        if not payload:
            return {
                "available": False,
                "status": "NOT_FOUND",
                "message": "Chapter not found in verified Class 10 corpus.",
            }

        ch = payload["chapter"]
        pages = payload["pages"]
        doc_status = payload["document_status"]

        # Hard Tamil / OCR_REQUIRED gate — never calls Gemini, never substitutes English content
        if doc_status == "OCR_REQUIRED" or not pages:
            return {
                "available": False,
                "status": "OCR_REQUIRED",
                "ai_status": "BLOCKED_OCR_REQUIRED",
                "chapter_id": chapter_id,
                "subject": ch["subject"],
                "medium": ch["medium"],
                "chapter_title": ch["chapter_title"],
                "message": (
                    payload.get("document_error")
                    or f"{ch['subject']} ({ch['medium']} Medium) requires OCR validation before grounded study packs can be generated."
                ),
            }

        source_doc = ch["source_document"]
        sents = _extract_clean_sentences(pages)

        # 1. Grounded Chapter Summary (verbatim key sentences from opening/core pages with page refs)
        summary_points: List[Dict[str, Any]] = []
        seen_s = set()
        for item in sents:
            norm_key = item["text"][:60].lower()
            if norm_key in seen_s:
                continue
            seen_s.add(norm_key)
            summary_points.append({
                "text": item["text"],
                "provenance": "SOURCE_VERIFIED",
                "source_document": source_doc,
                "source_page": item["page"],
            })
            if len(summary_points) >= 6:
                break

        # 2. Grounded Key Concepts / Definitions
        key_concepts = _extract_grounded_definitions(pages, source_doc)

        # 3. Grounded Short & Long Questions (drawn strictly from actual chapter book-back & Public Exam Qs)
        detail = SchoolCorpusService.get_chapter_detail(chapter_id) or {}
        bb_qs = detail.get("book_back_questions") or []
        pub_qs = detail.get("public_exam_questions") or []

        short_answers: List[Dict[str, Any]] = []
        long_answers: List[Dict[str, Any]] = []

        for q in (pub_qs + bb_qs):
            q_txt = _clean_q_text(q.get("question_text", ""))
            q_type = (q.get("question_type") or "").lower()
            marks = q.get("marks")
            evidence = _find_supporting_evidence(q_txt, sents)

            qa_entry = {
                "question_id": q["question_id"],
                "question_text": q_txt,
                "question_type": q_type or "short_answer",
                "marks": marks,
                "grounded_answer_excerpt": evidence["text"] if evidence else None,
                "provenance": "SOURCE_VERIFIED" if evidence else "NEEDS_REVIEW",
                "source_document": q.get("source_document") or source_doc,
                "source_page": q.get("source_page"),
                "evidence_page": evidence["page"] if evidence else None,
                "note": None if evidence else "Direct verbatim answer not located in textbook excerpt; awaiting verified answer guide.",
            }

            if (marks is not None and marks >= 5) or q_type == "long_answer":
                if len(long_answers) < 4:
                    long_answers.append(qa_entry)
            else:
                if len(short_answers) < 6:
                    short_answers.append(qa_entry)
            if len(short_answers) >= 6 and len(long_answers) >= 4:
                break

        # 4. Grounded Practice Questions (actual chapter MCQs / exercises — never fabricated)
        practice_questions = [
            {
                "question_id": q["question_id"],
                "question_number": q.get("question_number"),
                "question_text": _clean_q_text(q["question_text"]),
                "question_type": q.get("question_type"),
                "options": q.get("options") or [],
                "provenance": "SOURCE_VERIFIED",
                "source_document": q.get("source_document") or source_doc,
                "source_page": q.get("source_page"),
            }
            for q in bb_qs[:8]
        ]

        math_warning = (
            "Mathematics English Medium textbook uses custom symbol font mappings on formula pages; verify symbolic expressions against original textbook PDF."
            if ch["subject"] == "Mathematics" and ch["medium"] == "English"
            else None
        )

        base_pack: Dict[str, Any] = {
            "available": True,
            "status": "SOURCE_VERIFIED" if not math_warning else "NEEDS_REVIEW",
            "ai_status": "DETERMINISTIC_TEXTBOOK_ONLY",
            "ai_notice": None,
            "chapter_id": chapter_id,
            "subject": ch["subject"],
            "medium": ch["medium"],
            "edition": ch["edition"],
            "chapter_title": ch["chapter_title"],
            "source_document": source_doc,
            "pdf_page_range": [ch["pdf_start_page"], ch["pdf_end_page"]],
            "generation_method": "deterministic_textbook_only",
            "math_symbol_notice": math_warning,
            "summary_points": summary_points,
            "key_concepts": key_concepts,
            "short_answers": short_answers,
            "long_answers": long_answers,
            "practice_questions": practice_questions,
        }

        if not use_ai:
            return base_pack

        # 5. Optional Live Gemini Grounding Layer (strictly verified against cleaned chapter pages)
        if not settings.GEMINI_API_KEY or not GENAI_AVAILABLE:
            base_pack["ai_status"] = "BLOCKED_API_KEY_NOT_CONFIGURED"
            base_pack["ai_notice"] = (
                "Live Gemini AI generation is unavailable (GEMINI_API_KEY not configured); "
                "returning explicitly labelled deterministic textbook-only study pack."
            )
            return base_pack

        prompt, system_instruction = cls._build_grounded_prompt(
            ch, pages, short_answers + long_answers
        )
        try:
            raw_ai = cls._call_gemini_grounded(prompt, system_instruction)
        except TimeoutError as te:
            logger.warning(f"[SchoolGroundingService] Gemini timed out for {chapter_id}: {te}")
            base_pack["ai_status"] = "FALLBACK_GEMINI_TIMEOUT"
            base_pack["ai_notice"] = (
                "AI generation timed out; returning explicitly labelled deterministic textbook-only study pack."
            )
            return base_pack
        except Exception as exc:
            logger.error(f"[SchoolGroundingService] Gemini call failed for {chapter_id}: {exc}")
            base_pack["ai_status"] = "FALLBACK_GEMINI_ERROR"
            base_pack["ai_notice"] = (
                "AI generation encountered an error; returning explicitly labelled deterministic textbook-only study pack."
            )
            return base_pack

        if raw_ai is None:
            base_pack["ai_status"] = "FALLBACK_GEMINI_MALFORMED"
            base_pack["ai_notice"] = (
                "AI returned an empty or unparseable response; returning explicitly labelled deterministic textbook-only study pack."
            )
            return base_pack

        return cls._validate_and_merge_gemini(raw_ai, ch, pages, base_pack)
