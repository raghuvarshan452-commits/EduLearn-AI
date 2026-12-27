"""
YouTube URL Validation & Metadata Extraction Service.
Enforces strict YouTube domain allowlist to prevent SSRF and never fabricates metadata.
"""
import re
from typing import Optional, Tuple
from urllib.parse import urlparse, parse_qs, quote
import httpx

from app.youtube_learning.schemas import VideoMetadata

ALLOWED_YOUTUBE_HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "youtu.be",
    "www.youtu.be",
    "youtube-nocookie.com",
    "www.youtube-nocookie.com",
}

VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")


def format_timestamp(seconds: float) -> str:
    """Formats seconds into MM:SS or HH:MM:SS."""
    total = max(0, int(seconds))
    hrs = total // 3600
    mins = (total % 3600) // 60
    secs = total % 60
    if hrs > 0:
        return f"{hrs:02d}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"


def extract_video_id(raw_url: str) -> Tuple[Optional[str], Optional[str], str]:
    """
    Validates a YouTube URL against the strict domain allowlist and extracts the 11-char video_id.
    Returns (video_id, normalized_watch_url, error_message).
    """
    if not raw_url or not isinstance(raw_url, str):
        return None, None, "Please provide a YouTube URL."

    url_str = raw_url.strip()
    if not url_str.startswith(("http://", "https://")):
        url_str = "https://" + url_str

    try:
        parsed = urlparse(url_str)
    except Exception:
        return None, None, "Invalid URL format."

    host = (parsed.hostname or "").lower()
    if host not in ALLOWED_YOUTUBE_HOSTS:
        return None, None, "Unsupported URL domain. Only official YouTube links (youtube.com, youtu.be) are supported."

    video_id: Optional[str] = None
    path = parsed.path.strip("/")

    if host in {"youtu.be", "www.youtu.be"}:
        first_seg = path.split("/")[0] if path else ""
        if VIDEO_ID_RE.match(first_seg):
            video_id = first_seg
    else:
        if path == "watch":
            qs = parse_qs(parsed.query)
            candidate = (qs.get("v") or [""])[0]
            if VIDEO_ID_RE.match(candidate):
                video_id = candidate
        else:
            parts = path.split("/")
            if len(parts) >= 2 and parts[0] in {"shorts", "embed", "live", "v"}:
                if VIDEO_ID_RE.match(parts[1]):
                    video_id = parts[1]

    if not video_id:
        return None, None, "Could not extract a valid 11-character YouTube video ID from this URL."

    normalized = f"https://www.youtube.com/watch?v={video_id}"
    return video_id, normalized, ""


def fetch_video_metadata(video_id: str, normalized_url: str) -> VideoMetadata:
    """
    Retrieves authentic video metadata via YouTube oEmbed.
    Falls back to minimal factual fields if oEmbed is unreachable, without fabricating channel/duration.
    """
    oembed_url = f"https://www.youtube.com/oembed?url={quote(normalized_url, safe='')}&format=json"
    title = f"YouTube Lecture ({video_id})"
    channel_name: Optional[str] = None
    thumbnail_url = f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg"
    duration_seconds: Optional[int] = None

    try:
        with httpx.Client(timeout=8.0, follow_redirects=False) as client:
            resp = client.get(oembed_url)
            if resp.status_code == 200:
                data = resp.json()
                if data.get("title"):
                    title = str(data["title"]).strip()
                if data.get("author_name"):
                    channel_name = str(data["author_name"]).strip()
                if data.get("thumbnail_url"):
                    thumbnail_url = str(data["thumbnail_url"]).strip()
    except Exception:
        pass

    return VideoMetadata(
        video_id=video_id,
        video_url=normalized_url,
        title=title,
        channel_name=channel_name,
        duration_seconds=duration_seconds,
        thumbnail_url=thumbnail_url,
    )

