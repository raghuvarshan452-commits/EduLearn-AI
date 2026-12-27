"""
Phase 6H: Official Answer-Key Integration for Exercise 3.20 (Doc 5093, Page 359 -> Page 164).

Rules:
  - Promotes ONLY entries explicitly marked `OFFICIAL_ANSWER_KEY_VERIFIED` in
    `ex320_human_approvals.json`.
  - Writes verified official key registry to:
      `corpus_engine/data/phase5/official_answer_keys/verified_official_answer_keys.json`
  - Backs up `tn_class10_corpus.db` before updating ONLY the linked `BB_TM_V2_5093_P164_Q*`
    rows with official textbook back-of-book answer-key provenance (`TEXTBOOK_VERIFIED`,
    `answer_source_page = 359`).
  - Strictly preserves original extraction records, Page 164 `REJECTED` audit history,
    immutable 20-page ground truth, original PDFs, and College Mode.
"""
import json
import re
import shutil
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

CORPUS_ROOT = Path(__file__).resolve().parents[1]
DB_PATH = CORPUS_ROOT / "data" / "database" / "tn_class10_corpus.db"
BACKUP_PATH = CORPUS_ROOT / "data" / "database" / "backups" / "tn_class10_corpus_pre_ex320_key_integration.db"
KEY_DIR = CORPUS_ROOT / "data" / "phase5" / "official_answer_keys" / "doc5093_p359"
APPROVALS_PATH = KEY_DIR / "ex320_human_approvals.json"
REGISTRY_PATH = CORPUS_ROOT / "data" / "phase5" / "official_answer_keys" / "verified_official_answer_keys.json"
PILOT_APPROVALS_PATH = CORPUS_ROOT / "data" / "phase5" / "tamil_pilot_30" / "pilot_human_approvals.json"


def integrate_ex320_official_keys() -> Dict[str, Any]:
    if not APPROVALS_PATH.exists():
        raise FileNotFoundError(f"Human approvals not found: {APPROVALS_PATH}")

    approvals = json.loads(APPROVALS_PATH.read_text(encoding="utf-8"))

    # Safety check: verify Page 164 historical REJECTED status is still preserved
    p_appr = json.loads(PILOT_APPROVALS_PATH.read_text(encoding="utf-8"))
    assert p_appr["PILOT_5093_p164"]["validation_status"] == "REJECTED"

    BACKUP_PATH.parent.mkdir(parents=True, exist_ok=True)
    if not BACKUP_PATH.exists():
        shutil.copy2(DB_PATH, BACKUP_PATH)

    existing_registry: Dict[str, Any] = {}
    if REGISTRY_PATH.exists():
        try:
            existing_registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
        except Exception:
            existing_registry = {}

    conn = sqlite3.connect(str(DB_PATH))
    cur = conn.cursor()

    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    integrated_ids: List[str] = []
    skipped: List[Dict[str, str]] = []

    for qnum in [str(i) for i in range(1, 9)]:
        entry = approvals.get(qnum)
        if not entry or entry.get("validation_status") != "OFFICIAL_ANSWER_KEY_VERIFIED":
            skipped.append({"question_number": qnum, "reason": "Not OFFICIAL_ANSWER_KEY_VERIFIED"})
            continue

        qid = entry.get("promoted_question_id") or f"BB_TM_V2_5093_P164_Q{qnum}"
        lbl = (entry.get("approved_option_label") or "").strip()
        txt = (entry.get("approved_option_text") or "").strip()
        m_let = re.search(r"([அஆஇஈ])", lbl)
        opt_letter = m_let.group(1) if m_let else ""
        if not opt_letter or not txt:
            skipped.append({"question_number": qnum, "reason": "Missing Tamil option letter or answer text"})
            continue

        canonical_answer = f"({opt_letter}) {txt}"

        cur.execute(
            """
            UPDATE book_back_questions
            SET correct_answer = ?,
                answer_provenance = 'TEXTBOOK_VERIFIED',
                answer_source_document = 'Tamil Medium Books/10th_Mathametics Tamil Medium_Text.pdf',
                answer_source_page = 359,
                answer_confidence = 1.0
            WHERE question_id = ?
            """,
            (canonical_answer, qid),
        )
        if cur.rowcount == 0:
            skipped.append({"question_number": qnum, "reason": f"Question ID {qid} not found in book_back_questions"})
            continue

        existing_registry[qid] = {
            "question_id": qid,
            "doc_id": 5093,
            "chapter_number": 3,
            "exercise_number": "3.20",
            "question_number": qnum,
            "question_source_page": 164,
            "answer_key_source_document": "Tamil Medium Books/10th_Mathametics Tamil Medium_Text.pdf",
            "answer_key_source_page": 359,
            "official_option_letter": opt_letter,
            "official_option_label": f"({opt_letter})",
            "official_option_text": txt,
            "canonical_answer": canonical_answer,
            "validation_status": "OFFICIAL_ANSWER_KEY_VERIFIED",
            "reviewer": entry.get("reviewer"),
            "reviewed_at": entry.get("reviewed_at"),
            "integrated_at": now,
        }
        integrated_ids.append(qid)

    conn.commit()
    conn.close()

    REGISTRY_PATH.parent.mkdir(parents=True, exist_ok=True)
    REGISTRY_PATH.write_text(json.dumps(existing_registry, indent=2, ensure_ascii=False), encoding="utf-8")

    return {
        "integrated_at": now,
        "integrated_count": len(integrated_ids),
        "integrated_question_ids": integrated_ids,
        "skipped": skipped,
        "registry_path": str(REGISTRY_PATH),
        "db_backup_path": str(BACKUP_PATH),
        "page_164_status_preserved": p_appr["PILOT_5093_p164"]["validation_status"],
    }


if __name__ == "__main__":
    print(json.dumps(integrate_ex320_official_keys(), indent=2, ensure_ascii=False))
