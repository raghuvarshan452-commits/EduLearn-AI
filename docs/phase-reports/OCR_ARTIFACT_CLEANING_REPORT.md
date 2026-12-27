# OCR Artefact Detection & Cleaning Report

**Date:** 2026-12-12  
**Centralized Engine:** `corpus_engine/ocr_cleaning/ocr_artifact_cleaner.py`  
**Reprocessing Pipeline:** `corpus_engine/ocr_cleaning/reprocess_corpus_artifacts.py`  
**Database:** `corpus_engine/data/database/tn_class10_corpus.db` (additive `ocr_cleaning_audit` table added; raw OCR immutable)

---

## 1. Summary Metrics

| Metric | Count |
|---|---:|
| **Total pages inspected** (`tamil_ocr_pages` + `document_pages`) | **4,301** |
| **Tamil OCR pages cleaned** (`raw_text` kept immutable) | **2,783** |
| **Document pages cleaned** (English / other textbooks) | **1,516** |
| **Total artefacts detected** | **16,546** |
| **Artefacts safely removed (`HIGH_CONFIDENCE`)** | **15,168** |
| **Book-back questions inspected / cleaned** | **3,517 / 632** |
| **Book-back answers cleaned** | **388** |
| **Book-back questions flagged for human review (`NEEDS_REVIEW`)** | **127** |
| **Public exam questions inspected / cleaned** | **603 / 1** |
| **Guide answers inspected / cleaned** | **11,870 / 1,010** |
| **Legitimate academic/historical dates preserved** | **3,695** |
| **Failed cleaning operations** | **0** |

---

## 2. Before vs. After Corpus Artefact Audit

| Artefact Category | Before Cleaning | After Cleaning | Notes |
|---|---:|---:|---|
| Combined PDF/scanner date-time stamps (`book_back_questions`) | 72 | **0** | All `.indd` + scan timestamps removed |
| Standalone `HH:MM:SS` timestamps (`book_back_questions`) | 72 | **0** | All export timestamps removed |
| Adobe InDesign `.indd` footers (`book_back_questions`) | 98 | **0** | 100% removed |
| ASCII control characters (`\x07`, `\x02`, etc.) | 517 | **0** | 100% removed |
| Publisher watermarks (`book_back_questions.correct_answer`) | 369 | **0** | Sura/Surya/TNKalvi watermarks removed |
| Publisher watermarks (`extracted_guide_answers`) | 972 | **0** | 100% removed |
| Legitimate math pipes (`{x \| x ...}`, `\|x - 3\|`) | Preserved | **Preserved** | Set-builder & absolute value pipes untouched |
| Legitimate Civics government URLs (`www.tn.gov.in`, etc.) | 3 | **3 (Preserved)** | Academic textbook references untouched |

---

## 3. Sample Before-and-After Examples (from `ocr_cleaning_audit`)

1. **Tamil Running Footer & Border Garbage (`BB_TM_D017EBDB79F9`, Maths TM p.20):**
   - **Raw:** `... என்ற உறவானது X லிருந்து N-&& ஒரு சாற்பாகுமா? 10 ஆம் வகுப்பு - கணிதம் ¢ தா || ® Lis`
   - **Cleaned:** `... என்ற உறவானது X லிருந்து N-&& ஒரு சாற்பாகுமா?`
   - **Action:** `remove_running_footer` (`HIGH_CONFIDENCE`)

2. **Scanner Date-Time Stamp & Pipe (`BB_TM_CA05D5FF50BF`, Maths TM p.38):**
   - **Raw:** `fog=gof எனில் ... ro த 10 ஆம் வகுப்பு - கணிதம் 23-11-2022 2.28.48 PM | i`
   - **Cleaned:** `fog=gof எனில் ...`
   - **Actions:** `remove_datetime_timestamp`, `remove_running_footer` (`HIGH_CONFIDENCE`)

3. **InDesign Footer + Control Chars (`BBQ_F87AE389B21F79`, English p.23):**
   - **Raw:** `... C. \x07Based on your understanding of the poem... 10th English_Unit_1.indd 26 28-11-2022 18:18:49`
   - **Cleaned:** `... C. Based on your understanding of the poem...`
   - **Actions:** `remove_control_chars`, `remove_indd_footer`, `remove_datetime_timestamp` (`HIGH_CONFIDENCE`)

4. **Social Science Historical Dates Preserved (30-Page Representative Validation):**
   - Preserved dates include `1867-1912`, `1869`, `1880`, `1894-1895`, `1919`, `1914ஆம் ஆண்டில்`, `15 August 1947`, `கி.பி. 1914` while stripping `10th_History_Unit_1_TM.indd 2 10-02-2023 12:10:31 |`.

---

## 4. Integration Points

- **Centralized Engine:** `corpus_engine/ocr_cleaning/ocr_artifact_cleaner.py` (`OCRArtifactCleaner`, `DocumentArtifactProfile`, `clean_academic_text`, `clean_question_and_options`).
- **Tamil Textbook Integration:** `corpus_engine/processors/tamil_textbook_integrator.py` routes cleaning through `clean_academic_text`.
- **Backend School Mode Services:**
  - `backend/app/services/content_quality.py` (`enrich_book_back_item`, `enrich_important_question_item`) cleans all questions, options, answers, and Important Questions via the centralized cleaner and attaches `raw_ocr_text`, `cleaning_actions`, and `cleaning_confidence`.
  - `backend/app/services/school_corpus_service.py` (`clean_textbook_page_text`) cleans textbook pages retrieved for AI Answer Intelligence context.

---

## 5. Validation & Regression Test Results

| Test Suite | Result | Details |
|---|---|---|
| `corpus_engine/tests/test_ocr_artifact_cleaner.py` | **16 / 16 PASSED** | Covers timestamps (`12/3/2022 12:25:41 pu \|`), trailing pipes vs. math pipes, document-level repeated headers/footers, historical date preservation, Tamil Unicode, math/science notation, options, numbering, publisher footers, control chars, immutability, idempotency, source page preservation, and exact Tamil screenshot regression. |
| 30-Page Representative Validation (all 6 doc types) | **PASSED** | 30 pages, 104 artefacts removed, historical dates preserved, 100% idempotent. |
| School Mode & Tamil Corpus Regression Suite | **11 / 11 PASSED** | Raw OCR untouched (`2,785` rows), English intact (`65` ch / `911` topics / `2,363` book-back), Tamil intact (`65` ch / `153` topics / `1,154` book-back), zero auto-verified OCR answers. |
| Frontend Build (`tsc && vite build`) | **PASSED** | Zero TypeScript or Vite errors; College Mode untouched. |
