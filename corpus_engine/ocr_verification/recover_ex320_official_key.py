"""
Phase 6D: Official Back-of-Book Answer-Key Recovery for Exercise 3.20
  Source: Document ID 5093 (`10th_Mathametics Tamil Medium_Text.pdf`), Page 359 ONLY.

1. Renders ONLY page 359 at 350 DPI (full page + cropped Exercise 3.20 table region).
2. Extracts Q1–Q8 from the official Exercise 3.20 table using Gemini Vision.
3. Preserves exact Tamil option labels (அ, ஆ, இ, ஈ); never infers unreadable cells.
4. Maps Q1–Q8 to the 8 human-approved Page 164 MCQs and compares against independent
   SymPy results from `math_answer_verifier.py` (never auto-resolves conflicts).
5. Saves results with status `PENDING_HUMAN_APPROVAL` — never claims official
   verification before human review.
"""
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

import pymupdf as fitz

_CORPUS_ROOT = Path(__file__).resolve().parents[1]
_REPO_ROOT = _CORPUS_ROOT.parent
if str(_CORPUS_ROOT) not in sys.path:
    sys.path.insert(0, str(_CORPUS_ROOT))
if str(_REPO_ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT / "backend"))


def _load_env() -> None:
    ef = _REPO_ROOT / "backend" / ".env"
    if not ef.exists():
        return
    for raw in ef.read_text(encoding="utf-8").splitlines():
        ln = raw.strip()
        if not ln or ln.startswith("#") or "=" not in ln:
            continue
        k, v = ln.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_env()

from google import genai
from google.genai import types as genai_types

from app.services.math_answer_verifier import verify_math_mcq
from ocr_verification.math_ocr_engine import _parse_vision_json

PDF_BASE_DIR = Path(r"C:\Users\raghu\Downloads\10th")
PDF_NAME = "10th_Mathametics Tamil Medium_Text.pdf"
PDF_PATH = next(PDF_BASE_DIR.rglob(PDF_NAME))

OUT_DIR = _CORPUS_ROOT / "data" / "phase5" / "official_answer_keys" / "doc5093_p359"
FULL_IMG = OUT_DIR / "doc5093_p359_full.png"
TABLE_IMG = OUT_DIR / "doc5093_p359_ex320_table.png"
OUTPUT_JSON = OUT_DIR / "ex320_official_key_extraction.json"
P164_MCQS_PATH = _CORPUS_ROOT / "data" / "phase5" / "tamil_pilot_30" / "recovery_5093_p164" / "recovered_mcqs.json"

EX320_KEY_PROMPT = """You are a high-precision academic OCR engine reading the official back-of-book answer key table for Tamil Nadu Class 10 Samacheer Kalvi Mathematics (Tamil Medium), Exercise 3.20 (பயிற்சி 3.20) on Page 359.

CRITICAL RULES:
1. Locate ONLY the `பயிற்சி 3.20` (Exercise 3.20) answer-key table in this 350-DPI image.
2. Read the exact table columns for Questions 1 through 8 (1, 2, 3, 4, 5, 6, 7, 8).
3. Preserve the EXACT printed Tamil option label for each question: `(அ)`, `(ஆ)`, `(இ)`, or `(ஈ)`.
4. NEVER guess, solve, or infer an unreadable cell — if any cell is genuinely unclear or ambiguous, set `"ambiguous": true` and `"official_option_label": "[UNCERTAIN]"`.
5. Also transcribe the raw table row text for auditability.

Return STRICTLY a JSON object:
{
  "exercise_heading": "பயிற்சி 3.20",
  "raw_table_transcription": "Exact row-by-row transcription of the பயிற்சி 3.20 table",
  "answers": [
    {"question_number": "1", "official_option_label": "(ஈ)", "raw_cell": "(ஈ)", "ambiguous": false, "notes": ""},
    {"question_number": "2", "official_option_label": "(அ)", "raw_cell": "(அ)", "ambiguous": false, "notes": ""}
  ]
}"""


def _normalize_tamil_label(raw: str) -> str:
    m = re.search(r"([அஆஇஈ])", raw or "")
    return m.group(1) if m else ""


def recover_ex320_official_key(dpi: int = 350) -> Dict[str, Any]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Render ONLY Page 359 at 350 DPI (full page + bottom Exercise 3.20 table crop)
    with fitz.open(str(PDF_PATH)) as doc:
        page = doc[359 - 1]
        w, h = float(page.rect.width), float(page.rect.height)
        page.get_pixmap(dpi=dpi).save(str(FULL_IMG))
        # Exercise 3.20 table sits in the bottom 25% of Page 359
        table_bbox = (round(w * 0.03, 1), round(h * 0.72, 1), round(w * 0.97, 1), round(h * 0.96, 1))
        page.get_pixmap(dpi=dpi, clip=fitz.Rect(*table_bbox)).save(str(TABLE_IMG))

    # 2. Extract Q1–Q8 from the 350-DPI table crop via Gemini Vision
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    model_name = os.getenv("AI_MODEL", "gemini-2.5-flash").strip()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY not configured.")

    client = genai.Client(api_key=api_key)
    resp = client.models.generate_content(
        model=model_name,
        contents=[
            EX320_KEY_PROMPT,
            genai_types.Part.from_bytes(data=TABLE_IMG.read_bytes(), mime_type="image/png"),
        ],
        config=genai_types.GenerateContentConfig(
            temperature=0.0,
            response_mime_type="application/json",
        ),
    )
    parsed = _parse_vision_json(resp.text or "")
    if not parsed or not isinstance(parsed.get("answers"), list):
        raise RuntimeError(f"Could not parse Gemini Vision JSON for Ex 3.20 answer key: {(resp.text or '')[:250]}")

    # 3. Load the 8 human-approved Page 164 MCQs & run independent SymPy verification
    p164_data = json.loads(P164_MCQS_PATH.read_text(encoding="utf-8"))
    p164_by_num = {str(q["question_number"]): q for q in p164_data.get("questions", [])}
    extracted_by_num = {str(a.get("question_number")): a for a in parsed.get("answers", [])}

    entries: List[Dict[str, Any]] = []
    sympy_agrees = 0
    sympy_conflicts = 0
    sympy_unsupported = 0
    ambiguous_count = 0

    for qn in [str(i) for i in range(1, 9)]:
        ext = extracted_by_num.get(qn, {})
        q164 = p164_by_num.get(qn, {})
        raw_lbl = (ext.get("official_option_label") or "").strip()
        norm_lbl = _normalize_tamil_label(raw_lbl)
        is_ambig = bool(ext.get("ambiguous")) or not norm_lbl
        if is_ambig:
            ambiguous_count += 1

        # Map extracted option label to exact Page 164 option text
        opt_slot = {"அ": "option_a", "ஆ": "option_b", "இ": "option_c", "ஈ": "option_d"}.get(norm_lbl)
        mapped_opt_text = q164.get(opt_slot, "") if opt_slot else ""

        # Run independent SymPy verification on the Page 164 question
        sym_res = verify_math_mcq(
            question_text=q164.get("question_statement", ""),
            options=q164.get("options", []),
        )

        if is_ambig:
            cmp_status = "AMBIGUOUS_NEEDS_HUMAN_CORRECTION"
        elif sym_res.status == "MATHEMATICALLY_VERIFIED":
            if sym_res.verified_option_label == norm_lbl:
                cmp_status = "AGREES_WITH_SYMPY"
                sympy_agrees += 1
            else:
                cmp_status = "CONFLICT_REQUIRES_HUMAN_REVIEW"
                sympy_conflicts += 1
        elif sym_res.status == "VERIFICATION_UNSUPPORTED":
            cmp_status = "SYMPY_UNSUPPORTED_NEEDS_HUMAN_REVIEW"
            sympy_unsupported += 1
        else:
            cmp_status = "SYMPY_FAILED_NEEDS_HUMAN_REVIEW"
            sympy_conflicts += 1

        entry = {
            "question_number": qn,
            "promoted_question_id": f"BB_TM_V2_5093_P164_Q{qn}",
            "doc_id": 5093,
            "answer_key_page": 359,
            "question_source_page": 164,
            "chapter_number": 3,
            "exercise_number": "3.20",
            "question_statement": q164.get("question_statement", ""),
            "question_options": q164.get("options", []),
            "gemini_extracted_label": f"({norm_lbl})" if norm_lbl else raw_lbl,
            "normalized_option_letter": norm_lbl,
            "raw_cell": ext.get("raw_cell", raw_lbl),
            "mapped_option_text": mapped_opt_text,
            "ambiguous": is_ambig,
            "extraction_notes": ext.get("notes", ""),
            "sympy_status": sym_res.status,
            "sympy_verified_option": f"({sym_res.verified_option_label})" if sym_res.verified_option_label else None,
            "sympy_method": sym_res.method,
            "sympy_category": sym_res.category,
            "comparison_status": cmp_status,
            "human_verification_status": "PENDING_HUMAN_APPROVAL",
        }
        entries.append(entry)
        print(
            f"  [Q{qn}/8] Official={entry['gemini_extracted_label']:<5} | SymPy={str(entry['sympy_verified_option']):<5} "
            f"| {cmp_status:<36} | Opt={mapped_opt_text[:40]}"
        )

    summary = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "doc_id": 5093,
        "source_document": PDF_NAME,
        "page_number": 359,
        "dpi": dpi,
        "model": model_name,
        "exercise_number": "3.20",
        "table_bbox": list(table_bbox),
        "full_image_file": FULL_IMG.name,
        "table_image_file": TABLE_IMG.name,
        "total_extracted": len(entries),
        "matched_to_p164_questions": sum(1 for e in entries if e["mapped_option_text"]),
        "sympy_agrees_count": sympy_agrees,
        "sympy_conflicts_count": sympy_conflicts,
        "sympy_unsupported_count": sympy_unsupported,
        "ambiguous_count": ambiguous_count,
        "human_approved_count": 0,
        "official_verification_claimed": False,
    }

    payload = {
        "summary": summary,
        "raw_table_transcription": parsed.get("raw_table_transcription", ""),
        "entries": entries,
    }
    OUTPUT_JSON.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return payload


if __name__ == "__main__":
    print("Recovering Exercise 3.20 official answer key (doc=5093, page=359 ONLY, 350 DPI)...")
    res = recover_ex320_official_key(dpi=350)
    print("\n=== EXERCISE 3.20 OFFICIAL KEY EXTRACTION SUMMARY ===")
    print(json.dumps(res["summary"], indent=2, ensure_ascii=False))
