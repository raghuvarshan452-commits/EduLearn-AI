# PHASE 1 — TAMIL NADU CLASS 10 CORPUS PROCESSING REPORT

**Date:** 2026-12-10  
**Corpus Engine Directory:** `C:\Users\raghu\.gemini\antigravity\scratch\edufusion_ai\corpus_engine\`  
**Source Dataset (Read-Only, Untouched):** `C:\Users\raghu\Downloads\10th` (`5,102` PDFs)  
**Scope Executed:** Full inventory scan (`5,102` PDFs indexed) + **Priority 1 processing ONLY** (`29` documents: `21` Official Public Exam papers + `8` Official Samacheer Kalvi Textbooks). Priorities 2–4 (`5,073` documents) remain `PENDING` awaiting user approval.

---

## 1. What Has Been Implemented

An independent, offline, resumable corpus-processing engine was built in `edufusion_ai/corpus_engine/` with zero coupling to the existing EduLearn AI FastAPI backend or student database (`edufusion.db`):

- **Configuration (`config/settings.py`)**: Verified 8-textbook edition registry, TN portal watermark regex filters, syllabus-scope & source-reliability constants, and verification statuses.
- **Offline SQLite Corpus Database (`processors/database.py`)**: `corpus_engine/data/database/tn_class10_corpus.db` with `PRAGMA foreign_keys=ON` and WAL mode storing `documents`, `document_pages`, `questions`, `answers`, `duplicate_links`, `processing_runs`, and `validation_logs`.
- **Inventory Scanner & Conservative Classifier (`scanners/inventory_scanner.py`, `classifiers/metadata_classifier.py`)**: Streams all `5,102` PDFs without loading them into memory; classifies Subject, Medium, Document Type, Academic Year, Exam Year, Exam Date, District, Publisher, Priority Tier (`1`–`4`), Syllabus Scope (`FULL_SYLLABUS` vs `PARTIAL_SYLLABUS` vs `CURRICULUM_REFERENCE`), and Source Reliability (`OFFICIAL_BOARD`, `OFFICIAL_TEXTBOOK`, `PRIVATE_GUIDE`, `DISTRICT_SCHOOL`). Unavailable fields remain `UNKNOWN`.
- **Three-Tier PDF Extraction Engine (`extractors/pdf_extractor.py`, `extractors/ocr_interface.py`)**:
  - **Tier 1**: Page-wise digital extraction via `PyMuPDF` (`pymupdf` primary, `pypdf` fallback) with watermark stripping and page traceability.
  - **Tier 2**: Detects image-only, blank, and watermark-only scanned PDFs (`OCR_REQUIRED`); exposes `BaseOCREngine` / `PendingOCREngine` pluggable OCR interface.
  - **Tier 3**: Detects Adobe InDesign Tamil glyph-order corruption (queues Tamil textbooks for Vision OCR), legacy non-Unicode Tamil font encodings (Vanavil/Bamini/STMZH), and custom math symbol fonts; handles `pypdf` decompression-limit PDFs via `PyMuPDF`.
- **Two-Level Deduplication (`deduplication/deduplicator.py`)**: SHA-256 exact file duplicate detection (non-destructive flagging), exact normalized question deduplication, token-Jaccard near-duplicate question detection (`>= 0.82`), and numbered-variant filename candidate detection (never auto-merged).
- **Structured Question Extractor (`processors/question_extractor.py`)**: Parses TN SSLC sections, explicit marks (`14×1=14`, `10×2=20`, etc.), standalone & inline question numbers, question types, and source page numbers while keeping unknown chapters/topics/marks strictly `null`.
- **Quality Validation (`validators/quality_validator.py`)**: 9-check validation engine assigning `AUTO_VERIFIED`, `NEEDS_REVIEW`, `OCR_REQUIRED`, `EXTRACTION_FAILED`, or `PENDING`.
- **Exporters, Reports & Resumable CLI (`exporters/exporter.py`, `reports/report_generator.py`, `processors/pipeline.py`, `run.py`, `README.md`)**: Batch execution, `--resume` default, `--retry-failed`, CSV/JSONL exports, and Markdown/JSON processing reports.
- **Automated Test Suite (`tests/test_corpus_engine.py`)**: **9 / 9 pytest functions (all 12 required scenarios) PASSED in 1.60s with 0 warnings.**

---

## 2. What Has Actually Been Processed (Priority 1 Only)

| Metric | Verified Count |
|---|---:|
| Total PDFs Discovered & Indexed in Inventory | **5,102** (Priority 1: `29`, Priority 2: `8`, Priority 3: `3,656`, Priority 4: `1,409`) |
| **PDFs Processed (Priority 1 ONLY)** | **29** (`21` Official Public Exams + `8` Official Textbooks) |
| PDFs Pending (Priorities 2–4 — Not Yet Processed) | **5,073** |
| Priority 1 Digitally Extracted (`COMPLETED`) | **22** (`4` English textbooks + `3` English Public Exams + `15` Bilingual Public Exams) |
| Priority 1 Auto-Verified (`AUTO_VERIFIED`) | **6** (`Science EM`, `Social Science EM`, `English` textbooks + `3` English Public Exams) |
| Priority 1 Requiring Manual Review (`NEEDS_REVIEW`) | **16** (`Mathematics EM` textbook w/ custom math symbol font + `15` Bilingual Public Exams where English extracted cleanly and Tamil uses legacy non-Unicode font) |
| Priority 1 Requiring OCR (`OCR_REQUIRED`) | **7** (`3` Tamil Public Exams + `4` Tamil/TM Official Textbooks) |
| Failed Documents (`EXTRACTION_FAILED`) | **0** |

*Note: Full corpus processing has **NOT** been run — only the 29 Priority 1 documents were processed.*

---

## 3. Questions Extracted (Verified Priority 1 Results)

- **Total Structured Questions Extracted:** **603** (all with `source_document`, `source_page`, `marks` where explicitly declared, `question_type`, `extraction_method`, `confidence`, and `verification_status`; `chapter` and `topic` kept `null` — never fabricated).
- **By Subject:** Mathematics `226`, Science `170`, English `141`, Social Science `66`, Tamil `0` *(all 3 Tamil Public Exam papers require legacy-font conversion/OCR)*.
- **By Medium:** English `603` *(from 3 English Public Exams + clean English side of 15 Bilingual Public Exams)*.
- **By Examination Year:** `2021` (`170`), `2022` (`99`), `2023` (`96`), `2024` (`78`), `2025` (`82`), `2026` (`78`).
- **Cross-Paper Duplicate Questions Detected:** **18** exact normalized duplicate question links + **19** near-duplicate question links (`Jaccard >= 0.82`) across 2021–2026 Public Exams.
- **Near-Duplicate Filename Candidate Groups Across Full Inventory:** **967** groups flagged as candidates (not merged).

---

## 4. Documents Requiring OCR (Priority 1 — 7 Documents)

1. `Public Exam Question papers/10th-tamil-paper-i-public-exam-sep-2021-tnkalvi-online.pdf` — Legacy non-Unicode Tamil font encoding.
2. `Public Exam Question papers/10th-part-i-tamil-public-exam-may-2022-tnkalvi-online.pdf` — Legacy non-Unicode Tamil font encoding.
3. `Public Exam Question papers/10th-part-i-tamil-public-exam-mar-2023-tnkalvi-online.pdf` — Legacy non-Unicode Tamil font encoding.
4. `Tamil and English Book/Class 10 Tamil Full Textbook 2025-2026 Download PDF New01.pdf` — Adobe InDesign Tamil glyph-order corruption (Vision OCR required).
5. `Tamil Medium Books/10th_Mathametics Tamil Medium_Text.pdf` — Adobe InDesign Tamil glyph-order corruption (Vision OCR required).
6. `Tamil Medium Books/10th_Science_TM_Text.pdf` — Adobe InDesign Tamil glyph-order corruption (Vision OCR required).
7. `Tamil Medium Books/10th_Social Science_TM_Text.pdf` — Adobe InDesign Tamil glyph-order corruption (Vision OCR required).

---

## 5. Documents Requiring Manual Review (Priority 1 — 16 Documents)

- **1 English Textbook:** `English Medium Books/10th_Mathametics English Medium_Text.pdf` (English prose clean; custom math symbol font requires formula verification).
- **15 Bilingual Official Public Exam Papers** (Maths 2021–2026, Science 2021–2026, Social Science 2021–2023): English question text extracted cleanly; Tamil side uses legacy non-Unicode font and requires converter/OCR. *(Note: May 2022 & Mar 2023 Maths/Science/Social PDFs use slightly different layout formatting on later pages, yielding fewer parsed questions than 2021/2024–2026 and warranting layout refinement in Phase 2.)*

---

## 6. Generated Output Artifacts

- **SQLite Corpus DB:** `corpus_engine/data/database/tn_class10_corpus.db`
- **Inventory CSV (5,102 rows):** `corpus_engine/data/inventory/documents_inventory.csv`
- **Structured Questions JSONL (603 rows):** `corpus_engine/data/questions/questions.jsonl`
- **Structured Questions CSV (603 rows):** `corpus_engine/data/questions/questions.csv`
- **Answers JSONL:** `corpus_engine/data/answers/answers.jsonl` *(0 answers — Priority 2 answer guides not yet processed)*
- **Per-Document Extracted Page Traces:** `corpus_engine/data/extracted_text/doc_*.json`
- **Processing Reports:** `corpus_engine/data/reports/processing_report.md` and `processing_report.json`

---

## 7. Safety Verification

- **Original Dataset (`C:\Users\raghu\Downloads\10th`):** Verified **5,102** files untouched, zero modifications/deletions/renames.
- **Existing EduLearn AI App & Student DB (`backend/edufusion.db`):** Verified untouched (`4,263,936` bytes, `LastWriteTime: 11/17/2026 12:47:25 PM`); no backend or frontend files modified during Phase 1.

---

## 8. What Remains Before Phase 2

1. **OCR & Legacy Tamil Font Converter Integration:** Plug a Tamil+English OCR engine (e.g., Surya OCR / Tesseract `tam+eng` / Vision OCR) and a deterministic Vanavil/Bamini-to-Unicode converter into `extractors/ocr_interface.py` to process the 7 Priority 1 Tamil documents + Tamil halves of the 15 bilingual Public Exams.
2. **Textbook Chapter/Topic & Book-Back Exercise Extraction:** Parse the 4 extracted English textbooks (and post-OCR Tamil textbooks) into canonical chapter/topic tables so questions can be mapped to verified chapters without guessing.
3. **Priority 2–4 Batch Processing (Upon Approval):** Process Priority 2 (`8` Answer Guides — 7 scanned + 1 Bamini digital), Priority 3 (`3,656` district exams), and Priority 4 (`1,409` revision/unit tests) in controlled batches with perceptual deduplication before OCR.
4. **Source Missing Official Public Exams (Optional):** Acquire the 9 missing Mar 2024–2026 Public Exam papers for Tamil, English, and Social Science.
