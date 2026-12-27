"""
Long Lecture Transcript Chunking Service.
Splits lengthy transcripts into chronological, bounded chunks (~2500 words each)
while preserving timestamps and avoiding cutting mid-sentence.
"""
from typing import List, Dict, Any

MAX_WORDS_PER_CHUNK = 2400


def chunk_transcript_segments(segments: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Groups cleaned transcript segments chronologically into bounded chunks.
    Returns list of {chunk_index, start_timestamp, start_seconds, end_timestamp, text, word_count}.
    """
    if not segments:
        return []

    chunks: List[Dict[str, Any]] = []
    current_lines: List[str] = []
    current_words = 0
    chunk_start_ts = segments[0].get("timestamp", "00:00")
    chunk_start_sec = float(segments[0].get("start", 0.0))
    chunk_end_ts = chunk_start_ts

    for seg in segments:
        text = seg.get("text", "").strip()
        if not text:
            continue
        ts = seg.get("timestamp", "00:00")
        words = len(text.split())

        if current_words + words > MAX_WORDS_PER_CHUNK and current_lines:
            chunks.append({
                "chunk_index": len(chunks),
                "start_timestamp": chunk_start_ts,
                "start_seconds": int(chunk_start_sec),
                "end_timestamp": chunk_end_ts,
                "text": "\n".join(current_lines),
                "word_count": current_words,
            })
            current_lines = []
            current_words = 0
            chunk_start_ts = ts
            chunk_start_sec = float(seg.get("start", 0.0))

        current_lines.append(f"[{ts}] {text}")
        current_words += words
        chunk_end_ts = ts

    if current_lines:
        chunks.append({
            "chunk_index": len(chunks),
            "start_timestamp": chunk_start_ts,
            "start_seconds": int(chunk_start_sec),
            "end_timestamp": chunk_end_ts,
            "text": "\n".join(current_lines),
            "word_count": current_words,
        })

    return chunks

