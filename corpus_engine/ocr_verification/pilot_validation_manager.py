"""
Pilot Human-Validation Manager & Phase 5 Strict Promotion Gate.

Manages human review of the 30 controlled Tamil OCR pilot pages:
  - Preserves original `pilot_30_results.json` Gemini extraction completely immutable.
  - Stores human approvals, edits (Tamil text, LaTeX math, questions, MCQ options),
    reviewer identity, timestamps, change summaries, and append-only audit history
    in `corpus_engine/data/phase5/tamil_pilot_30/pilot_human_approvals.json`.
  - Enforces Phase 5 Promotion Gate: NEVER auto-promotes `HIGH_CONFIDENCE_CANDIDATE`
    pages. Only explicitly `HUMAN_APPROVED` pages that pass completeness, math visual
    verification, MCQ 4-option separation, reading-order, and artifact-free checks
    are marked `PROMOTION_ELIGIBLE`.
  - Strictly read-only with respect to `tn_class10_corpus.db`, original PDFs, and the
    20-page immutable ground-truth backup.
"""
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

_CORPUS_ROOT = Path(__file__).resolve().parents[1]
if str(_CORPUS_ROOT) not in sys.path:
    sys.path.insert(0, str(_CORPUS_ROOT))

from ocr_verification.math_expression_validator import (
    extract_latex_expressions,
    validate_page_math_expressions,
)
from ocr_verification.tamil_mcq_extractor import TamilMCQExtractor
from ocr_verification.tamil_question_validator import TAMIL_CHAR_RE, validate_tamil_question

PILOT_DIR = _CORPUS_ROOT / "data" / "phase5" / "tamil_pilot_30"
PILOT_RESULTS_PATH = PILOT_DIR / "pilot_30_results.json"
PILOT_PAGES_IMG_DIR = PILOT_DIR / "pages"
PILOT_CROPS_DIR = PILOT_DIR / "crops"
PILOT_APPROVALS_PATH = PILOT_DIR / "pilot_human_approvals.json"
PROMOTION_GATE_REPORT_PATH = PILOT_DIR / "pilot_promotion_gate_report.json"

VALID_PILOT_STATUSES = ("HUMAN_APPROVED", "NEEDS_CORRECTION", "REJECTED")

_TIMESTAMP_RE = re.compile(r"\b\d{1,2}[/-]\d{1,2}[/-]20\d{2}\s+\d{1,2}:\d{2}:\d{2}")
_INDD_RE = re.compile(r"\.indd\b", re.IGNORECASE)


def make_pilot_id(doc_id: int, page_number: int) -> str:
    return f"PILOT_{int(doc_id)}_p{int(page_number):03d}"


def _load_pilot_results() -> Dict[str, Any]:
    if not PILOT_RESULTS_PATH.exists():
        raise FileNotFoundError(f"Pilot results file not found: {PILOT_RESULTS_PATH}")
    return json.loads(PILOT_RESULTS_PATH.read_text(encoding="utf-8"))


def load_pilot_approvals() -> Dict[str, Dict[str, Any]]:
    if not PILOT_APPROVALS_PATH.exists():
        return {}
    try:
        data = json.loads(PILOT_APPROVALS_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _check_artifacts(text: str) -> List[str]:
    issues: List[str] = []
    if "[image](image)" in (text or "").lower():
        issues.append("Contains OCR placeholder [image](image).")
    if _TIMESTAMP_RE.search(text or ""):
        issues.append("Contains scanner/PDF timestamp artifact.")
    if _INDD_RE.search(text or ""):
        issues.append("Contains InDesign (.indd) footer artifact.")
    return issues


def get_pilot_review_dataset() -> Dict[str, Any]:
    """
    Return the 30-page pilot dataset merged with human review state, sorted so
    priority review pages (LOW_CONFIDENCE / Maths doc 5093 p.40) appear first.
    """
    raw = _load_pilot_results()
    approvals = load_pilot_approvals()
    pages = raw.get("pages", [])

    merged_records: List[Dict[str, Any]] = []
    for p in pages:
        doc_id = int(p["doc_id"])
        pno = int(p["page_number"])
        pid = make_pilot_id(doc_id, pno)
        appr = approvals.get(pid, {})

        is_priority = (
            (doc_id == 5093 and pno in (40, 164))
            or p.get("routing_tier") == "LOW_CONFIDENCE"
            or appr.get("validation_status") == "REJECTED"
        )
        special_advisory = None
        repaired_mcqs_candidate = None
        recovery_path = PILOT_DIR / f"recovery_{doc_id}_p{pno}" / "recovered_mcqs.json"
        recovered_questions: List[Dict[str, Any]] = []
        if recovery_path.exists():
            try:
                rec_payload = json.loads(recovery_path.read_text(encoding="utf-8"))
                recovered_questions = rec_payload.get("questions", [])
            except Exception:
                recovered_questions = []

        if doc_id == 5093 and pno == 40:
            repaired_objs = TamilMCQExtractor.extract_mcqs_from_text(
                p.get("gemini_cleaned_text", ""),
                source_document=p.get("source_document", ""),
                source_page=pno,
                subject=p.get("subject", "Mathematics"),
                base_verification_status="OCR_EXTRACTED",
            )
            repaired_mcqs_candidate = [m.to_dict() for m in repaired_objs]
            special_advisory = {
                "title": "Priority Special Review — Mathematics Doc 5093, Page 40 (Q6)",
                "issue": (
                    "Root cause verified against original PDF page 40: Gemini Vision extracted Q6 accurately "
                    "('$(a + 2, 4)$ மற்றும் $(5, 2a + b)$ ஆகிய வரிசைச் சோடிகள் சமம் எனில், $(a, b)$ என்பது'), "
                    "but the previous MCQ parser mistook the math variable 'b)' inside $(5, 2a + b)$ and $(a, b)$ "
                    "for an English option label. TamilMCQExtractor has been patched to skip $...$ math spans and "
                    "use strictly Tamil labels (அ, ஆ, இ, ஈ). Verify Q6 options (அ) (2,-2), (ஆ) (5,1), (இ) (2,3), "
                    "(ஈ) (3,-2) against the PDF image before approving."
                ),
                "target_question": "6",
                "repaired_mcqs_count": len(repaired_mcqs_candidate),
            }
        elif doc_id == 5093 and pno == 164:
            special_advisory = {
                "title": "Question-Level Recovery — Rejected Mathematics Doc 5093, Page 164 (8 MCQs)",
                "issue": (
                    "Original page rejection is preserved in the audit history. Root cause fixed: JSON '\\r' escape "
                    "previously corrupted '\\right)' and '\\right|' in Q5 and Q7. All 8 MCQs were re-extracted "
                    "independently at 300 DPI and passed 40/40 KaTeX rendering checks. Approve each MCQ individually "
                    "below to promote verified questions to Book-Back Practice without requiring full-page approval."
                ),
                "target_question": "1-8",
                "recovered_questions_count": len(recovered_questions),
            }

        rec = {
            "pilot_id": pid,
            "pilot_index": p.get("pilot_index"),
            "doc_id": doc_id,
            "page_number": pno,
            "subject": p.get("subject"),
            "medium": p.get("medium", "Tamil"),
            "source_document": p.get("source_document"),
            "chapter_id": p.get("chapter_id"),
            "chapter_number": p.get("chapter_number"),
            "chapter_title": p.get("chapter_title"),
            "layout_type": p.get("layout_type"),
            "regions": p.get("regions", []),
            "page_image_file": f"pilot_{doc_id}_p{pno:03d}.png",
            "crop_files": p.get("crop_files", []),
            "routing_tier": p.get("routing_tier"),
            "review_priority": "HIGH" if is_priority else p.get("review_priority", "LOW"),
            "review_reasons": p.get("review_reasons", []),
            "is_priority_special_review": is_priority,
            "special_advisory": special_advisory,
            # Immutable original extractions
            "original_gemini_text": p.get("gemini_cleaned_text", ""),
            "tesseract_comparison_text": p.get("tesseract_retained_text", ""),
            "original_mcqs": p.get("extracted_mcqs", []),
            "original_numbered_questions": p.get("numbered_questions", []),
            "original_math_expressions": p.get("math_expressions_structured", []),
            "math_validation": p.get("math_validation", {}),
            "diagram_references": p.get("diagram_references", []),
            "diagram_labels": p.get("diagram_labels", []),
            "provider_comparison": p.get("provider_comparison", {}),
            # Human review overlay (stored separately in pilot_human_approvals.json)
            "validation_status": appr.get("validation_status", "PENDING_HUMAN_REVIEW"),
            "reviewer": appr.get("reviewer", ""),
            "reviewed_at": appr.get("reviewed_at"),
            "reviewer_notes": appr.get("reviewer_notes", ""),
            "math_visually_verified": bool(appr.get("math_visually_verified", False)),
            "human_corrected_text": appr.get("human_corrected_text", p.get("gemini_cleaned_text", "")),
            "human_corrected_math_expressions": appr.get(
                "human_corrected_math_expressions",
                p.get("math_expressions_structured", []),
            ),
            "human_corrected_mcqs": appr.get(
                "human_corrected_mcqs",
                repaired_mcqs_candidate if repaired_mcqs_candidate is not None else p.get("extracted_mcqs", []),
            ),
            "human_corrected_questions": appr.get(
                "human_corrected_questions",
                p.get("numbered_questions", []),
            ),
            "recovered_questions": recovered_questions,
            "question_approvals": appr.get("question_approvals", {}),
            "changes_summary": appr.get("changes_summary"),
            "audit_history": appr.get("audit_history", []),
        }
        merged_records.append(rec)

    # Sort: Priority special review first, then LOW/MEDIUM confidence, then by pilot_index
    tier_rank = {"LOW_CONFIDENCE": 0, "MEDIUM_CONFIDENCE": 1, "HIGH_CONFIDENCE_CANDIDATE": 2}
    merged_records.sort(
        key=lambda r: (
            0 if r["is_priority_special_review"] else 1,
            tier_rank.get(r["routing_tier"], 9),
            int(r["pilot_index"] or 0),
        )
    )

    counts = {
        "total": len(merged_records),
        "human_approved": sum(1 for r in merged_records if r["validation_status"] == "HUMAN_APPROVED"),
        "needs_correction": sum(1 for r in merged_records if r["validation_status"] == "NEEDS_CORRECTION"),
        "rejected": sum(1 for r in merged_records if r["validation_status"] == "REJECTED"),
        "pending_human_review": sum(1 for r in merged_records if r["validation_status"] == "PENDING_HUMAN_REVIEW"),
        "high_confidence_candidates": sum(1 for r in merged_records if r["routing_tier"] == "HIGH_CONFIDENCE_CANDIDATE"),
        "low_confidence_pages": sum(1 for r in merged_records if r["routing_tier"] == "LOW_CONFIDENCE"),
    }

    return {
        "summary": counts,
        "pilot_meta": raw.get("summary", {}),
        "records": merged_records,
    }


def save_pilot_human_review(
    pilot_id: str,
    *,
    validation_status: str,
    reviewer: str,
    human_corrected_text: str,
    reviewer_notes: str = "",
    math_visually_verified: bool = False,
    human_corrected_math_expressions: Optional[List[Dict[str, Any]]] = None,
    human_corrected_mcqs: Optional[List[Dict[str, Any]]] = None,
    human_corrected_questions: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """
    Save an explicit human validation decision for a pilot page without ever
    modifying `pilot_30_results.json`. Records reviewer, timestamp, changes,
    status, and append-only audit history.
    """
    if validation_status not in VALID_PILOT_STATUSES:
        raise ValueError(f"Invalid validation_status: {validation_status}")

    reviewer_clean = (reviewer or "").strip()
    if not reviewer_clean:
        raise ValueError("Reviewer name is required.")

    text_clean = (human_corrected_text or "").strip()
    if validation_status == "HUMAN_APPROVED" and not text_clean:
        raise ValueError("Human-corrected transcription cannot be empty when approving.")

    raw = _load_pilot_results()
    target = None
    for p in raw.get("pages", []):
        if make_pilot_id(int(p["doc_id"]), int(p["page_number"])) == pilot_id:
            target = p
            break
    if target is None:
        raise KeyError(f"Unknown pilot_id: {pilot_id}")

    orig_text = (target.get("gemini_cleaned_text") or "").strip()
    orig_mcqs = target.get("extracted_mcqs", [])
    orig_math = target.get("math_expressions_structured", [])
    orig_qs = target.get("numbered_questions", [])

    final_mcqs = human_corrected_mcqs if human_corrected_mcqs is not None else orig_mcqs
    final_math = human_corrected_math_expressions if human_corrected_math_expressions is not None else orig_math
    final_qs = human_corrected_questions if human_corrected_questions is not None else orig_qs

    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    changes_summary = {
        "text_modified": text_clean != orig_text,
        "char_delta": len(text_clean) - len(orig_text),
        "mcqs_modified": final_mcqs != orig_mcqs,
        "math_modified": final_math != orig_math,
        "questions_modified": final_qs != orig_qs,
        "math_visually_verified": bool(math_visually_verified),
    }

    approvals = load_pilot_approvals()
    prev_entry = approvals.get(pilot_id, {})
    history = list(prev_entry.get("audit_history", []))
    history.append({
        "timestamp": now,
        "reviewer": reviewer_clean,
        "validation_status": validation_status,
        "reviewer_notes": (reviewer_notes or "").strip(),
        "changes_summary": changes_summary,
    })

    saved_entry = {
        "pilot_id": pilot_id,
        "doc_id": int(target["doc_id"]),
        "page_number": int(target["page_number"]),
        "subject": target.get("subject"),
        "validation_status": validation_status,
        "reviewer": reviewer_clean,
        "reviewed_at": now,
        "reviewer_notes": (reviewer_notes or "").strip(),
        "math_visually_verified": bool(math_visually_verified),
        "human_corrected_text": text_clean,
        "human_corrected_math_expressions": final_math,
        "human_corrected_mcqs": final_mcqs,
        "human_corrected_questions": final_qs,
        "changes_summary": changes_summary,
        "question_approvals": prev_entry.get("question_approvals", {}),
        "audit_history": history,
    }

    approvals[pilot_id] = saved_entry
    PILOT_APPROVALS_PATH.parent.mkdir(parents=True, exist_ok=True)
    PILOT_APPROVALS_PATH.write_text(
        json.dumps(approvals, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return saved_entry


def save_pilot_question_review(
    pilot_id: str,
    question_number: str,
    *,
    validation_status: str,
    reviewer: str,
    question_statement: str,
    option_a: str,
    option_b: str,
    option_c: str,
    option_d: str,
    math_visually_verified: bool = False,
    reviewer_notes: str = "",
) -> Dict[str, Any]:
    """
    Question-Level Human Approval:
      - Allows approving, editing, or rejecting an INDIVIDUAL MCQ without requiring
        the entire page to be approved as one unit.
      - Strictly preserves the original page-level `validation_status` (e.g., `REJECTED`)
        and page-level `audit_history` untouched.
      - Never modifies `pilot_30_results.json`.
    """
    if validation_status not in VALID_PILOT_STATUSES:
        raise ValueError(f"Invalid validation_status: {validation_status}")

    reviewer_clean = (reviewer or "").strip()
    if not reviewer_clean:
        raise ValueError("Reviewer name is required.")

    qnum = str(question_number).strip()
    stem = (question_statement or "").strip()
    oa, ob, oc, od = (option_a or "").strip(), (option_b or "").strip(), (option_c or "").strip(), (option_d or "").strip()

    if validation_status == "HUMAN_APPROVED":
        if not stem:
            raise ValueError("Question statement cannot be empty when approving.")
        if not all((oa, ob, oc, od)):
            raise ValueError("All four MCQ options (அ, ஆ, இ, ஈ) are required when approving.")

    raw = _load_pilot_results()
    target = next(
        (p for p in raw.get("pages", []) if make_pilot_id(int(p["doc_id"]), int(p["page_number"])) == pilot_id),
        None,
    )
    if target is None:
        raise KeyError(f"Unknown pilot_id: {pilot_id}")

    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    full_q_text = f"{qnum}. {stem}\n(அ) {oa}\n(ஆ) {ob}\n(இ) {oc}\n(ஈ) {od}"
    math_val = validate_page_math_expressions(full_q_text)
    artifact_issues = _check_artifacts(full_q_text)

    approvals = load_pilot_approvals()
    page_entry = approvals.get(pilot_id)
    if page_entry is None:
        # Initialize container WITHOUT changing page status (stays PENDING_HUMAN_REVIEW)
        page_entry = {
            "pilot_id": pilot_id,
            "doc_id": int(target["doc_id"]),
            "page_number": int(target["page_number"]),
            "subject": target.get("subject"),
            "validation_status": "PENDING_HUMAN_REVIEW",
            "reviewer": "",
            "reviewed_at": None,
            "reviewer_notes": "",
            "math_visually_verified": False,
            "human_corrected_text": target.get("gemini_cleaned_text", ""),
            "human_corrected_math_expressions": target.get("math_expressions_structured", []),
            "human_corrected_mcqs": target.get("extracted_mcqs", []),
            "human_corrected_questions": target.get("numbered_questions", []),
            "question_approvals": {},
            "audit_history": [],
        }

    q_map = dict(page_entry.get("question_approvals", {}))
    prev_q = q_map.get(qnum, {})
    q_history = list(prev_q.get("audit_history", []))
    q_history.append({
        "timestamp": now,
        "reviewer": reviewer_clean,
        "validation_status": validation_status,
        "math_visually_verified": bool(math_visually_verified),
        "reviewer_notes": (reviewer_notes or "").strip(),
    })

    q_entry = {
        "question_id": f"{pilot_id}_Q{qnum}",
        "pilot_id": pilot_id,
        "doc_id": int(target["doc_id"]),
        "page_number": int(target["page_number"]),
        "chapter_number": target.get("chapter_number"),
        "subject": target.get("subject"),
        "question_number": qnum,
        "question_statement": stem,
        "option_a": oa,
        "option_b": ob,
        "option_c": oc,
        "option_d": od,
        "options": [f"(அ) {oa}", f"(ஆ) {ob}", f"(இ) {oc}", f"(ஈ) {od}"],
        "validation_status": validation_status,
        "reviewer": reviewer_clean,
        "reviewed_at": now,
        "math_visually_verified": bool(math_visually_verified),
        "reviewer_notes": (reviewer_notes or "").strip(),
        "math_validation": math_val,
        "artifact_issues": artifact_issues,
        "audit_history": q_history,
    }
    q_map[qnum] = q_entry
    page_entry["question_approvals"] = q_map
    # Explicitly preserve original page validation_status & audit_history!
    approvals[pilot_id] = page_entry

    PILOT_APPROVALS_PATH.parent.mkdir(parents=True, exist_ok=True)
    PILOT_APPROVALS_PATH.write_text(
        json.dumps(approvals, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return q_entry


def evaluate_pilot_promotion_gate(write_report: bool = True) -> Dict[str, Any]:
    """
    Phase 5 Strict Promotion Gate:
      - NEVER auto-promotes `HIGH_CONFIDENCE_CANDIDATE` pages.
      - Only explicitly `HUMAN_APPROVED` pages are evaluated for promotion eligibility.
      - Independently verifies:
          1. Question completeness & Tamil Unicode integrity
          2. Mathematical expression LaTeX validity + reviewer visual verification
          3. MCQ 4-option (அ, ஆ, இ, ஈ) clean separation
          4. Reading order (no column interleaving)
          5. Zero scanner timestamps, `.indd` footers, or `[image](image)` artifacts
    """
    ds = get_pilot_review_dataset()
    records = ds["records"]
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    page_reports: List[Dict[str, Any]] = []
    eligible_count = 0
    blocked_pending_count = 0
    blocked_gate_fail_count = 0

    for r in records:
        status = r["validation_status"]
        if status != "HUMAN_APPROVED":
            blocked_pending_count += 1
            page_reports.append({
                "pilot_id": r["pilot_id"],
                "doc_id": r["doc_id"],
                "page_number": r["page_number"],
                "subject": r["subject"],
                "routing_tier": r["routing_tier"],
                "validation_status": status,
                "gate_decision": "BLOCKED_PENDING_HUMAN_APPROVAL",
                "blocking_reasons": [
                    f"Page status is {status}. HIGH_CONFIDENCE_CANDIDATE pages are never auto-promoted without explicit HUMAN_APPROVED sign-off."
                ],
                "checks": {},
            })
            continue

        text = r["human_corrected_text"] or ""
        mcqs = r["human_corrected_mcqs"] or []
        math_exprs = r["human_corrected_math_expressions"] or []
        inline_latex = extract_latex_expressions(text)
        has_math = bool(inline_latex or math_exprs)

        # 1. Question completeness
        tamil_chars = len(TAMIL_CHAR_RE.findall(text))
        q_complete_ok = tamil_chars >= 50 and len(text.strip()) >= 80

        # 2. Math validation + explicit human visual check
        math_val = validate_page_math_expressions(text, math_exprs) if has_math else {"status": "VALID", "invalid_expressions": 0, "total_expressions": 0}
        math_syntax_ok = math_val.get("status") != "NEEDS_REVIEW"
        math_visual_ok = (not has_math) or bool(r.get("math_visually_verified"))

        # 3. MCQ 4-option separation check
        mcq_issues: List[str] = []
        for m in mcqs:
            qnum = m.get("question_number", "?")
            opts = [m.get("option_a"), m.get("option_b"), m.get("option_c"), m.get("option_d")]
            if not all(o and str(o).strip() for o in opts):
                mcq_issues.append(f"MCQ Q{qnum} missing one or more of the 4 options (அ-ஈ).")
            elif m.get("validation_status") == "NEEDS_REVIEW" and not r.get("changes_summary", {}).get("mcqs_modified"):
                mcq_issues.append(f"MCQ Q{qnum} still flagged NEEDS_REVIEW ({'; '.join(m.get('issues', []))}).")
        mcq_ok = len(mcq_issues) == 0

        # 4. Reading order check
        tval = validate_tamil_question(
            question_text=text[:2000],
            question_type="MCQ" if mcqs else "Short Answer",
            source_page=r["page_number"],
            source_document=r["source_document"],
            medium="Tamil",
            subject=r["subject"],
            base_verification_status="STRUCTURE_VERIFIED",
        )
        reading_order_issues = [i for i in tval.issues if "interleaving" in i.lower() or "mojibake" in i.lower()]
        reading_order_ok = len(reading_order_issues) == 0

        # 5. Artifact check
        artifact_issues = _check_artifacts(text)
        artifacts_ok = len(artifact_issues) == 0

        blocking: List[str] = []
        if not q_complete_ok:
            blocking.append(f"Question completeness failed (Tamil chars={tamil_chars}).")
        if not math_syntax_ok:
            blocking.append(f"Math LaTeX syntax check failed ({math_val.get('invalid_expressions', 0)} invalid).")
        if not math_visual_ok:
            blocking.append("Mathematical expressions have not been visually verified against the original PDF image.")
        blocking.extend(mcq_issues)
        blocking.extend(reading_order_issues)
        blocking.extend(artifact_issues)

        if blocking:
            blocked_gate_fail_count += 1
            decision = "BLOCKED_GATE_FAILURE"
        else:
            eligible_count += 1
            decision = "PROMOTION_ELIGIBLE"

        page_reports.append({
            "pilot_id": r["pilot_id"],
            "doc_id": r["doc_id"],
            "page_number": r["page_number"],
            "subject": r["subject"],
            "routing_tier": r["routing_tier"],
            "validation_status": status,
            "reviewer": r["reviewer"],
            "reviewed_at": r["reviewed_at"],
            "gate_decision": decision,
            "blocking_reasons": blocking,
            "checks": {
                "question_completeness": q_complete_ok,
                "math_syntax_valid": math_syntax_ok,
                "math_visually_verified": math_visual_ok,
                "mcq_4opt_separation": mcq_ok,
                "reading_order_clean": reading_order_ok,
                "artifact_free": artifacts_ok,
            },
        })

    # Question-Level Promotion Gate (independent of page-level rejection/approval!)
    question_reports: List[Dict[str, Any]] = []
    q_eligible_count = 0
    q_blocked_pending_count = 0
    q_blocked_fail_count = 0

    for r in records:
        q_approvals = r.get("question_approvals", {}) or {}
        rec_qs = r.get("recovered_questions", []) or []
        # Include every recovered question and any explicitly reviewed question
        seen_qnums: List[str] = []
        rec_by_num: Dict[str, Dict[str, Any]] = {}
        for rq in rec_qs:
            qn = str(rq.get("question_number"))
            rec_by_num[qn] = rq
            if qn not in seen_qnums:
                seen_qnums.append(qn)
        for qn in q_approvals.keys():
            if str(qn) not in seen_qnums:
                seen_qnums.append(str(qn))

        for qn in seen_qnums:
            qa = q_approvals.get(qn)
            if not qa or qa.get("validation_status") != "HUMAN_APPROVED":
                q_blocked_pending_count += 1
                question_reports.append({
                    "question_id": f"{r['pilot_id']}_Q{qn}",
                    "pilot_id": r["pilot_id"],
                    "doc_id": r["doc_id"],
                    "page_number": r["page_number"],
                    "question_number": qn,
                    "subject": r["subject"],
                    "page_status_preserved": r["validation_status"],
                    "question_status": qa.get("validation_status") if qa else "RECOVERED_PENDING_HUMAN_APPROVAL",
                    "gate_decision": "BLOCKED_PENDING_HUMAN_APPROVAL",
                    "blocking_reasons": [
                        "Question awaits explicit question-level HUMAN_APPROVED sign-off."
                    ],
                })
                continue

            full_q = f"{qn}. {qa['question_statement']}\n" + "\n".join(qa.get("options", []))
            has_q_math = bool(extract_latex_expressions(full_q))
            q_math_val = validate_page_math_expressions(full_q) if has_q_math else {"invalid_expressions": 0}
            q_math_syntax_ok = q_math_val.get("invalid_expressions", 0) == 0
            q_math_visual_ok = (not has_q_math) or bool(qa.get("math_visually_verified"))
            q_4opts_ok = all(bool((qa.get(s) or "").strip()) for s in ("option_a", "option_b", "option_c", "option_d"))
            q_artifacts = _check_artifacts(full_q)

            q_blocking: List[str] = []
            if not q_4opts_ok:
                q_blocking.append("Missing one or more of the 4 options (அ-ஈ).")
            if not q_math_syntax_ok:
                q_blocking.append(f"LaTeX validation failed ({q_math_val.get('invalid_expressions')} invalid).")
            if not q_math_visual_ok:
                q_blocking.append("Mathematical expressions not visually verified against original PDF crop.")
            q_blocking.extend(q_artifacts)

            if q_blocking:
                q_blocked_fail_count += 1
                q_dec = "BLOCKED_GATE_FAILURE"
            else:
                q_eligible_count += 1
                q_dec = "QUESTION_PROMOTION_ELIGIBLE"

            question_reports.append({
                "question_id": qa["question_id"],
                "pilot_id": r["pilot_id"],
                "doc_id": r["doc_id"],
                "page_number": r["page_number"],
                "question_number": qn,
                "subject": r["subject"],
                "page_status_preserved": r["validation_status"],
                "question_status": qa["validation_status"],
                "reviewer": qa["reviewer"],
                "reviewed_at": qa["reviewed_at"],
                "gate_decision": q_dec,
                "blocking_reasons": q_blocking,
                "checks": {
                    "all_4_options_present": q_4opts_ok,
                    "math_syntax_valid": q_math_syntax_ok,
                    "math_visually_verified": q_math_visual_ok,
                    "artifact_free": len(q_artifacts) == 0,
                },
            })

    report = {
        "generated_at": now,
        "policy": "STRICT_HUMAN_APPROVAL_REQUIRED_NO_AUTO_PROMOTION",
        "summary": {
            "total_pilot_pages": len(records),
            "human_approved_pages": ds["summary"]["human_approved"],
            "promotion_eligible_pages": eligible_count,
            "blocked_pending_human_approval": blocked_pending_count,
            "blocked_gate_failure": blocked_gate_fail_count,
            "question_level_total_tracked": len(question_reports),
            "question_level_promotion_eligible": q_eligible_count,
            "question_level_pending_human_approval": q_blocked_pending_count,
            "question_level_blocked_gate_failure": q_blocked_fail_count,
            "bulk_ocr_allowed": False,
            "unapproved_ai_answer_generation_allowed": False,
        },
        "pages": page_reports,
        "question_level_promotion": question_reports,
    }

    if write_report:
        PROMOTION_GATE_REPORT_PATH.write_text(
            json.dumps(report, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
    return report
