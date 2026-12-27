"""
Conversational Noise Filtering & Academic Concept Extraction Helpers
for YouTube Learning Studio.
"""
import re
from typing import List, Dict, Any

CONVERSATIONAL_PATTERNS = [
    r"\bhey\s+guys\b",
    r"\bhello\s+everyone\b",
    r"\bwelcome\s+back\b",
    r"\btake\s+a\s+deep\s+breath\b",
    r"\bdon'?t\s+worry\b",
    r"\bif\s+you'?re\s+struggling\b",
    r"\bsubscribe\b",
    r"\bhit\s+the\s+bell\b",
    r"\blike\s+and\s+share\b",
    r"\bleave\s+a\s+comment\b",
    r"\bin\s+this\s+video\s+i'?m\s+going\s+to\b",
    r"\bsticking\s+it\s+inside\b",
    r"\bthank\s+you\s+for\s+watching\b",
    r"\bsee\s+you\s+in\s+the\s+next\b",
    r"\bsmash\s+that\s+like\b",
]

_CONV_RE = re.compile("|".join(CONVERSATIONAL_PATTERNS), re.IGNORECASE)
_FILLER_PREFIX_RE = re.compile(
    r"^(?:so|well|okay|ok|alright|now|basically|actually|literally|um+|uh+|you know|i mean|let's see|and then|and)\b[\s,:-]*",
    re.IGNORECASE,
)


def is_conversational_noise(text: str) -> bool:
    """Returns True if the text is primarily conversational filler, greeting, promo, or fragment."""
    cleaned = (text or "").strip()
    if not cleaned:
        return True
    if _CONV_RE.search(cleaned):
        return True
    low = cleaned.lower()
    if low.startswith(("hey ", "hi ", "hello ", "guys ", "so today ", "today we're going to ")):
        if len(cleaned.split()) < 14:
            return True
    return False


def strip_conversational_prefixes(sentence: str) -> str:
    """Removes leading conversational filler words while preserving academic meaning."""
    s = (sentence or "").strip()
    for _ in range(3):
        next_s = _FILLER_PREFIX_RE.sub("", s).strip()
        if next_s == s:
            break
        s = next_s
    if s:
        s = s[0].upper() + s[1:]
    return s


def clean_academic_sentences(segments: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Filters conversational noise from transcript segments and returns cleaned
    academic sentences paired with their original timestamp metadata.
    """
    results: List[Dict[str, Any]] = []
    seen = set()
    for seg in segments or []:
        raw_text = (seg.get("text") or "").strip()
        if not raw_text:
            continue
        ts = seg.get("timestamp", "00:00")
        start_sec = int(seg.get("start", 0))
        for raw_sent in re.split(r"(?<=[.!?])\s+", raw_text):
            sent = strip_conversational_prefixes(raw_sent)
            if len(sent.split()) < 4 or is_conversational_noise(sent):
                continue
            key = re.sub(r"\W+", "", sent.lower())[:60]
            if key in seen:
                continue
            seen.add(key)
            results.append({
                "text": sent,
                "timestamp": ts,
                "start_seconds": start_sec,
            })
    return results


def extract_clean_topic_title(text: str, fallback: str = "Core Concept") -> str:
    """Extracts a concise, noun-phrase academic topic title instead of a raw sentence fragment."""
    cleaned = strip_conversational_prefixes(text or "")
    # Match "X is defined as / refers to / means ..."
    m = re.match(r"^([A-Za-z0-9\-\s]{3,40}?)\s+(?:is defined as|refers to|means|are|is a|is an|is the)\b", cleaned, re.IGNORECASE)
    if m:
        candidate = m.group(1).strip(" .,:;-")
        if 1 <= len(candidate.split()) <= 5 and not is_conversational_noise(candidate + " concept"):
            return candidate.title() if candidate.islower() else candidate

    # Otherwise extract capitalized multi-word terms or meaningful non-stopword phrase
    cap_match = re.findall(r"\b(?:[A-Z][a-zA-Z0-9]+(?:\s+[A-Z][a-zA-Z0-9]+){0,3})\b", cleaned)
    for cm in cap_match:
        if len(cm) > 3 and not _CONV_RE.search(cm):
            return cm[:55]

    words = [w.strip(".,;:!?\"'()") for w in cleaned.split() if len(w.strip(".,;:!?\"'()")) > 3]
    stop = {"this", "that", "these", "those", "with", "from", "into", "about", "which", "when", "where", "there", "their", "going", "show", "know"}
    key_words = [w for w in words if w.lower() not in stop][:4]
    if key_words:
        return " ".join(w.capitalize() for w in key_words)
    return fallback
