# TAMIL OCR 300-DPI BENCHMARK REPORT

**Project:** EduLearn AI — Tamil Nadu State Board Class 10 Academic Intelligence  
**Date:** December 2026  
**Engine Tested:** `AutoOCRRouter` → `TesseractLocalOCREngine` (`tesseract 5.5.0`, `300 DPI`, `tam+eng`, `--psm 6`)  
**Raw OCR Outputs Directory:** `corpus_engine/data/phase5/tamil_ocr_benchmark/`  
**Bulk OCR Status:** **NOT RUN** (4 representative benchmark pages only; all `5,102` original PDFs in `C:\Users\raghu\Downloads\10th` untouched)

---

## 1. Environment & `AutoOCRRouter` Detection Verification

Verified directly via `AutoOCRRouter(db).environment_report()` and automated test `test_9_tamil_tesseract_eng_and_tam_detection_and_auto_ocr_router`:

```json
{
  "gemini_vision_available": false,
  "gemini_model": "gemini-2.5-flash",
  "tesseract_available": true,
  "tesseract_binary": "C:\\Program Files\\Tesseract-OCR\\tesseract.EXE",
  "tesseract_languages": ["eng", "osd", "tam"],
  "tamil_ocr_ready": true,
  "english_ocr_ready": true
}
```

- Both **`eng`** and **`tam`** are automatically detected.
- `AutoOCRRouter` successfully invokes `TesseractLocalOCREngine` with **`tam+eng`** at **300 DPI** and caches outputs in `ocr_cache` while preserving all prior `ocr_unavailable` audit rows in `tamil_ocr_results`.

---

## 2. Four-Page 300-DPI Benchmark Results

| # | Category | Source Document | Page | Time (s) | Total Chars | Tamil Chars (Words) | English Chars (Words) | Q# Detected | Garbage Symbols | Benchmark Status |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| 1 | **Tamil Textbook** | `Tamil and English Book/Class 10 Tamil Full Textbook 2025-2026 Download PDF New01.pdf` | 13 | 6.35 | 2,040 | 1,626 (189) | 56 (9) | 2 | 0 | **`NEEDS_REVIEW`** *(2-col merge)* |
| 2 | **Tamil Public Exam** | `Public Exam Question papers/10th-part-i-tamil-public-exam-mar-2023-tnkalvi-online.pdf` | 2 | 5.28 | 1,536 | 983 (118) | 134 (26) | 8 | 0 | **`BENCHMARK_ACCEPTABLE`** |
| 3 | **Tamil Answer Guide (Legacy Bamini)** | `tamil Medium Guides/10th Surya Social TM 2020-2021 Full Guide.pdf` | 15 | 4.77 | 1,686 | 1,230 (173) | 8 (3) | 3 | 2 | **`BENCHMARK_ACCEPTABLE`** |
| 4 | **Mixed Tamil + English (Science Public Exam)** | `Public Exam Question papers/10th-a-science-public-exam-mar-2024-tnkalvi-online.pdf` | 2 | 3.63 | 1,093 | 289 (44) | 413 (71) | 4 | 7 | **`NEEDS_REVIEW`** *(superscripts)* |

*Note: On Sample 4 (Mixed Tamil+English), English token recall against the digital PyMuPDF English layer was **`86.9%`** (`0.869`), with the lost tokens concentrated in Q3's scientific units (`J mol⁻¹ K⁻¹`).*

---

## 3. Visual & Linguistic Quality Evaluation (Raw OCR vs. 300-DPI Page Images)

Every raw `.txt` output was compared directly against its 300-DPI rendered PNG image:

### Sample 1 — Tamil Textbook Page (`1_tamil_textbook_p13`)
- **Tamil Character Recognition & Readability:** ~90%+ of words are readable Tamil Unicode (`அன்னை மொழியே!`, `திருக்குறளால்`, `பத்துப்பாட்டே! எட்டுத்தொகையே!`, `கற்பவை கற்றபின்...`, and both numbered exercise poems transcribed nearly verbatim).
- **Layout Defect Found (`--psm 6`):** The upper section is **2-column prose**; `--psm 6` read across both columns horizontally, interleaving left-column and right-column lines (e.g., `பாடலின் பொருள்` merged with `செமுமை மிக்க தமிழே!`).
- **Observed Character Substitutions:** `செழுமை` → `செமுமை` (`ழ` → `ம`), `செழுந்தமிழே!` → `செழுந்தமிமே!`, `நூல் வெளி` → `நூல் எவளி`, `இடம்பெற்றுள்ளன` → `= QLbaunmMierereor` (adjacent to decorative quill illustration), `மெய்ப்பொருளுரை` → `மய்ப்‌ஸபாொருளுரை`.
- **Verdict:** **`NEEDS_REVIEW`** — Requires `--psm 3` (automatic multi-column page segmentation) before bulk Tamil textbook extraction.

### Sample 2 — Tamil Public Exam Question Paper (`2_tamil_public_exam_p2`)
- **Tamil Character Recognition & Readability:** **~97%+ readability** across all 8 single-column questions (`4.` through `11.`) and all `(அ)`, `(ஆ)`, `(இ)`, `(ஈ)` options — even recognizing **Tamil numerals** (`௪`, `௬`, `ங`, `௭`) in Q9.
- **Minor Substitutions:** Q6 `(ஆ) அரு + துணை` → `(ஆ) AG + துணை` (cross-script `tam+eng` Latin bleed); Q9 Tamil numeral `௫` → `௬`.
- **Layout Preservation:** Excellent; question numbering, poetry indentations, and options preserved cleanly.
- **Verdict:** **`BENCHMARK_ACCEPTABLE`** (still requires human/post-OCR review before marking `VERIFIED`).

### Sample 3 — Tamil Answer Guide (`3_tamil_answer_guide_p15`, Legacy Bamini PDF)
- **Before vs. After:** Raw PyMuPDF extracted **0 Tamil Unicode characters** (pure legacy Bamini gibberish: `nfhol;l ,l=;fis epug;g[f.`). 300-DPI Tesseract recovered **`1,230` Tamil Unicode chars (`173` words)** across **all 15 fill-in-the-blanks questions + `விடை:` answers + Section III (`சரியான கூற்றைத் தேர்வு செய்யவும்`)**.
- **Minor Artifacts:** Decorative left-margin dots/borders transcribed as leading `:` or `|` or `ட்‌`; `II. கோடிட்ட இடங்களை நிரப்புக.` → `Il. கோமழட்ட இடங்களை நிரப்புக.`; blank underscores (`_____`) omitted.
- **Verdict:** **`BENCHMARK_ACCEPTABLE`** for prose/Social Science Tamil guides (with simple leading-punctuation cleanup).

### Sample 4 — Mixed Tamil + English Page (`4_mixed_tamil_english_p2`, Science Public Exam Mar 2024)
- **Prose & MCQ Quality:** **~95% Tamil readability** and **`86.9%` English token recall** across Q1, Q2, and Q4, completely unaffected by the large diagonal `tnkalvi.online` watermark!
- **Scientific Formula Failure (Q3):**
  - **Actual Image:** `3.81 J மோல்⁻¹ K⁻¹` / `(d) 8.31 J mol⁻¹ K⁻¹`
  - **Raw OCR:** `3.81] மோல்‌” 11 1` / `(ல) 831] ௦ 11 1`
  - Negative superscripts (`⁻¹`), unit `J`, and `(d)` were corrupted.
- **Verdict:** **`NEEDS_REVIEW`** — Suitable for prose/MCQ bilingual extraction, **NOT** reliable for Physics/Mathematics superscripts or equations without Vision OCR or manual review.

---

## 4. Comparison With Existing OCR Audit History & Readiness Decision

| Table | Before Benchmark | After Benchmark | Notes |
|---|---:|---:|---|
| `tamil_ocr_results` | 4 rows (`ocr_unavailable` / `OCR_REQUIRED`) | **8 rows** (`4` prior `OCR_REQUIRED` preserved + `2` `BENCHMARK_ACCEPTABLE` + `2` `NEEDS_REVIEW`) | Complete audit history preserved via `(source_document, page_number, provider_name)` unique key. |
| `ocr_cache` | 8 rows | **12 rows** | All 4 `tesseract_local` (`tam+eng`) pages cached cleanly. |
| Tamil `textbook_chapters` / `book_back_questions` | `OCR_REQUIRED` (0 verified) | **Unchanged (`OCR_REQUIRED` / NOT auto-verified)** | Per strict policy: OCR completion never auto-marks academic content as `VERIFIED`. |

### Updated Tamil OCR Readiness Assessment
- **Technical Readiness (`AutoOCRRouter`):** **READY (`eng` + `tam` detected)** for **single-column Tamil prose, Tamil Public Exam papers, and legacy-Bamini Tamil Social Science/Tamil guides**.
- **Conditional Readiness (`NEEDS_REVIEW`):**
  1. **Multi-column Tamil textbooks** require switching from `--psm 6` to `--psm 3` (auto layout segmentation) before bulk processing.
  2. **Mathematics & Science formula/superscript pages** (`mol⁻¹ K⁻¹`, fractions, equations) require Gemini Vision OCR or human verification — Tesseract `tam+eng` alone corrupts exponents and math symbols.

---

## 5. Saved Artifacts & Safety Verification

- **Raw OCR Text Files (saved separately):**
  - `corpus_engine/data/phase5/tamil_ocr_benchmark/1_tamil_textbook_p13_raw_ocr.txt`
  - `corpus_engine/data/phase5/tamil_ocr_benchmark/2_tamil_public_exam_p2_raw_ocr.txt`
  - `corpus_engine/data/phase5/tamil_ocr_benchmark/3_tamil_answer_guide_p15_raw_ocr.txt`
  - `corpus_engine/data/phase5/tamil_ocr_benchmark/4_mixed_tamil_english_p2_raw_ocr.txt`
- **300-DPI Reference PNGs & JSON Metrics:** `corpus_engine/data/phase5/tamil_ocr_benchmark/tamil_ocr_benchmark_results.json`
- **Automated Tests:** `corpus_engine/tests/test_phase5_answer_intelligence.py` — **9 / 9 PASSED** (including `test_9_tamil_tesseract_eng_and_tam_detection_and_auto_ocr_router`).
- **Safety:** Zero bulk OCR executed; original `5,102` PDFs untouched; College Mode untouched; prior OCR audit history preserved.
