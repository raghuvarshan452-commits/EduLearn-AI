"""
AI Lecture Knowledge Map Service for YouTube Learning Studio.
Builds a lightweight, collapsible topic-subtopic hierarchy grounded in the lecture
transcript, Smart Notes, and aligned video timestamps.
"""
from typing import List, Dict, Any, Optional

from app.core.config import settings
from app.services.gemini_service import GeminiAIService
from app.youtube_learning.transcript_filter import is_conversational_noise, extract_clean_topic_title


def _match_timestamp(topic_title: str, video_refs: List[Dict[str, Any]], segments: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Finds the best matching real timestamp from video_references or transcript_segments."""
    low = (topic_title or "").lower()
    words = [w for w in low.replace("-", " ").split() if len(w) > 3]

    for ref in video_refs or []:
        ref_topic = (ref.get("topic") or "").lower()
        if low and (low in ref_topic or ref_topic in low or any(w in ref_topic for w in words)):
            return {
                "timestamp": ref.get("timestamp") or "Unavailable",
                "start_seconds": ref.get("start_seconds"),
            }

    for seg in segments or []:
        seg_text = (seg.get("text") or "").lower()
        if words and sum(1 for w in words if w in seg_text) >= max(1, min(2, len(words))):
            return {
                "timestamp": seg.get("timestamp") or "Unavailable",
                "start_seconds": int(seg.get("start", 0)),
            }

    return {"timestamp": None, "start_seconds": None}


def generate_lecture_knowledge_map(
    title: str,
    smart_notes: Dict[str, Any],
    segments: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Generates a hierarchical knowledge map:
    {
      "root": subject/lecture title,
      "topics": [
        {
          "id": "topic-1",
          "title": "...",
          "timestamp": "04:20" | None,
          "start_seconds": 260 | None,
          "summary": "...",
          "subtopics": [{"id": "topic-1-1", "title": "...", "timestamp": ..., "start_seconds": ...}]
        }
      ]
    }
    """
    subject_area = (smart_notes or {}).get("subject_area") or title
    video_refs = (smart_notes or {}).get("video_references") or []
    core_concepts = (smart_notes or {}).get("core_concepts") or []
    definitions = (smart_notes or {}).get("important_definitions") or []

    if settings.GEMINI_API_KEY and GeminiAIService.get_client() and core_concepts:
        concept_lines = "\n".join(
            f"- {c.get('title', '')}: {c.get('explanation', '')[:200]}"
            for c in core_concepts[:10]
        )
        ref_lines = "\n".join(
            f"- [{r.get('timestamp', '00:00')}] {r.get('topic', '')}"
            for r in video_refs[:15]
        )
        prompt = f"""Build a clean academic Knowledge Map hierarchy for this lecture.

LECTURE: {title}
SUBJECT AREA: {subject_area}

CORE CONCEPTS:
{concept_lines}

TIMESTAMP REFERENCES:
{ref_lines or 'None provided'}

Return strictly valid JSON:
{{
  "root": "{subject_area}",
  "topics": [
    {{
      "title": "Main Topic Name",
      "summary": "1 concise sentence explaining this topic in the lecture.",
      "timestamp": "MM:SS or null if unavailable",
      "start_seconds": 120,
      "subtopics": [
        {{"title": "Subtopic Name", "timestamp": "MM:SS or null", "start_seconds": 140}}
      ]
    }}
  ]
}}
Include 3 to 6 main topics, each with 2 to 4 subtopics grounded strictly in the lecture concepts above."""
        parsed = GeminiAIService._call_gemini_json(
            prompt=prompt,
            system_instruction="You are an academic curriculum architect. Build concise, accurate topic hierarchies.",
            thinking_level="LOW",
        )
        if isinstance(parsed, dict) and isinstance(parsed.get("topics"), list) and parsed["topics"]:
            normalized_topics = []
            for idx, t in enumerate(parsed["topics"][:8], 1):
                t_title = (t.get("title") or f"Topic {idx}").strip()
                matched = _match_timestamp(t_title, video_refs, segments)
                ts = t.get("timestamp") or matched["timestamp"]
                sec = t.get("start_seconds") if isinstance(t.get("start_seconds"), int) else matched["start_seconds"]
                subtopics = []
                for s_idx, st in enumerate(t.get("subtopics") or [], 1):
                    st_title = (st.get("title") if isinstance(st, dict) else str(st)).strip()
                    if not st_title:
                        continue
                    st_match = _match_timestamp(st_title, video_refs, segments)
                    subtopics.append({
                        "id": f"topic-{idx}-{s_idx}",
                        "title": st_title,
                        "timestamp": (st.get("timestamp") if isinstance(st, dict) else None) or st_match["timestamp"],
                        "start_seconds": (
                            st.get("start_seconds")
                            if isinstance(st, dict) and isinstance(st.get("start_seconds"), int)
                            else st_match["start_seconds"]
                        ),
                    })
                normalized_topics.append({
                    "id": f"topic-{idx}",
                    "title": t_title,
                    "summary": (t.get("summary") or "").strip(),
                    "timestamp": ts if ts and ts != "null" else None,
                    "start_seconds": sec,
                    "subtopics": subtopics,
                })
            if normalized_topics:
                return {"root": parsed.get("root") or subject_area, "topics": normalized_topics}

    # Deterministic fallback from core_concepts, video_references, and definitions
    topics: List[Dict[str, Any]] = []
    seen_titles = set()
    for idx, c in enumerate(core_concepts[:8], 1):
        raw_title = (c.get("title") or "").strip()
        c_title = (
            extract_clean_topic_title(raw_title, f"Concept {idx}")
            if (not raw_title or is_conversational_noise(raw_title))
            else raw_title
        )
        if c_title.lower() in seen_titles:
            continue
        seen_titles.add(c_title.lower())
        matched = _match_timestamp(c_title, video_refs, segments)
        pts = c.get("points") or []
        subtopics = []
        for s_idx, pt in enumerate(pts[:4], 1):
            raw_pt = str(pt).split(":")[0].strip()
            if not raw_pt or is_conversational_noise(raw_pt):
                continue
            label = raw_pt[:70]
            sub_match = _match_timestamp(label, video_refs, segments)
            subtopics.append({
                "id": f"topic-{idx}-{s_idx}",
                "title": label,
                "timestamp": sub_match["timestamp"],
                "start_seconds": sub_match["start_seconds"],
            })
        topics.append({
            "id": f"topic-{idx}",
            "title": c_title,
            "summary": (c.get("explanation") or "")[:200],
            "timestamp": c.get("timestamp") or matched["timestamp"],
            "start_seconds": c.get("start_seconds") if isinstance(c.get("start_seconds"), int) else matched["start_seconds"],
            "subtopics": subtopics,
        })

    if not topics and video_refs:
        for idx, ref in enumerate(video_refs[:6], 1):
            topics.append({
                "id": f"topic-{idx}",
                "title": ref.get("topic") or f"Section {idx}",
                "summary": "",
                "timestamp": ref.get("timestamp"),
                "start_seconds": ref.get("start_seconds"),
                "subtopics": [],
            })

    if not topics and definitions:
        topics.append({
            "id": "topic-1",
            "title": title,
            "summary": (smart_notes or {}).get("overview", ""),
            "timestamp": segments[0].get("timestamp") if segments else None,
            "start_seconds": int(segments[0].get("start", 0)) if segments else None,
            "subtopics": [
                {
                    "id": f"topic-1-{i}",
                    "title": d.get("term", ""),
                    "timestamp": None,
                    "start_seconds": None,
                }
                for i, d in enumerate(definitions[:5], 1)
                if d.get("term")
            ],
        })

    return {"root": subject_area, "topics": topics}
