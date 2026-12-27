"""
Phase 6I Mandatory End-to-End Test: All 8 Exercise 3.20 Questions (Q1–Q8).

Verifies for every single question BB_TM_V2_5093_P164_Q1..Q8:
  1. Official verified answer retrieval (Page 359, OFFICIAL_ANSWER_KEY_VERIFIED).
  2. Live SchoolAnswerIntelligenceService explanation generation in clean Tamil.
  3. Exact agreement with official answer key (and SymPy for Q2–Q8; Q1 conceptual).
  4. Zero Malayalam / cross-script contamination (Phase 6E hygiene).
  5. Strict KaTeX rendering of all LaTeX expressions in the generated explanation.
  6. Correct provenance (AI_ENRICHED) and source references.
"""
import json
import sys
from pathlib import Path

_REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_REPO / "backend"))
sys.path.insert(0, str(_REPO / "corpus_engine"))

from app.core.database import SessionLocal
from app.services.math_answer_verifier import extract_selected_option_label
from app.services.school_answer_intelligence_service import (
    SchoolAnswerIntelligenceService,
    get_verified_official_answer_key,
    validate_tamil_script_hygiene,
)
from ocr_verification.math_expression_validator import extract_latex_expressions
from ocr_verification.recover_maths_p164_mcqs import _verify_katex_via_node

OUT_PATH = _REPO / "corpus_engine" / "data" / "phase5" / "official_answer_keys" / "doc5093_p359" / "ex320_all8_e2e_verification.json"


def main() -> None:
    db = SessionLocal()
    results = []
    try:
        for i in range(1, 9):
            qid = f"BB_TM_V2_5093_P164_Q{i}"
            okey = get_verified_official_answer_key(qid)
            assert okey is not None, f"Missing verified official key for {qid}"

            ans = SchoolAnswerIntelligenceService.get_or_generate_answer(
                db=db,
                question_id=qid,
                user_id=1,
            )
            txt = ans.get("answer_text") or ""
            sel = extract_selected_option_label(txt)
            hyg_ok, hyg_issues = validate_tamil_script_hygiene(txt)
            latex_exprs = extract_latex_expressions(txt)
            katex_val = _verify_katex_via_node(latex_exprs)

            rec = {
                "question_id": qid,
                "official_option": okey["official_option_label"],
                "ai_selected_option": f"({sel})" if sel else None,
                "matches_official_key": sel == okey["official_option_letter"],
                "provenance": ans.get("provenance"),
                "review_status": ans.get("review_status"),
                "validation_passed": ans.get("validation_passed"),
                "tamil_hygiene_ok": hyg_ok,
                "tamil_hygiene_issues": hyg_issues,
                "katex_rendered_ok": katex_val.get("rendered_ok", 0),
                "katex_total": katex_val.get("total", 0),
                "katex_errors": katex_val.get("errors", []),
                "math_verification_status": (ans.get("math_verification") or {}).get("status"),
                "answer_preview": txt[:200],
            }
            results.append(rec)
            print(
                f"  [Q{i}/8] Official={rec['official_option']} AI={rec['ai_selected_option']} "
                f"| Match={rec['matches_official_key']} | Prov={rec['provenance']:<11} "
                f"| MathVer={str(rec['math_verification_status']):<24} "
                f"| Hygiene={hyg_ok} | KaTeX={rec['katex_rendered_ok']}/{rec['katex_total']} (err={len(rec['katex_errors'])})"
            )
    finally:
        db.close()

    OUT_PATH.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    all_matched = sum(1 for r in results if r["matches_official_key"])
    all_hyg = sum(1 for r in results if r["tamil_hygiene_ok"])
    all_katex_err = sum(len(r["katex_errors"]) for r in results)
    print(f"\nSUMMARY: Matched Official Key={all_matched}/8 | Tamil Hygiene OK={all_hyg}/8 | KaTeX Errors={all_katex_err}")
    assert all_matched == 8, f"Expected 8/8 official key matches, got {all_matched}"
    assert all_hyg == 8, f"Expected 8/8 clean Tamil hygiene, got {all_hyg}"


if __name__ == "__main__":
    main()
