"""
Small Cross-Subject Tamil OCR Pilot (4 Unseen Pages — 1 per Subject:
Mathematics TM, Science TM, Social Science TM, Tamil).

Strictly disjoint from BOTH the 20-page ground-truth benchmark AND the 30-page pilot.
Validates the hardened pipeline end-to-end:
  - Fixed LaTeX JSON escape handling (\right, \frac, \text, \theta, etc.)
  - Fixed TamilMCQExtractor (skips $...$ math spans, strictly uses அ/ஆ/இ/ஈ)
  - Real Node KaTeX rendering verification (throwOnError: true)
  - Centralized OCRArtifactCleaner

Safeguards:
  - Does NOT start bulk OCR or bulk AI answer generation.
  - Does NOT write to `book_back_questions`, original PDFs, or immutable ground-truth backups.
"""
import json
import os
import sqlite3
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

_CORPUS_ROOT = Path(__file__).resolve().parents[1]
_REPO_ROOT = _CORPUS_ROOT.parent
if str(_CORPUS_ROOT) not in sys.path:
    sys.path.insert(0, str(_CORPUS_ROOT))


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

from extractors.ocr_providers import GeminiVisionOCREngine
from ocr_cleaning.ocr_artifact_cleaner import clean_academic_text
from ocr_verification.layout_region_extractor import detect_page_layout, extract_page_by_regions
from ocr_verification.math_expression_validator import extract_latex_expressions, validate_page_math_expressions
from ocr_verification.math_ocr_engine import MathematicalOCREngine
from ocr_verification.multi_engine_verifier import compute_cer_wer
from ocr_verification.recover_maths_p164_mcqs import _verify_katex_via_node
from ocr_verification.run_30_page_pilot import GROUND_TRUTH_20_PAGES, _resolve_pdf_path
from ocr_verification.tamil_mcq_extractor import TamilMCQExtractor

DB_PATH = _CORPUS_ROOT / "data" / "database" / "tn_class10_corpus.db"
PILOT_30_PATH = _CORPUS_ROOT / "data" / "phase5" / "tamil_pilot_30" / "pilot_30_results.json"
OUT_DIR = _CORPUS_ROOT / "data" / "phase5" / "small_pilot_v2"
CROPS_DIR = OUT_DIR / "crops"
OUT_JSON = OUT_DIR / "small_pilot_4pages.json"


def _already_used_pages() -> Set[Tuple[int, int]]:
    used = set(GROUND_TRUTH_20_PAGES)
    if PILOT_30_PATH.exists():
        d = json.loads(PILOT_30_PATH.read_text(encoding="utf-8"))
        for p in d.get("pages", []):
            used.add((int(p["doc_id"]), int(p["page_number"])))
    return used


def run_small_pilot() -> Dict[str, Any]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    CROPS_DIR.mkdir(parents=True, exist_ok=True)
    used = _already_used_pages()

    conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row

    # Select 1 rich unseen exercise/MCQ page per subject
    targets = [
        (5093, "Mathematics"),
        (5094, "Science"),
        (5095, "Social Science"),
        (5097, "Tamil"),
    ]

    math_engine = MathematicalOCREngine(dpi=280)
    gemini_engine = GeminiVisionOCREngine()
    pages_out: List[Dict[str, Any]] = []

    for doc_id, subj in targets:
        doc_row = conn.execute(
            "SELECT doc_id, relative_path, file_name FROM documents WHERE doc_id = ?", (doc_id,)
        ).fetchone()
        pdf_path = _resolve_pdf_path(doc_row["relative_path"], doc_row["file_name"])
        chapters = conn.execute(
            "SELECT chapter_id, chapter_number, chapter_title, pdf_start_page, pdf_end_page FROM textbook_chapters WHERE doc_id = ?",
            (doc_id,),
        ).fetchall()

        cand_rows = conn.execute(
            """
            SELECT page_number, cleaned_text, raw_text, tamil_char_count
            FROM tamil_ocr_pages
            WHERE doc_id = ? AND tamil_char_count >= 180
              AND (cleaned_text LIKE '%சரியான%' OR cleaned_text LIKE '%பலவுள்%' OR cleaned_text LIKE '%பயிற்சி%' OR cleaned_text LIKE '%மதிப்பீடு%')
            ORDER BY page_number ASC
            """,
            (doc_id,),
        ).fetchall()

        chosen = None
        chosen_ch = None
        for row in cand_rows:
            pno = int(row["page_number"])
            if (doc_id, pno) in used:
                continue
            for ch in chapters:
                if ch["pdf_start_page"] and ch["pdf_end_page"] and int(ch["pdf_start_page"]) <= pno <= int(ch["pdf_end_page"]):
                    chosen = row
                    chosen_ch = ch
                    break
            if chosen:
                break

        assert chosen is not None, f"No unseen candidate page found for {subj} (doc={doc_id})"
        pno = int(chosen["page_number"])
        t0 = time.time()
        layout = detect_page_layout(pdf_path, pno)

        if subj in ("Mathematics", "Science"):
            mres = math_engine.extract_math_page(
                pdf_path=pdf_path,
                source_document=doc_row["file_name"],
                page_number=pno,
                crop_dir=CROPS_DIR,
                review_id_prefix=f"sp2_{doc_id}_p{pno}",
            )
            raw_gem = mres.reconstructed_text
            math_struct = mres.math_expressions
            diag_labels = mres.diagram_labels
        else:
            lres = extract_page_by_regions(
                pdf_path=pdf_path,
                page_number_1based=pno,
                engine=gemini_engine,
                languages=["tam", "eng"],
                dpi=220,
            )
            raw_gem = lres.reconstructed_text
            math_struct = []
            diag_labels = []

        cleaned = clean_academic_text(raw_gem, source_document=doc_row["file_name"], source_page=pno, subject=subj).cleaned_text
        inline_latex = extract_latex_expressions(cleaned)
        math_val = validate_page_math_expressions(cleaned, math_struct)
        katex_val = _verify_katex_via_node(inline_latex)
        mcqs = TamilMCQExtractor.extract_mcqs_from_text(
            cleaned, source_document=doc_row["file_name"], source_page=pno, subject=subj
        )
        complete_4opt = sum(1 for m in mcqs if m.validation_status != "NEEDS_REVIEW")
        tess_txt = chosen["cleaned_text"] or chosen["raw_text"] or ""
        cer_dis, wer_dis = compute_cer_wer(tess_txt, cleaned) if (tess_txt and cleaned) else (1.0, 1.0)
        elapsed = round(time.time() - t0, 2)

        rec = {
            "doc_id": doc_id,
            "subject": subj,
            "page_number": pno,
            "chapter_number": chosen_ch["chapter_number"],
            "chapter_title": chosen_ch["chapter_title"],
            "layout_type": layout.layout_type,
            "elapsed_seconds": elapsed,
            "mcqs_extracted": len(mcqs),
            "mcqs_complete_4opt": complete_4opt,
            "inline_latex_count": len(inline_latex),
            "latex_invalid_count": math_val.get("invalid_expressions", 0),
            "katex_rendered_ok": katex_val.get("rendered_ok", 0),
            "katex_errors_count": len(katex_val.get("errors", [])),
            "diagram_labels_count": len(diag_labels),
            "cross_engine_cer_disagreement": round(float(cer_dis), 4),
            "human_approved": False,
        }
        pages_out.append(rec)
        print(
            f"  [{subj:<14}] doc={doc_id} p={pno:<3} Ch.{chosen_ch['chapter_number']} "
            f"| {layout.layout_type:<13} | MCQs={complete_4opt}/{len(mcqs)} "
            f"| KaTeX={rec['katex_rendered_ok']}/{rec['inline_latex_count']} (err={rec['katex_errors_count']}) | {elapsed}s"
        )

    conn.close()
    payload = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "disjoint_from_gt20_and_pilot30": True,
        "pages": pages_out,
    }
    OUT_JSON.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return payload


if __name__ == "__main__":
    print("Running hardened 4-page cross-subject Tamil OCR pilot (1 unseen page per subject)...")
    run_small_pilot()
