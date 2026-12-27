# Tamil OCR Accuracy & Verification — 50-Question Benchmark Report

**Status:** Benchmark Complete — **Bulk AI Answer Generation PAUSED Pending Review**
**OCR Providers Configured:** Tesseract (`True`, langs: `['eng', 'osd', 'tam']`), Gemini Vision (`True`, model: `gemini-3.5-flash-lite`), Google Document AI (`False`)

---

## 1. Root-Cause Diagnosis (Where Corruption Occurs)

Comparing original source PDF pages against raw Tesseract OCR, cleaned OCR, and extracted questions proves that Tamil corruption originates from **three distinct upstream causes** (not frontend formatting):

1. **Tesseract Tamil Glyph Substitutions (Character Recognition):** Systematic misreads including `பொருளின்` → `வாருளின்`, `ஆண்டு` → `ஆண்ரு`, `மட்டுமே` → `மட்ருமே`, `நாடு` → `நாரு`, `செய்து` → `சசய்து`, `கையெழுத்திடப்பட்ட` → `கைமழுத்திடப்பட்ட`, and math symbols (`g = 9.8` → `= 9`, `B` → `72`).
2. **2-Column Reading-Order Interleaving:** Tesseract PSM 3 merges left and right columns horizontally on multi-column exercise pages (e.g., Maths TM p.13 merges Q1 and Q2 on the same line).
3. **MCQ Option Segmentation Loss:** Across all 133 Science TM MCQs from Tesseract-only extraction, **95 had 0 extracted options**, **26 had partial options (1–3)**, and only **12 had all 4 options**.

---

## 2. 50-Question Benchmark Baseline Validation (Tesseract-Only Gate Results)

| Category | Questions | `NEEDS_REVIEW` | `OCR_EXTRACTED` | `REJECTED` | Eligible for AI (Unverified Tesseract) | Glyph Corrupted | Interleaved | Complete MCQs |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Tamil | 10 | 0 | 10 | 0 | 0 | 0 | 0 | — |
| Mathematics | 10 | 4 | 6 | 0 | 0 | 3 | 1 | — |
| Science | 10 | 8 | 2 | 0 | 0 | 3 | 0 | 3/10 |
| Social Science | 10 | 6 | 4 | 0 | 0 | 5 | 0 | — |
| Tamil Public Exams | 10 | 0 | 10 | 0 | 0 | 0 | 0 | — |
| **Total** | **50** | **18** | **32** | **0** | **0** | — | — | — |

> **Safeguard Confirmed:** `0 / 50` unverified Tesseract Tamil questions were allowed through to AI answer generation. All corrupted or incomplete items are gated as `NEEDS_REVIEW`.

---

## 3. Multi-Engine Verification Results (Tesseract vs. Gemini Vision on Original PDF Page Images)

| Representative Page | PDF Image | Providers Run | Selected Provider | Tesseract vs. Vision CER | Tesseract vs. Vision WER | Quality Score (Tess / Vision) | Gate Status |
|---|---|---|---|---:|---:|---|---|
| Science TM (MCQ) (p.20) | [Page 20 PNG](file:///C:/Users/raghu/.gemini/antigravity/scratch/edufusion_ai/corpus_engine/data/phase5/tamil_benchmark_50/images/doc_5094_p020.png) | tesseract, gemini_vision | `gemini_vision` | 49.9% | 25.7% | 0.5 / 0.85 | `NEEDS_REVIEW` |
| Mathematics TM (2-Column) (p.13) | [Page 13 PNG](file:///C:/Users/raghu/.gemini/antigravity/scratch/edufusion_ai/corpus_engine/data/phase5/tamil_benchmark_50/images/doc_5093_p013.png) | tesseract, gemini_vision | `gemini_vision` | 51.6% | 44.2% | 0.46 / 0.7 | `NEEDS_REVIEW` |
| Social Science TM (History Eval) (p.22) | [Page 22 PNG](file:///C:/Users/raghu/.gemini/antigravity/scratch/edufusion_ai/corpus_engine/data/phase5/tamil_benchmark_50/images/doc_5095_p022.png) | tesseract, gemini_vision | `gemini_vision` | 47.0% | 21.2% | 0.61 / 0.85 | `NEEDS_REVIEW` |
| Tamil Textbook (Evaluation) (p.26) | [Page 26 PNG](file:///C:/Users/raghu/.gemini/antigravity/scratch/edufusion_ai/corpus_engine/data/phase5/tamil_benchmark_50/images/doc_5097_p026.png) | tesseract, gemini_vision | `tesseract` | N/A | N/A | 0.7 / N/A | `OCR_EXTRACTED` |
| Tamil Public Exam (p.1) | [Page 1 PNG](file:///C:/Users/raghu/.gemini/antigravity/scratch/edufusion_ai/corpus_engine/data/phase5/tamil_benchmark_50/images/doc_13_p001.png) | tesseract, gemini_vision | `gemini_vision` | 46.0% | 11.8% | 0.85 / 0.85 | `NEEDS_REVIEW` |

---

## 4. Side-by-Side Comparison (Original PDF Image vs. Tesseract vs. Multi-Engine Verified)

### Science TM (MCQ) — `Tamil Medium Books/10th_Science_TM_Text.pdf` (Page 20)
- **Original PDF Page Image:** [doc_5094_p020.png](file:///C:/Users/raghu/.gemini/antigravity/scratch/edufusion_ai/corpus_engine/data/phase5/tamil_benchmark_50/images/doc_5094_p020.png)
- **Tesseract Excerpt:** `ஓ  “ திருப்புத்திறனின்‌ திசை, பொருட்களில்‌ வலஞ்சுழியாக இருப்பின்‌ எதிற்குறியாகவும்‌, இடஞ்சுழியாக இருப்பின்‌ நேற்குறியாகவும்‌ கொள்ளப்படுவது மரபாகும்‌  விசையின்‌ அலகு Sl முறையில்‌ நியூட்டன்‌ (N) மற்றும்‌ CGS அலகு முறையில்‌ டைன்‌ (dyne) ஆகும்‌`
- **Selected Multi-Engine (`gemini_vision`) Excerpt:** `* திருப்புத்திறனின் திசை, பொருட்களில் வலஞ்சுழியாக இருப்பின் எதிர்குறியாகவும், இடஞ்சுழியாக இருப்பின் நேர்க்கurியாகவும் கொள்வது மரபாகும் * விசையின் அலகு SI முறையில் நியூட்டன் (N) மற்றும் CGS அலகு முறையில் டைன் (dyne) ஆகும். * கணத்தாக்கு மதிப்பானது (J) விசை (F) ம`
- **Disagreements Logged:** Significant disagreement between Tesseract and Gemini Vision (CER=49.86%, WER=25.73%).

### Mathematics TM (2-Column) — `Tamil Medium Books/10th_Mathametics Tamil Medium_Text.pdf` (Page 13)
- **Original PDF Page Image:** [doc_5093_p013.png](file:///C:/Users/raghu/.gemini/antigravity/scratch/edufusion_ai/corpus_engine/data/phase5/tamil_benchmark_50/images/doc_5093_p013.png)
- **Tesseract Excerpt:** `ம அ  1.4 உறவுகள்‌ (Relations)  நம்‌ அன்றாட வாழ்வில்‌ இரு பாருள்கள்‌ சில விதிகளுக்குட்பட்ரு ஒன்றுக்கொன்று தொடர்பில்‌ இருப்பதை நாம்‌ காண்கிறோம்‌. அந்த இரண்ரு பொருள்களும்‌ ஒரு சில விதிகளுக்குட்பட்ரு அத்‌சதொடர்பை ஏற்படுத்துகின்றன. அவ்வாறனில்‌, `
- **Selected Multi-Engine (`gemini_vision`) Excerpt:** `1.4 உறவுகள் (Relations)  நம் அன்றாட வாழ்வில் இரு பொருள்கள் சில விதிகளுக்குட்பட்டு ஒன்றுக்கொன்று தொடர்பில் இருப்பதை நாம் காண்கிறோம். அந்த இரண்டு பொருள்களும் ஒரு சில விதிகளுக்குட்பட்டு அத்தொடர்பை ஏற்படுத்துகின்றன. அவ்வாறெனில், அத்தொடர்பை எப்படி வெளிப்படுத்தலாம்?`
- **Disagreements Logged:** Significant disagreement between Tesseract and Gemini Vision (CER=51.64%, WER=44.16%).

### Social Science TM (History Eval) — `Tamil Medium Books/10th_Social Science_TM_Text.pdf` (Page 22)
- **Original PDF Page Image:** [doc_5095_p022.png](file:///C:/Users/raghu/.gemini/antigravity/scratch/edufusion_ai/corpus_engine/data/phase5/tamil_benchmark_50/images/doc_5095_p022.png)
- **Tesseract Excerpt:** `6 க்‌ 1 சறியான விடையைத்‌  தேர்வு செய்யவும்‌  1. முதல்‌ உலகப்போரின்‌ இறுதியில்‌ நிலைகுலைந்து போன மூன்று பெரும்‌ பேரரசுகள்‌ யாவை? அ) ஜெர்மனி,  உதுமானியர்‌  ஆ) ஜெர்மனி, ஆஸ்திரிய- ஹங்கேரி, ரஷ்யா இ) ஸ்பெயின்‌, போர்ச்சுகல்‌, இத்தாலி FF) ஜெர்மனி, `
- **Selected Multi-Engine (`gemini_vision`) Excerpt:** `பிற்சி  I சரியான விடையைத் தேர்வு செய்யவும் 1. முதல் உலகப்போரின் இறுதியில் நிலைகுலைந்து போன மூன்று பெரும் பேரரசுகள் யாவை? அ) ஜெர்மனி, ஆஸ்திரிய-ஹங்கேரி, உதுமானியர் ஆ) ஜெர்மனி, ஆஸ்திரிய-ஹங்கேரி, ரஷ்யா இ) ஸ்பெயின், போர்ச்சுகல், இத்தாலி ஈ) ஜெர்மனி, ஆஸ்திரிய-ஹங்கேரி`
- **Disagreements Logged:** Significant disagreement between Tesseract and Gemini Vision (CER=46.97%, WER=21.25%).

---

## 5. Next Steps (Awaiting Review)

- **Bulk AI answer generation remains paused** per instructions.
- Corrupted/unverified Tamil questions are now isolated in the frontend **OCR & Structure Review Queue** and blocked from AI guessing at the backend safeguard layer.
- Once this 50-question benchmark is reviewed, we can run Vision-backed page verification selectively on evaluation/exercise pages only (~140 pages across the 4 Tamil textbooks) to promote verified Tamil questions to `STRUCTURE_VERIFIED`.