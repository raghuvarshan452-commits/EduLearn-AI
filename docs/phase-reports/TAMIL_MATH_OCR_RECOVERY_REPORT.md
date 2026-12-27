# Tamil Mathematical & Scientific OCR Recovery Report

**Date:** 2026-12-12  
**Status:** **8 Non-Approved Maths & Science Pages Recovered as `candidate_v2` — Awaiting Human Approval**  
**Bulk OCR / Bulk AI Answer Generation:** **PAUSED** (all 12 `HUMAN_APPROVED` records and 8 original records preserved)

---

## 1. Phase 1 Audit: Root Cause of the 8 Non-Approved Maths & Science Pages

All 12 `HUMAN_APPROVED` pages were Tamil Textbook (4/4), Social Science TM (4/4), and Tamil Public Exams (4/4). All **8 non-approved pages** were Mathematics TM (`GT20_05`–`GT20_08`) and Science TM (`GT20_09`–`GT20_12`):

1. **False 2-Column Horizontal Clipping on Single-Column + Graph Pages (`GT20_07` Maths p.38, `GT20_08` Maths p.80):** The previous layout heuristic sliced single-column pages with right-side diagrams at `x = 0.50W`, clipping equations mid-formula (`f(x) = ax^3 + bx^2 + cx + d` → `f(x) = ax^3 + bx^2 + c`) and words (`அல்லது` → `அ`).
2. **Unrendered Raw LaTeX in Review UI & Frontend:** Previous Gemini Vision emitted raw `$...$` LaTeX (`$3.81\text{ J மோல்}^{-1}\text{ K}^{-1}$`, `$\Omega$`), which displayed as raw source text instead of rendered mathematical notation.
3. **Low-Resolution & Unvalidated Formula Extraction:** 180–200 DPI renders lacked clarity on subscripts (`R_1, R_2, R_3`), negative exponents (`K^{-1}`), fractions, and circuit/diagram labels (`5 Ω`, `10 Ω`, `20 Ω`, `10 V`), and no expression-level validator existed.

---

## 2. Mathematical OCR & Validation Architecture (Phases 2–5)

- **Safe Gutter Column Detection** ([layout_region_extractor.py](file:///c:/Users/raghu/.gemini/antigravity/scratch/edufusion_ai/corpus_engine/ocr_verification/layout_region_extractor.py)): Requires a genuine center gutter (`crossing_mid <= 1`) before splitting into two columns and adds `±2%` overlap padding so no symbol at a column edge is clipped.
- **280-DPI Region-Based Mathematical OCR Engine** ([math_ocr_engine.py](file:///c:/Users/raghu/.gemini/antigravity/scratch/edufusion_ai/corpus_engine/ocr_verification/math_ocr_engine.py)): Renders original PDF regions at 280 DPI (`corpus_engine/data/phase5/ground_truth_20/math_crops/`), extracts Tamil prose verbatim alongside structured `$...$` / `$$...$$` LaTeX expressions and diagram/circuit labels, and marks illegible symbols `[UNCERTAIN]` instead of guessing.
- **Expression-Level Mathematical Validator** ([math_expression_validator.py](file:///c:/Users/raghu/.gemini/antigravity/scratch/edufusion_ai/corpus_engine/ocr_verification/math_expression_validator.py)): Validates balanced braces/parentheses/brackets, `\frac{num}{den}`, `\sqrt{...}`, superscripts/subscripts, trailing operators, and OCR glyph corruption; flags uncertain expressions `NEEDS_REVIEW`.
- **KaTeX Rendering:** Integrated KaTeX into both the Human Review UI (`review_ui.html`) and the React student frontend ([MathText.tsx](file:///c:/Users/raghu/.gemini/antigravity/scratch/edufusion_ai/frontend/src/components/ui/MathText.tsx) wired into [BookBackPracticeView.tsx](file:///c:/Users/raghu/.gemini/antigravity/scratch/edufusion_ai/frontend/src/components/school/BookBackPracticeView.tsx)).

---

## 3. Recovery Results for All 8 Pages (`candidate_v2` — Not Auto-Approved)

| Review ID | Category | Page | Previous Status | New Layout (280 DPI) | Crops | Extracted Exprs | Valid LaTeX | Formula Completeness | Validation Status |
|---|---|---:|---|---|---:|---:|---:|---:|---|
| `GT20_05_DOC5093_P013` | Mathematics TM | 13 | `NEEDS_CORRECTION` | `single_column` | 1 | 44 | 44 | 100.0% | `VALID` |
| `GT20_06_DOC5093_P020` | Mathematics TM | 20 | `NEEDS_CORRECTION` | `single_column` | 1 | 41 | 40 | 97.6% | `NEEDS_REVIEW` |
| `GT20_07_DOC5093_P038` | Mathematics TM | 38 | `NEEDS_CORRECTION` | `single_column` (fixed) | 1 | 23 | 23 | 100.0% | `VALID` |
| `GT20_08_DOC5093_P080` | Mathematics TM | 80 | `NEEDS_CORRECTION` | `single_column` (fixed) | 1 | 42 | 42 | 100.0% | `VALID` |
| `GT20_09_DOC5094_P020` | Science TM | 20 | `NEEDS_CORRECTION` | `two_column` | 2 | 37 | 37 | 100.0% | `VALID` |
| `GT20_10_DOC5094_P037` | Science TM | 37 | `PENDING_HUMAN_VERIFICATION` | `two_column` | 2 | 30 | 30 | 100.0% | `VALID` |
| `GT20_11_DOC5094_P048` | Science TM | 48 | `PENDING_HUMAN_VERIFICATION` | `two_column` | 2 | 13 | 13 | 100.0% | `VALID` |
| `GT20_12_DOC5094_P064` | Science TM | 64 | `REJECTED` | `two_column` | 2 | 39 | 39 | 100.0% | `VALID` |
| **Total** | **8 Pages** | — | — | — | **12** | **269** | **268** | **99.6%** | **7 VALID / 1 REVIEW** |

---

## 4. Phase 8 Audited Ground-Truth Metrics (Strictly on 12 `HUMAN_APPROVED` Pages)

Unapproved, rejected, and empty-reference pages are strictly excluded from ground-truth scoring:

| Provider | Evaluated Pages | Tamil Char Accuracy | Tamil Word Accuracy | Reading-Order Accuracy | Math Symbol Accuracy |
|---|---:|---:|---:|---:|---:|
| **Tesseract (`tam+eng`)** | 12 | 56.2% | 79.5% | 75.0% | 51.0% |
| **Layout-Aware Gemini Vision** | 12 | **100.0%** | **99.9%** | **100.0%** | **100.0%** |

> Once the 8 regenerated Maths & Science `candidate_v2` pages are reviewed and approved by you in `http://127.0.0.1:8000/api/v1/ocr-review/ui`, their independent ground-truth Tamil and Mathematical accuracy metrics will automatically update across all 20 pages.

---

## 5. Automated Test & Build Results (Phase 9)

- **Corpus & Math OCR Regression Suite:** **39 / 39 PASSED** (`test_ocr_artifact_cleaner.py`: 16, `test_tamil_ocr_verification.py`: 12, `test_ground_truth_and_layout.py`: 6, `test_math_ocr_recovery.py`: 5).
- **Frontend TypeScript & KaTeX Production Build (`tsc && vite build`):** **PASSED** (0 errors).
- **Review Interface:** Live at **http://127.0.0.1:8000/api/v1/ocr-review/ui** with 280-DPI region crops, rendered KaTeX preview, structured expression badges, previous vs. `candidate_v2` comparison, and live KaTeX editor preview.

---

## 6. Remaining Limitations & Next Step

- `GT20_06_DOC5093_P020` has 1 of 41 expressions flagged `NEEDS_REVIEW` by the expression validator and should be inspected closely in the Review UI.
- **Awaiting your human review and approval** of the 8 regenerated `candidate_v2` pages at `http://127.0.0.1:8000/api/v1/ocr-review/ui` before any bulk processing is considered.
