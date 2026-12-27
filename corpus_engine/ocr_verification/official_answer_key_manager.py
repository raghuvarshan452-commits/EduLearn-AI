"""
Phase 6D: Official Answer-Key Human-Verification Manager.

Preserves Gemini Vision's extraction (`ex320_official_key_extraction.json`) immutable
and stores explicit human approvals separately in `ex320_human_approvals.json`.

Only human-approved entries may receive `OFFICIAL_ANSWER_KEY_VERIFIED` status.
Never auto-approves or auto-resolves conflicting answers.
"""
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

CORPUS_ROOT = Path(__file__).resolve().parents[1]
KEY_DIR = CORPUS_ROOT / "data" / "phase5" / "official_answer_keys" / "doc5093_p359"
EXTRACTION_PATH = KEY_DIR / "ex320_official_key_extraction.json"
APPROVALS_PATH = KEY_DIR / "ex320_human_approvals.json"

VALID_KEY_STATUSES = ("OFFICIAL_ANSWER_KEY_VERIFIED", "NEEDS_CORRECTION", "REJECTED")


def load_key_approvals() -> Dict[str, Dict[str, Any]]:
    if not APPROVALS_PATH.exists():
        return {}
    try:
        data = json.loads(APPROVALS_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def get_ex320_review_payload() -> Dict[str, Any]:
    if not EXTRACTION_PATH.exists():
        raise FileNotFoundError(f"Official answer-key extraction not found: {EXTRACTION_PATH}")
    raw = json.loads(EXTRACTION_PATH.read_text(encoding="utf-8"))
    approvals = load_key_approvals()

    merged_entries: List[Dict[str, Any]] = []
    for e in raw.get("entries", []):
        qn = str(e["question_number"])
        appr = approvals.get(qn, {})
        merged_entries.append({
            **e,
            "human_verification_status": appr.get("validation_status", "PENDING_HUMAN_APPROVAL"),
            "approved_option_label": appr.get("approved_option_label", e.get("gemini_extracted_label", "")),
            "approved_option_text": appr.get("approved_option_text", e.get("mapped_option_text", "")),
            "reviewer": appr.get("reviewer", ""),
            "reviewed_at": appr.get("reviewed_at"),
            "reviewer_notes": appr.get("reviewer_notes", ""),
            "audit_history": appr.get("audit_history", []),
        })

    verified_cnt = sum(1 for x in merged_entries if x["human_verification_status"] == "OFFICIAL_ANSWER_KEY_VERIFIED")
    needs_fix_cnt = sum(1 for x in merged_entries if x["human_verification_status"] == "NEEDS_CORRECTION")
    rejected_cnt = sum(1 for x in merged_entries if x["human_verification_status"] == "REJECTED")
    pending_cnt = len(merged_entries) - verified_cnt - needs_fix_cnt - rejected_cnt

    return {
        "summary": {
            **raw.get("summary", {}),
            "human_approved_count": verified_cnt,
            "needs_correction_count": needs_fix_cnt,
            "rejected_count": rejected_cnt,
            "pending_human_approval_count": pending_cnt,
            "official_verification_complete": verified_cnt == len(merged_entries) and len(merged_entries) > 0,
        },
        "raw_table_transcription": raw.get("raw_table_transcription", ""),
        "entries": merged_entries,
    }


def save_ex320_human_approval(
    question_number: str,
    *,
    validation_status: str,
    reviewer: str,
    approved_option_label: str,
    approved_option_text: str,
    reviewer_notes: str = "",
) -> Dict[str, Any]:
    if validation_status not in VALID_KEY_STATUSES:
        raise ValueError(f"Invalid validation_status: {validation_status}")
    reviewer_clean = (reviewer or "").strip()
    if not reviewer_clean:
        raise ValueError("Reviewer name is required.")

    qn = str(question_number).strip()
    lbl_clean = (approved_option_label or "").strip()
    txt_clean = (approved_option_text or "").strip()
    if validation_status == "OFFICIAL_ANSWER_KEY_VERIFIED":
        if not re.search(r"[அஆஇஈ]", lbl_clean):
            raise ValueError("Approved option label must include a valid Tamil option letter (அ, ஆ, இ, ஈ).")
        if not txt_clean:
            raise ValueError("Approved option text cannot be empty.")

    raw = json.loads(EXTRACTION_PATH.read_text(encoding="utf-8"))
    target = next((e for e in raw.get("entries", []) if str(e["question_number"]) == qn), None)
    if target is None:
        raise KeyError(f"Unknown Exercise 3.20 question_number: {qn}")

    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    approvals = load_key_approvals()
    prev = approvals.get(qn, {})
    history = list(prev.get("audit_history", []))
    history.append({
        "timestamp": now,
        "reviewer": reviewer_clean,
        "validation_status": validation_status,
        "approved_option_label": lbl_clean,
        "reviewer_notes": (reviewer_notes or "").strip(),
    })

    saved = {
        "question_number": qn,
        "promoted_question_id": target.get("promoted_question_id"),
        "doc_id": 5093,
        "answer_key_page": 359,
        "exercise_number": "3.20",
        "validation_status": validation_status,
        "approved_option_label": lbl_clean,
        "approved_option_text": txt_clean,
        "reviewer": reviewer_clean,
        "reviewed_at": now,
        "reviewer_notes": (reviewer_notes or "").strip(),
        "audit_history": history,
    }
    approvals[qn] = saved
    APPROVALS_PATH.parent.mkdir(parents=True, exist_ok=True)
    APPROVALS_PATH.write_text(json.dumps(approvals, indent=2, ensure_ascii=False), encoding="utf-8")
    return saved
