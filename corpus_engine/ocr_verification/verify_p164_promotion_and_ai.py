"""
Verify:
  1. All 8 promoted Page 164 MCQs appear at the top of Mathematics TM Chapter 3 Book-Back Practice.
  2. AI Answer Generation (`SchoolAnswerIntelligenceService`) succeeds cleanly on promoted MCQs
     using textbook + answer-guide context as supporting sources (targeted verification, NOT bulk).
"""
import json
import sys
from pathlib import Path

_REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_REPO / "backend"))
sys.path.insert(0, str(_REPO / "corpus_engine"))

from app.core.database import SessionLocal
from app.services.school_corpus_service import SchoolCorpusService
from app.services.school_answer_intelligence_service import SchoolAnswerIntelligenceService


def main() -> None:
    res = SchoolCorpusService.get_book_back_questions(
        subject="Mathematics",
        medium="Tamil",
        chapter_id="CH_TM_23B1EAB6B1DA",
        limit=20,
    )
    p164 = [q for q in res["items"] if q.get("source_page") == 164]
    print(f"Promoted P164 MCQs returned in top-20 Chapter 3 Book-Back Practice: {len(p164)}/8")
    for q in p164:
        print(f"  - {q['question_id']} | Q{q['question_number']} | status={q['verification_status']} | opts={len(q.get('options') or [])}")

    assert len(p164) == 8, f"Expected all 8 promoted MCQs in top-20, got {len(p164)}"

    db = SessionLocal()
    try:
        sample_ids = ["BB_TM_V2_5093_P164_Q2", "BB_TM_V2_5093_P164_Q5", "BB_TM_V2_5093_P164_Q7"]
        results = []
        for qid in sample_ids:
            ans = SchoolAnswerIntelligenceService.get_or_generate_answer(
                db=db,
                question_id=qid,
                user_id=1,
            )
            results.append({
                "question_id": qid,
                "provenance": ans.get("provenance"),
                "validation_passed": ans.get("validation_passed"),
                "review_status": ans.get("review_status"),
                "source_references": ans.get("source_references"),
                "answer_preview": (ans.get("answer_text") or "")[:240],
            })
            print(f"\n[{qid}] provenance={ans.get('provenance')} valid={ans.get('validation_passed')} review={ans.get('review_status')}")
            print("  ANSWER:", (ans.get("answer_text") or "")[:260])
            print("  REFS:", ans.get("source_references"))
    finally:
        db.close()

    out_path = _REPO / "corpus_engine" / "data" / "phase5" / "tamil_pilot_30" / "recovery_5093_p164" / "ai_answer_verification.json"
    out_path.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nSaved AI answer verification results to {out_path}")


if __name__ == "__main__":
    main()
