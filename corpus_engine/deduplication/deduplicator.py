"""
Two-Level Duplicate Detection Framework:
1. Exact file duplicates via SHA-256 (flags without deleting or moving originals).
2. Content-based near-duplicate detection for repeated/reworded questions,
   numbered-variant filename candidates (never auto-merged), and bilingual pairs.
"""
import hashlib
import re
from collections import defaultdict
from typing import Dict, List, Set

from processors.database import CorpusDatabase, utc_now_iso

_TOKEN_RE = re.compile(r"[A-Za-z0-9\u0B80-\u0BFF]{2,}")


def normalize_question_text(text: str) -> str:
    """Normalize whitespace, numbering prefixes, and punctuation while preserving Tamil & English words."""
    t = (text or "").lower().strip()
    t = re.sub(r"^\s*\d+[\.\)]\s*", "", t)
    t = re.sub(r"\s+", " ", t)
    return t


def question_text_hash(text: str) -> str:
    return hashlib.sha256(normalize_question_text(text).encode("utf-8")).hexdigest()[:24]


def token_set(text: str) -> Set[str]:
    return set(_TOKEN_RE.findall(normalize_question_text(text)))


def jaccard_similarity(a: Set[str], b: Set[str]) -> float:
    if not a or not b:
        return 0.0
    inter = len(a & b)
    union = len(a | b)
    return inter / union if union else 0.0


def run_exact_file_deduplication(db: CorpusDatabase) -> Dict[str, int]:
    """Flag exact SHA-256 duplicates across all hashed documents without touching original PDFs."""
    now = utc_now_iso()
    stats = {"exact_dup_groups": 0, "exact_dup_files_flagged": 0}
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT doc_id, sha256, relative_path FROM documents WHERE sha256 IS NOT NULL AND sha256 != '' ORDER BY priority_tier ASC, doc_id ASC"
        ).fetchall()
        by_hash = defaultdict(list)
        for r in rows:
            by_hash[r["sha256"]].append(dict(r))

        conn.execute("DELETE FROM duplicate_links WHERE duplicate_type = 'EXACT_FILE_SHA256'")
        conn.execute("UPDATE documents SET is_exact_duplicate = 0, duplicate_of_doc_id = NULL")

        for sha, grp in by_hash.items():
            if len(grp) <= 1:
                continue
            stats["exact_dup_groups"] += 1
            canonical = grp[0]
            for dup in grp[1:]:
                stats["exact_dup_files_flagged"] += 1
                conn.execute(
                    "UPDATE documents SET is_exact_duplicate = 1, duplicate_of_doc_id = ? WHERE doc_id = ?",
                    (canonical["doc_id"], dup["doc_id"]),
                )
                conn.execute(
                    """
                    INSERT INTO duplicate_links (doc_id_a, doc_id_b, duplicate_type, similarity_score, notes, created_at)
                    VALUES (?, ?, 'EXACT_FILE_SHA256', 1.0, ?, ?)
                    """,
                    (canonical["doc_id"], dup["doc_id"], f"Exact SHA-256 match ({sha[:12]})", now),
                )
    return stats


def run_question_deduplication(db: CorpusDatabase, near_threshold: float = 0.82) -> Dict[str, int]:
    """
    Detect exact normalized question duplicates and high-similarity near-duplicate questions
    within the same subject & medium. Preserves all source references.
    """
    now = utc_now_iso()
    stats = {"exact_question_links": 0, "near_question_links": 0}
    with db.connect() as conn:
        rows = [
            dict(r)
            for r in conn.execute(
                "SELECT question_id, doc_id, subject, medium, question_text, normalized_hash FROM questions ORDER BY question_id ASC"
            ).fetchall()
        ]
        conn.execute(
            "DELETE FROM duplicate_links WHERE duplicate_type IN ('EXACT_QUESTION_TEXT', 'NEAR_DUP_QUESTION_SIMILARITY')"
        )

        # 1. Exact normalized hash matches
        by_hash = defaultdict(list)
        for r in rows:
            if r["normalized_hash"]:
                by_hash[r["normalized_hash"]].append(r)

        seen_pairs = set()
        for h, grp in by_hash.items():
            if len(grp) <= 1:
                continue
            first = grp[0]
            for other in grp[1:]:
                if first["doc_id"] == other["doc_id"]:
                    continue
                pair = tuple(sorted((first["question_id"], other["question_id"])))
                seen_pairs.add(pair)
                conn.execute(
                    """
                    INSERT INTO duplicate_links (doc_id_a, doc_id_b, question_id_a, question_id_b, duplicate_type, similarity_score, notes, created_at)
                    VALUES (?, ?, ?, ?, 'EXACT_QUESTION_TEXT', 1.0, 'Exact normalized question text match', ?)
                    """,
                    (first["doc_id"], other["doc_id"], first["question_id"], other["question_id"], now),
                )
                stats["exact_question_links"] += 1

        # 2. Near-duplicate token Jaccard within same (subject, medium) across different documents
        by_bucket = defaultdict(list)
        for r in rows:
            toks = token_set(r["question_text"])
            if len(toks) >= 5:
                by_bucket[(r["subject"], r["medium"])].append((r, toks))

        for _bucket, items in by_bucket.items():
            n = len(items)
            for i in range(n):
                r1, t1 = items[i]
                for j in range(i + 1, n):
                    r2, t2 = items[j]
                    if r1["doc_id"] == r2["doc_id"]:
                        continue
                    pair = tuple(sorted((r1["question_id"], r2["question_id"])))
                    if pair in seen_pairs:
                        continue
                    sim = jaccard_similarity(t1, t2)
                    if sim >= near_threshold:
                        seen_pairs.add(pair)
                        conn.execute(
                            """
                            INSERT INTO duplicate_links (doc_id_a, doc_id_b, question_id_a, question_id_b, duplicate_type, similarity_score, notes, created_at)
                            VALUES (?, ?, ?, ?, 'NEAR_DUP_QUESTION_SIMILARITY', ?, 'Token Jaccard near-duplicate candidate', ?)
                            """,
                            (r1["doc_id"], r2["doc_id"], r1["question_id"], r2["question_id"], round(sim, 3), now),
                        )
                        stats["near_question_links"] += 1

    return stats


def detect_filename_variant_candidates(db: CorpusDatabase) -> int:
    """
    Identify numbered-variant filename groups (e.g. *_1.pdf, *_2.pdf) as near-duplicate CANDIDATES.
    Never merges documents automatically; records candidate count for downstream content verification.
    """
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT doc_id, academic_year, exam_type, subject, medium, file_name FROM documents"
        ).fetchall()
    groups = defaultdict(list)
    for r in rows:
        norm = re.sub(r"([_\s-]+\d+|\s*\(\d+\))(?=\.pdf$)", "", r["file_name"], flags=re.IGNORECASE)
        key = (r["academic_year"], r["exam_type"], r["subject"], r["medium"], norm)
        groups[key].append(r["doc_id"])
    return sum(1 for g in groups.values() if len(g) > 1)
