"""
Read-only academic content quality inspector and safe text cleaner for School Mode.
- Preserves valid Tamil Unicode (\u0B80-\u0BFF) and mathematical/scientific notation.
- Never invents, guesses, or silently rewrites corrupted OCR characters.
- Detects U+FFFD replacement characters, suspicious control/private-use glyphs,
  and legacy non-Unicode/mojibake artefacts (e.g., 'A»x') and flags them as NEEDS_REVIEW.
"""
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

_CORPUS_ENGINE_DIR = Path(__file__).resolve().parents[3] / "corpus_engine"
if _CORPUS_ENGINE_DIR.exists() and str(_CORPUS_ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(_CORPUS_ENGINE_DIR))

from ocr_cleaning.ocr_artifact_cleaner import clean_academic_text
from ocr_verification.tamil_question_validator import (
    reconstruct_mcq_structure,
    validate_tamil_question,
)

# Non-printable ASCII control characters (excluding \t, \n, \r)
_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
# Unicode replacement character U+FFFD or Private Use Area glyphs
_REPLACEMENT_RE = re.compile(r"[\ufffd\ue000-\uf8ff]")
# Common mojibake / legacy encoding artefacts (e.g. A»x, Â, Ã, ¢, ¤, ¦, ¨, ¬, ¯, ´, ¸, Ð, Ñ, Þ)
_MOJIBAKE_CHAR_RE = re.compile(r"[»«ÂÃ¢¤¦¨¬¯´¸ÐÑÞßØÙÚÛÜÝàáâãäåæçèéêëìíîïðñòóôõöøùúûüýþÿ]")
# Suspicious artefact pattern like "A»x" or isolated mojibake embedded inside words
_INLINE_ARTEFACT_RE = re.compile(r"[A-Za-z0-9][»«¢¤¦¨¬¯´¸ÂÃ][A-Za-z0-9]|[»«]{1,}|[\ufffd]")
# Excessive repeated broken punctuation/symbol noise (not math formulas)
_NOISE_CLUSTER_RE = re.compile(r"[~`|\\]{3,}")

VERIFIED_PROVENANCES = {"ANSWER_GUIDE_VERIFIED", "TEXTBOOK_VERIFIED"}


def safe_clean_display_text(text: str) -> str:
    """
    Safely normalize whitespace and strip non-printable control characters for display.
    Preserves Tamil Unicode, line breaks, numbered points, and valid math/science symbols.
    Does NOT replace or guess corrupted characters.
    """
    if not text:
        return ""
    cleaned = _CTRL_RE.sub(" ", text)
    cleaned = cleaned.replace("\r\n", "\n").replace("\r", "\n")
    lines = [re.sub(r"[ \t]{2,}", " ", ln).strip() for ln in cleaned.split("\n")]
    # Collapse 3+ consecutive blank lines to at most 1 blank line
    out_lines: List[str] = []
    blank_run = 0
    for ln in lines:
        if not ln:
            blank_run += 1
            if blank_run <= 1 and out_lines:
                out_lines.append("")
        else:
            blank_run = 0
            out_lines.append(ln)
    return "\n".join(out_lines).strip()


def inspect_academic_text(text: str) -> Tuple[str, List[str]]:
    """
    Inspect academic question/answer text for OCR or encoding corruption.
    Returns (status, flags) where status is 'CLEAN' or 'NEEDS_REVIEW'.
    """
    if not text:
        return "CLEAN", []

    flags: List[str] = []
    if "\ufffd" in text:
        flags.append("replacement_char_ufffd")
    if _REPLACEMENT_RE.search(text.replace("\ufffd", "")):
        flags.append("private_use_glyph")
    if _CTRL_RE.search(text):
        flags.append("control_characters")
    if _INLINE_ARTEFACT_RE.search(text):
        flags.append("ocr_symbol_artefact")
    else:
        mojibake_hits = _MOJIBAKE_CHAR_RE.findall(text)
        if len(mojibake_hits) >= 2:
            flags.append("legacy_encoding_mojibake")
    if _NOISE_CLUSTER_RE.search(text):
        flags.append("symbol_noise_cluster")

    status = "NEEDS_REVIEW" if flags else "CLEAN"
    return status, flags


def enrich_book_back_item(item: Dict[str, Any]) -> Dict[str, Any]:
    """
    Attach safe cleaned display fields (via centralized OCRArtifactCleaner) and
    non-destructive content quality flags to a book-back question item.
    Never promotes unverified or corrupted answers to VERIFIED.
    """
    q_raw = item.get("question_text") or ""
    a_raw = item.get("correct_answer") or ""
    subj = item.get("subject") or ""
    med = item.get("medium") or ""
    src_doc = item.get("source_document") or ""
    src_page = item.get("source_page")

    q_clean_res = clean_academic_text(
        q_raw,
        source_document=src_doc,
        source_page=src_page,
        subject=subj,
        medium=med,
        content_kind="question",
    )
    a_clean_res = clean_academic_text(
        a_raw,
        source_document=item.get("answer_source_document") or src_doc,
        source_page=item.get("answer_source_page") or src_page,
        subject=subj,
        medium=med,
        content_kind="answer",
    )

    q_cleaned = safe_clean_display_text(q_clean_res.cleaned_text)
    a_cleaned = safe_clean_display_text(a_clean_res.cleaned_text) if a_raw else a_raw

    q_status, q_flags = inspect_academic_text(q_cleaned)
    a_status, a_flags = inspect_academic_text(a_cleaned or "")
    if q_clean_res.review_status == "NEEDS_REVIEW":
        q_status = "NEEDS_REVIEW"
    if a_clean_res.review_status == "NEEDS_REVIEW":
        a_status = "NEEDS_REVIEW"

    opt_flags: List[str] = []
    cleaned_options: List[str] = []
    for opt in item.get("options") or []:
        o_res = clean_academic_text(
            str(opt),
            source_document=src_doc,
            source_page=src_page,
            subject=subj,
            medium=med,
            content_kind="option",
        )
        o_txt = safe_clean_display_text(o_res.cleaned_text)
        _, of = inspect_academic_text(o_txt)
        opt_flags.extend(of)
        cleaned_options.append(o_txt)

    all_flags = sorted(set(q_flags + a_flags + opt_flags))

    # Reconstruct MCQ stem/options cleanly when inline options are present
    qtype = (item.get("question_type") or "").lower()
    if qtype == "multiple_choice":
        recon_stem, recon_opts, _ = reconstruct_mcq_structure(q_cleaned, cleaned_options)
        if recon_stem:
            q_cleaned = recon_stem
        if recon_opts:
            cleaned_options = recon_opts

    # Run 5-state Tamil academic validation & AI eligibility gate
    is_tamil = med == "Tamil" or subj == "Tamil"
    base_v = item.get("verification_status") or ("OCR_EXTRACTED" if is_tamil else "AUTO_VERIFIED")
    val_res = validate_tamil_question(
        question_text=q_cleaned,
        question_type=qtype,
        options=cleaned_options,
        question_number=item.get("question_number"),
        source_page=src_page,
        source_document=src_doc,
        medium=med,
        subject=subj,
        base_verification_status=base_v,
    )

    if val_res.status in ("NEEDS_REVIEW", "REJECTED"):
        q_status = "NEEDS_REVIEW"

    quality_status = (
        "NEEDS_REVIEW"
        if (all_flags or q_status == "NEEDS_REVIEW" or a_status == "NEEDS_REVIEW")
        else "CLEAN"
    )

    raw_prov = item.get("answer_provenance") or "ANSWER_UNAVAILABLE"
    effective_prov = raw_prov
    if a_status == "NEEDS_REVIEW" and raw_prov in VERIFIED_PROVENANCES:
        effective_prov = "NEEDS_REVIEW"

    return {
        **item,
        "raw_ocr_text": q_raw,
        "question_text": q_cleaned,
        "correct_answer": a_cleaned,
        "options": cleaned_options,
        "cleaning_actions": q_clean_res.cleaning_actions,
        "cleaning_confidence": q_clean_res.cleaning_confidence,
        "question_verification_status": val_res.status,
        "eligible_for_ai_answer": val_res.eligible_for_ai_answer,
        "validation_issues": val_res.issues,
        "answer_provenance": effective_prov,
        "raw_answer_provenance": raw_prov,
        "content_quality_status": quality_status,
        "content_quality_flags": all_flags,
        "question_needs_review": q_status == "NEEDS_REVIEW",
        "answer_needs_review": a_status == "NEEDS_REVIEW",
    }


def enrich_important_question_item(item: Dict[str, Any]) -> Dict[str, Any]:
    """
    Attach safe cleaned display text (via centralized OCRArtifactCleaner) and OCR quality flags
    to an Important Question item without modifying its priority_score, priority_category, or ranking_explanation.
    """
    q_raw = item.get("question_text") or ""
    q_clean_res = clean_academic_text(
        q_raw,
        source_document=item.get("source_document") or "",
        source_page=item.get("source_page"),
        subject=item.get("subject") or "",
        medium=item.get("medium") or "",
        content_kind="question",
    )
    q_cleaned = safe_clean_display_text(q_clean_res.cleaned_text)
    q_status, q_flags = inspect_academic_text(q_cleaned)
    if q_clean_res.review_status == "NEEDS_REVIEW":
        q_status = "NEEDS_REVIEW"
    return {
        **item,
        "raw_ocr_text": q_raw,
        "question_text": q_cleaned,
        "cleaning_actions": q_clean_res.cleaning_actions,
        "cleaning_confidence": q_clean_res.cleaning_confidence,
        "content_quality_status": q_status,
        "content_quality_flags": q_flags,
        "needs_review": q_status == "NEEDS_REVIEW",
    }
