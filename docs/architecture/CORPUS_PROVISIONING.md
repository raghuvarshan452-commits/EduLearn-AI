# School Mode Corpus Provisioning Guide

EduLearn AI's **Tamil Nadu Class 10 SSLC School Mode** reads Samacheer Kalvi textbook chapters, book-back exercises, and public examination intelligence from a separate, strictly read-only SQLite corpus database.

To keep the Git repository lightweight and avoid distributing textbook-derived or generated OCR artifacts in version control, `corpus_engine/data/` is excluded via `.gitignore`.

## 1. Expected Corpus Database Location

```text
edufusion_ai/
└── corpus_engine/
    └── data/
        └── database/
            └── tn_class10_corpus.db   # Opened strictly read-only by SchoolCorpusService
```

The backend resolves this path relative to the repository root (`corpus_engine/data/database/tn_class10_corpus.db`) and opens it in SQLite read-only mode so student usage never mutates textbook or exam records.

## 2. How to Provision the Corpus Locally

The corpus ingestion, cleaning, and verification source code is included in `corpus_engine/`:

1. Install corpus engine Python dependencies:
   ```bash
   cd corpus_engine
   pip install -r requirements.txt
   ```
2. Place your legitimately obtained Samacheer Kalvi Class 10 source PDFs in `corpus_engine/data/textbooks/` (excluded from Git).
3. Run the corpus pipeline scripts from `corpus_engine/`:
   - `python run.py` — base textbook extraction and SQLite corpus build.
   - `python run_phase5.py` — academic content structuring and book-back/public exam indexing.
   - `python run_tamil_recovery.py` — Tamil medium OCR recovery pipeline (requires local Tesseract 5+ with `tam+eng` traineddata and/or configured Gemini Vision verification).
4. Alternatively, copy an already-built `tn_class10_corpus.db` from your internal team storage directly into `corpus_engine/data/database/tn_class10_corpus.db`.

## 3. Behavior When the Corpus Database Is Missing

- **College Mode** is completely unaffected and continues to operate normally using `backend/edufusion.db` (or the configured `DATABASE_URL`).
- **School Mode** remains accessible for Class 10 profile configuration and study planner setup, while corpus-backed endpoints (Subjects & Chapters, Book-Back Practice, Important Questions) gracefully report empty/unavailable corpus data rather than crashing the backend process.
