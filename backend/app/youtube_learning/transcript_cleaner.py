"""
Transcript Cleaning & Normalization Service.
Removes caption artifacts ([Music], [Applause]), normalizes spacing, and merges short
fragments while preserving accurate timestamps.
"""
import re
from typing import List, Dict, Any

from app.youtube_learning.video_service import format_timestamp

_ARTIFACT_RE = re.compile(
    r"\[(?:music|applause|laughter|cheering|silence|inaudible|background noise|sound)\]",
    re.IGNORECASE,
)


def clean_transcript_segments(raw_segments: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Cleans individual caption snippets and merges very short consecutive fragments."""
    cleaned: List[Dict[str, Any]] = []

    for seg in raw_segments or []:
        text = str(seg.get("text", "")).replace("\n", " ")
        text = _ARTIFACT_RE.sub(" ", text)
        text = re.sub(r"\s+", " ", text).strip()
        if not text:
            continue

        start = float(seg.get("start", 0.0))
        duration = float(seg.get("duration", 0.0))

        # Merge short fragments (< 12 words) into previous segment if within 8 seconds and not ending with sentence punctuation
        if (
            cleaned
            and len(cleaned[-1]["text"].split()) < 14
            and (start - cleaned[-1]["start"]) <= 8.0
            and not cleaned[-1]["text"].endswith((".", "?", "!"))
        ):
            prev = cleaned[-1]
            # Avoid duplicating overlapping auto-caption tail
            if not prev["text"].lower().endswith(text.lower()):
                prev["text"] = f"{prev['text']} {text}".strip()
            prev["duration"] = max(prev["duration"], (start + duration) - prev["start"])
        else:
            cleaned.append({
                "start": round(start, 2),
                "duration": round(duration, 2),
                "text": text,
                "timestamp": format_timestamp(start),
            })

    return cleaned


def segments_to_plain_text(segments: List[Dict[str, Any]]) -> str:
    """Combines cleaned segments into readable academic text."""
    lines = []
    for seg in segments:
        ts = seg.get("timestamp") or format_timestamp(seg.get("start", 0.0))
        lines.append(f"[{ts}] {seg.get('text', '').strip()}")
    return "\n".join(lines).strip()

