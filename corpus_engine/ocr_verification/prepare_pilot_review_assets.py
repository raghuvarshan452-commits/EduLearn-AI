"""
Render original full-page PDF images (read-only) for all 30 controlled pilot pages
into `corpus_engine/data/phase5/tamil_pilot_30/pages/` for human side-by-side review.

Never modifies original PDFs or `pilot_30_results.json`.
"""
import json
import sqlite3
from pathlib import Path
import pymupdf as fitz

CORPUS_ROOT = Path(__file__).resolve().parents[1]
DB_PATH = CORPUS_ROOT / "data" / "database" / "tn_class10_corpus.db"
PDF_BASE_DIR = Path(r"C:\Users\raghu\Downloads\10th")
PILOT_DIR = CORPUS_ROOT / "data" / "phase5" / "tamil_pilot_30"
PAGES_IMG_DIR = PILOT_DIR / "pages"
RESULTS_PATH = PILOT_DIR / "pilot_30_results.json"


def _resolve_pdf(relative_path: str, file_name: str) -> Path:
    for c in (PDF_BASE_DIR / relative_path, PDF_BASE_DIR / file_name):
        if c.exists():
            return c
    for m in PDF_BASE_DIR.rglob(file_name):
        return m
    raise FileNotFoundError(f"PDF not found: {file_name}")


def render_all_pilot_page_images(dpi: int = 200) -> int:
    PAGES_IMG_DIR.mkdir(parents=True, exist_ok=True)
    data = json.loads(RESULTS_PATH.read_text(encoding="utf-8"))
    pages = data.get("pages", [])

    conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    doc_paths = {}
    for row in conn.execute("SELECT doc_id, relative_path, file_name FROM documents WHERE doc_id IN (5093,5094,5095,5097)"):
        doc_paths[int(row["doc_id"])] = _resolve_pdf(row["relative_path"], row["file_name"])
    conn.close()

    rendered = 0
    by_doc = {}
    for p in pages:
        by_doc.setdefault(int(p["doc_id"]), []).append(int(p["page_number"]))

    for doc_id, pnos in by_doc.items():
        pdf_path = doc_paths[doc_id]
        with fitz.open(str(pdf_path)) as doc:
            for pno in pnos:
                out_png = PAGES_IMG_DIR / f"pilot_{doc_id}_p{pno:03d}.png"
                if not out_png.exists():
                    pix = doc[pno - 1].get_pixmap(dpi=dpi)
                    pix.save(str(out_png))
                rendered += 1

    print(f"Verified/rendered {rendered} original PDF page PNGs in {PAGES_IMG_DIR}")

    # Inspect Maths doc=5093 p=40 Q6 for Phase 3 Special Review
    p40 = next((p for p in pages if int(p["doc_id"]) == 5093 and int(p["page_number"]) == 40), None)
    if p40:
        print("\n=== SPECIAL REVIEW: Maths doc=5093 p=40 ===")
        for m in p40.get("extracted_mcqs", []):
            if str(m.get("question_number")) in ("5", "6", "7"):
                print(json.dumps(m, indent=2, ensure_ascii=False))
    return rendered


if __name__ == "__main__":
    render_all_pilot_page_images()
