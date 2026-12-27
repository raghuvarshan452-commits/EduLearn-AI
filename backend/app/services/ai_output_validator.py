"""
Shared AI Output Validation & Source-Grounding Utilities (Phase 2C).

Provides reusable validation across Smart Summaries, Question Generation,
Quizzes, and YouTube Studio to ensure:
  - Expected JSON structure and required fields are present.
  - Empty / boilerplate responses are rejected.
  - Duplicate or near-duplicate questions are deduplicated.
  - Mark classifications are valid.
  - SOURCE_VERIFIED vs AI_ENRICHED provenance is strictly enforced (never
    allowing ungrounded AI text to pose as SOURCE_VERIFIED).
"""
import re
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

VALID_SOURCE_STATUSES = {"SOURCE_VERIFIED", "AI_ENRICHED"}
VALID_MARK_ALLOCATIONS = {1, 2, 3, 4, 5, 6, 8, 10, 12, 13, 15}
_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "into", "about",
    "which", "what", "when", "where", "define", "explain", "describe", "state",
    "list", "discuss", "compare", "contrast", "briefly", "detail", "marks",
    "are", "was", "were", "have", "has", "been", "being", "their", "there",
}


def normalize_text_for_dedup(text: str) -> str:
    """Normalize a question or statement for duplicate / near-duplicate detection."""
    cleaned = re.sub(r"[^a-z0-9\s]", " ", (text or "").lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def _content_tokens(text: str) -> Set[str]:
    return {
        tok
        for tok in re.findall(r"[a-z0-9]{3,}", (text or "").lower())
        if tok not in _STOPWORDS
    }


def is_near_duplicate(candidate: str, existing_normalized: Iterable[str], jaccard_threshold: float = 0.80) -> bool:
    """Return True if candidate is identical or near-duplicate of any existing item."""
    norm = normalize_text_for_dedup(candidate)
    if not norm:
        return True
    cand_tokens = _content_tokens(norm)
    for prev in existing_normalized:
        if norm == prev:
            return True
        prev_tokens = _content_tokens(prev)
        if cand_tokens and prev_tokens:
            overlap = len(cand_tokens & prev_tokens)
            union = len(cand_tokens | prev_tokens)
            if union > 0 and (overlap / union) >= jaccard_threshold:
                return True
    return False


def is_grounded_in_source(claim_text: str, source_corpus: str, min_overlap_ratio: float = 0.20) -> bool:
    """
    Lightweight lexical grounding check: verifies that meaningful content tokens
    from ``claim_text`` actually appear in ``source_corpus``.
    """
    if not claim_text or not source_corpus or not source_corpus.strip():
        return False
    claim_tokens = _content_tokens(claim_text)
    if not claim_tokens:
        return False
    source_tokens = _content_tokens(source_corpus)
    if not source_tokens:
        return False
    overlap = len(claim_tokens & source_tokens)
    return (overlap / len(claim_tokens)) >= min_overlap_ratio


def classify_source_status(
    claimed_status: Optional[str],
    claim_text: str,
    source_corpus: str,
) -> str:
    """
    Enforce SOURCE_VERIFIED vs AI_ENRICHED provenance:
      - Never marks content as SOURCE_VERIFIED when source_corpus is empty or
        the claim has no lexical grounding in the supplied source material.
    """
    norm_status = (claimed_status or "").strip().upper()
    if norm_status == "SOURCE_VERIFIED" and is_grounded_in_source(claim_text, source_corpus):
        return "SOURCE_VERIFIED"
    if is_grounded_in_source(claim_text, source_corpus, min_overlap_ratio=0.35):
        return "SOURCE_VERIFIED"
    return "AI_ENRICHED"


def validate_required_fields(payload: Any, required_fields: Iterable[str]) -> Tuple[bool, List[str]]:
    """Verify payload is a dict with all required non-empty fields."""
    if not isinstance(payload, dict):
        return False, ["Payload must be a JSON object."]
    issues: List[str] = []
    for field in required_fields:
        val = payload.get(field)
        if val is None or (isinstance(val, str) and not val.strip()):
            issues.append(f"Missing or empty required field '{field}'.")
    return len(issues) == 0, issues


def validate_and_deduplicate_questions(
    questions: List[Dict[str, Any]],
    source_corpus: str = "",
    require_marks: bool = False,
) -> Tuple[List[Dict[str, Any]], List[str]]:
    """
    Validate generated exam/practice questions:
      - Requires non-empty question text and answer.
      - Removes exact and near-duplicate questions.
      - Validates marks when present or required.
      - Normalizes source_status to SOURCE_VERIFIED or AI_ENRICHED.
    """
    valid: List[Dict[str, Any]] = []
    warnings: List[str] = []
    seen_norm: List[str] = []

    for idx, q in enumerate(questions or []):
        if not isinstance(q, dict):
            warnings.append(f"Item {idx} is not an object; skipped.")
            continue
        q_text = str(q.get("question") or q.get("question_text") or "").strip()
        ans_text = str(q.get("answer") or q.get("correct_answer") or "").strip()
        if len(q_text) < 8 or not ans_text:
            warnings.append(f"Item {idx} missing valid question or answer; skipped.")
            continue

        if is_near_duplicate(q_text, seen_norm):
            warnings.append(f"Duplicate question skipped: '{q_text[:60]}'")
            continue

        marks = q.get("marks")
        if marks is not None:
            if isinstance(marks, int) and marks not in VALID_MARK_ALLOCATIONS:
                warnings.append(f"Invalid mark classification '{marks}' on item {idx}; skipped.")
                continue
        elif require_marks:
            warnings.append(f"Missing mark classification on item {idx}; skipped.")
            continue

        item = dict(q)
        if source_corpus:
            item["source_status"] = classify_source_status(
                item.get("source_status") or item.get("grounding"),
                f"{q_text} {ans_text}",
                source_corpus,
            )
        seen_norm.append(normalize_text_for_dedup(q_text))
        valid.append(item)

    return valid, warnings
