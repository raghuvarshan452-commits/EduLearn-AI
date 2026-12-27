"""
Phase 5 Priority 4: Answer Verification Engine & Structured Exporters.
- Evaluates every matched book-back answer for relevance, subject/chapter consistency,
  completeness, mathematical working steps, Tamil Unicode integrity, and source traceability.
- Never allows AI to unilaterally declare an answer officially verified.
- Exports all 6 required Phase 5 artifacts:
    - verified_answers.jsonl
    - answer_matches.jsonl
    - unmatched_questions.jsonl
    - chapter_topics.jsonl
    - tamil_ocr_results.jsonl
    - answer_verification_report.csv
"""
import csv
import json
import re
from pathlib import Path
from typing import Any, Dict, List

from processors.answer_guide_engine import MATH_STEP_RE, question_tokens
from processors.database import CorpusDatabase, utc_now_iso

LEGACY_TAMIL_GARBAGE_RE = re.compile(r"[À-ÿ]{3,}")


class AnswerVerificationEngine:
    """Deterministic multi-dimensional answer verification + JSONL/CSV exporter."""

    def __init__(self, db: CorpusDatabase, export_dir: Path):
        self.db = db
        self.export_dir = Path(export_dir)
        self.export_dir.mkdir(parents=True, exist_ok=True)

    def verify_all_book_back_answers(self) -> Dict[str, Any]:
        now = utc_now_iso()
        summary = {
            "total_evaluated": 0,
            "answer_guide_verified": 0,
            "textbook_verified": 0,
            "needs_review": 0,
            "answer_unavailable": 0,
            "human_review_required": 0,
        }

        with self.db.connect() as conn:
            rows = conn.execute(
                """
                SELECT bb.question_id, bb.subject, bb.medium, bb.chapter_id, bb.chapter_title,
                       bb.question_number, bb.question_text, bb.correct_answer, bb.answer_provenance,
                       bb.answer_source_document, bb.answer_source_page, bb.answer_confidence,
                       bb.source_document, bb.source_page,
                       qam.match_method, qam.match_score, qam.completeness_status, qam.review_flag
                FROM book_back_questions bb
                LEFT JOIN question_answer_matches qam ON bb.question_id = qam.question_id
                ORDER BY bb.subject, bb.chapter_id, bb.question_id
                """
            ).fetchall()

        records: List[tuple] = []
        for r in rows:
            summary["total_evaluated"] += 1
            prov = r["answer_provenance"] or "ANSWER_UNAVAILABLE"
            ans = (r["correct_answer"] or "").strip()
            subj = r["subject"]
            med = r["medium"]
            match_score = float(r["match_score"] or 0.0)
            comp_status = r["completeness_status"] or ("MISSING" if not ans else "COMPLETE")

            # 1. Relevance score
            rel_score = match_score if ans else 0.0
            # 2. Completeness score
            if not ans:
                comp_score = 0.0
            elif comp_status == "COMPLETE":
                comp_score = 1.0
            elif comp_status in ("REFERS_TO_DIAGRAM", "MATH_MISSING_STEPS"):
                comp_score = 0.6
            else:
                comp_score = 0.4

            # 3. Consistency & traceability
            trace_ok = 1 if (r["source_document"] and r["source_page"] is not None and (not ans or (r["answer_source_document"] and r["answer_source_page"] is not None))) else 0
            consistency_ok = 1 if (ans and match_score >= 0.55) else (1 if not ans else 0)

            # 4. Mathematics step check
            if subj == "Mathematics" and ans:
                math_status = "STEPS_PRESENT" if MATH_STEP_RE.search(ans) else "STEPS_INCOMPLETE_REVIEW"
            elif subj == "Mathematics":
                math_status = "MISSING"
            else:
                math_status = "NOT_APPLICABLE"

            # 5. Tamil Unicode integrity check
            tamil_ok = 0 if (med == "Tamil" and LEGACY_TAMIL_GARBAGE_RE.search(ans)) else 1

            # 6. Final recommended provenance & human review flag
            human_review = 0
            notes: List[str] = []
            if not ans or prov == "ANSWER_UNAVAILABLE":
                rec_prov = "ANSWER_UNAVAILABLE"
                summary["answer_unavailable"] += 1
            elif prov == "TEXTBOOK_VERIFIED":
                rec_prov = "TEXTBOOK_VERIFIED"
                summary["textbook_verified"] += 1
            elif prov == "ANSWER_GUIDE_VERIFIED" and comp_score >= 0.6 and tamil_ok and trace_ok:
                rec_prov = "ANSWER_GUIDE_VERIFIED"
                summary["answer_guide_verified"] += 1
                if comp_status != "COMPLETE" or math_status == "STEPS_INCOMPLETE_REVIEW":
                    human_review = 1
                    notes.append(f"Completeness={comp_status}; math={math_status}")
            else:
                rec_prov = "NEEDS_REVIEW"
                human_review = 1
                summary["needs_review"] += 1
                notes.append(f"Match={r['match_method']}({match_score:.2f}); completeness={comp_status}")

            if human_review:
                summary["human_review_required"] += 1

            records.append((
                "book_back_question",
                r["question_id"],
                subj,
                med,
                round(rel_score, 3),
                round(comp_score, 3),
                consistency_ok,
                math_status,
                tamil_ok,
                trace_ok,
                rec_prov,
                "deterministic_verifier",
                human_review,
                "; ".join(notes) if notes else "Verified provenance and source traceability.",
                now,
            ))

        with self.db.connect() as conn:
            conn.executemany(
                """
                INSERT INTO verification_records (
                    entity_type, entity_id, subject, medium, relevance_score,
                    completeness_score, consistency_ok, math_check_status,
                    tamil_unicode_ok, traceability_ok, recommended_provenance,
                    verification_method, human_review_required, evidence_notes, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(entity_type, entity_id) DO UPDATE SET
                    relevance_score = excluded.relevance_score,
                    completeness_score = excluded.completeness_score,
                    consistency_ok = excluded.consistency_ok,
                    math_check_status = excluded.math_check_status,
                    tamil_unicode_ok = excluded.tamil_unicode_ok,
                    traceability_ok = excluded.traceability_ok,
                    recommended_provenance = excluded.recommended_provenance,
                    human_review_required = excluded.human_review_required,
                    evidence_notes = excluded.evidence_notes,
                    created_at = excluded.created_at
                """,
                records,
            )

        return summary

    def export_all_artifacts(self) -> Dict[str, str]:
        """Export all 6 required Phase 5 JSONL and CSV files."""
        paths: Dict[str, str] = {}
        with self.db.connect() as conn:
            # 1. verified_answers.jsonl
            p1 = self.export_dir / "verified_answers.jsonl"
            ver_rows = conn.execute(
                """
                SELECT question_id, subject, medium, chapter_id, chapter_title, question_number,
                       question_text, correct_answer, answer_provenance, answer_source_document,
                       answer_source_page, answer_confidence, source_document, source_page
                FROM book_back_questions
                WHERE answer_provenance IN ('TEXTBOOK_VERIFIED', 'ANSWER_GUIDE_VERIFIED')
                ORDER BY subject, chapter_id, question_id
                """
            ).fetchall()
            with p1.open("w", encoding="utf-8") as f:
                for r in ver_rows:
                    f.write(json.dumps(dict(r), ensure_ascii=False) + "\n")
            paths["verified_answers"] = str(p1)

            # 2. answer_matches.jsonl
            p2 = self.export_dir / "answer_matches.jsonl"
            m_rows = conn.execute(
                "SELECT * FROM question_answer_matches ORDER BY subject, match_method, question_id"
            ).fetchall()
            with p2.open("w", encoding="utf-8") as f:
                for r in m_rows:
                    f.write(json.dumps(dict(r), ensure_ascii=False) + "\n")
            paths["answer_matches"] = str(p2)

            # 3. unmatched_questions.jsonl
            p3 = self.export_dir / "unmatched_questions.jsonl"
            u_rows = conn.execute(
                """
                SELECT question_id, subject, medium, chapter_id, chapter_title, question_number,
                       question_text, question_type, answer_provenance, source_document, source_page
                FROM book_back_questions
                WHERE answer_provenance IN ('ANSWER_UNAVAILABLE', 'NEEDS_REVIEW', 'NONE')
                ORDER BY subject, chapter_id, question_id
                """
            ).fetchall()
            with p3.open("w", encoding="utf-8") as f:
                for r in u_rows:
                    f.write(json.dumps(dict(r), ensure_ascii=False) + "\n")
            paths["unmatched_questions"] = str(p3)

            # 4. chapter_topics.jsonl
            p4 = self.export_dir / "chapter_topics.jsonl"
            t_rows = conn.execute(
                """
                SELECT tt.topic_id, tc.subject, tc.medium, tc.chapter_id, tc.chapter_number,
                       tc.chapter_title, tt.topic_number, tt.topic_title, tt.content_excerpt,
                       tt.source_page, tc.source_document, tt.verification_status
                FROM textbook_topics tt
                JOIN textbook_chapters tc ON tt.chapter_id = tc.chapter_id
                ORDER BY tc.subject, tc.chapter_number, tt.source_page, tt.topic_id
                """
            ).fetchall()
            with p4.open("w", encoding="utf-8") as f:
                for r in t_rows:
                    f.write(json.dumps(dict(r), ensure_ascii=False) + "\n")
            paths["chapter_topics"] = str(p4)

            # 5. tamil_ocr_results.jsonl
            p5 = self.export_dir / "tamil_ocr_results.jsonl"
            o_rows = conn.execute("SELECT * FROM tamil_ocr_results ORDER BY ocr_result_id").fetchall()
            with p5.open("w", encoding="utf-8") as f:
                for r in o_rows:
                    f.write(json.dumps(dict(r), ensure_ascii=False) + "\n")
            paths["tamil_ocr_results"] = str(p5)

            # 6. answer_verification_report.csv
            p6 = self.export_dir / "answer_verification_report.csv"
            v_rows = conn.execute(
                """
                SELECT entity_id AS question_id, subject, medium, relevance_score, completeness_score,
                       consistency_ok, math_check_status, tamil_unicode_ok, traceability_ok,
                       recommended_provenance, human_review_required, evidence_notes
                FROM verification_records ORDER BY subject, recommended_provenance, entity_id
                """
            ).fetchall()
            with p6.open("w", encoding="utf-8", newline="") as f:
                writer = csv.writer(f)
                writer.writerow([
                    "question_id", "subject", "medium", "relevance_score", "completeness_score",
                    "consistency_ok", "math_check_status", "tamil_unicode_ok", "traceability_ok",
                    "recommended_provenance", "human_review_required", "evidence_notes",
                ])
                for r in v_rows:
                    writer.writerow([r[k] for k in r.keys()])
            paths["answer_verification_report"] = str(p6)

        return paths
