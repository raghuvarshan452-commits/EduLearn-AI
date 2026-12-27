# PHASE 2 — TAMIL NADU CLASS 10 TEXTBOOK INTELLIGENCE REPORT

**Date:** 2026-12-10  
**Corpus Engine Directory:** `C:\Users\raghu\.gemini\antigravity\scratch\edufusion_ai\corpus_engine\`  
**Corpus Database (Backed Up Before Extension):** `corpus_engine/data/database/tn_class10_corpus.db`  
**Phase 1 DB Backup:** `C:\Users\raghu\.gemini\antigravity\brain\dcbf8b02-b835-43c7-87f5-af90e817fe02\scratch\tn_class10_corpus_phase1_backup.db`  
**Source Dataset (Read-Only, Untouched):** `C:\Users\raghu\Downloads\10th` (`5,102` PDFs)  
**Student DB (`backend/edufusion.db`):** Untouched (`4,263,936` bytes)

---

## 1. Executive Summary

Phase 2 extended the existing independent `corpus_engine/` with:
1. **Shared Textbook Intelligence & Question Bank Schema** (`textbook_chapters`, `textbook_topics`, `book_back_questions`, `cross_medium_links`, `ocr_cache`) added non-destructively to `tn_class10_corpus.db`.
2. **OCR Provider Abstraction (`extractors/ocr_providers.py`)** supporting `GeminiVisionOCREngine` (reusing `google.genai` + `AI_MODEL=gemini-2.5-flash` with rate-limit retry & SQLite caching) and `TesseractLocalOCREngine` (local Tesseract v5.5.0 CLI on 250-DPI PyMuPDF renders with language-pack verification).
3. **4-Page Representative OCR Sample Verification** (`corpus_engine/data/reports/ocr_verification_report.md`).
4. **Canonical Chapter, Topic & Book-Back Question Extraction (`processors/textbook_parser.py`)** yielding **65 canonical chapters**, **75 TOC topics**, and **2,363 source-page-traceable book-back questions** across all 4 English-medium Samacheer Kalvi Class 10 textbooks.
5. **Answer Guide Inspection & Exact/Semantic Matching Engine (`processors/guide_matcher.py`)** verifying PyMuPDF readability across **all 8 Answer Guides** (including the 2 Sura guides that previously crashed `pypdf`!) and enforcing strict `ANSWER_GUIDE` provenance.
6. **Cross-Medium Linker (`processors/cross_medium_linker.py`)** enforcing verified-only English ↔ Tamil linking (0 fabricated links while Tamil textbooks await Tamil OCR).
7. **Automated Verification Suite (`tests/test_phase2_textbook_intelligence.py`)**: **16 / 16 tests (Phase 1 + Phase 2) PASSED in 9.73s.**

---

## 2. Actual Coverage by Subject and Medium (Honest Verified Counts)

| Subject | Medium | Textbook Edition | Extraction Status | Chapters Extracted | Topics Extracted | Book-Back Questions | Answers Linked | Notes / Blockers |
|---|---|---|---|---:|---:|---:|---:|---|
| **English** | English | First Ed 2019; Rev 2020–2023; Reprint 2021, 2024 | `AUTO_EXTRACTED` | **7 / 7** | **21** | **154** | 0 (`PENDING`) | Prose, Poem, Supplementary units & exercises extracted. |
| **Mathematics** | English | First Ed 2019; Rev 2020–2023; Reprint 2024 | `AUTO_EXTRACTED` / `NEEDS_REVIEW` | **8 / 8** | **54** | **943** | 0 (`PENDING`) | Flagged `NEEDS_REVIEW` for custom math symbol font verification on formula pages. |
| **Science** | English | First Ed 2019; Rev 2020–2023; Reprint 2021, 2024 | `AUTO_EXTRACTED` | **23 / 23** | 0 *(chapter-level TOC only)* | **882** | 0 (`PENDING`) | Covers Physics (1–6), Chemistry (7–11), Biology (12–23). |
| **Social Science** | English | First Ed 2019; Rev 2020–2023; Reprint 2021, 2024 | `AUTO_EXTRACTED` | **27 / 27** | 0 *(chapter-level TOC only)* | **384** | 0 (`PENDING`) | Covers History (1–10), Geography (1–7), Civics (1–5), Economics (1–5). |
| **Tamil** | Tamil | First Ed 2019; Revised 2020–2025 | `OCR_REQUIRED` | **0** | **0** | **0** | 0 | Adobe InDesign Tamil glyph-order corruption; blocked on Tamil OCR (`tam.traineddata` or `GEMINI_API_KEY`). |
| **Mathematics** | Tamil | First Ed 2019; Rev 2020–2023; Reprint 2024 | `OCR_REQUIRED` | **0** | **0** | **0** | 0 | Adobe InDesign Tamil glyph-order corruption; blocked on Tamil OCR. |
| **Science** | Tamil | First Ed 2019; Rev 2020–2023; Reprint 2021, 2024 | `OCR_REQUIRED` | **0** | **0** | **0** | 0 | Adobe InDesign Tamil glyph-order corruption; blocked on Tamil OCR. |
| **Social Science** | Tamil | First Ed 2019; Rev 2020–2023; Reprint 2021, 2024 | `OCR_REQUIRED` | **0** | **0** | **0** | 0 | Adobe InDesign Tamil glyph-order corruption; blocked on Tamil OCR. |
| **TOTAL** | — | — | — | **65** | **75** | **2,363** | **0** | **Zero fabricated chapters, answers, or cross-medium links.** |

---

## 3. OCR Environment & 4-Page Sample Verification Results

Full report: [ocr_verification_report.md](file:///c:/Users/raghu/.gemini/antigravity/scratch/edufusion_ai/corpus_engine/data/reports/ocr_verification_report.md)

- **Gemini Vision (`google.genai`):** SDK installed; `GEMINI_API_KEY` **not configured** in local environment.
- **Local Tesseract CLI (`v5.5.0`):** Installed at `C:\Program Files\Tesseract-OCR\tesseract.exe` with **`eng` + `osd` installed**, and **`tam` NOT installed**.

| Representative Sample | Page | Engine | Success | Extracted Chars | Token Recall vs Digital Ref | Status | Assessment |
|---|---:|---|---|---:|---:|---|---|
| 1. Tamil Textbook (`Class 10 Tamil Full Textbook 2025-2026`) | p.16 | `ocr_unavailable` | False | 0 | N/A | `OCR_REQUIRED` | Honest gate: requires `tam.traineddata` or `GEMINI_API_KEY`. |
| 2. Tamil Public Exam (`10th-part-i-tamil-public-exam-mar-2023`) | p.2 | `ocr_unavailable` | False | 0 | N/A | `OCR_REQUIRED` | Honest gate: requires `tam.traineddata` or `GEMINI_API_KEY`. |
| 3. Mixed Tamil–English Public Exam (`10th-a-science-public-exam-mar-2024`) | p.2 | `tesseract_local (eng)` | True | 1,086 | **85.1%** | `NEEDS_REVIEW` | English questions accurately recovered; Tamil lines garbled under `eng`-only pack (needs `tam+eng` or Gemini Vision). |
| 4. English Mathematics Equations (`10th_Mathametics English Medium_Text.pdf`) | p.16 | `tesseract_local (eng)` | True | 2,413 | **88.9%** | `NEEDS_REVIEW` | Prose & subscripts mostly recovered (`A1..A5` partially degraded to `A,`); complex equations require Gemini Vision for high fidelity. |

---

## 4. Answer Guide PyMuPDF Inspection (All 8 Guides)

Full JSON: [guide_inspection.json](file:///c:/Users/raghu/.gemini/antigravity/scratch/edufusion_ai/corpus_engine/data/textbooks/guide_inspection.json)

- **PyMuPDF Readability:** **8 / 8 (100%)** opened cleanly with **0 decompression errors** (resolving the `pypdf` decompression-limit crashes on `10th Science Sura Guide EM - 520 Pages` and `10th Maths Sura Guide TM - 320 Pages`).
- **Key Discovery (Watermark Stripping via PyMuPDF):**
  - **4 English Guides (`Way to Success English` 164p, `Sura Maths EM` 280p, `Sura Science EM` 520p, `Sura Social Science EM` 384p):** After stripping `tamilaruvi.in` / `t.me/tamilaruviweb` watermarks, PyMuPDF detected **real underlying digital English text** (`DIGITAL_TEXT`)! Ready for structured Q&A extraction + exact/semantic matching against our 2,363 book-back questions.
  - **3 Tamil Guides (`Sura Maths TM` 320p, `Sura Science TM` 304p, `Surya Social TM` 399p):** `DIGITAL_LEGACY_BAMINI_TAMIL` (require Bamini-to-Unicode converter or Tamil OCR).
  - **1 Tamil Guide (`10th Tamil Complete Full Guide` 450p):** `SCANNED_WATERMARK_OVERLAY` (`OCR_REQUIRED`).

---

## 5. Exports & Database Artifacts Produced

- **SQLite Corpus DB:** `corpus_engine/data/database/tn_class10_corpus.db` (Phase 1 `5,102` docs & `603` Public Exam questions preserved intact + Phase 2 `65` chapters, `75` topics, `2,363` book-back questions, `ocr_cache`).
- **Chapters:** [chapters.jsonl](file:///c:/Users/raghu/.gemini/antigravity/scratch/edufusion_ai/corpus_engine/data/textbooks/chapters.jsonl), [chapters.csv](file:///c:/Users/raghu/.gemini/antigravity/scratch/edufusion_ai/corpus_engine/data/textbooks/chapters.csv)
- **Topics:** [topics.jsonl](file:///c:/Users/raghu/.gemini/antigravity/scratch/edufusion_ai/corpus_engine/data/textbooks/topics.jsonl)
- **Book-Back Question Bank:** [book_back_questions.jsonl](file:///c:/Users/raghu/.gemini/antigravity/scratch/edufusion_ai/corpus_engine/data/textbooks/book_back_questions.jsonl), [book_back_questions.csv](file:///c:/Users/raghu/.gemini/antigravity/scratch/edufusion_ai/corpus_engine/data/textbooks/book_back_questions.csv)
- **Answer Guide Inspection:** [guide_inspection.json](file:///c:/Users/raghu/.gemini/antigravity/scratch/edufusion_ai/corpus_engine/data/textbooks/guide_inspection.json)
- **OCR Sample Verification:** [ocr_verification_report.md](file:///c:/Users/raghu/.gemini/antigravity/scratch/edufusion_ai/corpus_engine/data/reports/ocr_verification_report.md)

---

## 6. Incomplete Coverage & Prerequisites Before Phase 3

1. **Tamil OCR Unlock (Required for 4 Tamil Textbooks + Tamil Guides + Tamil Public Exams):** Either install `tam.traineddata` into `C:\Program Files\Tesseract-OCR\tessdata\` (offline local Tamil OCR) OR set `GEMINI_API_KEY` in the environment (Gemini Vision OCR). Once enabled, re-run `--ocr-sample` and batch-OCR the 4 Tamil textbooks, then run `link_cross_medium_chapters()`.
2. **Full Answer-Guide Q&A Extraction (English Sura / Way to Success Guides):** Now that PyMuPDF proved all 4 English guides contain extractable digital text after watermark stripping, parse their Q&A pairs and run `match_guide_answers_to_book_back()` to populate `ANSWER_GUIDE`-provenance answers for the 2,363 English book-back questions.
3. **Human Verification & Sub-Topic Enrichment:** Spot-check `NEEDS_REVIEW` items (especially Mathematics EM symbol formulas and English comprehension/grammar question splits) and extract in-chapter sub-headings for Science EM and Social Science EM.
4. **Remaining 5,073 Exam Papers:** Intentionally untouched during Phase 2; ready for Phase 3 once approved.
