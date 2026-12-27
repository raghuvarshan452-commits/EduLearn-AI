"""
Streaming dataset inventory scanner.
Walks the read-only dataset folder without loading PDFs into memory.
"""
import hashlib
import os
from pathlib import Path
from typing import Dict, Iterator, Optional

from classifiers.metadata_classifier import classify_document
from processors.database import CorpusDatabase


def compute_sha256(file_path: Path, chunk_size: int = 1048576) -> str:
    h = hashlib.sha256()
    with open(file_path, "rb") as fh:
        while True:
            chunk = fh.read(chunk_size)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def iter_dataset_pdfs(dataset_root: Path) -> Iterator[Path]:
    """Yield PDF paths lazily across all nested subdirectories."""
    for root, dirs, files in os.walk(dataset_root):
        dirs.sort()
        for fname in sorted(files):
            if fname.lower().endswith(".pdf"):
                yield Path(root) / fname


def scan_inventory(
    dataset_root: Path,
    db: CorpusDatabase,
    priority_filter: Optional[int] = None,
    hash_on_scan: bool = False,
) -> Dict[str, int]:
    """
    Scans dataset_root and upserts document metadata into SQLite.
    Preserves existing processing statuses for resumable execution.
    """
    counts = {"discovered": 0, "upserted": 0, "priority_1": 0, "priority_2": 0, "priority_3": 0, "priority_4": 0}
    for pdf_path in iter_dataset_pdfs(dataset_root):
        counts["discovered"] += 1
        rel = os.path.relpath(pdf_path, dataset_root).replace("\\", "/")
        size = pdf_path.stat().st_size
        meta = classify_document(rel, file_size_bytes=size)
        tier = meta["priority_tier"]
        counts[f"priority_{tier}"] = counts.get(f"priority_{tier}", 0) + 1

        if priority_filter is not None and tier != priority_filter:
            continue

        if hash_on_scan:
            meta["sha256"] = compute_sha256(pdf_path)

        db.upsert_document(meta)
        counts["upserted"] += 1

    return counts
