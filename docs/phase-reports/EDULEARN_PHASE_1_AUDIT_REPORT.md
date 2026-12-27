# EduLearn AI — Phase 1: Complete Technical Audit Report

**Audit Date:** 2026-12-26  
**Project Location:** `C:\Users\raghu\.gemini\antigravity\scratch\edufusion_ai`  
**Audit Mode:** STRICTLY READ-ONLY (zero source files modified, zero databases altered, zero dependencies installed/removed)  

---

## 1. Executive Summary

EduLearn AI is a dual-mode adaptive learning and exam-preparation platform serving both **College Mode** (generic university exam prep with uploaded materials, AI summaries, SM-2 flashcards, adaptive quizzes, exam timetable scheduling, analytics, and YouTube Learning Studio) and **School Mode** (Tamil Nadu Class 10 SSLC Samacheer Kalvi corpus with Book-Back Practice, Important Questions, Study Planner, Tamil OCR verification pipeline, SymPy math verifier, and official back-of-book answer-key recovery).

### Key Findings
- **Strengths:** Clean React 18 + TypeScript + Tailwind frontend compiling with `0` TypeScript errors; well-structured FastAPI backend with consistent `user_id` scoping on core student routes; genuinely impressive TN Class 10 School Mode corpus (`81.4 MB` read-only SQLite DB), SymPy mathematical answer verification engine, Tamil script hygiene validator, and 350-DPI official answer-key recovery workflow.
- **Critical Blockers (P0):**
  1. **Unauthenticated 17-endpoint `/api/v1/ocr-review/*` router** exposed in `backend/app/main.py` allowing any unauthenticated network client to overwrite server-side JSON approval/dataset files on disk.
  2. **Hardcoded fallback JWT `SECRET_KEY`** in `backend/app/core/config.py:32` enabling full JWT forgery if unset in production.
  3. **`backend/app/schemas/exam.py:54-59` duplicate `TimetableConfirmResponse`** referencing `ExamResponse` before definition (`NameError` risk on direct import) and missing `pydantic-settings` / `sympy` in `backend/requirements.txt`.
- **High-Impact Functional & Integration Defects (P1):**
  - `DashboardView.tsx` Weak Topics widget has a schema mismatch (`Topic[]` vs `AnalyticsTopicItem[]`), rendering blank topic names and fallback bars.
  - `OnboardingWizard.tsx:97-107` unmounts before `confirmTimetable()` finishes, making Step 4 unreachable.
  - `adaptive_engine.py:492-496, 689-693` infinitely duplicates `[Catch-up]` tasks when `reschedule-missed` is called repeatedly, and quiz-triggered task insertion bypasses daily capacity checks (`adaptive_engine.py:377-410`).
  - `GeminiAIService` lacks HTTP timeouts, retries, and rate limiting, and silently falls back to hardcoded AI-History/DFS templates (`claude_service.py`) and hardcoded CS/BIOS quiz distractors (`quiz_engine.py:40-59`) for *any* subject.
  - Zero rate limiting on `/auth/login`, `/auth/register`, and all College/YouTube LLM endpoints; `bcrypt>=4.0` 72-byte UTF-8 crash risk on multi-byte Tamil passwords.
  - **0 frontend automated tests** and 10/23 backend test suites lacking isolated DB fixtures or mocking live Gemini calls.

### Overall Implementation Completion Estimate: **~63%** (Production-Readiness Weighted)

| Dimension | Weight | Score | Evidence Basis |
|---|---:|---:|---|
| **Functional Completeness** | 35% | 74% | Core College & School features exist; missing standalone Question Gen API, PDF Knowledge Map, manual Exam/Task/Flashcard CRUD, College navbar search, and pagination in School Mode. |
| **Integration Completeness** | 25% | 62% | Broken handoffs: Flashcards → Mastery/Calendar, Materials → Calendar sync, Multi-topic/YouTube Quiz → Topic mastery, Analytics → QuizView subject selection, Dashboard Weak Topics schema mismatch. |
| **Reliability & Security** | 25% | 55% | 2 P0 security vulnerabilities, no global rate limiting, import-time `migrate_db.py` mutating user settings (`daily_hours_weekend`), SQLite missing WAL/`busy_timeout`, hardcoded LLM fallbacks, unmocked timeouts. |
| **Testing & Validation** | 15% | 52% | `101/103` corpus tests pass, `47/48` executed isolated backend tests pass, `tsc` & `vite build` pass; `0` frontend tests, `2` stale corpus tests failing, `1` backend suite failing, `1` timing out, `789+` deprecation warnings. |
| **Weighted Total** | **100%** | **63.0%** | `0.35(74) + 0.25(62) + 0.25(55) + 0.15(52) = 62.95%` |

---

## 2. Project Architecture & Dependency Overview

### High-Level Architecture
- **Frontend (`frontend/`):** React `18.3`, TypeScript, Vite `6.4.3`, Tailwind CSS, KaTeX, Recharts, Lucide icons. Uses client-side state routing (`AppContext.currentView`) — no `react-router-dom`. Proxies `/api` to `http://127.0.0.1:8000` (`frontend/vite.config.ts:10-13`).
- **Backend (`backend/`):** FastAPI + SQLAlchemy 2.0 + Pydantic v2 (`app/main.py` mounts 14 routers, 86 routes under `/api/v1`). Synchronous request handlers for both DB and Gemini SDK calls.
- **Databases (SQLite):**
  - `backend/edufusion.db` (`4.48 MB`, 24 tables): Application user data, College Mode entities, YouTube records, School Mode user progress & AI answer cache (`school_generated_answers`).
  - `corpus_engine/data/database/tn_class10_corpus.db` (`81.39 MB`, 23 tables): Read-only TN Class 10 SSLC textbook/exam/answer-guide corpus accessed via SQLite URI `?mode=ro`.
  - **Stray file:** Root `edufusion.db` (`0 bytes`) created when scripts were invoked from repo root instead of `backend/`.
- **Offline Corpus & OCR Pipeline (`corpus_engine/`):** Multi-engine OCR (`TesseractLocalOCREngine`, `GeminiVisionOCREngine`, `GoogleDocumentAIOCREngine`), layout/column region extractor, 280/300-DPI `MathematicalOCREngine`, centralized `OCRArtifactCleaner`, `TamilMCQExtractor`, immutable 20-page ground-truth backup, 30-page pilot, and Exercise 3.20 official answer-key recovery.

### Dependency Audit
- **Frontend (`frontend/package.json`):** Clean minimal dependencies (`react`, `react-dom`, `katex`, `@types/katex`, `lucide-react`, `recharts`, `canvas-confetti`). **Missing:** Any test runner (`vitest`/`jest`/`playwright`) or ESLint/Prettier scripts.
- **Backend (`backend/requirements.txt`):**
  - **Missing required runtime dependencies:** `pydantic-settings` (imported at `app/core/config.py:3`), `sympy` (imported at `app/services/math_answer_verifier.py:21`), `openpyxl` (used for Excel parsing), `pymupdf` (`fitz`, used by `ocr_review.py` → `corpus_engine`).
  - **Unused/redundant dependencies:** `passlib[bcrypt]` (replaced by direct `bcrypt` calls in `app/core/security.py:13-20`); dead `ANTHROPIC_API_KEY` and `import anthropic` (`claude_service.py:24-27`).
- **Unused / Obsolete Files:**
  - Root `edufusion.db` (0 bytes).
  - `frontend/src/components/demo/DemoWalkthroughBar.tsx` (0 imports).
  - `frontend/src/context/AuthContext.tsx:58-68` (`loginDemo`) & `frontend/src/services/api.ts:205` (`seedDemo`, plus 8 other unused API client methods).
  - `backend/app/services/gemini_service.py:267-297, 416-451` (unwired dead methods: `generateTwoMarkQuestions`, `generateShortAnswers`, `generateLongAnswers`, `generateStudyCoachRecommendation`).
  - `backend/app/main.py:5` (`StaticFiles` imported, unused).

---

## 3. Frontend Audit (`frontend/`)

- **TypeScript (`npx tsc --noEmit`):** 0 errors. **Production Build (`npm run build`):** 0 errors (`16.61s`, main JS chunk `1,241.69 kB` > `500 kB` warning — no route/view code-splitting).
- **Routing (`src/App.tsx:147-196`):** State-only routing (`AppContext.currentView`); no URL sync, so browser Back/Forward and deep links fail and refresh resets to dashboard.
- **API Client (`src/services/api.ts`):** Does not clear JWT/redirect on mid-session HTTP `401` (`api.ts:26-35`); FastAPI `422` array `detail` coerces to `[object Object]`; 9 exported methods are unused.
- **Global UI & College Mode Page Connectivity:**
  - `Navbar.tsx:87-96`: College Mode search bar is a **complete no-op** (`quickMatches` returns `[]` outside School Mode).
  - `OnboardingWizard.tsx:97-107`: Calls `updateUser({ is_onboarded: true })` **before** `confirmTimetable()`, unmounting the wizard prematurely and making Step 4 unreachable.
  - `DashboardView.tsx:36, 52-54, 466-482`: Weak Topics expects `Topic[]` (`top.id`, `top.name`, `top.current_mastery_pct`) while `/analytics/overview` returns `AnalyticsTopicItem[]` (`topic_id`, `topic_name`, `accuracy_pct`) → blank labels & fallback bars; broken Tailwind class `bg-[#FDF0EE]0` (`:478`); hardcoded exam time `"10:00 AM - 1:00 PM"` (`:426`); hardcoded capacity labels (`:110-112`); `"Calender"` typo (`:349`); UTC date bug (`:39`); non-interactive `MiniCalendarStrip`; no-op Weekly/Monthly toggle in `StudyActivityChart.tsx:26, 56-62`.
  - `SubjectsView.tsx`: Dead `semester` form field (`:26, :220-221`); missing loading/error/empty states for priorities.
  - `CalendarView.tsx`: Broken class `bg-[#EEF2EA]/70/70` (`:593`); hardcoded `09:00` timeline start and `10m` break (`:131-162`); silent `console.error` on failures.
  - `StudyMaterialsView.tsx`: `selectedSubjectId` doesn't update after async `subjects` load (`:26`); uses native `alert()` (`:152`); status badge hardcoded green (`:574-576`).
  - `SummariesView.tsx`: `loading` state never rendered in JSX (`:33`); no default subject auto-selection.
  - `FlashcardsView.tsx`: `new Date()` recreated every render in `useMemo` deps (`:112, 131, 143`); stale closure in keyboard listener (`:198-231`); `&t=` YouTube URL bug (`:507`).
  - `QuizView.tsx`: Ignores `AppContext.selectedSubjectId` (`:29`), breaking "Practice Quiz" links from `AnalyticsView.tsx:177-182`; timer hits `0` without auto-submitting (`:102-109`).
  - `FocusTimerModal.tsx`: Legacy dark styling; `estimated_duration_min === 0` yields `NaN` and auto-completes immediately (`:14, 23, 46`).
  - `dateUtils.ts:6-27`: `new Date("YYYY-MM-DD")` parses as UTC midnight, shifting dates back 1 day in negative UTC offsets.
- **School Mode Views:** Significantly cleaner and consistently built on `src/components/ui/` with 100% real `/api/v1/school/*` wiring. Minor gaps: `BookBackPracticeView.tsx:238` (`limit: 40`) and `ImportantQuestionsView.tsx:78` (`limit: 50`) lack pagination; `ImportantQuestionsView.tsx:145` does not wrap `question_text` in `<MathText />`; `SchoolModeContainer.tsx:83` drops `chapterId` when navigating to Important Questions.

---

## 4. Backend Audit (`backend/`)

- **Initialization (`app/main.py:15-53`):** Executes `Base.metadata.create_all()` and `migrate_db.migrate()` at **module import time** instead of FastAPI `lifespan`, swallowing migration exceptions. Only `CORSMiddleware` is configured (no security headers, global rate limiter, or global exception handler).
- **Routers (14 routers, 86 routes under `/api/v1`):**
  - Core College Mode, YouTube Studio, and School Mode routers are cleanly authenticated with `Depends(get_current_user)` and aligned with `frontend/src/services/api.ts`.
  - **Disconnected / Mismatched Routes:**
    - `POST /api/v1/demo/seed` (`demo.py`): Frontend `api.ts:205` omits `X-Demo-Seed-Key` header (always 401/403).
    - `POST /api/v1/school/chapters/{chapter_id}/study-pack` (`school.py:297`): Not called by frontend.
    - `POST /api/v1/school/book-back/{id}/answer` (`school.py:414`): Backend defaults `improve_verified=True`, while `api.ts:288` omits the param when `false` (cannot disable improvement).
    - `GET/POST /api/v1/calendar/reschedule-preview` (`calendar.py:78-79`): Duplicate method binding.
    - **All 17 routes in `app/api/ocr_review.py`** are completely unauthenticated dev/review routes exposed in the main app.
- **Missing CRUD:** No manual Exam `POST`/`PUT`/`DELETE` (`exams.py`), no manual Calendar task `POST`/`DELETE` (`calendar.py`), no manual Flashcard `POST` or single-card `DELETE` (`flashcards.py`), no StudyMaterial `DELETE` (`materials.py`), no standalone Subject `POST` (`exams.py`).
- **Schema / Code Defects:** Duplicate `TimetableConfirmResponse` referencing `ExamResponse` before definition (`schemas/exam.py:54-59`); deprecated Pydantic v1 `class Config` & `UserResponse.from_orm()` (`auth.py:44,55,59,87,105`); raw `str(e)` leaked in HTTP 500 (`materials.py:196`); `ThreadPoolExecutor` leak on timeout in `material_verification_service.py:233,243`.

---

## 5. Database Audit

### Application Database (`backend/edufusion.db` — 24 tables, 4.48 MB)
- **User Isolation:** Good on core tables (`user_id` FK present; `PRAGMA foreign_keys=ON` enabled in `database.py:19`).
- **Critical Migration & Data-Integrity Risks:**
  - **No Alembic:** Uses ad-hoc SQLite-only `migrate_db.py`, which hardcodes `DB_PATH = .../backend/edufusion.db` (`migrate_db.py:4`) and **ignores `settings.DATABASE_URL`**.
  - **Silent User-Data Overwrite (`migrate_db.py:100-113`):** Every app startup executes `UPDATE users SET daily_hours_weekend = 6.0 WHERE daily_hours_weekend = 5.0` (silently overwriting users who kept or chose `5.0`, which is still the registration default in `auth.py:33`!).
  - **SQLite Concurrency Risk (`database.py:5-32`):** Missing `PRAGMA journal_mode=WAL` and `PRAGMA busy_timeout` → high risk of `database is locked` under concurrent requests.
  - **Missing Indexes & Constraints (`models/models.py`):** Most `user_id`, `subject_id`, `topic_id`, `quiz_id`, and `calendar_id` FKs in College Mode tables are **unindexed** (unlike `school_models.py`, which properly defines indexes and `UniqueConstraint`s). Missing unique constraints on `Summary(user_id, subject_id, topic_id, mode)`, `Exam(user_id, subject_id)`, and `YouTubeStudyRecord(user_id, video_id)`.
  - **Relationship / Export Gaps:** `Topic.quizzes` back-relationship missing (`models.py:135-140`); `YouTubeStudyRecord` omitted from `models/__init__.py`; `User` lacks ORM `cascade="all, delete-orphan"` for `YouTubeStudyRecord` and `School*` models.
  - **Orphaned Disk Files:** `exams.py:40` never deletes uploaded timetable files; `materials.py:193-196` leaves failed uploads on disk; `demo.py:99` deletes DB rows without unlinking files.
  - **Timezone Mixing:** Mixes deprecated naive `datetime.utcnow` with timezone-aware `datetime.now(timezone.utc)` (`security.py:24-26`) and local `datetime.now()` (`exams.py:73`).

### Corpus Database (`corpus_engine/data/database/tn_class10_corpus.db` — 23 tables, 81.39 MB)
- Properly opened strictly read-only (`?mode=ro`) by `SchoolCorpusService._connect_ro()` (`school_corpus_service.py:57-64`). Contains 5,102 documents, 3,525 book-back questions, 2,785 Tamil OCR pages, 11,870 extracted guide answers, and 2,363 question-answer matches.

---

## 6. AI Engine Audit

- **Fragmented Gemini Clients:** `GeminiAIService` (`gemini_service.py`) is bypassed by 4 other modules instantiating `genai.Client` directly (`ai_service.py:20-42`, `exam_note_generator.py:35-55`, `ocr_service.py:39-65`, `youtube_learning/transcript_service.py:166-176`), three of which skip `validate_ai_model()`. A new `genai.Client` is created on every single call.
- **College Mode AI Weaknesses:**
  - `GeminiAIService._call_gemini_raw()` (`gemini_service.py:54-99`) has **no HTTP timeout, no `max_output_tokens`, no retry/backoff, and no rate limiting**, and swallows all exceptions into `None`.
  - **Hardcoded Fallback Contamination:** When Gemini fails or is unconfigured, `AIService.generate_summary()` (`ai_service.py:240-255`) falls back to `ClaudeSummaryService` (`claude_service.py:60-646`), which injects hardcoded **History of AI / AI Winter / DFS** templates on keyword overlap and generic CS boilerplate for arbitrary subjects. Similarly, `QuizEngine._DOMAIN_DISTRACTORS` (`quiz_engine.py:40-59`) injects hardcoded CS/BIOS distractors ("BIOS initialization", "network routing protocols") into extractive fallback MCQs.
  - **Synchronous Latency:** Smart Summary fires up to 4 sequential Gemini calls (`gemini_service.py:476-487`); YouTube Studio `/analyze` fires up to **9 sequential Gemini calls** in one HTTP request.
  - **Remote File Leak:** `youtube_learning/transcript_service.py:168-175` uploads media via `client.files.upload()` without deleting remote files afterward.
  - **Character-Only Context Truncation:** Fixed char slicing (`6k`–`14k` chars), no tokenizer-based budgeting.
- **School Mode AI Strengths (Reference Standard):**
  - `SchoolAnswerIntelligenceService` (`school_answer_intelligence_service.py`) implements prompt-injection sanitization, `<ACADEMIC_SOURCE>` delimiters, LaTeX JSON-escape repair, per-user rate limiting (30 req / 10m), per-key locking, 1 corrective retry loop, **independent SymPy symbolic math verification** (`math_answer_verifier.py`), **official human-verified answer-key precedence**, **Tamil cross-script hygiene validation** (catching Malayalam/Indic drift), and never fabricates answers when `GEMINI_API_KEY` is missing.
  - **Gap:** School Mode's AI rate limiter is in-memory only (not multi-worker safe) and `force_regenerate=true` overwrites the global shared `SchoolGeneratedAnswer` cache for all users.

---

## 7. Individual Module Audit & Module Status Matrix

| Module | Status | Evidence Summary & Key Issues |
|---|---|---|
| **A. AI Smart Summary** | **PARTIALLY IMPLEMENTED** | 3-tier Gemini pipeline + DB storage work, but cache key reads non-existent `uploaded_at` (`summary_cache_service.py:20`), double-fallback discards `ExamNoteGeneratorService` output (`ai_service.py:227-248`), falls back to hardcoded AI-History/DFS `ClaudeSummaryService`, and `SummariesView.tsx` hides loading state & doesn't auto-select a subject. |
| **B. Question Generation** | **PARTIALLY IMPLEMENTED** | **No standalone College-mode Question Generation API/view.** Only embedded inside Smart Summaries (`structured_data`) and YouTube Studio (`exam_questions`); 3 `GeminiAIService` question methods are dead code. School Mode serves pre-ingested book-back questions + verified AI answers. |
| **C. Flashcards** | **PARTIALLY IMPLEMENTED** | AI/extractive deck generation + SM-2 spaced-repetition review work (`4/4` backend tests pass), but no manual card creation or single-card delete, no answer validation, `FlashcardsView` has stale keyboard closure & broken `useMemo`, and **SM-2 reviews never feed back into topic mastery or calendar**. |
| **D. Quiz** | **PARTIALLY IMPLEMENTED** | Generation, scoring, and persistence work (`4/4` backend tests pass), but multi-topic quizzes collapse mastery into `sub_topics[-1]` (`adaptive_engine.py:329-333`), partial responses can misalign by list index (`quizzes.py:349-350`), extractive fallback injects BIOS distractors, `QuizView` ignores `AppContext.selectedSubjectId`, and timer doesn't auto-submit. |
| **E. AI Exam Planner** | **PARTIALLY IMPLEMENTED** | Timetable upload/parse (`3/3` tests) and initial schedule generation work, but planning is 100% deterministic (only timetable parsing uses Gemini), no manual Exam CRUD, **infinite duplicate `[Catch-up]` task bug** on re-reschedule (`adaptive_engine.py:495, 689`), quiz adaptation violates daily capacity (`:377-410`) and writes `task_id: None` (`:421`), and `OnboardingWizard` unmounts before `confirmTimetable()`. |
| **F. Calendar** | **PARTIALLY IMPLEMENTED** | Active calendar view, task toggle, and audit log work (`1/1` capacity test), but no manual task `POST`/`DELETE`, no date-range query params, uploading new materials never re-syncs existing calendar tasks, hardcoded `09:00` timeline/10m break, and broken Tailwind class `bg-[#EEF2EA]/70/70`. |
| **G. Learning Analytics** | **PARTIALLY IMPLEMENTED** | Real DB-backed metrics & Recharts charts (no fake hardcoded numbers in backend), but **`DashboardView` Weak Topics widget is broken** (schema mismatch `Topic[]` vs `AnalyticsTopicItem[]`), `StudyActivityChart` Weekly/Monthly toggle is a no-op, streaks omit flashcard reviews, mastery formulas differ between Dashboard & Analytics, and `ExplainableAIService` hardcodes `"45 minutes"`. |
| **H. YouTube Studio** | **IMPLEMENTED — NOT FULLY VERIFIED** | Full URL validation (SSRF-safe), transcript/media upload, smart notes, exam questions, flashcards, quiz, and doubt chat wired end-to-end (`6/6` backend tests pass). Needs verification under live load: up to 9 synchronous Gemini calls per analyze, uploaded media leaked on Gemini Files API, weak auto-subject linking (`user_subjects[0]`), no delete confirmation, UI jumps from section `F` to `H`. |
| **I. Knowledge Map** | **PARTIALLY IMPLEMENTED** | Exists **only** as a 2-level timestamped JSON tree inside YouTube Studio (`knowledge_map_service.py`). **Not implemented** for uploaded academic PDFs/DOCX/PPTX, no standalone view, and no concept-relationship graph edges. |
| **School Mode (Class 10)** | **VERIFIED WORKING (English + Ex. 3.20 TM); PARTIAL (Full Tamil Medium)** | Read-only 81 MB corpus, KaTeX rendering, SymPy verification (`7/7` Ex. 3.20 symbolic MCQs), Tamil script hygiene, and `8/8` human-approved Ex. 3.20 official answer keys verified (`67/67` targeted corpus/math/key tests pass). Limitations: `test_phase4_school_mode.py` has 1 failure, Book-Back & Important Questions lack pagination, `ImportantQuestionsView` lacks `<MathText />`, and remaining Tamil textbook chapters await controlled OCR batches. |

---

## 8. Security Audit

| ID | Severity | Vulnerability | Affected Location(s) |
|---|---|---|---|
| **SEC-1** | **P0 — Critical** | **Unauthenticated 17-endpoint Admin/OCR Review Router with Disk Writes:** Any network client can overwrite server-side ground-truth/pilot/answer-key JSON files and read internal assets without authentication. | `backend/app/api/ocr_review.py:83-326`, `backend/app/main.py:51` |
| **SEC-2** | **P0 — Critical** | **Hardcoded Fallback JWT `SECRET_KEY`:** Static default committed in source code signs auth JWTs and verification tokens; enables arbitrary account takeover if env var is unset. | `backend/app/core/config.py:32`, `backend/app/core/security.py:29` |
| **SEC-3** | **P1 — High** | **No Global Rate Limiting:** Zero brute-force protection on `/auth/login` and `/auth/register`, and zero quota/cost protection on all College Mode & YouTube Gemini endpoints. | `backend/app/api/auth.py:19,46`, `summaries.py`, `quizzes.py`, `flashcards.py`, `youtube_learning/router.py` |
| **SEC-4** | **P1 — High** | **Weak Password Policy, Multi-Byte UTF-8 Bcrypt Crash, No Token Revocation:** No min password length; `EmailStr` unused; `plain_password[:72].encode("utf-8")` can exceed 72 bytes for Tamil passwords and raise `ValueError` in `bcrypt>=4.0`; 7-day JWTs with no logout/blocklist/refresh. | `backend/app/schemas/auth.py:3-10`, `backend/app/core/security.py:13-20`, `config.py:34` |
| **SEC-5** | **P1 — High** | **File Upload Lacks Magic-Byte/MIME & Decompression-Bomb Checks + Disk-Fill Risk:** Extension-only validation in `file_security.py:30-59`; no `MAX_IMAGE_PIXELS` or ZIP-bomb cap; `exams.py:40` never cleans up uploaded timetables. | `backend/app/utils/file_security.py:30-59`, `backend/app/api/exams.py:40` |
| **SEC-6** | **P1 — High** | **Prefix-Based Path Traversal Guard (`str.startswith`):** Uses `str(path).startswith(str(base))` instead of `Path.is_relative_to()` / `os.path.commonpath()`. | `backend/app/api/ocr_review.py:74, 218` |
| **SEC-7** | **P2 — Medium** | **Shared Global Cache Overwrite & Unvalidated Corpus IDs:** Any authenticated user can force-regenerate shared `SchoolGeneratedAnswer` rows (`force_regenerate=true`) and store arbitrary `chapter_id`/`question_id` strings in progress tables. | `backend/app/api/school.py:310-339, 410-467` |
| **SEC-8** | **P2 — Medium** | **Error & Secret Hygiene:** Raw `str(e)` returned in HTTP 500 (`materials.py:196`); email enumeration on `/auth/register` (`auth.py:21-26`); `.gitignore` does **not** ignore `*.db` or `backend/uploads/`. | `backend/app/api/materials.py:196`, `auth.py:21-26`, `.gitignore` |
| **SEC-9** | **P2 — Medium** | **Overbroad CORS & `localStorage` JWT Storage:** `allow_credentials=True` with `allow_methods=["*"]` & `allow_headers=["*"]` while JWTs live in `localStorage` (XSS-accessible). | `backend/app/main.py:29-35`, `frontend/src/services/api.ts:10-13` |
| **Clean** | **Verified Safe** | **SQL Injection & SSRF:** All ORM and read-only SQLite queries are parameterized; YouTube URL validator uses strict domain allowlist + 11-char regex + `follow_redirects=False`. | `school_corpus_service.py`, `youtube_learning/video_service.py:12-95` |

---

## 9. Testing Report (Actual Executed Results)

### Commands Executed & Exact Results

| Suite / Check | Command Executed | Passed | Failed | Skipped / Not Run | Warnings / Notes |
|---|---|---:|---:|---:|---|
| **Corpus Engine Suite (13 files)** | `python -m pytest corpus_engine/tests/ -q` | **101** | **2** | 0 | 12 warnings (`29.70s`). Failures: `test_phase5_answer_intelligence.py` (`test_2` & `test_8`) assert stale hardcoded `book_back_questions == 2363` vs actual `3,525` after Tamil Medium integration. |
| **Isolated Backend Suites (13 files, offline `GEMINI_API_KEY=""`, 15s/file cap)** | `pytest tests/<file> -q --tb=no` per file in `backend/` | **47** | **1** | **1 timeout** (`test_phase0_stabilization.py` >15s) | 789 warnings (Pydantic v1 `Config`/`from_orm`, `datetime.utcnow`). Failure: `test_phase4_school_mode.py` (`1 failed, 2 passed`). 11/13 files 100% green (`test_adaptive_engine`, `test_adaptive_quiz_rebuild`, `test_calendar_capacity_refinement`, `test_flashcards_rebuild`, `test_material_verification`, `test_phase1`, `test_phase2`, `test_phase3`, `test_phase5_system`, `test_timetable_scheduling`, `test_youtube_studio`). |
| **Unsafe / Live-DB Backend Suites (10 files)** | *Inspected — NOT executed* | 0 | 0 | **10 suites not run** | `test_smart_summary_rebuild.py`, `test_education_level_and_quality.py`, `test_question_fidelity_and_ai_first.py`, `test_school_answer_intelligence.py` reference `SessionLocal`/`edufusion.db`; 6 other files lack isolated DB fixtures or invoke live Gemini. |
| **Frontend Unit/E2E Tests** | *(None configured)* | 0 | 0 | **0 test files** | No Vitest/Jest/Playwright suite exists in `frontend/`. |
| **Frontend TypeScript Check** | `cd frontend; npx tsc --noEmit` | **PASS** | **0** | 0 | `17s`, exit code `0`. |
| **Frontend Production Build** | `cd frontend; npm run build` | **PASS** | **0** | 0 | `16.61s`, exit code `0`. Vite chunk warning: `index-*.js` is `1,241.69 kB` (`330.27 kB` gzipped). |

---

## 10. End-to-End Integration Audit (12-Step Student Workflow)

1. **Auth:** Working (`POST /auth/register`, `/login`), but `OnboardingWizard` (`:97-107`) unmounts before `confirmTimetable()` completes.
2. **Upload Materials:** Requires an existing `Subject` (no standalone `POST /subjects` endpoint).
3. **Process Content:** Extracts text/topics cleanly, **but does NOT re-sync active `StudyCalendar`** (existing tasks keep `topic_id=None`).
4. **Smart Summary:** Works when Gemini succeeds; cache key misses `upload_date`; fallback injects hardcoded AI-History/DFS templates.
5. **Question Generation:** **Missing standalone College module** (embedded only in Summary `structured_data` and YouTube Studio).
6. **Flashcards:** SM-2 works locally, **completely disconnected from Topic mastery, weak-topic detection, and Calendar**.
7. **Take Quiz:** Works for single-topic quizzes; multi-topic quizzes stamp a single `topic_name`; partial responses can misalign by index.
8. **Store Performance:** Unit/subject/YouTube quizzes (`topic_id=None`) misattribute scores to `sub_topics[-1]` or drop mastery updates entirely.
9. **Weak Topics:** Works in backend for single-topic quizzes (`>=3` Qs), **broken in `DashboardView.tsx`** due to `Topic[]` vs `AnalyticsTopicItem[]` mismatch.
10. **Study Plan:** Quiz adaptation ignores daily capacity & saves `task_id: None`; `reschedule_missed_tasks` infinitely duplicates `[Catch-up]` tasks.
11. **Calendar:** Works for viewing/completing; lacks manual `POST`/`DELETE` tasks and date-range filters.
12. **Learning Analytics:** Real DB metrics, but streaks exclude flashcard reviews, mastery metric differs from Dashboard, and College Mode `AnalyticsView` → `QuizView` subject link is broken.

---

## 11. Prioritized Bug List (P0–P3)

### P0 — Critical
1. **Unauthenticated `/api/v1/ocr-review/*` router with file-write endpoints** (`backend/app/api/ocr_review.py:83-326`, `main.py:51`).
2. **Hardcoded fallback JWT `SECRET_KEY`** (`backend/app/core/config.py:32`).
3. **Duplicate `TimetableConfirmResponse` forward-reference bug** (`backend/app/schemas/exam.py:54-59`) + missing `pydantic-settings` & `sympy` in `backend/requirements.txt`.

### P1 — High
4. **No global rate limiting** on `/auth/login`, `/auth/register`, and all College/YouTube Gemini endpoints.
5. **Infinite duplicate `[Catch-up]` task bug** on repeated `reschedule-missed` (`adaptive_engine.py:492-496, 689-693`) + daily capacity violation & `task_id: None` on quiz adaptation (`:377-421`).
6. **`DashboardView.tsx` Weak Topics schema mismatch** (`DashboardView.tsx:36, 52-54, 466-482`) + broken `bg-[#FDF0EE]0` class.
7. **`OnboardingWizard.tsx:97-107` premature unmount** before `confirmTimetable()` finishes (Step 4 unreachable).
8. **`migrate_db.py` import-time execution**, hardcoded DB path ignoring `DATABASE_URL`, and silent overwrite of `daily_hours_weekend = 5.0` → `6.0` (`migrate_db.py:4, 100-113`).
9. **Multi-byte UTF-8 `bcrypt` crash risk** (`security.py:13-20`), empty/1-char passwords accepted, and no token revocation/refresh.
10. **Hardcoded AI-History/DFS fallback templates** (`claude_service.py`) and **BIOS quiz distractors** (`quiz_engine.py:40-59`) contaminating non-CS subjects when Gemini fails; no LLM timeouts/retries in `GeminiAIService`.
11. **Multi-topic/YouTube quiz mastery misattribution** to `sub_topics[-1]` (`adaptive_engine.py:329-333`) + positional response fallback bug (`quizzes.py:348-350`).
12. **SQLite missing WAL mode & `busy_timeout`** (`database.py:5-32`).

### P2 — Medium
13. **College Mode `Navbar` search bar is a no-op** (`Navbar.tsx:87-96`).
14. **Broken cross-view subject handoff** (`AnalyticsView` → `QuizView` ignores `AppContext.selectedSubjectId`; `StudyMaterialsView`/`FlashcardsView` don't sync async `subjects`).
15. **`summary_cache_service.py:20` reads non-existent `uploaded_at`** instead of `upload_date`.
16. **Flashcard SM-2 reviews disconnected** from Topic mastery, streaks, and Calendar; uploading materials doesn't re-sync Calendar.
17. **Knowledge Map absent for uploaded PDFs/notes** (YouTube Studio only).
18. **Missing manual CRUD** for Exams, Calendar tasks, Flashcards, Materials, and Subjects.
19. **School Mode pagination missing** (`BookBackPracticeView` `limit: 40`, `ImportantQuestionsView` `limit: 50`) and `<MathText />` missing in `ImportantQuestionsView.tsx:145`.
20. **Upload hygiene:** No magic-byte/MIME validation, orphaned timetable files (`exams.py:40`), leaked Gemini Files API uploads (`transcript_service.py:168-175`), `.gitignore` missing `*.db` & `backend/uploads/`.
21. **2 stale corpus tests failing** (`test_phase5_answer_intelligence.py`), **1 School Mode test failing** (`test_phase4_school_mode.py`), **1 backend test timing out** (`test_phase0_stabilization.py`), and **0 frontend tests**.

### P3 — Low
22. `StudyActivityChart` Weekly/Monthly toggle no-op; `MiniCalendarStrip` non-interactive; `"Calender"` typo (`DashboardView.tsx:349`); `bg-[#EEF2EA]/70/70` (`CalendarView.tsx:593`); `FocusTimerModal` dark styling & `0`-min `NaN`; `dateUtils.ts` UTC midnight shift; YouTube section `F`→`H` numbering gap; 789+ Pydantic/datetime deprecation warnings; unused `DemoWalkthroughBar.tsx` & 9 unused `api.ts` methods; root 0-byte `edufusion.db`; 1.24 MB unsplit Vite JS bundle.

---

## 12. Incomplete Features & 13. Technical Debt Summary

- **Incomplete Features:** Standalone College Question Generation API; Knowledge Map for uploaded academic materials; manual CRUD for Exams/Calendar/Flashcards/Materials; College Mode global search; School Mode pagination & full Tamil Medium corpus human-verified rollout beyond Exercise 3.20; frontend automated test suite.
- **Technical Debt:** Fragmented Gemini SDK clients (5 separate instantiations); ad-hoc `migrate_db.py` instead of Alembic; unindexed College Mode foreign keys; Pydantic v1 `Config`/`from_orm` & `datetime.utcnow` deprecations; dead Anthropic/Claude boilerplate; synchronous multi-call LLM endpoints blocking FastAPI workers.

---

## 14. Recommended Development Roadmap

1. **Sprint 1 — Security & Stability Hardening (P0 + Critical P1):**
   - Remove or admin-gate `/api/v1/ocr-review/*`; enforce mandatory `SECRET_KEY` in production; add global rate limiting (`slowapi`) on auth & LLM endpoints; fix `bcrypt` 72-byte UTF-8 truncation & password validation; add `*.db` and `backend/uploads/` to `.gitignore`; fix `schemas/exam.py` duplicate class & `requirements.txt`.
   - Move DB init into FastAPI `lifespan`, adopt Alembic, enable SQLite WAL + `busy_timeout`, remove destructive `daily_hours_weekend` overwrite in `migrate_db.py`, and add missing FK indexes.
2. **Sprint 2 — Core Workflow & UI Bug Fixes (P1):**
   - Fix `DashboardView` Weak Topics schema mismatch, `OnboardingWizard` unmount race, `adaptive_engine.py` infinite `[Catch-up]` loop & capacity check, `quizzes.py` multi-topic attribution & response mapping, and `summary_cache_service.py` `upload_date` key.
   - Centralize all Gemini calls through `GeminiAIService` with timeouts, retries, and clean error handling; replace hardcoded AI-History/DFS and BIOS fallback templates with honest `NEEDS_REVIEW` / extractive fallbacks.
3. **Sprint 3 — Integration, Missing CRUD & Test Coverage (P2):**
   - Wire Flashcard SM-2 reviews into Topic mastery & streaks; re-sync Calendar on material uploads; unify `AppContext.selectedSubjectId` across views; add Knowledge Map generation for uploaded PDFs; add missing CRUD endpoints and School Mode pagination + `<MathText />` in `ImportantQuestionsView`.
   - Fix `test_phase5_answer_intelligence.py`, `test_phase4_school_mode.py`, and `test_phase0_stabilization.py`; isolate the 10 remaining backend test suites; add Vitest + Playwright smoke tests for frontend.
4. **Sprint 4 — Scale & Polish (P3):**
   - Move multi-call Summary/YouTube pipelines to background tasks; add Vite lazy code-splitting (`React.lazy`); clean up dead files/methods and Pydantic v2 deprecations; continue controlled human-verified Tamil Medium OCR & official answer-key batches.

---

## 15. Overall Project Health Assessment

**Overall Health: MODERATE (63% Production-Ready) — Strong Architectural Foundation, Not Yet Production-Safe.**

EduLearn AI demonstrates genuine engineering depth in its TN Class 10 School Mode (read-only corpus architecture, SymPy mathematical answer verification, Tamil script hygiene, and human-in-the-loop official answer-key verification) and has a clean, type-safe React frontend. However, **it must not be deployed publicly in its current state** until the two P0 security issues (unauthenticated `/api/v1/ocr-review/*` write routes and hardcoded fallback `SECRET_KEY`), auth/LLM rate limiting, import-time `migrate_db.py` overwrites, and College Mode workflow/fallback defects are resolved.
