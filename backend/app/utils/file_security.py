import os
from pathlib import Path
import re
import uuid
import zipfile
from typing import Optional, Set, Tuple
from fastapi import HTTPException, UploadFile

DEFAULT_MAX_UPLOAD_BYTES = 25 * 1024 * 1024  # 25 MB
MAX_ZIP_UNCOMPRESSED_BYTES = 100 * 1024 * 1024  # 100 MB decompression bomb cap
MAX_ZIP_ENTRIES = 2000
MAX_ZIP_COMPRESSION_RATIO = 100.0

_OOXML_REQUIRED_PREFIXES = {
    "docx": "word/",
    "pptx": "ppt/",
    "xlsx": "xl/",
}
_OLE2_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
_ZIP_MAGICS = (b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08")
_TEXT_EXTS = {"txt", "md", "csv", "srt", "vtt"}


def safe_remove_file(path: Optional[str]) -> None:
    """Best-effort removal of a temporary or failed upload file."""
    if path and os.path.exists(path):
        try:
            os.remove(path)
        except OSError:
            pass


def sanitize_display_filename(raw_name: Optional[str], default_name: str = "upload.bin") -> str:
    """
    Produce a safe display filename while preserving Unicode (including Tamil),
    spaces, hyphens, and underscores. Never preserves directory traversal components.
    """
    if not raw_name:
        return default_name
    cleaned = raw_name.replace("\x00", "").strip()
    cleaned = cleaned.replace("\\", "/")
    cleaned = cleaned.split("/")[-1]
    cleaned = re.sub(r'[\x00-\x1f\x7f<>:"|?*]', "", cleaned)
    cleaned = cleaned.lstrip(". ").strip()
    if not cleaned or cleaned in (".", ".."):
        return default_name
    return cleaned[:200]


def build_safe_upload_path(
    upload_dir: str,
    prefix: str,
    original_filename: Optional[str],
    allowed_exts: Set[str],
) -> Tuple[str, str, str]:
    """
    Validates extension, generates a UUID-backed server-side filename, and verifies
    the resolved path strictly remains inside upload_dir using Path.is_relative_to().
    Returns: (safe_abs_path, safe_display_name, ext)
    """
    display_name = sanitize_display_filename(original_filename)
    ext = display_name.rsplit(".", 1)[-1].lower() if "." in display_name else ""
    if not ext or ext not in allowed_exts:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file format '.{ext}'. Allowed formats: {', '.join(sorted(allowed_exts))}.",
        )

    safe_prefix = re.sub(r"[^A-Za-z0-9_-]", "_", prefix)[:60] or "file"
    server_filename = f"{safe_prefix}_{uuid.uuid4().hex}.{ext}"

    os.makedirs(upload_dir, exist_ok=True)
    real_root = Path(upload_dir).resolve()
    real_target = (real_root / server_filename).resolve()

    if not real_target.is_relative_to(real_root):
        raise HTTPException(status_code=400, detail="Invalid upload destination path.")

    return str(real_target), display_name, ext


def save_upload_file_with_limit(
    upload_file: UploadFile,
    dest_path: str,
    max_bytes: int = DEFAULT_MAX_UPLOAD_BYTES,
) -> int:
    """Streams UploadFile to dest_path while enforcing max_bytes. Removes partial file on overflow/error."""
    total = 0
    try:
        with open(dest_path, "wb") as out:
            while True:
                chunk = upload_file.file.read(65536)
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise HTTPException(
                        status_code=400,
                        detail=f"File exceeds {max_bytes // (1024 * 1024)} MB upload limit.",
                    )
                out.write(chunk)
    except Exception:
        safe_remove_file(dest_path)
        raise
    if total == 0:
        safe_remove_file(dest_path)
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    return total


def _validate_ooxml_zip(file_path: str, ext: str) -> None:
    """Validate OOXML ZIP structure and guard against ZIP/decompression bombs and Zip Slip."""
    try:
        with zipfile.ZipFile(file_path, "r") as zf:
            infos = zf.infolist()
            if len(infos) == 0:
                raise HTTPException(status_code=400, detail="Uploaded archive document is empty.")
            if len(infos) > MAX_ZIP_ENTRIES:
                raise HTTPException(status_code=400, detail="Uploaded archive contains too many entries.")

            total_uncompressed = 0
            total_compressed = 0
            names = []
            for info in infos:
                name = info.filename
                if ".." in name or name.startswith("/") or name.startswith("\\"):
                    raise HTTPException(status_code=400, detail="Archive contains unsafe member paths.")
                names.append(name)
                total_uncompressed += max(0, info.file_size)
                total_compressed += max(1, info.compress_size)
                if total_uncompressed > MAX_ZIP_UNCOMPRESSED_BYTES:
                    raise HTTPException(
                        status_code=400,
                        detail="Uploaded document exceeds safe uncompressed size limits.",
                    )

            ratio = total_uncompressed / max(1, total_compressed)
            if total_uncompressed > 2 * 1024 * 1024 and ratio > MAX_ZIP_COMPRESSION_RATIO:
                raise HTTPException(
                    status_code=400,
                    detail="Uploaded archive exhibits an unsafe compression ratio.",
                )

            req_prefix = _OOXML_REQUIRED_PREFIXES.get(ext)
            if "[Content_Types].xml" not in names or (req_prefix and not any(n.startswith(req_prefix) for n in names)):
                raise HTTPException(
                    status_code=400,
                    detail=f"File content does not match a valid .{ext} document.",
                )
    except HTTPException:
        raise
    except zipfile.BadZipFile:
        raise HTTPException(status_code=400, detail=f"Uploaded .{ext} file is corrupted or malformed.")


def validate_uploaded_file_content(
    file_path: str,
    ext: str,
    content_type: Optional[str] = None,
) -> None:
    """
    Validate actual file content (magic bytes, structure, ZIP-bomb guards, text integrity)
    independent of filename extension. Removes the file automatically if validation fails.
    """
    ext_l = (ext or "").lower().lstrip(".")
    try:
        with open(file_path, "rb") as f:
            head = f.read(4096)
        if not head:
            raise HTTPException(status_code=400, detail="Uploaded file is empty.")

        if ext_l == "pdf":
            if not head.lstrip().startswith(b"%PDF-"):
                raise HTTPException(status_code=400, detail="Invalid PDF file signature.")
        elif ext_l == "png":
            if not head.startswith(b"\x89PNG\r\n\x1a\n"):
                raise HTTPException(status_code=400, detail="Invalid PNG image signature.")
        elif ext_l in ("jpg", "jpeg"):
            if not head.startswith(b"\xff\xd8\xff"):
                raise HTTPException(status_code=400, detail="Invalid JPEG image signature.")
        elif ext_l == "webp":
            if not (len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"WEBP"):
                raise HTTPException(status_code=400, detail="Invalid WEBP image signature.")
        elif ext_l in ("docx", "pptx", "xlsx"):
            if not head.startswith(_ZIP_MAGICS):
                raise HTTPException(status_code=400, detail=f"Invalid .{ext_l} archive signature.")
            _validate_ooxml_zip(file_path, ext_l)
        elif ext_l in ("doc", "ppt", "xls"):
            if not (head.startswith(_OLE2_MAGIC) or head.startswith(_ZIP_MAGICS)):
                raise HTTPException(status_code=400, detail=f"Invalid legacy .{ext_l} document signature.")
        elif ext_l in _TEXT_EXTS:
            if b"\x00" in head:
                raise HTTPException(status_code=400, detail=f"Binary content is not allowed in .{ext_l} text files.")
            try:
                head.decode("utf-8")
            except UnicodeDecodeError:
                try:
                    head.decode("latin-1")
                except UnicodeDecodeError:
                    raise HTTPException(status_code=400, detail=f"Uploaded .{ext_l} file is not readable text.")
    except HTTPException:
        safe_remove_file(file_path)
        raise
    except Exception:
        safe_remove_file(file_path)
        raise HTTPException(status_code=400, detail="Unable to validate uploaded file content.")
