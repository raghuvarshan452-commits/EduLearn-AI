"""
YouTube Lecture Smart Summary Generation Service.
Processes bounded transcript chunks and produces Smart Notes matching EduLearn AI's
Smart Summaries architecture with explicit Transcript Grounded vs AI Enriched provenance.
"""
from concurrent.futures import ThreadPoolExecutor
import logging
import re
from typing import List, Dict, Any

from app.core.config import settings
from app.services.gemini_service import GeminiAIService
from app.youtube_learning.schemas import VideoMetadata
from app.youtube_learning.transcript_filter import (
    clean_academic_sentences,
    extract_clean_topic_title,
    is_conversational_noise,
)

logger = logging.getLogger(__name__)


def _timestamp_to_seconds(ts: str) -> int:
    parts = [int(p) for p in ts.split(":") if p.isdigit()]
    if len(parts) == 3:
        return parts[0] * 3600 + parts[1] * 60 + parts[2]
    if len(parts) == 2:
        return parts[0] * 60 + parts[1]
    return 0


def generate_lecture_smart_notes(
    metadata: VideoMetadata,
    chunks: List[Dict[str, Any]],
    segments: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Synthesizes structured university-level Smart Notes from lecture transcript chunks.

    Phase 2C Efficiency:
      - Applies deterministic conversational noise filtering locally first.
      - When the cleaned transcript fits within the 14,000-character synthesis
        budget, sends it directly to a single Smart Notes Gemini call (avoiding
        up to 6 redundant sequential chunk-digest calls).
      - Only for very long lectures (>14,000 cleaned chars), runs at most 2
        bounded digest calls with controlled concurrency (max_workers=2).
    """
    if settings.GEMINI_API_KEY and GeminiAIService.get_client():
        cleaned_sents = clean_academic_sentences(segments)
        cleaned_combined = "\n".join(f"[{s['timestamp']}] {s['text']}" for s in cleaned_sents)
        if not cleaned_combined and chunks:
            cleaned_combined = "\n\n".join(ch.get("text", "") for ch in chunks)

        if len(cleaned_combined) <= 14000 or len(chunks) <= 1:
            combined_source = cleaned_combined[:14000]
        else:
            # Group chunks into at most 2 large segments and digest with controlled concurrency
            mid = max(1, len(chunks[:6]) // 2)
            grouped = [chunks[:mid], chunks[mid:6]]
            grouped = [g for g in grouped if g]

            def _digest_group(grp: List[Dict[str, Any]]) -> str:
                grp_text = "\n\n".join(ch.get("text", "") for ch in grp)[:10000]
                start_ts = grp[0].get("start_timestamp", "00:00")
                end_ts = grp[-1].get("end_timestamp", "00:00")
                c_prompt = (
                    f"Lecture: {metadata.title}\n"
                    f"Segment ({start_ts} - {end_ts}):\n{grp_text}\n\n"
                    "Extract ONLY academic concepts, formal definitions, technical terms, principles, "
                    "algorithms, comparisons, examples, and exam points in formal university prose "
                    "while preserving accurate [MM:SS] timestamps."
                )
                try:
                    digest = GeminiAIService._call_gemini_raw(
                        prompt=c_prompt,
                        system_instruction="You are a university textbook editor. Filter out conversational speech and extract pure academic knowledge.",
                        thinking_level="LOW",
                    )
                    return digest or grp_text[:6500]
                except Exception as exc:
                    logger.warning("[YouTubeSummary] Digest group failed (%s); using cleaned text.", type(exc).__name__)
                    return grp_text[:6500]

            with ThreadPoolExecutor(max_workers=min(2, len(grouped))) as pool:
                chunk_digests = list(pool.map(_digest_group, grouped))
            combined_source = "\n\n".join(chunk_digests)[:14000]

        # Step 2: Synthesize unified Smart Notes JSON
        sys_inst = (
            "You are a university professor authoring exam-ready textbook Smart Notes from a lecture. "
            "Never reproduce conversational greetings, speaker filler, or sentence fragments as headings or notes. "
            "Use concise, formal academic topic titles. "
            "Classify content as 'Transcript Grounded' (directly stated in lecture) or 'AI Enriched' (clarifying academic context). "
            "Never fabricate timestamps or claim AI-enriched context was spoken by the lecturer. Return strictly valid JSON."
        )
        prompt = f"""Generate comprehensive university Smart Notes for this lecture.

VIDEO TITLE: {metadata.title}
CHANNEL: {metadata.channel_name or 'Unknown'}

FILTERED ACADEMIC SOURCE (with [MM:SS] timestamps):
<<<
{combined_source[:14000]}
>>>

Return strictly a JSON object with these exact keys:
{{
  "overview": "2-3 sentence academic overview covering significance and scope.",
  "subject_area": "Detected academic subject (e.g., Java Programming, Artificial Intelligence, DBMS)",
  "learning_objectives": ["objective 1", "objective 2", "objective 3"],
  "core_concepts": [
    {{
      "title": "Concise Academic Topic Heading (never a conversational sentence)",
      "explanation": "Clear, formal academic explanation.",
      "points": ["Key characteristic or detail 1", "Detail 2"],
      "technical_terms": ["Term 1", "Term 2"],
      "timestamp": "MM:SS",
      "start_seconds": 135,
      "grounding": "Transcript Grounded"
    }}
  ],
  "detailed_notes_markdown": "Rich Markdown notes with ## headings, ### subheadings, numbered steps for algorithms/processes, bullet points, and comparison tables where helpful. Never copy raw conversational transcript.",
  "important_definitions": [
    {{"term": "Technical Term", "definition": "Formal concise exam definition.", "grounding": "Transcript Grounded"}}
  ],
  "examples_and_applications": ["Concrete example or application (mark [AI Enriched] if added for clarity)."],
  "formulas_and_procedures": ["Mathematical formula, complexity, or step-by-step algorithm from the lecture."],
  "key_takeaways": ["High-yield revision point 1", "Point 2", "Point 3"],
  "quick_revision": {{
    "keywords": ["Keyword 1", "Keyword 2"],
    "confused_concepts": ["Common misconception vs. actual rule"],
    "exam_points": ["High-probability exam point 1", "Point 2"]
  }},
  "video_references": [
    {{"topic": "Academic Topic Title", "timestamp": "MM:SS", "start_seconds": 135}}
  ],
  "grounding_summary": "Transcript Grounded + AI Enriched"
}}"""

        raw = GeminiAIService._call_gemini_json(
            prompt=prompt,
            system_instruction=sys_inst,
            thinking_level=settings.THINKING_LEVEL_EXAM_NOTES,
        )
        if isinstance(raw, dict) and raw.get("overview") and raw.get("detailed_notes_markdown"):
            # Ground timestamps to valid range
            max_sec = int(segments[-1]["start"]) + 60 if segments else 86400
            valid_refs = []
            for ref in raw.get("video_references", []):
                ts = str(ref.get("timestamp", "")).strip()
                sec = int(ref.get("start_seconds") or _timestamp_to_seconds(ts))
                if ts and 0 <= sec <= max_sec:
                    valid_refs.append({"topic": ref.get("topic", "Lecture Section"), "timestamp": ts, "start_seconds": sec})
            raw["video_references"] = valid_refs
            if len(raw.get("important_definitions") or []) < 2:
                extra_defs = _deterministic_smart_notes(metadata, segments).get("important_definitions", [])
                existing_terms = {str(d.get("term", "")).lower() for d in (raw.get("important_definitions") or [])}
                defs_list = list(raw.get("important_definitions") or [])
                for ed in extra_defs:
                    if ed["term"].lower() not in existing_terms:
                        defs_list.append(ed)
                        existing_terms.add(ed["term"].lower())
                raw["important_definitions"] = defs_list
            return raw

    # Deterministic Transcript-Grounded Fallback (never fabricates external facts)
    return _deterministic_smart_notes(metadata, segments)


def _deterministic_smart_notes(metadata: VideoMetadata, segments: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Builds structured Smart Notes from noise-filtered academic transcript sentences,
    using clean academic headings instead of raw conversational fragments.
    """
    cleaned_items = clean_academic_sentences(segments)
    sentences = [item["text"] for item in cleaned_items]
    if not sentences:
        sentences = [s["text"].strip() for s in segments if s.get("text", "").strip() and not is_conversational_noise(s["text"])]

    overview = (
        " ".join(sentences[:3])
        if sentences
        else f"Structured academic study notes for {metadata.title}."
    )

    # Extract formal definitions
    definitions = []
    def_re = re.compile(r"^([A-Z][A-Za-z0-9\s\-]{2,35}?)\s+(?:is defined as|refers to|means|is an?)\s+(.+)$")
    for sent in sentences:
        m = def_re.match(sent)
        if m and len(m.group(1).split()) <= 5 and not is_conversational_noise(m.group(1) + " term"):
            definitions.append({
                "term": m.group(1).strip(),
                "definition": sent,
                "grounding": "Transcript Grounded",
            })
        if len(definitions) >= 6:
            break

    # Group cleaned academic items into ~4-6 coherent sections
    step = max(1, len(cleaned_items) // 5) if cleaned_items else 1
    core_concepts = []
    detailed_sections = []
    video_references = []
    seen_titles = set()

    for idx in range(0, len(cleaned_items), step):
        group = cleaned_items[idx : idx + step]
        if not group:
            continue
        ts = group[0]["timestamp"]
        start_sec = group[0]["start_seconds"]
        group_sents = [g["text"] for g in group if len(g["text"].split()) >= 5]
        if not group_sents:
            continue

        sec_num = len(core_concepts) + 1
        clean_title = extract_clean_topic_title(group_sents[0], fallback=f"Core Concept {sec_num}")
        if clean_title.lower() in seen_titles:
            clean_title = f"{clean_title} (Part {sec_num})"
        seen_titles.add(clean_title.lower())

        core_concepts.append({
            "title": clean_title,
            "explanation": group_sents[0],
            "points": group_sents[1:4],
            "timestamp": ts,
            "start_seconds": start_sec,
            "grounding": "Transcript Grounded",
        })

        bullets = "\n".join([f"- {s}" for s in group_sents[1:6]])
        detailed_sections.append(f"## {clean_title} ({ts})\n\n{group_sents[0]}\n\n{bullets}".strip())

        video_references.append({
            "topic": clean_title,
            "timestamp": ts,
            "start_seconds": start_sec,
        })
        if len(core_concepts) >= 6:
            break

    examples = [s for s in sentences if any(k in s.lower() for k in ["for example", "such as", "consider", "instance", "suppose"])][:5]
    takeaways = [c["explanation"] for c in core_concepts[:5]]
    keywords = [d["term"] for d in definitions[:6]] or [c["title"] for c in core_concepts[:6]]

    return {
        "overview": overview,
        "subject_area": metadata.title,
        "learning_objectives": [f"Understand {c['title']}" for c in core_concepts[:4]],
        "core_concepts": core_concepts,
        "detailed_notes_markdown": "\n\n".join(detailed_sections) or overview,
        "important_definitions": definitions,
        "examples_and_applications": examples,
        "formulas_and_procedures": [],
        "key_takeaways": takeaways,
        "quick_revision": {
            "keywords": keywords,
            "confused_concepts": [],
            "exam_points": takeaways[:3],
        },
        "video_references": video_references,
        "grounding_summary": "Transcript Grounded",
    }

