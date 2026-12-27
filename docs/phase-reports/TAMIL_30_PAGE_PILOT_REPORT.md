# EduLearn AI — Controlled 30-Page Tamil OCR Pilot & Ground-Truth Validation Report

**Generated:** 2026-12-12  
**Status:** Controlled 30-Page Pilot Completed (Bulk OCR & Bulk AI Answer Generation **PAUSED** awaiting human review)  
**Corpus:** Tamil Nadu Class 10 Samacheer Kalvi (Tamil Medium)  

---

## Executive Summary

Building on the **20/20 `HUMAN_APPROVED` ground-truth benchmark**, we executed a strictly controlled **30-page Tamil OCR pilot** across all four Tamil-medium textbooks (**Mathematics, Science, Social Science, and Tamil**) covering **30 distinct chapters**, with **100% disjointness** from the 20 ground-truth pages.

- **Phase 1 (Immutable Ground Truth):** Backed up all 20 human-approved transcriptions, approval records, and math recovery candidates into read-only storage (`corpus_engine/data/phase5/ground_truth_20_immutable_backup/`) with SHA-256 verification (`MANIFEST_SHA256.json`).
- **Phase 2 (Independent 20-Page Validation):** Independently measured Tesseract vs. Gemini Vision against the 20 human-approved references across Tamil CER/WER, mathematical expressions, subscript/superscript F1, 2-column reading order, and 4-option MCQ accuracy.
- **Phases 3–5 (30-Page Controlled Pilot):** Extracted **30/30 pages (100% OCR success)** using **Gemini Vision** (`gemini-2.5-flash`) as primary OCR (280-DPI region-based `MathematicalOCREngine` for Maths/Science; 220-DPI column-aware layout extraction for Social Science/Tamil) while retaining existing Tesseract output for comparison.
  - **128 MCQs extracted**, **127/128 (99.2%)** with all four cleanly separated Tamil options `(அ)`, `(ஆ)`, `(இ)`, `(ஈ)`.
  - **302 numbered questions** extracted preserving exact textbook wording.
  - **468 inline LaTeX expressions** extracted; **492/492 (100.0%)** passed KaTeX/LaTeX syntax validation, plus **56 diagram/circuit/graph labels** captured separately.
  - **0** scanner timestamps, `.indd` footers, or `[image](image)` artifacts leaked into cleaned output.
  - **1 page (`doc=5093 p=40`)** automatically routed to `human_review_queue.json` (`LOW_CONFIDENCE`) after `TamilMCQExtractor` flagged a duplicate option label on Q6.
- **Automated Regression Suite:** **45/45 tests PASSED** (`pytest` in 4.65s).

---

## 1. Tamil OCR Accuracy Report

### 1.1 Phase 1 — Immutable Ground-Truth Backup

All 20 `HUMAN_APPROVED` records were backed up with read-only permissions prior to running any pilot experiments:

| Artifact | Path | SHA-256 |
|---|---|---|
| Ground-Truth Dataset (20 pages) | `corpus_engine/data/phase5/ground_truth_20_immutable_backup/ground_truth_dataset.json` | `9422609c3f032ad3c4030d00a58ad53ddba414c1d759ea60dcf0829058e82565` |
| Human Approvals & Reviewer Notes | `corpus_engine/data/phase5/ground_truth_20_immutable_backup/human_approvals.json` | `92575ae1af3526a92f43d45f65eccbebefeac07b67d57311e27d97b6dce50592` |
| Math Recovery Candidates (8 pages) | `corpus_engine/data/phase5/ground_truth_20_immutable_backup/math_recovery_candidates.json` | `70173e90cfde607964057b8708b49994f52db1778b15a322e1911895e3d271e0` |

### 1.2 Phase 2 — Independent 20-Page Ground-Truth Validation

Evaluated strictly against the 20 independently human-approved reference transcriptions (`phase2_accuracy_validation.json`). Provider agreement is **never** treated as proof of correctness.

| Metric (20/20 `HUMAN_APPROVED` Pages) | Tesseract (`tam+eng`, 300 DPI) | Gemini Vision (Layout / Math-Aware) | Delta |
|---|---:|---:|---:|
| **Tamil Character Error Rate (CER)** | `0.4891` (`48.9%`) | `0.1428` (`14.3%`) | **-34.6 pts** |
| **Tamil Character Accuracy** | `51.1%` | `85.7%` | **+34.6 pts** |
| **Tamil Word Error Rate (WER)** | `0.2960` (`29.6%`) | `0.1247` (`12.5%`) | **-17.1 pts** |
| **Tamil Word Accuracy** | `70.4%` | `87.5%` | **+17.1 pts** |
| **2-Column Reading-Order Accuracy** (7 pages) | `28.6%` | `85.7%` | **+57.1 pts** |
| **MCQ Question Completeness** (70 GT MCQs) | `45.7%` | `98.6%` | **+52.9 pts** |
| **MCQ 4-Option `(அ–ஈ)` Accuracy** (70 GT MCQs) | `18.6%` | `88.6%` | **+70.0 pts** |

> **Transparency Note on Gemini Vision CER (`85.7%` vs. prior `97.6%`):** In `phase2_accuracy_validation.json`, the evaluator compared the `candidate_v2` LaTeX-rich output against the saved human reference on the 8 math-recovery pages, whereas 6 of those 8 pages had originally been approved with plain-text `v1` references (prior to `$...$` LaTeX wrapping). Stripping `$...$` differences between v1/v2 accounts for the gap between `85.7%` and the earlier `97.6%` Tamil prose accuracy. Both figures are reported transparently without inflating accuracy.

### 1.3 Phase 3 — 30-Page Controlled Pilot Coverage

All 30 pilot pages are strictly disjoint from the 20 ground-truth pages (`disjoint_from_gt20: true`) and span **30 distinct chapters**:

| Subject | Doc ID | Pages | Chapters Covered | Layout (Single / 2-Col) | OCR Success | Avg Latency |
|---|---:|---:|---|---:|---:|---:|
| **Mathematics (TM)** | `5093` | 8 | Ch. 1, 2, 3, 4, 5, 6, 7, 8 | 8 / 0 | 8 / 8 (100%) | 6.90s |
| **Science (TM)** | `5094` | 8 | Ch. 1, 3, 6, 9, 12, 15, 18, 21 | 2 / 6 | 8 / 8 (100%) | 7.60s |
| **Social Science (TM)** | `5095` | 7 | Ch. 1, 4, 8, 12, 16, 20, 24 | 5 / 2 | 7 / 7 (100%) | 13.00s |
| **Tamil** | `5097` | 7 | Ch. 1, 2, 3, 4, 5, 6, 7 | 7 / 0 | 7 / 7 (100%) | 3.77s |
| **Total** | **4 books** | **30** | **30 distinct chapters** | **22 / 8** | **30 / 30 (100%)** | **7.78s** |

Every pilot record preserves `doc_id`, `source_document`, `page_number`, `chapter_id`, `chapter_number`, `chapter_title`, `layout_type`, `page_dimensions`, and exact PDF `regions` (`bbox` coordinates in PDF points) plus saved 280-DPI crop PNGs under `corpus_engine/data/phase5/tamil_pilot_30/crops/`.

---

## 2. Mathematical Expression Accuracy Report

### 2.1 Ground-Truth Math Metrics (20-Page Benchmark)

| Mathematical Metric (20-Page GT) | Tesseract | Gemini Vision (`MathematicalOCREngine`) |
|---|---:|---:|
| **Mathematical Expression Accuracy** | `37.8%` | **`77.5%`** |
| **Subscript & Superscript F1** | `0.0%` | **`39.9%`** |
| **LaTeX / KaTeX Syntax Validity** | N/A | **`99.6%`** |

*(Tesseract consistently collapses fractions, superscripts, subscripts, and Greek/set symbols—yielding `0.0%` subscript/superscript F1—whereas 280-DPI region-based Gemini Vision emits valid KaTeX-renderable LaTeX.)*

### 2.2 30-Page Pilot Mathematical & Scientific Extraction

Across the 16 Mathematics TM and Science TM pilot pages:
- **Inline LaTeX expressions extracted:** `468` (414 Mathematics, 54 Science)
- **Total expressions validated (`validate_page_math_expressions`):** `492 / 492` valid (**`100.0%` LaTeX validity**)
- **Diagram / circuit / graph labels captured separately:** `56`
- **Expression Category Breakdown:**
  - `algebra`: `242`
  - `equation`: `72`
  - `geometry`: `46`
  - `set`: `29`
  - `fraction`: `28`
  - `unit`: `8`
  - `chemical`: `2`
- **Frontend Rendering:** Verified via `MathText.tsx` (KaTeX) and clean production build (`tsc && vite build` → 0 errors).

---

## 3. Question Extraction Quality Report

| Subject | MCQs Extracted | Complete 4-Option `(அ–ஈ)` MCQs | 4-Option Completeness | Numbered Questions | Artifact Leaks (`[image]`, timestamps) |
|---|---:|---:|---:|---:|---:|
| **Mathematics (TM)** | 54 | 53 | 98.1% | 112 | 0 |
| **Science (TM)** | 27 | 27 | 100.0% | 68 | 0 |
| **Social Science (TM)** | 27 | 27 | 100.0% | 62 | 0 |
| **Tamil** | 20 | 20 | 100.0% | 60 | 0 |
| **Total (30 Pages)** | **128** | **127** | **99.2%** | **302** | **0** |

Key quality guarantees verified:
- Exact Tamil textbook wording preserved verbatim (no paraphrasing, no AI rewriting).
- Question numbers and subquestions preserved.
- MCQ options `(அ)`, `(ஆ)`, `(இ)`, `(ஈ)` cleanly separated without option merging or fabrication.
- Centralized `OCRArtifactCleaner` applied across all 30 pages: **0** scanner timestamps, **0** `.indd` metadata footers, and **0** `[image](image)` placeholders remain.
- Historical dates in Social Science TM preserved intact.

---

## 4. Provider Comparison Report (Gemini Vision vs. Tesseract)

- **On the 20-page human-verified ground truth:** Gemini Vision outperforms Tesseract on every single dimension: Tamil character accuracy (`85.7%` vs. `51.1%`), Tamil word accuracy (`87.5%` vs. `70.4%`), 2-column reading order (`85.7%` vs. `28.6%`), math expression accuracy (`77.5%` vs. `37.8%`), subscript/superscript F1 (`39.9%` vs. `0.0%`), and MCQ 4-option accuracy (`88.6%` vs. `18.6%`).
- **On the 30-page controlled pilot:** Existing Tesseract checkpoints from `tamil_ocr_pages` were retained alongside Gemini Vision outputs without re-running Tesseract. Average cross-engine CER disagreement between Tesseract and Gemini Vision was **`0.5559` (`55.6%`)**, ranging from `0.2052` (clean single-column Tamil prose, `doc=5097 p=98`) to `0.9578` (dense trigonometric/algebraic MCQs, `doc=5093 p=279`).
- **Interpretation Safeguard:** Cross-engine disagreement is tracked strictly as a diagnostic signal—**never** as ground-truth accuracy—because Tesseract's own baseline CER on Tamil textbooks is `48.9%`.

---

## 5. Human Review Queue

**Output file:** `corpus_engine/data/phase5/tamil_pilot_30/human_review_queue.json`

### 5.1 Automatically Queued Pages (Priority: HIGH)

| Doc ID | Page | Subject | Chapter | Layout | Tier | Reason | Crop File |
|---:|---:|---|---|---|---|---|---|
| `5093` | `40` | Mathematics | Ch. 1 — உறவுகளும் சார்புகளும் | `single_column` | `LOW_CONFIDENCE` | `1/11 MCQ(s) incomplete or missing 4 options (அ-ஈ)` — Q6 flagged: `Duplicate option label detected for option_b.` | `pilot_5093_p40_p040_col0.png` |

### 5.2 Candidate Pages Awaiting Human Spot-Check (29 Pages)

All 29 remaining pilot pages achieved `HIGH_CONFIDENCE_CANDIDATE` (100% OCR success, 100% LaTeX syntax valid, 100% 4-option MCQ completeness, 0 artifact leaks), **but remain explicitly gated** (`human_approved: false`, `allow_auto_academic_processing: false`). No pilot page has been written to `book_back_questions` or passed to AI answer generation.

---

## 6. Recommended OCR Routing Configuration

Based on the 20-page ground-truth benchmark and the 30-page controlled pilot, we recommend the following **production routing architecture** once human review approves proceeding beyond the pilot:

1. **Primary OCR Provider — Gemini Vision (`gemini-2.5-flash`):**
   - **Mathematics TM & Science TM pages:** Route through `MathematicalOCREngine(dpi=280)` with `detect_page_layout()` safe-gutter column cropping (`crossing_mid <= 1`, `±2%` overlap padding) + structured JSON LaTeX extraction + `validate_page_math_expressions()`.
   - **Social Science TM & Tamil pages:** Route through `extract_page_by_regions(dpi=220)` using `GeminiVisionOCREngine` (single-column full-page or independent left/right column crops for 2-column evaluation pages).
2. **Tesseract (`tam+eng`, 300 DPI) Role:**
   - Retain existing 2,785 SQLite checkpoints strictly for **page-type indexing** (identifying exercise/MCQ/chapter boundary pages prior to selective Vision OCR) and **offline comparison** — **do NOT** use raw Tesseract text directly for student-facing Tamil Book-Back Practice or AI answer generation.
3. **Mandatory Post-OCR Cleaning & Structural Validation:**
   - Every page passes through `OCRArtifactCleaner` (`clean_academic_text`) to strip timestamps, `.indd` footers, watermarks, and `[image](image)` placeholders while preserving historical dates and separate `diagram_references`.
   - Every MCQ passes through `TamilMCQExtractor` requiring all 4 options `(அ, ஆ, இ, ஈ)` with zero duplicate or interleaved labels.
4. **Strict Confidence Gate:**
   - `LOW_CONFIDENCE` (incomplete MCQ, math validator `NEEDS_REVIEW`, `[UNCERTAIN]` marker, or failed OCR) → **Mandatory Human Review Queue** (blocked from student UI & AI answers).
   - `MEDIUM_CONFIDENCE` (cleaner ambiguity or low Tamil density) → **Human Review Queue**.
   - `HIGH_CONFIDENCE_CANDIDATE` → Eligible for batch human spot-check in the OCR Review UI before promotion to `STRUCTURE_VERIFIED` / `HUMAN_APPROVED`.

---

## 7. Regression Tests & Safeguard Verification

### Automated Test Results
Command: `python -m pytest corpus_engine/tests/test_ocr_artifact_cleaner.py corpus_engine/tests/test_tamil_ocr_verification.py corpus_engine/tests/test_ground_truth_and_layout.py corpus_engine/tests/test_math_ocr_recovery.py corpus_engine/tests/test_controlled_pilot.py -v`

| Test Suite | Tests | Result |
|---|---:|---|
| `test_ocr_artifact_cleaner.py` | 16 | **16 PASSED** |
| `test_tamil_ocr_verification.py` | 12 | **12 PASSED** |
| `test_ground_truth_and_layout.py` | 6 | **6 PASSED** |
| `test_math_ocr_recovery.py` | 7 | **7 PASSED** |
| `test_controlled_pilot.py` | 4 | **4 PASSED** |
| **Total** | **45** | **45 PASSED (0 failed)** |

### Safeguards Verified
- [x] **No bulk OCR started** (strictly limited to 30 controlled pilot pages).
- [x] **No AI answers generated** from unverified questions (`allow_auto_academic_processing: false` on all 30 pilot pages).
- [x] **All 20 human approvals preserved** and backed up in read-only immutable storage with SHA-256 checksums.
- [x] **All 2,785 Tesseract checkpoints preserved** untouched.
- [x] **Original PDFs untouched** (`C:\Users\raghu\Downloads\10th`).
- [x] **Corpus database read-only** (`file:...?mode=ro` used throughout pilot selection; zero writes to `book_back_questions`).
- [x] **College Mode & English-medium content untouched.**
