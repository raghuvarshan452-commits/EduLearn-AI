"""
Cross-Medium (English <-> Tamil) Chapter & Question Linker.
Only creates links when BOTH English and Tamil entities are actually extracted.
Never assumes identical chapter numbering without verification; all auto-proposed
links start as NEEDS_REVIEW until human verified.
"""
from typing import Any, Dict

from processors.database import CorpusDatabase, utc_now_iso


def link_cross_medium_chapters(db: CorpusDatabase) -> Dict[str, Any]:
    """
    Link equivalent English and Tamil chapters only after both mediums exist in textbook_chapters.
    Matches by (subject, subdivision, chapter_number) as a candidate and flags NEEDS_REVIEW
    so human verification confirms equivalence.
    """
    now = utc_now_iso()
    links_created = 0
    unlinked_english = 0
    unlinked_tamil = 0

    with db.connect() as conn:
        en_rows = [
            dict(r)
            for r in conn.execute(
                "SELECT chapter_id, subject, subdivision, chapter_number, chapter_title FROM textbook_chapters WHERE medium = 'English'"
            ).fetchall()
        ]
        ta_rows = [
            dict(r)
            for r in conn.execute(
                "SELECT chapter_id, subject, subdivision, chapter_number, chapter_title FROM textbook_chapters WHERE medium = 'Tamil'"
            ).fetchall()
        ]

        ta_index = {
            (r["subject"], r.get("subdivision") or "", r["chapter_number"]): r
            for r in ta_rows
        }
        matched_ta = set()

        for en in en_rows:
            key = (en["subject"], en.get("subdivision") or "", en["chapter_number"])
            ta = ta_index.get(key)
            if ta:
                matched_ta.add(ta["chapter_id"])
                conn.execute(
                    """
                    INSERT OR REPLACE INTO cross_medium_links (
                        entity_type, english_id, tamil_id, subject, match_method,
                        confidence, verification_status, notes, created_at
                    ) VALUES ('CHAPTER', ?, ?, ?, 'structural_candidate_pending_human_check', 0.70, 'NEEDS_REVIEW', ?, ?)
                    """,
                    (
                        en["chapter_id"], ta["chapter_id"], en["subject"],
                        f"Candidate match: '{en['chapter_title']}' <-> '{ta['chapter_title']}'", now,
                    ),
                )
                links_created += 1
            else:
                unlinked_english += 1

        unlinked_tamil = sum(1 for r in ta_rows if r["chapter_id"] not in matched_ta)

    return {
        "links_created": links_created,
        "unlinked_english_chapters": unlinked_english,
        "unlinked_tamil_chapters": unlinked_tamil,
    }
