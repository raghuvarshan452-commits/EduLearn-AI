# EduLearn AI

**An Adaptive AI-Powered Learning and Exam Preparation Platform**

EduLearn AI is a full-stack educational technology platform designed to unify syllabus-grounded study material processing, active recall, adaptive assessment, and exam-driven study planning across two dedicated academic modes: **College Mode** (university semester exams) and **School Mode** (Tamil Nadu Class 10 SSLC Samacheer Kalvi).

---

## Problem Statement

Students preparing for university semester exams and state board public examinations typically juggle disconnected tools—PDF readers, note apps, static timetables, YouTube lectures, flashcard apps, and unverified AI chatbots. Generic AI tools frequently hallucinate outside the student's syllabus, lose track of source provenance, ignore real exam deadlines, and fail to adapt daily study schedules when a student struggles with a topic or misses a study session.

## Core Innovation

EduLearn AI places the **examination schedule and verified academic sources** at the center of a connected learning loop:

```text
Exam Timetable & Daily Study Capacity
        ↓
Uploaded Materials / YouTube Lectures / Samacheer Kalvi Corpus
        ↓
Topic Extraction → Grounded Smart Summaries (SOURCE_VERIFIED / AI_ENRICHED / UNKNOWN)
        ↓
Independent Question Bank → SM-2 Flashcards & Adaptive Quizzes
        ↓
Topic Mastery Analytics & 3-Tier Knowledge Map
        ↓
AI Study Coach ("What to study next & why") & Adaptive Study Calendar
```

Every module shares consistent student-owned data models, preserves source provenance, and keeps quiz mastery distinct from flashcard review accuracy.

---

## Learning Modes & Main Features

### 1. College Mode (University & Higher Education)
- **Exam Schedule & Priority Engine:** Timetable upload/entry with configurable urgency, workload, weakness, and revision weighting.
- **Study Materials & Topic Tree:** 2-step AI/heuristic alignment verification (`Verify Study Material` → upload & topic extraction) supporting PDF, DOCX, PPTX, TXT, CSV, XLSX, and images, with magic-byte & ZIP-bomb validation and safe deletion.
- **Smart Summaries & Provenance:** Structured university study notes with explicit provenance classification (`SOURCE_VERIFIED`, `AI_ENRICHED`, `UNKNOWN`).
- **Independent Question Bank:** Mark-allocated (`2 Marks`, `5 Marks`, `10+ Marks`) reusable question bank linked to summaries/topics, with 1-click **Add to Flashcards** and **Practice as Quiz**.
- **Active-Recall Flashcards (SM-2):** Spaced repetition scheduling (`Again`, `Hard`, `Good`, `Easy`) with preserved historical review logs (`ON DELETE SET NULL`) and explicit calendar synchronization.
- **Adaptive Quizzes:** Timed multi-question exam interface with question palette, review marking, server-side duplicate-submission guard, score feedback, and automatic topic mastery updates.
- **YouTube Learning Studio:** URL validation, transcript-grounded study notes, subject/topic association, and lecture-to-flashcard/quiz generation.
- **Knowledge Map & Learning Analytics:** 3-tier relationship classification (`STRUCTURAL_VERIFIED`, `EXPLICIT_ASSOCIATION`, `AI_SUGGESTED`), quiz mastery vs. flashcard accuracy breakdown, study streak tracking, and AI Study Coach recommendations.
- **Adaptive Study Calendar:** Capacity-constrained daily study planner with manual task CRUD, completion timestamp tracking, focus timer, and missed-session rescheduling.

### 2. School Mode (Tamil Nadu Class 10 SSLC — Samacheer Kalvi)
- **Dedicated Class 10 Workspace:** Separate onboarding profile (`English Medium` and `Tamil Medium`) with 6 dedicated views: **School Dashboard**, **Subjects & Chapters**, **Book-Back Practice**, **Important Questions**, **Study Planner**, and **Class 10 Profile**.
- **Read-Only Textbook & Exam Corpus:** Queries `tn_class10_corpus.db` in read-only mode without modifying textbook records.
- **Tamil OCR & Mathematical Verification Pipeline (`corpus_engine/`):** Multi-engine Tamil OCR verification (Tesseract + Gemini Vision), KaTeX mathematical expression rendering, SymPy independent math verification, Tamil script hygiene checks, and human-in-the-loop official answer-key approval workflows.

---

## Architecture & Technology Stack

```text
edufusion_ai/
├── backend/              # FastAPI REST API, SQLAlchemy 2 ORM, Pydantic v2, AI & adaptive services
│   ├── app/
│   │   ├── api/          # Auth, Dashboard, Exams, Materials, Summaries, Question Bank, Flashcards, Quizzes, Calendar, Analytics, Knowledge Map, AI Coach, School, OCR Review
│   │   ├── core/         # Config, JWT/bcrypt security, SQLite WAL/FK DB setup, rate limiter
│   │   ├── models/       # College Mode & School Mode ORM models
│   │   ├── schemas/      # Pydantic v2 request/response schemas
│   │   ├── services/     # Gemini client, grounding, SM-2, SymPy math verifier, corpus service
│   │   └── youtube_learning/
│   ├── tests/            # Pytest regression suites (isolated temporary SQLite DBs)
│   └── migrate_db.py     # Idempotent SQLite migration runner
├── frontend/             # React 18 + TypeScript + Vite + Tailwind CSS
│   ├── src/
│   │   ├── components/   # College Mode & School Mode views + shared UI primitives
│   │   ├── context/      # AuthContext & AppContext
│   │   ├── services/     # Fetch API client (api.ts)
│   │   └── test/         # Vitest + React Testing Library unit/component suites
│   └── e2e/              # Playwright end-to-end browser test suite
├── corpus_engine/        # TN Class 10 Samacheer Kalvi ingestion, OCR cleaning & verification source code
└── docs/                 # Architecture guides, developer setup, and phase audit/verification reports
```

- **Frontend:** React 18, TypeScript, Vite 6, Tailwind CSS, Recharts, KaTeX, Lucide Icons, Vitest, React Testing Library, Playwright.
- **Backend:** Python, FastAPI, Uvicorn, SQLAlchemy 2, Pydantic v2, PyJWT, bcrypt, SymPy, PyMuPDF, pypdf, python-docx, python-pptx, openpyxl, `google-genai`.
- **Database:** SQLite (WAL mode + `PRAGMA foreign_keys=ON` for local/single-instance use; PostgreSQL recommended for multi-instance production).

---

## Installation & Setup

### 1. Backend Setup
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate  |  macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```
Edit `backend/.env` and configure `SECRET_KEY` and `GEMINI_API_KEY` (leave `GEMINI_API_KEY` empty for offline/non-AI testing).

### 2. Frontend Setup
```bash
cd frontend
npm install
```

### 3. Database Initialization
Database tables and idempotent SQLite migrations run automatically during FastAPI startup (`app/main.py` lifespan). No manual schema creation is required for local SQLite development.

### 4. School Mode Corpus Setup
The School Mode corpus database (`corpus_engine/data/database/tn_class10_corpus.db`) and extracted textbook files are excluded from Git. See [docs/architecture/CORPUS_PROVISIONING.md](docs/architecture/CORPUS_PROVISIONING.md) for the expected directory structure, local build steps via `corpus_engine/`, and missing-corpus fallback behavior.

---

## Running Locally

### Start Backend API (`http://127.0.0.1:8000`)
```bash
cd backend
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

### Start Frontend Web App (`http://localhost:5173`)
```bash
cd frontend
npm run dev
```

---

## Testing

See [docs/development/LOCAL_SETUP_AND_TESTING.md](docs/development/LOCAL_SETUP_AND_TESTING.md) for full details.

- **Backend Regression (11 suites, isolated temp DBs):**
  ```bash
  cd backend
  python -m pytest tests/test_phase2e6_e2e_workflows.py tests/test_phase2e5_summary_question_bank.py tests/test_phase2e4_youtube_knowledge_map.py tests/test_phase2e3_flashcard_review_migration.py tests/test_phase2e3_crud_integration.py tests/test_phase2e2_flashcard_analytics.py tests/test_phase2e1_coach_calendar.py tests/test_phase2a_security_hardening.py tests/test_phase2b_backend_stability.py tests/test_phase2c_ai_reliability.py tests/test_timetable_scheduling.py -q
  ```
- **Frontend Unit & Component Tests (Vitest):**
  ```bash
  cd frontend
  npm run test:run
  npm run test:coverage
  ```
- **Frontend TypeScript & Production Build:**
  ```bash
  cd frontend
  npx tsc --noEmit
  npm run build
  ```
- **Playwright Browser E2E (against isolated test server):**
  ```bash
  cd frontend
  npm run test:e2e
  ```

---

## Security Notes

- Never commit `.env` files, API keys, JWT signing secrets, SQLite `.db` files, or user-uploaded documents.
- `GEMINI_API_KEY` is strictly server-side and never exposed to the frontend bundle.
- Production deployments (`ENVIRONMENT=production` or `staging`) fail fast on startup if `SECRET_KEY` is missing, weak (`< 32` chars), or matches a default placeholder.
- OCR review endpoints (`/api/v1/ocr-review/*`) require explicit reviewer authorization (`OCR_REVIEWER_EMAILS` allowlist or `X-OCR-Reviewer-Key`) and enforce `Path.is_relative_to()` traversal containment.
- Known production-hardening items (distributed Redis rate limiting, PostgreSQL + Alembic migration pipeline, HTTP security headers, JWT revocation, frontend code splitting, and modal focus trapping) are documented in [docs/phase-reports/EDULEARN_PHASE_2I_INITIAL_AUDIT.md](docs/phase-reports/EDULEARN_PHASE_2I_INITIAL_AUDIT.md).

---

## Current Development Status

| Milestone | Status | Verified Baseline |
|---|---|---|
| Phases 2A–2E.6 (Security, Stability, AI Grounding, College Integration) | Completed | 45/45 backend pytest tests passing |
| Phases 2F–2H (Frontend Browser Verification, Vitest & Playwright E2E) | Completed | 29/29 Vitest (47.08% stmts), 7/7 Playwright E2E, 0 TS errors, production build passing |
| Phase 2I (Production Readiness & Security Audit) | Audit Complete | Readiness score 68/100; remediation roadmap documented in `docs/phase-reports/` |
| School Mode Tamil OCR & Official Answer-Key Recovery | Controlled Pilot Verified | 20/20 ground-truth + 30-page pilot + Exercise 3.20 official key verified; bulk OCR intentionally paused pending human validation gates |
