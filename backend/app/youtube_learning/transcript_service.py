"""
Compliant YouTube Transcript Retrieval & Uploaded Media Fallback Service.
"""
import re
from typing import List, Dict, Any, Optional, Tuple

from app.core.config import settings
from app.youtube_learning.transcript_cleaner import clean_transcript_segments
from app.youtube_learning.video_service import format_timestamp

SUPPORTED_TEXT_EXTS = {"txt", "srt", "vtt"}
SUPPORTED_AUDIO_VIDEO_EXTS = {"mp3", "wav", "m4a", "mp4", "webm"}
MAX_MEDIA_SIZE_BYTES = 25 * 1024 * 1024  # 25 MB


def retrieve_youtube_transcript(video_id: str) -> Tuple[List[Dict[str, Any]], Optional[str], Optional[int], str]:
    """
    Retrieves captions/transcript for a YouTube video_id using youtube-transcript-api.
    Prefers manual English, then auto-generated English, then any available language.
    Returns (cleaned_segments, language_code, duration_seconds, error_message).
    """
    try:
        from youtube_transcript_api import YouTubeTranscriptApi
    except ImportError:
        return [], None, None, "Transcript library is not installed on the server."

    try:
        ytt_api = YouTubeTranscriptApi()
        transcript_list = ytt_api.list(video_id)

        chosen = None
        # 1. Prefer manual English
        try:
            chosen = transcript_list.find_manually_created_transcript(["en", "en-US", "en-GB"])
        except Exception:
            pass

        # 2. Fallback to auto-generated English
        if not chosen:
            try:
                chosen = transcript_list.find_generated_transcript(["en", "en-US", "en-GB"])
            except Exception:
                pass

        # 3. Fallback to any available transcript (translate to English if possible)
        if not chosen:
            available = list(transcript_list)
            if available:
                candidate = available[0]
                if getattr(candidate, "is_translatable", False):
                    try:
                        chosen = candidate.translate("en")
                    except Exception:
                        chosen = candidate
                else:
                    chosen = candidate

        if not chosen:
            return [], None, None, "No captions or transcript are available for this YouTube video."

        fetched = chosen.fetch()
        raw_segments = []
        for item in fetched:
            if isinstance(item, dict):
                raw_segments.append(item)
            else:
                raw_segments.append({
                    "start": getattr(item, "start", 0.0),
                    "duration": getattr(item, "duration", 0.0),
                    "text": getattr(item, "text", ""),
                })

        cleaned = clean_transcript_segments(raw_segments)
        if not cleaned:
            return [], None, None, "The retrieved transcript was empty or contained no readable lecture text."

        last = cleaned[-1]
        duration_sec = int(last["start"] + last.get("duration", 0.0))
        lang_code = getattr(chosen, "language_code", "en")
        return cleaned, lang_code, duration_sec, ""

    except Exception as e:
        err_name = type(e).__name__
        err_msg = str(e).lower()
        if "disabled" in err_msg or "TranscriptsDisabled" in err_name:
            return [], None, None, "Transcripts are disabled for this video by the uploader. Please upload the lecture audio, video, or .srt/.vtt/.txt transcript file instead."
        if "notranscript" in err_msg or "NoTranscriptFound" in err_name:
            return [], None, None, "No readable captions were found for this video. You can upload the lecture audio/video or transcript file below."
        if "unavailable" in err_msg or "VideoUnavailable" in err_name:
            return [], None, None, "This YouTube video is unavailable, private, or restricted."
        return [], None, None, f"Unable to retrieve transcript for this video ({err_name}). You can upload a lecture media or transcript file instead."


def _parse_srt_or_vtt(content: str) -> List[Dict[str, Any]]:
    """Parses SRT or WebVTT caption files into timestamped segments."""
    segments: List[Dict[str, Any]] = []
    time_re = re.compile(r"(\d{1,2}:)?(\d{2}):(\d{2})[.,](\d{3})\s*-->")

    blocks = re.split(r"\r?\n\r?\n+", content.strip())
    for block in blocks:
        lines = [l.strip() for l in block.splitlines() if l.strip()]
        if not lines or lines[0].upper().startswith("WEBVTT"):
            continue
        start_sec = None
        text_lines = []
        for ln in lines:
            m = time_re.search(ln)
            if m:
                hrs = int(m.group(1).rstrip(":")) if m.group(1) else 0
                mins = int(m.group(2))
                secs = int(m.group(3))
                start_sec = hrs * 3600 + mins * 60 + secs
            elif not ln.isdigit():
                # Strip VTT tags like <c> or <b>
                clean_ln = re.sub(r"<[^>]+>", "", ln).strip()
                if clean_ln:
                    text_lines.append(clean_ln)
        if text_lines:
            sec = start_sec if start_sec is not None else float(len(segments) * 15)
            segments.append({
                "start": float(sec),
                "duration": 10.0,
                "text": " ".join(text_lines),
                "timestamp": format_timestamp(sec),
            })

    return clean_transcript_segments(segments)


def process_uploaded_media(file_path: str, ext: str) -> Tuple[List[Dict[str, Any]], str, str]:
    """
    Processes user-uploaded fallback lecture files (.txt, .srt, .vtt, or audio/video).
    Returns (cleaned_segments, language, error_message).
    """
    ext = ext.lower().lstrip(".")

    if ext in {"srt", "vtt"}:
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            raw = f.read()
        segs = _parse_srt_or_vtt(raw)
        if not segs:
            return [], "en", "No readable caption segments found in the uploaded subtitle file."
        return segs, "en", ""

    if ext == "txt":
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            raw = f.read().strip()
        if len(raw.split()) < 15:
            return [], "en", "The uploaded text transcript contains too little content to synthesize study notes."
        paras = [p.strip() for p in re.split(r"\r?\n+", raw) if p.strip()]
        segs = [
            {
                "start": float(i * 20),
                "duration": 20.0,
                "text": p,
                "timestamp": format_timestamp(i * 20),
            }
            for i, p in enumerate(paras)
        ]
        return clean_transcript_segments(segs), "en", ""

    if ext in SUPPORTED_AUDIO_VIDEO_EXTS:
        if not settings.GEMINI_API_KEY:
            return [], "en", "Audio/video transcription requires GEMINI_API_KEY on the server. Please upload a .txt, .srt, or .vtt transcript file."
        try:
            from google import genai
            client = genai.Client(api_key=settings.GEMINI_API_KEY)
            uploaded = client.files.upload(file=file_path)
            resp = client.models.generate_content(
                model=settings.AI_MODEL,
                contents=[
                    uploaded,
                    "Transcribe this university lecture verbatim with timestamps in [MM:SS] format at the start of each paragraph. Do not summarize or skip technical terms.",
                ],
            )
            transcript = (resp.text or "").strip() if resp else ""
            if len(transcript.split()) < 20:
                return [], "en", "Could not extract sufficient speech from the uploaded media file."

            segs = []
            ts_re = re.compile(r"^\[(\d{1,2}):(\d{2})(?::(\d{2}))?\]\s*(.+)$")
            for idx, ln in enumerate(transcript.splitlines()):
                ln = ln.strip()
                if not ln:
                    continue
                m = ts_re.match(ln)
                if m:
                    if m.group(3):
                        sec = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
                    else:
                        sec = int(m.group(1)) * 60 + int(m.group(2))
                    text = m.group(4).strip()
                else:
                    sec = idx * 20
                    text = ln
                segs.append({"start": float(sec), "duration": 20.0, "text": text, "timestamp": format_timestamp(sec)})
            return clean_transcript_segments(segs), "en", ""
        except Exception as e:
            return [], "en", f"Media transcription failed: {type(e).__name__}. You may upload a .srt, .vtt, or .txt transcript instead."

    return [], "en", f"Unsupported file format '.{ext}'. Supported formats: .mp3, .wav, .m4a, .mp4, .webm, .srt, .vtt, .txt."

