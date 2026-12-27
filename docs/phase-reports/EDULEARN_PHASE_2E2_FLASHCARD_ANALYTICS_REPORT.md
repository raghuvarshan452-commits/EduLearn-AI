# EduLearn AI — Phase 2E.2: Flashcard, Mastery and Analytics Integration Report

**Date:** 2026-12-26  
**Project:** EduLearn AI (`C:\Users\raghu\.gemini\antigravity\scratch\edufusion_ai`)  
**Backup Checkpoint:** `audit/backups/phase2e2_pre_flashcard_analytics/` (14 original files preserved)

---

## 1. Executive Summary

Phase 2E.2 connected EduLearn AI's existing SM-2 flashcard system with College Mode's review history, topic learning progress, study calendar, study streaks, and Dashboard/Analytics reporting — without redesigning the UI, replacing SM-2, fabricating study duration, or conflating flashcard review accuracy with quiz-based examination mastery.

All **33/33** automated backend tests (Phase 2E.2 + Phase 2E.1 + Phase 2A + Phase 2B + Phase 2C + Dashboard + Timetable) passed with **0 failures** (0 real Gemini calls), frontend TypeScript checks (`npx tsc --noEmit`) passed with **0 errors**, and both `backend/edufusion.db` and the read-only corpus database `corpus_engine/data/database/tn_class10_corpus.db` remained completely untouched.

---

## 2. Issues Discovered

1. **No Per-Review Flashcard History:** `Flashcard` stored only `last_reviewed_at`, overwriting prior review timestamps and outcomes on every new review.
2. **Flashcard Reviews Excluded from Streaks:** Both `dashboard.py` and `analytics.py` computed `study_streak_days` solely from completed `StudyTask`s and `QuizAttempt`s, ignoring flashcard reviews.
3. **Due Flashcards Disconnected from Calendar & Dashboard:** SM-2 `next_review_at` dates were never aggregated or surfaced in `StudyCalendar` or `DashboardSummary`.
4. **Inconsistent Mastery Metrics:** `analytics.py` reported mean `Topic.current_mastery_pct` (`overall_mastery_pct`), while `dashboard.py` reported percentage of assessed topics at Strong (`topics_mastered_pct`), with no shared calculation service.
5. **Estimated-Only Study Time:** `analytics.py` and `dashboard.py` summed only `StudyTask.estimated_duration_min`, omitting actual recorded `QuizAttempt.duration_seconds` and failing to distinguish actual recorded duration from estimated task duration.

---

## 3. Root Causes

- Early flashcard implementation updated mutable state columns directly on `flashcards` without an append-only review log.
- `dashboard.py` and `analytics.py` each contained independent inline streak, mastery, and duration calculations rather than sharing a single domain metrics service.

---

## 4. Modified and Created Files

### Modified Files (14)
1. `backend/app/models/models.py` (added additive `FlashcardReview` model + `User.flashcard_reviews` / `Flashcard.reviews`)
2. `backend/app/models/__init__.py` (exported `FlashcardReview`)
3. `backend/migrate_db.py` (added additive `CREATE TABLE IF NOT EXISTS flashcard_reviews` + 5 indexes)
4. `backend/app/schemas/flashcard.py` (added optional `duration_seconds` on `FlashcardUpdate`)
5. `backend/app/api/flashcards.py` (persisted `FlashcardReview` on SM-2 ratings with 5s duplicate-click guard)
6. `backend/app/schemas/dashboard.py` (added standardized mastery, due-flashcard, accuracy, and study-time fields)
7. `backend/app/api/dashboard.py` (delegated streak, mastery, flashcard stats, and study time to `learning_metrics_service.py`)
8. `backend/app/schemas/analytics.py` (added `overall_quiz_mastery_pct`, `topics_strong_count`, `topics_strong_pct`, `flashcard_stats`, `study_time_breakdown`)
9. `backend/app/api/analytics.py` (delegated streak, mastery, flashcard stats, and study time to `learning_metrics_service.py`)
10. `backend/app/schemas/calendar.py` (added `due_flashcards_count`, `pending_unscheduled_due_flashcards`, `due_flashcard_groups`)
11. `backend/app/api/calendar.py` (integrated `sync_due_flashcard_calendar_tasks` into `GET /calendar/active`)
12. `frontend/src/types/index.ts` (additive TypeScript fields)
13. `frontend/src/components/dashboard/DashboardView.tsx` (displays due flashcard count on Flashcards quick-action card)
14. `frontend/src/components/analytics/AnalyticsView.tsx` (labels Card 1 as `Overall Quiz Mastery` and displays separate flashcard review accuracy)

### Created Files (2)
1. `backend/app/services/learning_metrics_service.py`
2. `backend/tests/test_phase2e2_flashcard_analytics.py`

---

## 5. Backup Details

All 14 modified files were backed up prior to editing in `audit/backups/phase2e2_pre_flashcard_analytics/`.

---

## 6. Flashcard Integration Changes

- Added append-only `FlashcardReview` table (`flashcard_reviews`) recording `user_id`, `flashcard_id`, `subject_id`, `topic_id`, `rating`, `is_correct` (`good`/`easy` = `True`, `again`/`hard` = `False`), `previous_interval_days`, `new_interval_days`, `previous_ease_factor`, `new_ease_factor`, `next_review_at`, optional `duration_seconds` (stored only when supplied — never fabricated), and `reviewed_at`.
- Preserved the exact SM-2 calculation in `PUT /api/v1/flashcards/{card_id}` and added a 5-second same-card same-rating duplicate-click guard.
- Preserved strict `user_id == current_user.id` ownership checks.

---

## 7. Mastery Separation and Calculation Rules

- **Quiz-Based Examination Mastery (`Topic.current_mastery_pct`):** Never overwritten or modified by flashcard reviews.
- **Overall Quiz Mastery (`overall_quiz_mastery_pct`):** Mean of `Topic.current_mastery_pct` across assessed topics (`total_questions_attempted >= 3`).
- **Topics at Strong Level (`topics_strong_count` / `topics_strong_pct`):** Count and percentage of assessed topics with `status == "Strong"` (`>= 75%`).
- **Flashcard Review Accuracy (`flashcard_review_accuracy_pct`):** `correct_reviews / total_reviews * 100` (returns `None` when `total_reviews == 0`), reported alongside per-topic `topic_flashcard_progress` strictly separate from quiz mastery.

---

## 8. Calendar Integration

- `compute_due_flashcard_groups()` aggregates due SM-2 flashcards (`next_review_at <= now`) by `(subject_id, topic_id)`.
- `sync_due_flashcard_calendar_tasks()` creates **at most one** aggregated `task_type="flashcards"` review task per due `(subject_id, topic_id)` group (15–30 minutes depending on card count).
- Prevents duplicate tasks if an uncompleted `flashcards` task already exists for that subject/topic.
- Strictly enforces weekday/weekend daily study capacity across the next 3 days; if all 3 days are at capacity, no task is added past capacity and `pending_unscheduled_due_flashcards` surfaces the pending count.
- Never modifies completed tasks.

---

## 9. Study Streak Implementation

- Centralized in `compute_study_streak()` (`learning_metrics_service.py`) and shared by both `dashboard.py` and `analytics.py`.
- Counts distinct dates (`<= today_date`) from completed `StudyTask`s, `QuizAttempt`s, `FlashcardReview`s, and historical `Flashcard.last_reviewed_at`.
- Deduplicates multiple activities/reviews on the same day into 1 streak day and ignores future-dated timestamps.

---

## 10. Study Time Calculation

- Centralized in `compute_study_time_breakdown()`:
  - `recorded_quiz_minutes`: sum of `QuizAttempt.duration_seconds / 60`.
  - `recorded_flashcard_minutes`: sum of persisted `FlashcardReview.duration_seconds / 60` (strictly `0.0` when no duration was recorded — never fabricated).
  - `actual_recorded_minutes`: `recorded_quiz_minutes + recorded_flashcard_minutes`.
  - `estimated_task_minutes`: sum of completed `StudyTask.estimated_duration_min`.
- Exposes `study_time_breakdown` in both Dashboard and Analytics so actual recorded time and estimated task time are transparently separated.

---

## 11. Dashboard and Analytics Consistency

Verified in `test_streak_study_time_and_dashboard_analytics_consistency`:
- `study_streak_days` is identical across Dashboard and Analytics.
- `overall_quiz_mastery_pct`, `topics_strong_count` / `topics_mastered_count`, `topics_strong_pct` / `topics_mastered_pct`, `assessed_topics_count` / `topics_assessed_count`, `flashcard_review_accuracy_pct`, and `study_time_breakdown` are computed by the same shared functions and return identical values.

---

## 12. Frontend Changes

Minimal, non-redesign updates only:
- `frontend/src/types/index.ts`: Added optional typed fields for `flashcard_stats`, `study_time_breakdown`, `due_flashcards_count`, and standardized mastery fields.
- `frontend/src/components/dashboard/DashboardView.tsx`: Surfaces `${due_flashcards_count} due for review` on the Flashcards quick-action card when due cards exist.
- `frontend/src/components/analytics/AnalyticsView.tsx`: Labels Card 1 explicitly as `Overall Quiz Mastery` and displays separate `Flashcard accuracy` when reviews exist.

---

## 13. Exact Tests Executed and Results

| Suite | Command | Result |
| :--- | :--- | :--- |
| **Phase 2E.2 + 2E.1 + 2A + 2B + 2C + Dashboard + Timetable** | `cd backend; python -m pytest tests/test_phase2e2_flashcard_analytics.py tests/test_phase2e1_coach_calendar.py tests/test_phase2a_security_hardening.py tests/test_phase2b_backend_stability.py tests/test_phase2c_ai_reliability.py tests/test_dashboard_real_data.py tests/test_timetable_scheduling.py -q` | **33 passed, 0 failed** (27.00s; isolated temp DBs; 0 real Gemini calls) |
| **Frontend TypeScript Check** | `cd frontend; npx tsc --noEmit` | **Exit code 0** (0 errors) |

---

## 14. Database Integrity

| Database | Size | `mtime` | `PRAGMA integrity_check` |
| :--- | :--- | :--- | :--- |
| `backend/edufusion.db` | `4,481,024` bytes | `2026-12-12T21:13:52` (unchanged) | `ok` |
| `corpus_engine/data/database/tn_class10_corpus.db` | `81,387,520` bytes | `2026-12-12T21:10:18` (unchanged) | `ok` |

---

## 15. Data-Preservation Confirmation

- Additive-only `flashcard_reviews` table added to ORM & `migrate_db.py` (`CREATE TABLE IF NOT EXISTS`); will be created non-destructively on next server startup.
- Existing users, flashcards, SM-2 intervals, quiz attempts, topic mastery, study calendars, and the read-only School Mode corpus remain 100% preserved and untouched.

---

## 16. Remaining Limitations

1. **Historical Flashcard Duration:** Historical flashcard reviews recorded before Phase 2E.2 do not have `duration_seconds` stored and are accurately reported as `0.0` recorded flashcard minutes rather than fabricated.
2. **YouTube Watch Duration:** YouTube Studio tracks video `duration_seconds` (video length), not actual student watch time, so it is intentionally excluded from actual recorded study time.
3. **Manual CRUD Endpoints:** Single-card flashcard create/delete and manual calendar task create/delete remain for Phase 2E.3.

---

## 17. Final Status Matrix

| Requirement | Status |
| :--- | :--- |
| Flashcard review history persistence (`FlashcardReview`) & duplicate guard | **FIXED AND VERIFIED** |
| Flashcard performance separated from quiz-based `Topic.current_mastery_pct` | **FIXED AND VERIFIED** |
| SM-2 due-card aggregation & daily-capacity-safe calendar sync | **FIXED AND VERIFIED** |
| Unified study streak including flashcard reviews (deduplicated, no future dates) | **FIXED AND VERIFIED** |
| Study time breakdown (actual recorded vs estimated task duration) | **FIXED AND VERIFIED** |
| Dashboard & Analytics metric consistency | **FIXED AND VERIFIED** |
| Minimal frontend integration (`DashboardView`, `AnalyticsView`, `types`) | **FIXED AND VERIFIED** |
