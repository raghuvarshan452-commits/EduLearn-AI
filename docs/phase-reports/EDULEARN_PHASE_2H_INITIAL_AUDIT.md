# EduLearn AI — Phase 2H Initial Audit (Read-Only)

**Date:** 2026-12-27  
**Project Directory:** `C:\Users\raghu\.gemini\antigravity\scratch\edufusion_ai`  
**Phase:** 2H — Complete User Workflow Verification & Playwright E2E Completion

---

## 1. Baseline Status (From Phase 2G)

- **Vitest unit/component tests:** 4 files, 23 passed, 0 failed (`11.78s`), with 1 React `act()` warning in `DashboardView` test (`frontend/src/test/components.core.test.tsx`).
- **Vitest V8 coverage baseline:** 36.73% Statements / 49.84% Branches / 22.16% Functions / 36.73% Lines.
  - Low-coverage critical modules: `StudyMaterialsView.tsx` (0.91%), `Onboarding` (`EducationLevelSetup.tsx` / `OnboardingWizard.tsx`, 2.11%), `School` (`SchoolModeContainer.tsx` + 6 views, 5.39%), `AnalyticsView.tsx` (47.50%).
- **Playwright E2E baseline:** 4 passed, 0 failed (`16.6s`) in `frontend/e2e/edulearn.e2e.spec.ts`.
- **Backend combined regression:** 45 passed, 0 failed across 12 test suites.

---

## 2. Read-Only Code Inspection Findings

### 2.1 Genuine Frontend Gap Identified
- **`frontend/src/components/materials/StudyMaterialsView.tsx`:** Backend `DELETE /api/v1/materials/{material_id}` (`backend/app/api/materials.py:237`) and frontend API client `api.deleteMaterial(id)` (`frontend/src/services/api.ts:111`) are already implemented, **but `StudyMaterialsView.tsx` does not render a Delete button or confirmation modal** in the Uploaded Files list.
  - **Planned minimal fix:** Wire a `Trash2` delete action button + confirmation modal using the existing `Modal` component (matching `CalendarView.tsx`), calling `api.deleteMaterial(id)` and refreshing materials/topics.

### 2.2 React `act()` Warning Root Cause
- **`frontend/src/test/components.core.test.tsx` (`DashboardView` test):** `DashboardView` invokes `api.getAnalyticsOverview()` inside `useEffect` (`DashboardView.tsx:48-57`), which resolves asynchronously and triggers `setAnalyticsOverview(...)` / `setWeakTopics(...)` after the synchronous assertions complete.
- **Planned clean fix:** Await the async `api.getAnalyticsOverview` resolution with `waitFor` in the test so state updates flush inside React Testing Library's `act()` boundary — without globally suppressing warnings.

### 2.3 Workflows Requiring End-to-End Playwright Completion
1. **Workflow A — Smart Summary Generation:** Existing E2E only checked saved summaries & badges. Needs subject auto-selection check, clicking `Synthesize Study Notes` / `Regenerate` with deterministic `page.route` mock (no live Gemini calls), loading state, generated markdown display, saved summary retrieval, `Verified`/`AI Enriched`/`Unknown` provenance verification, and Question Bank retrieval.
2. **Workflow B — Quiz Answering & Submission:** Existing E2E clicked `Practice as Quiz` and only asserted title visibility. Needs seeded objective MCQ Question Bank items, full answering across multiple questions, Next/Previous navigation verifying answer persistence, timer visibility, `Submit Quiz` → `Confirm & Submit`, `POST /api/v1/quizzes/submit` 200 assertion, score/results & question-wise feedback verification, and safe duplicate-submission guard check.
3. **Workflow C — Calendar Task CRUD:** Existing E2E only asserted a seeded task was visible. Needs `Add Task` modal creation, verifying task renders, marking Completed → asserting `completed_at` populated via API, reverting to Upcoming → asserting `completed_at === null`, and deleting task via confirmation modal → verifying removal.
4. **Workflow D — Material Upload & Deletion:** Existing E2E attached a file and clicked an unverified button without completing the 2-step `Verify Study Material` → `Continue & Extract Syllabus` / `Proceed & Extract Anyway` flow or deletion. Needs real temporary `.txt` upload via 2-step flow (with `page.route` verification mock or real local heuristic), verifying material listing + extracted topics, and deleting via the newly wired Delete control + verifying removal.
5. **Workflow E — YouTube Studio Validation & Association:** Existing E2E only checked a seeded record. Needs invalid URL validation feedback, valid URL validation + controlled mocked analysis (`page.route`), opening saved record, updating Subject & Topic association dropdowns (`PUT /api/v1/youtube/{id}/association`), and verifying persistence.
6. **Workflow F — School Mode Navigation:** Existing E2E only checked the initial screen and medium buttons. Needs full navigation across all 6 School Mode views (`School Dashboard`, `Subjects & Chapters`, `Book-Back Practice`, `Important Questions`, `Study Planner`, `Class 10 Profile`) plus English/Tamil medium switching (strictly read-only against corpus DB).

---

## 3. Initial Read-Only Database Snapshot

| Database | Size (bytes) | Last Modified | Integrity Check |
|---|---:|---|---|
| `backend\edufusion.db` | `4,481,024` | `2026-12-12T21:13:52` | `[('ok',)]` |
| `corpus_engine\data\database\tn_class10_corpus.db` | `81,387,520` | `2026-12-12T21:10:18` | `[('ok',)]` |

Both databases are untouched and verified healthy. All Phase 2H browser tests will run exclusively against an isolated temporary SQLite database on port `8011` and isolated Vite dev server on port `5179`.
