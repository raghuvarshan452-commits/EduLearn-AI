# Local Setup & Testing Guide

## Prerequisites

- **Python:** 3.11+ (tested on Python 3.14 on Windows)
- **Node.js:** 18+ with npm
- **Google Chrome** (optional, required only for Playwright browser E2E tests)

## 1. Environment Configuration

### Backend (`backend/.env`)
```bash
cp backend/.env.example backend/.env
```
Fill in `GEMINI_API_KEY` if you want live AI generation; leave it blank for offline/deterministic testing. Never commit `backend/.env`.

### Frontend Environment Variables
The Vite frontend uses relative `/api/v1` requests proxied to the FastAPI backend (`http://127.0.0.1:8000` by default in `frontend/vite.config.ts`). No secret keys or `.env` files are required in `frontend/`. For Playwright E2E runs against an isolated server, optional test-only environment variables are supported:
- `PLAYWRIGHT_BASE_URL` (default: `http://127.0.0.1:5179`)
- `PLAYWRIGHT_CHROME_PATH` (default: local Chrome executable path)

## 2. Running the Application Locally

### Backend (FastAPI)
```bash
cd backend
pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

### Frontend (React 18 + Vite)
```bash
cd frontend
npm install
npm run dev
```

## 3. Automated Testing

### Backend Regression Suite (Pytest — Isolated Temp SQLite DBs)
```bash
cd backend
python -m pytest tests/test_phase2e6_e2e_workflows.py tests/test_phase2e5_summary_question_bank.py tests/test_phase2e4_youtube_knowledge_map.py tests/test_phase2e3_flashcard_review_migration.py tests/test_phase2e3_crud_integration.py tests/test_phase2e2_flashcard_analytics.py tests/test_phase2e1_coach_calendar.py tests/test_phase2a_security_hardening.py tests/test_phase2b_backend_stability.py tests/test_phase2c_ai_reliability.py tests/test_timetable_scheduling.py -q
```

### Frontend Unit & Component Tests (Vitest + React Testing Library)
```bash
cd frontend
npm run test:run
npm run test:coverage
```

### Frontend TypeScript & Production Build
```bash
cd frontend
npx tsc --noEmit
npm run build
```

### End-to-End Browser Tests (Playwright)
Run against an isolated temporary SQLite database and dedicated local backend/Vite test ports (e.g., `8011` and `5179`) so development databases are never modified:
```bash
cd frontend
npm run test:e2e
```
