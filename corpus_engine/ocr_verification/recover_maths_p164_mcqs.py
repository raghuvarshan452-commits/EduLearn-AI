"""
Targeted High-Resolution (300 DPI) Per-Question Recovery for Rejected Page:
  Document ID: 5093 (10th_Mathametics Tamil Medium_Text.pdf)
  Page: 164 (Chapter 3, Exercise 3.20 — 8 Book-Back MCQs)

Workflow:
  1. Preserves original PDF, `pilot_30_results.json`, and original `REJECTED` page status/audit history.
  2. Crops all 8 MCQ regions independently at 300 DPI from page 164 (with generous vertical padding).
  3. Re-runs Gemini Vision (`gemini-2.5-flash`) independently on each question crop using
     LaTeX-safe JSON parsing (fixing the `\right` -> `<CR>ight` JSON escape bug).
  4. Validates every mathematical expression using `validate_page_math_expressions()` AND
     real KaTeX rendering (`frontend/node_modules/katex`, `throwOnError: true`) to guarantee
     zero raw LaTeX leaks and zero KaTeX render errors.
  5. Saves recovered question candidates to:
     `corpus_engine/data/phase5/tamil_pilot_30/recovery_5093_p164/recovered_mcqs.json`
     for question-level human approval in the OCR Review UI (never auto-approves).
"""
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

import pymupdf as fitz

_CORPUS_ROOT = Path(__file__).resolve().parents[1]
_REPO_ROOT = _CORPUS_ROOT.parent
if str(_CORPUS_ROOT) not in sys.path:
    sys.path.insert(0, str(_CORPUS_ROOT))


def _load_backend_env() -> None:
    env_file = _REPO_ROOT / "backend" / ".env"
    if not env_file.exists():
        return
    for raw in env_file.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip().strip('"').strip("'")
        if k and k not in os.environ:
            os.environ[k] = v


_load_backend_env()

from google import genai
from google.genai import types as genai_types

from ocr_cleaning.ocr_artifact_cleaner import clean_academic_text
from ocr_verification.math_expression_validator import (
    extract_latex_expressions,
    validate_page_math_expressions,
)
from ocr_verification.math_ocr_engine import _parse_vision_json

PDF_BASE_DIR = Path(r"C:\Users\raghu\Downloads\10th")
PDF_NAME = "10th_Mathametics Tamil Medium_Text.pdf"
PDF_PATH = next(PDF_BASE_DIR.rglob(PDF_NAME))
PILOT_DIR = _CORPUS_ROOT / "data" / "phase5" / "tamil_pilot_30"
RECOVERY_DIR = PILOT_DIR / "recovery_5093_p164"
CROPS_DIR = RECOVERY_DIR / "crops"
OUTPUT_JSON = RECOVERY_DIR / "recovered_mcqs.json"

# Normalized vertical bands (y0_frac, y1_frac) for Q1..Q8 on Page 164 of doc 5093
# Measured directly from pilot_5093_p164.png with generous overlap so no fraction/exponent is ever clipped
QUESTION_BANDS: List[Tuple[int, float, float]] = [
    (1, 0.165, 0.285),
    (2, 0.275, 0.375),
    (3, 0.365, 0.435),
    (4, 0.425, 0.515),
    (5, 0.505, 0.595),
    (6, 0.585, 0.728),
    (7, 0.720, 0.822),
    (8, 0.815, 0.895),
]

SINGLE_MCQ_PROMPT = """You are a high-precision Tamil Nadu Class 10 Samacheer Kalvi Mathematics (Tamil Medium) OCR engine.

Inspect this 300-DPI cropped image of a SINGLE multiple-choice question (Question #{qnum}) from Page 164 (Exercise 3.20).

CRITICAL RULES:
1. Transcribe Question #{qnum} and its FOUR options (அ), (ஆ), (இ), (ஈ) VERBATIM in clean Tamil Unicode.
2. NEVER paraphrase, simplify, solve, or fabricate any word or mathematical symbol.
3. Wrap EVERY mathematical expression in inline LaTeX `$ ... $`:
   - Fractions: `$\\frac{num}{den}$`
   - Division: `$\\div$`
   - Powers/Exponents: `$x^{2}$`, `$y^{4}$`, `$z^{10}$`
   - Scaled parentheses / absolute value bars: `$\\left(y + \\frac{1}{y}\\right)^{2}$`, `$\\frac{16}{5}\\left|\\frac{x^{2}z^{4}}{y^{2}}\\right|$`
   - Ensure EVERY LaTeX command uses proper double-escaped backslashes in JSON (`\\\\frac`, `\\\\left`, `\\\\right`, `\\\\div`).
4. Do NOT include any other question that might partially appear at the top or bottom edge of the crop. Extract ONLY Question #{qnum}.

Return STRICTLY a JSON object:
{
  "question_number": "{qnum}",
  "question_statement": "Exact Tamil + inline $...$ LaTeX statement without the leading question number",
  "option_a": "Exact option (அ) text/LaTeX without the (அ) label",
  "option_b": "Exact option (ஆ) text/LaTeX without the (ஆ) label",
  "option_c": "Exact option (இ) text/LaTeX without the (இ) label",
  "option_d": "Exact option (ஈ) text/LaTeX without the (ஈ) label",
  "math_expressions": [
    {"latex": "LaTeX without outer $", "category": "fraction|equation|algebra|power|root|absolute_value|other"}
  ],
  "uncertainty_notes": []
}"""


def _verify_katex_via_node(expressions: List[str]) -> Dict[str, Any]:
    """
    Render every LaTeX expression through the real KaTeX engine installed in
    `frontend/node_modules/katex` with `throwOnError: true` and verify zero
    unrendered raw LaTeX commands leak into the rendered text.
    """
    if not expressions:
        return {"katex_checked": True, "total": 0, "rendered_ok": 0, "errors": []}

    katex_dir = _REPO_ROOT / "frontend" / "node_modules" / "katex"
    if not katex_dir.exists():
        return {"katex_checked": False, "total": len(expressions), "rendered_ok": 0, "errors": ["katex package not found"]}

    js_code = r"""
const katex = require(process.argv[1]);
const exprs = JSON.parse(process.argv[2]);
const errors = [];
let ok = 0;
for (const expr of exprs) {
  try {
    const html = katex.renderToString(expr, { throwOnError: true, strict: 'warn' });
    // Inspect ONLY the visible katex-html output (exclude hidden MathML <annotation> source)
    const visibleHtml = html.replace(/<span class="katex-mathml">[\s\S]*?<\/span>/g, '');
    const plain = visibleHtml.replace(/<[^>]+>/g, '');
    if (/\\(?:frac|left|right|sqrt|div|times|text)\b/.test(plain)) {
      errors.push({ expr, error: 'Raw LaTeX command leaked into visible KaTeX output' });
    } else {
      ok += 1;
    }
  } catch (e) {
    errors.push({ expr, error: String(e.message || e) });
  }
}
console.log(JSON.stringify({ katex_checked: true, total: exprs.length, rendered_ok: ok, errors }));
"""
    proc = subprocess.run(
        ["node", "-e", js_code, str(katex_dir), json.dumps(expressions, ensure_ascii=False)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    if proc.returncode != 0:
        return {"katex_checked": False, "total": len(expressions), "rendered_ok": 0, "errors": [proc.stderr.strip()]}
    return json.loads(proc.stdout.strip())


def recover_page_164_mcqs(dpi: int = 300) -> Dict[str, Any]:
    RECOVERY_DIR.mkdir(parents=True, exist_ok=True)
    CROPS_DIR.mkdir(parents=True, exist_ok=True)

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    model_name = os.getenv("AI_MODEL", "gemini-2.5-flash").strip()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY not configured.")

    client = genai.Client(api_key=api_key)
    recovered: List[Dict[str, Any]] = []

    with fitz.open(str(PDF_PATH)) as doc:
        page = doc[164 - 1]
        w, h = float(page.rect.width), float(page.rect.height)

        for qnum, y0f, y1f in QUESTION_BANDS:
            bbox = (round(w * 0.04, 1), round(h * y0f, 1), round(w * 0.96, 1), round(h * y1f, 1))
            crop_name = f"pilot_5093_p164_q{qnum}.png"
            crop_path = CROPS_DIR / crop_name
            pix = page.get_pixmap(dpi=dpi, clip=fitz.Rect(*bbox))
            pix.save(str(crop_path))

            prompt = SINGLE_MCQ_PROMPT.replace("{qnum}", str(qnum))
            resp = client.models.generate_content(
                model=model_name,
                contents=[
                    prompt,
                    genai_types.Part.from_bytes(data=crop_path.read_bytes(), mime_type="image/png"),
                ],
                config=genai_types.GenerateContentConfig(
                    temperature=0.0,
                    response_mime_type="application/json",
                ),
            )
            parsed = _parse_vision_json(resp.text or "")
            if not parsed:
                raise RuntimeError(f"Failed to parse Gemini Vision JSON for Q{qnum}: {(resp.text or '')[:200]}")

            stem = clean_academic_text(parsed.get("question_statement", ""), source_document=PDF_PATH.name, source_page=164, subject="Mathematics").cleaned_text
            opt_a = clean_academic_text(parsed.get("option_a", ""), source_document=PDF_PATH.name, source_page=164, subject="Mathematics").cleaned_text
            opt_b = clean_academic_text(parsed.get("option_b", ""), source_document=PDF_PATH.name, source_page=164, subject="Mathematics").cleaned_text
            opt_c = clean_academic_text(parsed.get("option_c", ""), source_document=PDF_PATH.name, source_page=164, subject="Mathematics").cleaned_text
            opt_d = clean_academic_text(parsed.get("option_d", ""), source_document=PDF_PATH.name, source_page=164, subject="Mathematics").cleaned_text

            full_q_text = f"{qnum}. {stem}\n(அ) {opt_a}\n(ஆ) {opt_b}\n(இ) {opt_c}\n(ஈ) {opt_d}"
            inline_exprs = extract_latex_expressions(full_q_text)
            math_val = validate_page_math_expressions(full_q_text, parsed.get("math_expressions", []))
            katex_val = _verify_katex_via_node(inline_exprs)

            all_4_opts = all(bool(o.strip()) for o in (opt_a, opt_b, opt_c, opt_d))
            raw_latex_leak = any(
                re.search(r"(?:^|[^$])\\(?:frac|left|right|sqrt|div)\b", part)
                for part in (stem, opt_a, opt_b, opt_c, opt_d)
                if "$" not in part
            )

            issues: List[str] = []
            if not all_4_opts:
                issues.append("Missing one or more MCQ options (அ-ஈ).")
            if math_val.get("invalid_expressions", 0) > 0:
                issues.append(f"LaTeX validator flagged {math_val.get('invalid_expressions')} issue(s).")
            if not katex_val.get("katex_checked") or katex_val.get("errors"):
                issues.append(f"KaTeX render errors: {katex_val.get('errors')}")
            if raw_latex_leak:
                issues.append("Unwrapped raw LaTeX command detected outside $...$ delimiters.")

            q_rec = {
                "question_id": f"PILOT_5093_p164_Q{qnum}",
                "question_number": str(qnum),
                "doc_id": 5093,
                "page_number": 164,
                "chapter_number": 3,
                "subject": "Mathematics",
                "medium": "Tamil",
                "source_document": PDF_PATH.name,
                "dpi": dpi,
                "bbox": list(bbox),
                "crop_image_file": crop_name,
                "question_statement": stem,
                "option_a": opt_a,
                "option_b": opt_b,
                "option_c": opt_c,
                "option_d": opt_d,
                "options": [
                    f"(அ) {opt_a}",
                    f"(ஆ) {opt_b}",
                    f"(இ) {opt_c}",
                    f"(ஈ) {opt_d}",
                ],
                "inline_latex_expressions": inline_exprs,
                "math_expressions": parsed.get("math_expressions", []),
                "math_validation": math_val,
                "katex_validation": katex_val,
                "all_4_options_present": all_4_opts,
                "validation_status": "RECOVERED_PENDING_HUMAN_APPROVAL" if not issues else "NEEDS_REVIEW",
                "issues": issues,
                "uncertainty_notes": parsed.get("uncertainty_notes", []),
            }
            recovered.append(q_rec)
            print(
                f"  [Q{qnum}/8] {q_rec['validation_status']:<32} | 4-opts={all_4_opts} "
                f"| LaTeX={math_val['valid_expressions']}/{math_val['total_expressions']} "
                f"| KaTeX={katex_val['rendered_ok']}/{katex_val['total']}"
            )

    summary = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "doc_id": 5093,
        "page_number": 164,
        "chapter_number": 3,
        "subject": "Mathematics",
        "dpi": dpi,
        "model": model_name,
        "total_mcqs": len(recovered),
        "recovered_clean_count": sum(1 for q in recovered if q["validation_status"] == "RECOVERED_PENDING_HUMAN_APPROVAL"),
        "katex_total_expressions": sum(q["katex_validation"]["total"] for q in recovered),
        "katex_rendered_ok": sum(q["katex_validation"]["rendered_ok"] for q in recovered),
        "katex_errors_count": sum(len(q["katex_validation"]["errors"]) for q in recovered),
        "auto_approved_count": 0,
    }

    payload = {"summary": summary, "questions": recovered}
    OUTPUT_JSON.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return payload


def revalidate_saved_recovery() -> Dict[str, Any]:
    data = json.loads(OUTPUT_JSON.read_text(encoding="utf-8"))
    questions = data.get("questions", [])
    for q in questions:
        qnum = q["question_number"]
        stem, oa, ob, oc, od = q["question_statement"], q["option_a"], q["option_b"], q["option_c"], q["option_d"]
        full_q_text = f"{qnum}. {stem}\n(அ) {oa}\n(ஆ) {ob}\n(இ) {oc}\n(ஈ) {od}"
        inline_exprs = extract_latex_expressions(full_q_text)
        math_val = validate_page_math_expressions(full_q_text, q.get("math_expressions", []))
        katex_val = _verify_katex_via_node(inline_exprs)
        all_4_opts = all(bool(o.strip()) for o in (oa, ob, oc, od))
        raw_latex_leak = any(
            re.search(r"(?:^|[^$])\\(?:frac|left|right|sqrt|div)\b", part)
            for part in (stem, oa, ob, oc, od)
            if "$" not in part
        )
        issues: List[str] = []
        if not all_4_opts:
            issues.append("Missing one or more MCQ options (அ-ஈ).")
        if math_val.get("invalid_expressions", 0) > 0:
            issues.append(f"LaTeX validator flagged {math_val.get('invalid_expressions')} issue(s).")
        if not katex_val.get("katex_checked") or katex_val.get("errors"):
            issues.append(f"KaTeX render errors: {katex_val.get('errors')}")
        if raw_latex_leak:
            issues.append("Unwrapped raw LaTeX command detected outside $...$ delimiters.")
        q["inline_latex_expressions"] = inline_exprs
        q["math_validation"] = math_val
        q["katex_validation"] = katex_val
        q["all_4_options_present"] = all_4_opts
        q["issues"] = issues
        q["validation_status"] = "RECOVERED_PENDING_HUMAN_APPROVAL" if not issues else "NEEDS_REVIEW"
        print(
            f"  [Q{qnum}/8] {q['validation_status']:<32} | 4-opts={all_4_opts} "
            f"| LaTeX={math_val['valid_expressions']}/{math_val['total_expressions']} "
            f"| KaTeX={katex_val['rendered_ok']}/{katex_val['total']}"
        )

    data["summary"]["recovered_clean_count"] = sum(
        1 for q in questions if q["validation_status"] == "RECOVERED_PENDING_HUMAN_APPROVAL"
    )
    data["summary"]["katex_total_expressions"] = sum(q["katex_validation"]["total"] for q in questions)
    data["summary"]["katex_rendered_ok"] = sum(q["katex_validation"]["rendered_ok"] for q in questions)
    data["summary"]["katex_errors_count"] = sum(len(q["katex_validation"]["errors"]) for q in questions)
    OUTPUT_JSON.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return data


if __name__ == "__main__":
    if "--revalidate" in sys.argv and OUTPUT_JSON.exists():
        print("Re-validating all 8 recovered MCQs on doc=5093 page=164 with LaTeX & KaTeX...")
        out = revalidate_saved_recovery()
    else:
        print("Recovering all 8 MCQs on Mathematics TM doc=5093 page=164 at 300 DPI...")
        out = recover_page_164_mcqs(dpi=300)
    print("\n=== PAGE 164 RECOVERY SUMMARY ===")
    print(json.dumps(out["summary"], indent=2, ensure_ascii=False))
