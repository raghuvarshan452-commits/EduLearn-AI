# Tamil Medium Availability — Phase 1 Diagnostic Report

**Date:** 2026-12-12  
**Database Inspected:** `corpus_engine/data/database/tn_class10_corpus.db`  
**Pipeline Inspected:** `corpus_engine/processors/tamil_recovery_engine.py`, `backend/app/services/school_corpus_service.py`, `backend/app/api/school.py`, `frontend/src/components/school/SchoolSubjectsView.tsx`

---

## 1. Executive Root-Cause Summary

Tamil OCR is **already complete** across all **2,785 pages** of the **11 Tamil documents** (0 failed textbook pages; 99.2% of textbook pages contain ≥50 readable Tamil Unicode characters).

However, **Subjects & Chapters** still displays `"Tamil (Tamil Medium) — OCR REQUIRED"` and `"Chapters: 0"` because of **three exact pipeline/integration disconnects**:

1. **Completed OCR outputs were never synced into `document_pages` or parsed into structural tables.**  
   `tamil_recovery_engine.py` wrote all 1,280 Tamil textbook OCR pages into `tamil_ocr_pages`, leaving `document_pages` with the legacy corrupted InDesign text (`ocr_required = 1` on all 1,280 rows). Textbook structure extraction (`textbook_chapters`, `textbook_topics`, `book_back_questions`) was never executed on the 4 Tamil-medium textbooks, leaving **0 Tamil chapters**, **0 Tamil topics**, and **0 Tamil book-back questions**.
2. **Stale `OCR_REQUIRED` status in `documents`.**  
   All 4 Tamil-medium textbook records (`doc_id` 5093, 5094, 5095, 5097) still carry `processing_status = 'OCR_REQUIRED'`, `verification_status = 'OCR_REQUIRED'`, and `error_message = 'InDesign Tamil glyph-order corruption detected; queued for Vision OCR.'`.
3. **Backend readiness checks & static notices.**  
   - `SchoolCorpusService.get_subjects_overview()` marks any subject with `tb_status == "OCR_REQUIRED" or ch_cnt == 0` as `OCR_REQUIRED`.
   - `SchoolCorpusService.get_chapters()` falls back to `tb["processing_status"]` (`OCR_REQUIRED`) when `chapters` is empty.
   - `backend/app/api/school.py` returns a hardcoded static notice for `medium == "Tamil"` regardless of actual corpus availability.

---

## 2. Database Evidence (`tn_class10_corpus.db`)

### 2.1 `tamil_ocr_pages` Summary (2,785 Total Pages)

| Stage | Documents | Total Pages | `OCR_EXTRACTED` | `NEEDS_REVIEW` | `FAILED` | Pages w/ ≥50 Tamil Chars |
|---|---:|---:|---:|---:|---:|---:|
| `textbook` | 4 | 1,280 | 738 | 542 | 0 | 1,270 (99.2%) |
| `answer_guide` | 4 | 1,473 | 978 | 493 | 2 | 1,452 (98.6%) |
| `public_exam` | 3 | 32 | 31 | 1 | 0 | 31 (96.9%) |
| **Total** | **11** | **2,785** | **1,747** | **1,036** | **2** | **2,753 (98.9%)** |

### 2.2 Per-Textbook OCR Readiness (`stage = 'textbook'`)

| `doc_id` | Subject | Medium | Pages | `OCR_EXTRACTED` | `NEEDS_REVIEW` | Formula-Flagged | Avg Tamil Chars/Page | Current `documents.processing_status` |
|---:|---|---|---:|---:|---:|---:|---:|---|
| 5097 | Tamil | Tamil | 184 | 182 | 2 | 1 | 1,380.1 | `OCR_REQUIRED` (stale) |
| 5095 | Social Science | Tamil | 368 | 362 | 6 | 6 | 2,126.0 | `OCR_REQUIRED` (stale) |
| 5094 | Science | Tamil | 360 | 168 | 192 | 192 | 1,992.2 | `OCR_REQUIRED` (stale) |
| 5093 | Mathematics | Tamil | 368 | 26 | 342 | 342 | 980.2 | `OCR_REQUIRED` (stale) |

> **Note on `NEEDS_REVIEW` in Maths & Science:** 100% of the `NEEDS_REVIEW` flags in Mathematics (342/342) and Science (192/192) were triggered by `formula_review_required = 1` (formula safeguard heuristic), **not** because Tamil prose failed to extract (366/368 Maths pages and 359/360 Science pages have ≥50 valid Tamil Unicode characters).

### 2.3 Legacy Tables vs. Tamil Coverage

| Table | English Medium Rows | Tamil Medium Rows | Observation |
|---|---:|---:|---|
| `textbook_chapters` | 65 | **0** | Never populated for Tamil textbooks |
| `textbook_topics` | 911 | **0** | Never populated for Tamil textbooks |
| `book_back_questions` | 2,363 | **0** | Never populated for Tamil textbooks |
| `extracted_guide_answers` | 9,803 | **2,067** | Already extracted from 4 Tamil guides (Tamil: 512, Social: 840, Science: 671, Maths: 44) |
| `tamil_ocr_results` | — | 8 | Legacy benchmark sample rows only |
| `ocr_cache` | — | 12 | Legacy pre-recovery cache entries |

---

## 3. Chapter Boundary Verification

Inspection of both `tamil_ocr_pages` and the intact ASCII InDesign footer tags in `document_pages` confirms that **all 4 Tamil-medium textbooks have exact, verifiable chapter boundaries**:

- **Tamil (`doc_id=5097`)**: Clear 2-page TOC (`பொருளடக்கம்`) on PDF pages 8–9 listing **7 இயல்கள் (Chapters 1–7)** with exact topics and book page numbers.
- **Mathematics TM (`doc_id=5093`)**: Exact InDesign chapter markers (`10th_Maths_Chapter 1_Tamil.indd` through `Chapter 8`) across PDF pages 7–352 (8 chapters) + TOC on PDF pages 5–6.
- **Science TM (`doc_id=5094`)**: Exact InDesign unit markers (`10th_Science_TM_Unit-01.indd` through `Unit-23`) across PDF pages 9–341 (23 units: Physics 1–6, Chemistry 7–11, Biology 12–23).
- **Social Science TM (`doc_id=5095`)**: Exact InDesign unit markers across PDF pages 7–364 (27 units: History 1–10, Geography 1–7, Civics 1–5, Economics 1–5).

---

## 4. Remediation Plan (Phases 2–8)

1. **Phase 2 & 3 (Structure Extraction & Tamil Unicode Cleaning):** Build a dedicated, non-destructive `TamilTextbookIntegrator` (`corpus_engine/processors/tamil_textbook_integrator.py`) that reads strictly from `tamil_ocr_pages` (never reruns OCR, never deletes raw OCR), cleans headers/footers/watermarks, flags corrupted glyph or formula-heavy pages as `NEEDS_REVIEW`, and extracts validated chapters, topics, and book-back questions for all 4 Tamil textbooks.
2. **Phase 4 & 5 (Additive Database Integration):** Sync cleaned OCR text into `document_pages` (preserving raw OCR separately in `tamil_ocr_pages`), insert deduplicated Tamil chapters, topics, and book-back questions into `textbook_chapters`, `textbook_topics`, and `book_back_questions` (linked to existing Tamil `extracted_guide_answers` where matched), and update `documents` status accurately (`COMPLETED` / `PARTIALLY_AVAILABLE` / `NEEDS_REVIEW` as warranted by actual validation).
3. **Phase 6 (AI Answer Intelligence):** Extend `SchoolAnswerIntelligenceService` to support Tamil-medium questions (academic Tamil prompt, Tamil textbook page retrieval, Tamil guide answer lookup, Tamil Unicode validation, and honest provenance).
4. **Phase 7 & 8 (Frontend & Full Validation):** Update `SchoolCorpusService`, `school.py`, `SchoolSubjectsView.tsx`, and `SchoolDashboardView.tsx` to display accurate availability (`AVAILABLE` / `PARTIALLY_AVAILABLE`), verified vs. review-required chapter counts, and review indicators; then validate all 12 test criteria.
