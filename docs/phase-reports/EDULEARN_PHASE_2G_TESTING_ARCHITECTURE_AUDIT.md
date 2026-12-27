# EduLearn AI — Phase 2G Testing Architecture Audit

**Date:** 2026-12-27  
**Project Directory:** `C:\Users\raghu\.gemini\antigravity\scratch\edufusion_ai`  
**Audit Scope:** Read-only inspection of frontend testing capabilities, TypeScript/Vite setup, contexts, API client, and Phase 2F browser harness prior to installing or modifying any files.

---

## 1. Existing Testing Tools

- **Backend (`backend/tests/`):** `pytest` (`9.1.1`) with 12 regression suites (`45` tests passing) covering Phases 2A–2E.6, Dashboard, and Timetable scheduling using isolated temporary SQLite databases and mocked Gemini responses.
- **Frontend (`frontend/`):**
  - React `18.3.1`, TypeScript `5.7.3`, Vite `6.2.0`, Tailwind CSS `3.4.17`.
  - `package.json` scripts: `dev`, `dev:daemon`, `build` (`tsc && vite build`), `preview`.
  - **Zero** frontend unit, component, or E2E test frameworks installed or configured (`vitest`, `@testing-library/react`, `@playwright/test`, `jsdom` all absent).
  - Phase 2F ran a standalone scratch headless Chrome CDP script (`run_chrome_e2e.py`) using local `C:\Program Files\Google\Chrome\Application\chrome.exe`.

---

## 2. Missing Testing Capabilities

1. **Frontend Unit & Component Test Runner:** No Vitest or React Testing Library setup, no DOM matchers (`@testing-library/jest-dom`), no coverage reporting (`@vitest/coverage-v8`).
2. **API Client & Context Automated Tests:** No automated tests verifying `api.ts` error handling (400/401/403/404/429/500/network/invalid JSON) or `AuthContext` / `AppContext` state lifecycle.
3. **Repeatable Playwright E2E Suite:** No repository-level Playwright configuration (`playwright.config.ts`) or full UI interaction specs covering Workflows A–I against an isolated test DB.

---

## 3. Initial State-Reset Defect Identified During Inspection

- **`frontend/src/context/AppContext.tsx` (lines 121–125):** When `user` or `token` becomes `null` on logout, `AppContext` does not clear `subjects`, `exams`, `activeCalendar`, `whatToStudyNext`, `dashboardSummary`, `selectedSubjectId`, `focusTask`, or `schoolNavContext`. Stale user data can persist in memory across logout/account switches. Will be backed up, fixed, and covered by an automated regression test in Phase 2G.

---

## 4. Required Dependencies (Minimal Set)

Install as `devDependencies` in `frontend/package.json`:
- `vitest` (compatible with Vite `6.2.0`)
- `@vitest/coverage-v8`
- `@testing-library/react`
- `@testing-library/jest-dom`
- `@testing-library/user-event`
- `jsdom`
- `@playwright/test` (configured to use existing local Chrome `C:\Program Files\Google\Chrome\Application\chrome.exe`, avoiding redundant browser binary downloads)

---

## 5. Proposed Test Structure & Potential Configuration Conflicts

### Proposed Structure
- `frontend/vitest.config.ts` — dedicated Vitest config (preserves `vite.config.ts` untouched, excludes `e2e/` from Vitest, configures `jsdom`, `src/test/setup.ts`, and V8 coverage).
- `frontend/src/test/setup.ts` — `@testing-library/jest-dom`, RTL `cleanup()`, `matchMedia` / `ResizeObserver` mocks, deterministic storage cleanup.
- `frontend/src/test/api.test.ts` — Central API client tests.
- `frontend/src/test/contexts.test.tsx` — `AuthContext` & `AppContext` state & logout-reset tests.
- `frontend/src/test/components.core.test.tsx` — Auth, Dashboard, Smart Summary, Question Bank component tests.
- `frontend/src/test/components.modules.test.tsx` — Flashcards, Quizzes, Calendar, YouTube Studio, Knowledge Map, Learning Analytics component tests.
- `frontend/playwright.config.ts` — Isolated Playwright E2E config targeting `http://127.0.0.1:5179` (proxying to isolated backend `http://127.0.0.1:8011`), using local Chrome, screenshot on failure.
- `frontend/e2e/edulearn.e2e.spec.ts` — Complete interactive browser E2E suite (Workflows A–I + Accessibility & Responsive checks).

### Potential Conflicts Mitigated
- `tsconfig.json` has `"include": ["src"]` and `"noEmit": true` — placing E2E tests in `frontend/e2e/` keeps Playwright types out of the app's `tsc --noEmit` build while Vitest test globals use explicit imports from `vitest` (`describe`, `it`, `expect`, `vi`).
- Keeping `vitest.config.ts` separate from `vite.config.ts` avoids any Vite production build config conflict.

---

## 6. Initial Real Database Snapshot (Read-Only)

| Database | Size (bytes) | Last Modified (local) | `PRAGMA integrity_check` |
| --- | ---: | --- | --- |
| `backend\edufusion.db` | `4,481,024` | `2026-12-12T21:13:52` | `[('ok',)]` |
| `corpus_engine\data\database\tn_class10_corpus.db` | `81,387,520` | `2026-12-12T21:10:18` | `[('ok',)]` |
