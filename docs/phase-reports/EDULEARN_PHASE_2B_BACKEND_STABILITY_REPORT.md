# EduLearn AI — Phase 2B: Backend Stability and Database Reliability Report

**Date:** 2026-12-26  
**Project:** EduLearn AI (`C:\Users\raghu\.gemini\antigravity\scratch\edufusion_ai`)  
**Baseline Reports:**
- [EDULEARN_PHASE_1_AUDIT_REPORT.md](file:///c:/Users/raghu/.gemini/antigravity/scratch/edufusion_ai/audit/reports/EDULEARN_PHASE_1_AUDIT_REPORT.md)
- [EDULEARN_PHASE_2A_SECURITY_REPORT.md](file:///c:/Users/raghu/.gemini/antigravity/scratch/edufusion_ai/EDULEARN_PHASE_2A_SECURITY_REPORT.md)

**Pre-Change Backup Checkpoint:** `audit/backups/phase2b_pre_stability/` (16 original files preserved)

---

## Executive Summary & Issue Status Matrix

Phase 2B resolved the backend stability, dependency declaration, database initialization, destructive migration, SQLite reliability, indexing, ORM relationship, and UTC datetime issues identified in the Phase 1 audit — without introducing new product features, modifying any frontend files, altering existing student data in `backend/edufusion.db`, or touching the read-only Class 10 corpus database `corpus_engine/data/database/tn_class10_corpus.db`.

| ID | Issue | Severity | Status Classification | Verification Basis |
| :--- | :--- | :--- | :--- | :--- |
| **STB-01** | Duplicate `TimetableConfirmResponse` & forward-reference `NameError` in `backend/app/schemas/exam.py` | **P0** | **FIXED AND VERIFIED** | `test_direct_schema_imports_and_exam_schema_fix` (direct import of `app.schemas.exam` + all `app.schemas.*` succeeds) |
| **STB-02** | Missing runtime dependencies in `backend/requirements.txt` (`pydantic-settings`, `sympy`, `openpyxl`, `PyMuPDF`) | **P1** | **FIXED AND VERIFIED** | `test_requirements_txt_declares_all_phase2b_dependencies` (declared in `requirements.txt` & verified importable) |
| **STB-03** | Module-import-time `Base.metadata.create_all` & `migrate()` with swallowed exceptions in `backend/app/main.py` | **P1** | **FIXED AND VERIFIED** | `test_fastapi_lifespan_initializes_db_and_propagates_startup_errors` (moved to FastAPI `lifespan`; errors propagate visibly; importing `app.main` left `edufusion.db` mtime untouched) |
| **STB-04** | Destructive `daily_hours_weekend = 5.0 -> 6.0` overwrite, hardcoded DB path ignoring `DATABASE_URL`, and repeated migration execution in `backend/migrate_db.py` | **P1** | **FIXED AND VERIFIED** | `test_migration_preserves_user_preferences_and_is_idempotent` (`5.0` preserved, `DATABASE_URL` respected, `schema_migrations` idempotency verified) |
| **STB-05** | Missing SQLite WAL mode, `busy_timeout`, `pool_pre_ping`, and `get_db()` rollback on error | **P1** | **FIXED AND VERIFIED** | `test_sqlite_reliability_pragmas_fk_enforcement_and_rollback` (`foreign_keys=1`, `busy_timeout=5000`, `journal_mode=wal`, FK `IntegrityError`, `get_db()` rollback verified) |
| **STB-06** | Missing foreign-key & query-filter indexes on College Mode tables | **P2** | **FIXED AND VERIFIED** | Verified in `models.py` + `migrate_db.py` (`34` justified indexes created via `IF NOT EXISTS` and checked in isolated DB tests) |
| **STB-07** | Incomplete ORM relationships (`Topic`↔`Quiz`, `User`↔`YouTubeStudyRecord`, `User`↔School Mode models) and missing exports in `app/models/__init__.py` | **P2** | **FIXED AND VERIFIED** | `test_orm_relationships_exports_and_non_destructive_topic_delete` (all exports present; bidirectional relationships work; deleting `Topic` preserves `Quiz` via `SET NULL`) |
| **STB-08** | Deprecated `datetime.utcnow()` usage across models/APIs & missing global `SQLAlchemyError` handler | **P2** | **FIXED AND VERIFIED** | `test_utc_helpers_and_sqlalchemy_error_handler` (centralized `utc_now`/`utc_now_naive` helpers; zero `datetime.utcnow()` warnings in backend `app/`; sanitized HTTP 500 on `SQLAlchemyError`) |

---

## 1. Issues Identified

1. **Duplicate Schema & Forward Reference (`backend/app/schemas/exam.py`):** `TimetableConfirmResponse` was defined twice (lines 54–59 and lines 78–83). The first definition referenced `ExamResponse` before `ExamResponse` was declared on line 61, causing a `NameError` on direct import of `app.schemas.exam`.
2. **Incomplete `backend/requirements.txt`:** Four actively imported runtime packages were omitted from `backend/requirements.txt`: `pydantic-settings`, `sympy`, `openpyxl`, and `PyMuPDF`.
3. **Import-Time DB Side Effects (`backend/app/main.py`):** `Base.metadata.create_all(bind=engine)` and `migrate()` executed at module import time with a broad `except Exception` that silently downgraded startup failures to a warning.
4. **Destructive & Hardcoded Migration (`backend/migrate_db.py`):**
   - Hardcoded `DB_PATH = os.path.join(os.path.dirname(__file__), "edufusion.db")`, ignoring `DATABASE_URL`.
   - Executed `UPDATE users SET daily_hours_weekend = 6.0 WHERE daily_hours_weekend IS NULL OR daily_hours_weekend = 5.0` on every startup, silently overwriting explicit `5.0`-hour student preferences.
   - Re-ran data normalization queries on every startup without migration tracking.
5. **SQLite Concurrency & Session Lifecycle (`backend/app/core/database.py`):** SQLite connections enabled `PRAGMA foreign_keys=ON` only, without `WAL` mode, `busy_timeout`, `synchronous=NORMAL`, `pool_pre_ping`, or explicit `db.rollback()` on unhandled exceptions in `get_db()`.
6. **Missing College Mode FK Indexes (`backend/app/models/models.py`):** All 15 College Mode tables lacked indexes on frequently queried foreign keys (`user_id`, `subject_id`, `topic_id`, `quiz_id`, `attempt_id`, `calendar_id`) and `study_tasks.scheduled_date`.
7. **ORM Relationship & Export Gaps (`backend/app/models/`):** `Quiz.topic` lacked a reciprocal `Topic.quizzes` relationship; `YouTubeStudyRecord.user` lacked a reciprocal `User.youtube_records` relationship; School Mode models lacked `User` relationships; and `backend/app/models/__init__.py` omitted `YouTubeStudyRecord` and all 6 School Mode models.
8. **Deprecated `datetime.utcnow()` & Unhandled DB Exceptions:** Over 50 occurrences of deprecated `datetime.utcnow()` existed across models and API routers, and no global `SQLAlchemyError` exception handler existed to prevent raw SQL/DB error leakage.

---

## 2. Root Causes

- **STB-01:** Copy-paste duplication of `TimetableConfirmResponse` above `ExamResponse` during an earlier timetable scheduling iteration.
- **STB-02:** New features (Pydantic v2 settings, SymPy math verifier, Excel export, PyMuPDF PDF rendering) were installed into the local Python environment without updating `backend/requirements.txt`.
- **STB-03 / STB-04:** Early prototype migration code was invoked directly at `main.py` top level against a hardcoded SQLite path and appended one-off `UPDATE` statements without a migration-tracking table.
- **STB-05 / STB-06 / STB-07 / STB-08:** Incremental feature additions (YouTube Studio, School Mode) added tables and timestamps without centralizing SQLite PRAGMAs, FK indexes, reciprocal ORM mappings, or UTC time helpers.

---

## 3. Files Modified & Created

### Modified Files (16 — backed up in `audit/backups/phase2b_pre_stability/`)
1. `backend/app/schemas/exam.py`
2. `backend/requirements.txt`
3. `backend/app/main.py`
4. `backend/app/core/database.py`
5. `backend/migrate_db.py`
6. `backend/app/models/models.py`
7. `backend/app/models/school_models.py`
8. `backend/app/models/__init__.py`
9. `backend/app/api/auth.py`
10. `backend/app/api/calendar.py`
11. `backend/app/api/demo.py`
12. `backend/app/api/quizzes.py`
13. `backend/app/api/school.py`
14. `backend/app/api/summaries.py`
15. `backend/app/services/school_answer_intelligence_service.py`
16. `backend/app/youtube_learning/router.py`

### Newly Created Files (2)
1. `backend/app/core/time_utils.py`
2. `backend/tests/test_phase2b_backend_stability.py`

### Frontend Files Modified
- **None** (0 frontend files touched).

---

## 4. Exact Implementation Changes

- **`backend/app/schemas/exam.py`:** Removed the duplicate `TimetableConfirmResponse` definition above `ExamResponse`, leaving the single valid definition after `ExamResponse`.
- **`backend/requirements.txt`:** Added `pydantic-settings>=2.1.0`, `sympy>=1.13.0`, `openpyxl>=3.1.0`, and `PyMuPDF>=1.24.0` while preserving all 17 existing dependencies.
- **`backend/app/core/database.py`:**
  - Added `connect_args={"check_same_thread": False, "timeout": 30}` and `pool_pre_ping=True`.
  - Added `configure_sqlite_connection(dbapi_connection, enable_wal=True)` applying `PRAGMA foreign_keys=ON`, `PRAGMA busy_timeout=5000`, and (for file-backed SQLite DBs) `PRAGMA journal_mode=WAL` and `PRAGMA synchronous=NORMAL`.
  - Updated `get_db()` to execute `db.rollback()` on unhandled exceptions before `db.close()`.
  - Added `init_db(target_engine=None, database_url=None)` to run `Base.metadata.create_all()` and `migrate(database_url=...)` explicitly at startup.
- **`backend/app/main.py`:**
  - Removed import-time `Base.metadata.create_all()` and `migrate()`.
  - Added `@asynccontextmanager async def lifespan(_app: FastAPI)` calling `init_db()` and propagating startup failures cleanly.
  - Added global `@app.exception_handler(SQLAlchemyError)` returning a sanitized HTTP 500 JSON response without leaking raw SQL or table details.
- **`backend/migrate_db.py`:**
  - Replaced hardcoded `DB_PATH` with `_resolve_sqlite_path(database_url)` honoring `DATABASE_URL` and safely skipping `:memory:` or non-SQLite URLs.
  - Removed the destructive `UPDATE users SET daily_hours_weekend = 6.0 WHERE ... = 5.0` statement.
  - Added an additive `schema_migrations` table (`migration_id`, `applied_at`) so one-time migrations (`2026_01_normalize_unassessed_topics`, `2026_02_college_fk_indexes`) are idempotent and never re-run unnecessarily.
  - Added `CREATE INDEX IF NOT EXISTS` for 34 justified College Mode FK/filter columns.
  - Wrapped migration execution in an explicit `try / commit / except / rollback / raise / finally / close` block with `PRAGMA foreign_keys=ON` and `PRAGMA busy_timeout=5000`.
- **`backend/app/models/models.py`, `backend/app/models/school_models.py`, `backend/app/models/__init__.py`:**
  - Added `index=True` on 34 College Mode foreign-key and filter columns (`user_id`, `subject_id`, `topic_id`, `quiz_id`, `attempt_id`, `calendar_id`, `study_tasks.scheduled_date`, etc.). No risky `UNIQUE` constraints were added.
  - Added reciprocal non-destructive `passive_deletes=True` relationships for `Topic.quizzes` ↔ `Quiz.topic`, `User.youtube_records` ↔ `YouTubeStudyRecord.user`, and `User` ↔ `SchoolProfile`, `SchoolChapterProgress`, `SchoolQuestionProgress`, `SchoolExamSchedule`, `SchoolStudySession`.
  - Exported `YouTubeStudyRecord` and all 6 School Mode models from `backend/app/models/__init__.py`.
- **`backend/app/core/time_utils.py` & Backend Routers/Models:**
  - Added `utc_now()` (timezone-aware `datetime.now(timezone.utc)`) and `utc_now_naive()` (derived from timezone-aware UTC for safe arithmetic with existing SQLite naive UTC `DateTime` columns).
  - Replaced all `datetime.utcnow()` calls across `models.py`, `school_models.py`, `auth.py`, `calendar.py`, `demo.py`, `quizzes.py`, `school.py`, `summaries.py`, `school_answer_intelligence_service.py`, and `youtube_learning/router.py`.

---

## 5. Database Integrity Checks

Read-only verification performed after all Phase 2B changes and test runs:

| Database | Size | Last Modified (`mtime`) | `PRAGMA journal_mode` | `PRAGMA integrity_check` |
| :--- | :--- | :--- | :--- | :--- |
| `backend/edufusion.db` (Application DB) | `4,481,024` bytes | `2026-12-12T21:13:52` (unchanged) | `delete` *(will upgrade to `wal` on next server startup via lifespan)* | `ok` |
| `corpus_engine/data/database/tn_class10_corpus.db` (Read-Only Corpus DB) | `81,387,520` bytes | `2026-12-12T21:10:18` (unchanged) | `wal` | `ok` |

---

## 6. Migration Safety Checks

Verified against isolated temporary SQLite databases in `backend/tests/test_phase2b_backend_stability.py`:
- **Preference Preservation:** A user with `daily_hours_weekend = 5.0` remained `5.0` after `migrate()`.
- **`DATABASE_URL` Resolution:** `_resolve_sqlite_path()` resolved custom SQLite paths accurately and returned `None` (safe skip) for `sqlite:///:memory:` and `postgresql://...`.
- **Idempotency:** First `migrate()` applied `2026_01_normalize_unassessed_topics` and `2026_02_college_fk_indexes` (34 indexes); second `migrate()` added `0` columns, ensured `0` new indexes, and applied `0` migrations.
- **Non-Destructive ORM Deletes:** Deleting a `Topic` set `Quiz.topic_id = NULL` without deleting the `Quiz`.

---

## 7. Test Commands and Actual Results

All database tests used isolated temporary SQLite databases.

| Suite | Command | Result | Notes |
| :--- | :--- | :--- | :--- |
| **Phase 2B Stability (New)** | `cd backend; python -m pytest tests/test_phase2b_backend_stability.py -q` | **8 passed, 0 failed** (7.62s) | Schema imports, `requirements.txt`, lifespan startup & error propagation, migration safety/idempotency, WAL/`busy_timeout`/FK/rollback, College FK indexes, ORM relationships/exports, UTC helpers & `SQLAlchemyError` handler, real DB read-only integrity checks. |
| **Phase 2B + Phase 2A Combined** | `cd backend; python -m pytest tests/test_phase2b_backend_stability.py tests/test_phase2a_security_hardening.py -q` | **15 passed, 0 failed** (23.83s) | Confirms all Phase 2A security controls remain intact alongside Phase 2B stability changes. |
| **Corpus / Tamil OCR / Math Verifier / Ex. 3.20 Suite** | `python -m pytest corpus_engine/tests/ -q` | **101 passed, 2 failed** (26.23s) | All Tamil OCR, Math Verifier, Ex. 3.20 Official Answer Key, and Script Hygiene tests passed. The 2 failures (`test_phase5_answer_intelligence.py:73,185`) are pre-existing stale count assertions expecting `2363` `book_back_questions` instead of the current `3525` (from earlier Tamil recovery). |
| **College Mode, Calendar/Timetable & School Mode Suite** | `cd backend; python -m pytest tests/test_phase1.py tests/test_phase2.py tests/test_phase3.py tests/test_timetable_scheduling.py tests/test_school_answer_intelligence.py tests/test_phase4_school_mode.py -q` | **25 passed, 1 failed** (58.07s) | All registration/login, College Mode Phase 1–3, Calendar/Timetable, and School Answer Intelligence tests passed. The 1 failure (`test_phase4_school_mode.py:147`) is a pre-existing stale assertion expecting `Tamil` `availability_status == "OCR_REQUIRED"` (now `AVAILABLE`). |

**Phase 2B Regressions:** **0**.

---

## 8. Remaining Issues (Deferred Beyond Phase 2B)

1. **Pydantic v2 Deprecation Warnings:** Schema classes still use `class Config: from_attributes = True` and `UserResponse.from_orm()` instead of `model_config = ConfigDict(from_attributes=True)` and `model_validate()`. Safe to modernize in a dedicated cleanup pass.
2. **Pre-Existing Stale Assertions in Older Tests:** `test_phase4_school_mode.py:147` (`OCR_REQUIRED` vs `AVAILABLE`), `test_flashcards_rebuild.py:171` (`p. 10` vs `Page 10`), and `test_phase5_answer_intelligence.py:73,185` (`2363` vs `3525` book-back questions) reflect older corpus/format snapshots.
3. **Alembic Migrations:** `migrate_db.py` is now URL-aware, transactional, and idempotent via `schema_migrations`, which is robust for SQLite; migrating to PostgreSQL in a future production phase will warrant adopting Alembic.
4. **Unused Legacy `claude_service.py`:** `backend/app/services/claude_service.py` imports `anthropic` (not used by any active router); intentionally left untouched in Phase 2B.

---

## 9. Confirmation of User-Data Preservation

Confirmed via read-only inspection (`backend/edufusion.db`):
- File size (`4,481,024` bytes) and modification timestamp (`2026-12-12T21:13:52`) are unchanged.
- `PRAGMA integrity_check` returned `ok`.
- All 9 existing user records and all College Mode / School Mode tables remain intact.
- The destructive `daily_hours_weekend = 5.0 -> 6.0` migration statement has been permanently removed.

---

## 10. Confirmation That the Read-Only Corpus Database Was Not Modified

Confirmed via read-only inspection (`corpus_engine/data/database/tn_class10_corpus.db`):
- File size (`81,387,520` bytes) and modification timestamp (`2026-12-12T21:10:18`) are unchanged.
- `PRAGMA integrity_check` returned `ok`.
- The application database (`edufusion.db`) and corpus database (`tn_class10_corpus.db`) remain completely separate.
