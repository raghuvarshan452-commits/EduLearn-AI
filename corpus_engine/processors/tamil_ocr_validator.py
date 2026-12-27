"""
Phase 5 Priority 3: Tamil OCR Validation Runner.
- Reuses existing AutoOCRRouter (extractors/ocr_providers.py) — never duplicates OCR infrastructure.
- Evaluates Tesseract Tamil pack (`tam.traineddata`) and Gemini Vision (`GEMINI_API_KEY`) availability honestly.
- Runs the 4-sample validation protocol:
    1. One Tamil textbook page.
    2. One Tamil public examination paper page.
    3. One mixed Tamil-English page.
    4. One Tamil Mathematics page.
- Records honest results in `tamil_ocr_results`; NEVER fabricates OCR output when prerequisites are absent.
"""
from pathlib import Path
from typing import Any, Dict, List

from extractors.ocr_providers import AutoOCRRouter
from processors.database import CorpusDatabase, utc_now_iso


class TamilOCRValidator:
    """Honest Tamil OCR readiness check & 4-sample validation runner."""

    def __init__(self, db: CorpusDatabase, dataset_root: Path):
        self.db = db
        self.dataset_root = Path(dataset_root)
        self.router = AutoOCRRouter(db=db)

    def _select_validation_samples(self) -> List[Dict[str, Any]]:
        samples: List[Dict[str, Any]] = []
        with self.db.connect() as conn:
            # 1. Tamil textbook page
            tb = conn.execute(
                "SELECT doc_id, subject, medium, relative_path FROM documents "
                "WHERE LOWER(document_type) LIKE '%textbook%' AND medium = 'Tamil' AND subject = 'Tamil' LIMIT 1"
            ).fetchone()
            if tb:
                samples.append({**dict(tb), "category": "TAMIL_TEXTBOOK_SAMPLE", "page": 10, "languages": ["tam"]})

            # 2. Tamil public exam paper
            pe = conn.execute(
                "SELECT doc_id, subject, medium, relative_path FROM documents "
                "WHERE priority_tier = 1 AND LOWER(document_type) LIKE '%public%' AND subject = 'Tamil' LIMIT 1"
            ).fetchone()
            if pe:
                samples.append({**dict(pe), "category": "TAMIL_PUBLIC_EXAM_SAMPLE", "page": 1, "languages": ["tam"]})

            # 3. Mixed Tamil-English public exam paper (Science bilingual)
            mix = conn.execute(
                "SELECT doc_id, subject, medium, relative_path FROM documents "
                "WHERE priority_tier = 1 AND LOWER(document_type) LIKE '%public%' AND subject = 'Science' LIMIT 1"
            ).fetchone()
            if mix:
                samples.append({**dict(mix), "category": "MIXED_TAMIL_ENGLISH_SAMPLE", "page": 2, "languages": ["tam", "eng"]})

            # 4. Tamil Mathematics textbook page
            math_tm = conn.execute(
                "SELECT doc_id, subject, medium, relative_path FROM documents "
                "WHERE LOWER(document_type) LIKE '%textbook%' AND subject = 'Mathematics' AND medium = 'Tamil' LIMIT 1"
            ).fetchone()
            if math_tm:
                samples.append({**dict(math_tm), "category": "TAMIL_MATH_SAMPLE", "page": 10, "languages": ["tam", "eng"]})

        return samples

    def run_validation(self) -> Dict[str, Any]:
        env = self.router.environment_report()
        samples = self._select_validation_samples()
        now = utc_now_iso()
        results: List[Dict[str, Any]] = []

        for s in samples:
            pdf_path = self.dataset_root / s["relative_path"]
            if not pdf_path.exists():
                continue

            res = self.router.ocr_page(
                pdf_path=pdf_path,
                source_document=s["relative_path"],
                page_number=s["page"],
                languages=s["languages"],
                doc_id=s["doc_id"],
            )
            tamil_chars = sum(1 for c in res.text if "\u0B80" <= c <= "\u0BFF")
            status = "VALIDATED_SAMPLE" if (res.success and tamil_chars >= 20) else "OCR_REQUIRED"
            assessment = (
                f"Extracted {len(res.text)} chars ({tamil_chars} Tamil Unicode chars) via {res.engine_name}."
                if res.success
                else f"BLOCKED: {res.error}"
            )

            with self.db.connect() as conn:
                conn.execute(
                    """
                    INSERT INTO tamil_ocr_results (
                        doc_id, source_document, document_category, subject, medium,
                        page_number, provider_name, languages, status, extracted_text,
                        tamil_char_count, accuracy_assessment, error_message, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(source_document, page_number, provider_name) DO UPDATE SET
                        status = excluded.status,
                        extracted_text = excluded.extracted_text,
                        tamil_char_count = excluded.tamil_char_count,
                        accuracy_assessment = excluded.accuracy_assessment,
                        error_message = excluded.error_message,
                        created_at = excluded.created_at
                    """,
                    (
                        s["doc_id"], s["relative_path"], s["category"], s["subject"], s["medium"],
                        s["page"], res.engine_name, "+".join(s["languages"]), status, res.text,
                        tamil_chars, assessment, res.error, now,
                    ),
                )

            results.append({
                "category": s["category"],
                "source_document": s["relative_path"],
                "page": s["page"],
                "languages": s["languages"],
                "provider": res.engine_name,
                "status": status,
                "tamil_chars": tamil_chars,
                "error": res.error,
            })

        install_instructions = None
        if not env["tamil_ocr_ready"]:
            install_instructions = (
                "Option A (Offline Tesseract): Download tam.traineddata from "
                "https://github.com/tesseract-ocr/tessdata_best/raw/main/tam.traineddata "
                "and place it in C:\\Program Files\\Tesseract-OCR\\tessdata\\tam.traineddata, "
                "then verify with `tesseract --list-langs`.\n"
                "Option B (Gemini Vision): Set GEMINI_API_KEY in backend/.env and re-run Phase 5 Tamil OCR."
            )

        return {
            "environment": env,
            "tamil_ocr_ready": env["tamil_ocr_ready"],
            "samples_tested": len(results),
            "samples_passed": sum(1 for r in results if r["status"] == "VALIDATED_SAMPLE"),
            "results": results,
            "install_instructions": install_instructions,
        }
