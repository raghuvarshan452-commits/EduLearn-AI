# Tamil OCR Ground-Truth Validation & Layout Extraction Report

**Date:** 2026-12-12  
**Status:** **20-Page Reference Dataset Ready — Awaiting Human Ground-Truth Approval**  
**Bulk OCR / Bulk AI Answer Generation:** **PAUSED** (strictly gated until human approval)

---

## 1. Manually Verifiable 20-Page Reference Dataset (Phase 1)

- **Dataset Artifact:** `corpus_engine/data/phase5/ground_truth_20/ground_truth_dataset.json`
- **Human Approvals Store (Separate):** `corpus_engine/data/phase5/ground_truth_20/human_approvals.json`
- **Rendered Original PDF Page Images (20 PNGs):** `corpus_engine/data/phase5/ground_truth_20/images/`
- **Coverage:** 4 Tamil Textbook pages (`doc_id=5097`), 4 Mathematics TM pages (`doc_id=5093`), 4 Science TM pages (`doc_id=5094`), 4 Social Science TM pages (`doc_id=5095`), and 4 Tamil Public Examination pages.
- **Zero Ground-Truth Fabrication:** All 20 records start with `manually_verified_reference_transcription: null` and `validation_status: "PENDING_HUMAN_VERIFICATION"` until a human reviewer verifies them against the original PDF page image.

---

## 2. Human OCR Comparison & Approval Interface (Phase 1)

- **Live Review UI:** `http://127.0.0.1:8000/api/v1/ocr-review/ui` (source: `corpus_engine/data/phase5/ground_truth_20/review_ui.html`)
- **Backend Review API:** `backend/app/api/ocr_review.py`
  - `GET /api/v1/ocr-review/dataset` — Loads all 20 records + live ground-truth evaluation metrics.
  - `GET /api/v1/ocr-review/image/{filename}` — Serves the original PDF page PNG safely.
  - `POST /api/v1/ocr-review/approve/{review_id}` — Saves human-verified transcription, `validation_status` (`HUMAN_APPROVED` / `NEEDS_CORRECTION` / `REJECTED`), and notes to `human_approvals.json` and recomputes true ground-truth CER/WER automatically.
- `tn_class10_corpus.db` remains strictly **read-only** from the backend.

---

## 3. Page Layout & Region Extraction Results (Phase 2)

- **Module:** `corpus_engine/ocr_verification/layout_region_extractor.py`
- **Capabilities:** PyMuPDF block-geometry layout detection (`single_column` vs. `two_column`), header/footer margin exclusion, independent left-column and right-column PNG cropping with preserved PDF coordinates `(x0, y0, x1, y1)`, per-column Gemini Vision transcription, and top-to-bottom column reading-order reconstruction.
- **20-Page Dataset Detection:** **9 / 20 pages** were automatically detected as **two-column layouts** and processed column-by-column rather than as interleaved full-page text.

---

## 4. Dedicated Tamil MCQ Structure Recognition Results (Phase 3)

- **Module:** `corpus_engine/ocr_verification/tamil_mcq_extractor.py` (`TamilMCQExtractor`)
- **Strict Rules:** Extracts `question_number`, complete `question_statement`, and separate `option_a (அ)`, `option_b (ஆ)`, `option_c (இ)`, `option_d (ஈ)`. Never merges options, never invents missing options, and flags the entire MCQ `NEEDS_REVIEW` if any option is missing or unreadable.

### Pre-Approval Structural Diagnostics Across the 20 Pages

| Extraction Strategy | MCQs Detected | Complete 4-Option MCQs (`அ, ஆ, இ, ஈ`) | Complete 4-Option Rate |
|---|---:|---:|---:|
| **Tesseract Local (`tam+eng`, full page)** | 33 | 13 | **39.4%** |
| **Layout-Aware Gemini Vision (column-cropped)** | **70** | **64** | **91.4%** |

---

## 5. Ground-Truth Accuracy Evaluation & Confidence-Based Routing (Phases 4 & 5)

- **Module:** `corpus_engine/ocr_verification/ground_truth_evaluator.py`
- **Ground-Truth Evaluation Status:**
  - `human_verified_pages`: **0 / 20** (`PENDING_HUMAN_VERIFICATION`)
  - `recommended_provider`: **`PENDING_HUMAN_GROUND_TRUTH`** (provider agreement is never treated as proof of accuracy; true CER, WER, reading-order accuracy, and Tamil Unicode integrity will compute automatically as pages are approved in `/api/v1/ocr-review/ui`).
- **Confidence-Based Routing Distribution (20 Pages):**
  - `HIGH_CONFIDENCE` (eligible for auto academic processing): **0**
  - `MEDIUM_CONFIDENCE` (awaiting human approval / minor review): **1**
  - `LOW_CONFIDENCE` (high cross-engine disagreement / OCR issues): **19**

---

## 6. Test & Build Validation (Phase 6)

| Suite | Result | Details |
|---|---|---|
| `corpus_engine/tests/test_ocr_artifact_cleaner.py` | **16 / 16 PASSED** | Timestamps, pipes, headers/footers, dates, immutability, idempotency |
| `corpus_engine/tests/test_tamil_ocr_verification.py` | **12 / 12 PASSED** | Glyph corruption, MCQ completeness, AI safeguard gate, provider failure |
| `corpus_engine/tests/test_ground_truth_and_layout.py` | **6 / 6 PASSED** | Tamil MCQ 4-option separation, real PDF layout detection, 3-tier confidence routing, ground-truth evaluator honesty & CER/WER |
| **Total Automated Tests** | **34 / 34 PASSED** | `0` failures |
| Frontend Build (`tsc && vite build`) | **PASSED** | Zero errors; College Mode & English-medium content untouched |

---

## 7. Remaining Limitations & Next Step

1. **Human Ground-Truth Sign-Off Required:** Open `http://127.0.0.1:8000/api/v1/ocr-review/ui` to inspect the 20 original PDF page images alongside Tesseract and Layout-Aware Gemini Vision outputs and approve/correct the reference transcriptions.
2. **Bulk Processing Gated:** Once you approve the 20-page ground truth and confirm the measured CER/WER against your verified references, we can selectively process the remaining Tamil evaluation/exercise pages under the `HIGH_CONFIDENCE` routing gate.
