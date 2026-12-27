# EduLearn AI — Phase 2E.1: AI Study Coach and Calendar Correctness Report

**Date:** 2026-12-26  
**Project:** EduLearn AI (`C:\Users\raghu\.gemini\antigravity\scratch\edufusion_ai`)  
**Backup Checkpoint:** `audit/backups/phase2e1_pre_coach_calendar/` (7 original files preserved)

---

## 1. Issues Fixed

| ID | Issue | Status |
| :--- | :--- | :--- |
| **2E1-01** | `GET /api/v1/coach/explain-task/{task_id}` crashed (`TypeError` / HTTP 500) on unassessed topics (`Topic.current_mastery_pct = None`) | **FIXED AND VERIFIED** |
| **2E1-02** | `PUT /api/v1/calendar/tasks/{task_id}` retained stale `completed_at` timestamp when reverting a completed task to `Upcoming` or `Postponed` | **FIXED AND VERIFIED** |
| **2E1-03** | Arbitrary fallback values (`days = 10`, `mastery = 50.0` in `ai_coach.py`; `days_left = 30`, `exam_date = now` in `analytics.py`) fabricated exam/mastery data | **FIXED AND VERIFIED** |

---

## 2. Root Causes

1. **AI Coach Null Mastery Crash:** `ai_coach.py:47` evaluated `top.current_mastery_pct if top else 50.0`. For any unassessed `Topic` (`top is not None`, `current_mastery_pct is None`), `None` was passed directly into `ExplainableAIService.explain_task_schedule()`, which executed `f"{mastery_pct:.1f}%"` and raised `TypeError: unsupported format string passed to NoneType.__format__`.
2. **Stale Calendar Completion Timestamp:** `calendar.py:110-113` set `task.completed_at = utc_now_naive()` when `status == "Completed"` but had no branch clearing `task.completed_at` when transitioning away from `"Completed"`.
3. **Arbitrary Placeholders:** Missing `Exam` records fell back to hardcoded `days = 10` (`ai_coach.py:45`) and `days_left = 30` / `exam_date = now` (`analytics.py:78,84`), while missing topics fell back to `mastery = 50.0` (`ai_coach.py:47`).

---

## 3. Modified and Created Files

### Modified Files (7)
1. `backend/app/api/ai_coach.py`
2. `backend/app/services/explainable_ai.py`
3. `backend/app/api/calendar.py`
4. `backend/app/schemas/analytics.py`
5. `backend/app/api/analytics.py`
6. `frontend/src/types/index.ts` *(minimal nullable type alignment only)*
7. `frontend/src/components/analytics/AnalyticsView.tsx` *(minimal null guard only)*

### Created Files (1)
1. `backend/tests/test_phase2e1_coach_calendar.py`

---

## 4. Backup Details

All 7 modified files were backed up before editing at `audit/backups/phase2e1_pre_coach_calendar/`:
- `backend/app/api/ai_coach.py`
- `backend/app/services/explainable_ai.py`
- `backend/app/api/calendar.py`
- `backend/app/api/analytics.py`
- `backend/app/schemas/analytics.py`
- `frontend/src/types/index.ts`
- `frontend/src/components/analytics/AnalyticsView.tsx`

---

## 5. Implementation Details

- **AI Study Coach (`ai_coach.py`, `explainable_ai.py`):**
  - Passed `days_to_exam = ex.prep_days if ex else None` and `mastery_pct = top.current_mastery_pct if top else None`.
  - Updated `ExplainableAIService.explain_task_schedule()` to accept `Optional[int]` and `Optional[float]`.
  - When `mastery_pct is None`, returns `"Not yet assessed — complete a quiz to establish topic mastery."` instead of formatting `None` or inventing `50.0%`.
  - When `days_to_exam is None`, returns `"No examination scheduled yet for {subject_name}."` instead of inventing `10 day(s)`.
  - Preserved exact formatting and `Weak` / `Developing` / `Strong` classification for assessed topics and preserved user ownership (`StudyTask.user_id == current_user.id`).
- **Calendar Completion Timestamps (`calendar.py`):**
  - `status == "Completed"` → sets `task.completed_at = utc_now_naive()`.
  - `status in ("Upcoming", "Postponed", "InProgress", "Missed", "NeedsRevision")` → resets `task.completed_at = None`.
  - Updating unrelated fields (`title`, `priority`, `estimated_duration_min`, `scheduled_date`) when `status is None` preserves the existing `completed_at` timestamp untouched.
- **Analytics Missing Exam Handling (`schemas/analytics.py`, `api/analytics.py`, `types/index.ts`, `AnalyticsView.tsx`):**
  - Updated `SubjectProgressItem.exam_date` and `days_remaining` to `Optional` (`None` when `has_exam=False`).
  - Removed hardcoded `days_left = 30` and `exam_date = now` in `analytics.py`.
  - Updated `AnalyticsView.tsx` guard (`sp.has_exam === false || !sp.exam_date`) and `types/index.ts` types so missing exam dates render `"No exam scheduled"` safely.

---

## 6. Tests Actually Executed

1. **Combined Backend Suite (isolated temporary SQLite DBs, 0 real Gemini calls):**
   ```powershell
   cd backend; python -m pytest tests/test_phase2e1_coach_calendar.py tests/test_phase2a_security_hardening.py tests/test_phase2b_backend_stability.py tests/test_phase2c_ai_reliability.py tests/test_dashboard_real_data.py tests/test_timetable_scheduling.py -q
   ```
2. **Frontend TypeScript Verification:**
   ```powershell
   cd frontend; npx tsc --noEmit
   ```
3. **Read-Only Database Integrity Verification:**
   Checked `backend/edufusion.db` and `corpus_engine/data/database/tn_class10_corpus.db` via `sqlite3` URI `?mode=ro`.

---

## 7. Exact Test Results

| Check | Result |
| :--- | :--- |
| `test_phase2e1_coach_calendar.py` (AI Coach assessed/unassessed/missing/auth, Calendar status transitions & unrelated edits, Analytics missing exam) | **3 passed, 0 failed** |
| Phase 2A Security + Phase 2B Stability + Phase 2C AI Reliability + Dashboard + Timetable combined (`task-1336`) | **30 passed, 0 failed** (24.88s) |
| Frontend `npx tsc --noEmit` | **Exit code 0** (0 errors) |

---

## 8. Database Integrity & Data Preservation Results

| Database | Size | `mtime` | `PRAGMA integrity_check` |
| :--- | :--- | :--- | :--- |
| `backend/edufusion.db` | `4,481,024` bytes | `2026-12-12T21:13:52` (unchanged) | `ok` |
| `corpus_engine/data/database/tn_class10_corpus.db` | `81,387,520` bytes | `2026-12-12T21:10:18` (unchanged) | `ok` |

- Zero schema migrations required.
- Existing users, subjects, exams, study tasks, completion history, and the read-only School Mode corpus remain 100% intact.

---

## 9. Remaining Limitations (Deferred to Subsequent Phases)

- Manual Calendar task CRUD (`POST /calendar/tasks`, `DELETE /calendar/tasks/{id}`) and Flashcard/Exam/Material/YouTube CRUD endpoints remain deferred to Phase 2E.2.
- Dashboard vs Analytics metric alignment (streak including flashcards, study time including quiz duration) remains deferred to a subsequent phase.
