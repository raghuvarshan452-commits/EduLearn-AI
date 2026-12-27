"""
Structured JSONL and CSV exporters for the TN Class 10 Corpus Engine.
"""
import csv
import json
from pathlib import Path
from typing import Dict

from config.settings import ensure_output_dirs
from processors.database import CorpusDatabase

QUESTION_JSON_FIELDS = [
    "question_id", "question_text", "subject", "medium", "chapter", "topic",
    "question_number", "marks", "question_type", "academic_year", "exam_year",
    "exam_type", "syllabus_scope", "source_document", "source_page",
    "extraction_method", "confidence", "verification_status",
]


def export_all(db: CorpusDatabase, data_dir: Path) -> Dict[str, str]:
    dirs = ensure_output_dirs(data_dir)
    outputs: Dict[str, str] = {}

    with db.connect() as conn:
        # 1. Documents inventory CSV
        docs = [dict(r) for r in conn.execute("SELECT * FROM documents ORDER BY priority_tier ASC, doc_id ASC").fetchall()]
        inv_csv = dirs["inventory"] / "documents_inventory.csv"
        if docs:
            with open(inv_csv, "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=list(docs[0].keys()))
                w.writeheader()
                w.writerows(docs)
        else:
            inv_csv.write_text("", encoding="utf-8")
        outputs["inventory_csv"] = str(inv_csv)

        # 2. Questions JSONL & CSV
        questions = [dict(r) for r in conn.execute("SELECT * FROM questions ORDER BY doc_id ASC, source_page ASC, question_id ASC").fetchall()]
        q_jsonl = dirs["questions"] / "questions.jsonl"
        q_csv = dirs["questions"] / "questions.csv"
        with open(q_jsonl, "w", encoding="utf-8") as jf:
            for q in questions:
                rec = {k: q.get(k) for k in QUESTION_JSON_FIELDS}
                jf.write(json.dumps(rec, ensure_ascii=False) + "\n")
        with open(q_csv, "w", newline="", encoding="utf-8") as cf:
            w = csv.DictWriter(cf, fieldnames=QUESTION_JSON_FIELDS)
            w.writeheader()
            for q in questions:
                w.writerow({k: q.get(k) for k in QUESTION_JSON_FIELDS})
        outputs["questions_jsonl"] = str(q_jsonl)
        outputs["questions_csv"] = str(q_csv)

        # 3. Answers JSONL
        answers = [dict(r) for r in conn.execute("SELECT * FROM answers ORDER BY doc_id ASC, source_page ASC").fetchall()]
        a_jsonl = dirs["answers"] / "answers.jsonl"
        with open(a_jsonl, "w", encoding="utf-8") as af:
            for a in answers:
                af.write(json.dumps(a, ensure_ascii=False) + "\n")
        outputs["answers_jsonl"] = str(a_jsonl)

    return outputs
