# Tamil Nadu Class 10 Corpus Processing Engine (`corpus_engine/`)

An independent, offline, resumable document-processing pipeline that transforms Tamil Nadu State Board (Samacheer Kalvi) Class 10 / SSLC PDFs into a structured academic corpus (SQLite + JSONL + CSV) without modifying original PDFs or touching the EduLearn AI student database (`edufusion.db`).

## Directory Structure

```
corpus_engine/
├── config/           # Paths, verified textbook metadata, watermark rules, status constants
├── scanners/         # Streaming inventory scanner + SHA-256 hashing
├── classifiers/      # Conservative subject/medium/exam-type/syllabus-scope classifier
├── extractors/       # 3-Tier PyMuPDF extractor + pluggable OCR interface
├── deduplication/    # SHA-256 exact file dedup + content-based question dedup
├── processors/       # SQLite corpus DB, structured question extractor, batch pipeline
├── validators/       # 9-check quality validation engine
├── exporters/        # JSONL & CSV exporters
├── reports/          # Readable Markdown & JSON processing reports
├── tests/            # Automated pytest suite (12+ unit & sample tests)
├── data/             # Generated offline outputs (inventory, extracted_text, questions, answers, reports, database)
├── requirements.txt
└── run.py            # CLI entry point
```

## Installation

```bash
cd corpus_engine
pip install -r requirements.txt
```

## Exact Execution Commands

### 1. Run Automated Tests
```bash
cd corpus_engine
python -m pytest tests/ -v
```

### 2. Scan Full Inventory & Process Priority 1 Only (21 Public Exam Papers + 8 Official Textbooks)
```bash
cd corpus_engine
python run.py --scan --priority 1 --batch-size 5 --export --report
```

### 3. Resume Interrupted Priority Processing (Skips Already Processed Files)
```bash
python run.py --priority 1 --batch-size 5 --export --report
```

### 4. Retry Failed Documents Only
```bash
python run.py --retry-failed --export --report
```

### 5. Process Other Priority Tiers (Only When Approved)
- Priority 2 (8 Answer Guides): `python run.py --priority 2 --batch-size 4 --export --report`
- Priority 3 (District Quarterly / Half-Yearly / Mid-Term / Model): `python run.py --priority 3 --batch-size 25 --export --report`
- Priority 4 (Revision / Unit Tests / Other): `python run.py --priority 4 --batch-size 25 --export --report`

### 6. Phase 5 — Academic Content Completion & Answer Intelligence Engine
Extracts all 8 answer guides, matches answers to the 2,363 book-back questions with strict provenance, enriches Science & Social Science chapter topics, validates Tamil OCR readiness, runs the Answer Verification Engine, and exports all 6 JSONL/CSV artifacts to `data/phase5/`:
```bash
cd corpus_engine
python run_phase5.py
python -m pytest tests/test_phase5_answer_intelligence.py -v
```

### 7. Enabling Tamil OCR (Optional Prerequisite)
- **Offline Tesseract:** Download `tam.traineddata` from `https://github.com/tesseract-ocr/tessdata_best/raw/main/tam.traineddata` into `C:\Program Files\Tesseract-OCR\tessdata\tam.traineddata` and verify via `tesseract --list-langs`.
- **Gemini Vision OCR:** Configure `GEMINI_API_KEY` in `backend/.env` and re-run `python run_phase5.py`.
