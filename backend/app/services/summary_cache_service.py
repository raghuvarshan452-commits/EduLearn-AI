import hashlib
from typing import List, Any, Optional
from app.core.config import settings


class SummaryCacheService:
    """
    Content-Addressed Multi-Factor Smart Summary Cache.

    Computes a stable SHA-256 content hash over the actual extracted text of all
    uploaded study materials for the subject, combined with user_id, subject_id,
    unit_name, topic_id, summary mode/depth, prompt_version, and model_version.

    Any edit or replacement of uploaded source material immediately changes the
    content hash and invalidates stale cached summaries.
    """

    @classmethod
    def compute_source_hash(cls, materials: List[Any]) -> str:
        """Compute a deterministic SHA-256 hash over actual extracted source text and metadata."""
        hasher = hashlib.sha256()
        for m in sorted(materials or [], key=lambda x: (getattr(x, "id", 0), getattr(x, "file_name", ""))):
            p_doc = getattr(m, "processed_doc", None)
            extracted_text = (getattr(p_doc, "extracted_text", "") or "").strip()
            text_digest = hashlib.sha256(extracted_text.encode("utf-8")).hexdigest()
            upload_ts = str(getattr(m, "upload_date", "") or "")
            file_size = str(getattr(m, "file_size", len(extracted_text)) or 0)
            hasher.update(
                f"{getattr(m, 'id', 0)}:{getattr(m, 'file_name', '')}:{file_size}:{upload_ts}:{text_digest}\n".encode("utf-8")
            )
        return hasher.hexdigest()[:20]

    @classmethod
    def compute_cache_key(
        cls,
        subject_id: int,
        topic_id: Optional[int],
        unit_name: Optional[str],
        materials: List[Any],
        mode: Optional[str] = None,
        user_id: Optional[int] = None,
    ) -> str:
        """
        Generate composite cache key:
        [u<user_id>:]subject_id:unit_id:topic_id[:mode]:source_hash:prompt_version:model_version
        """
        source_ver = cls.compute_source_hash(materials)
        unit_clean = (unit_name or "nounit").strip().replace(" ", "_")
        mode_clean = (mode or "all").strip().lower()
        user_part = f"u{user_id}:" if user_id is not None else ""
        return (
            f"{user_part}{subject_id}:{unit_clean}:{topic_id or 'notopic'}:"
            f"{mode_clean}:{source_ver}:{settings.PROMPT_VERSION}:{settings.MODEL_VERSION}"
        )
