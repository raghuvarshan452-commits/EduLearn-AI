"""
Idempotent, URL-aware SQLite schema migration runner for EduLearn AI.

Safety guarantees:
  - Respects the configured DATABASE_URL (never hardcodes a path that ignores it).
  - Never modifies the separate read-only Class 10 corpus database.
  - Never overwrites explicit user preferences (e.g. daily_hours_weekend).
  - Records applied one-time migrations in ``schema_migrations`` so repeated
    startups are fast, idempotent no-ops.
  - Wraps changes in an explicit transaction with rollback on error.
"""
from datetime import datetime, timezone
import logging
import os
from pathlib import Path
import sqlite3
from typing import Optional
from urllib.parse import unquote

logger = logging.getLogger(__name__)

BACKEND_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = BACKEND_DIR / "edufusion.db"

# Justified College Mode FK & query-filter indexes (additive, IF NOT EXISTS)
COLLEGE_FK_INDEXES = [
    ("ix_subjects_user_id", "subjects", "user_id"),
    ("ix_exams_user_id", "exams", "user_id"),
    ("ix_exams_subject_id", "exams", "subject_id"),
    ("ix_study_materials_user_id", "study_materials", "user_id"),
    ("ix_study_materials_subject_id", "study_materials", "subject_id"),
    ("ix_topics_user_id", "topics", "user_id"),
    ("ix_topics_subject_id", "topics", "subject_id"),
    ("ix_summaries_user_id", "summaries", "user_id"),
    ("ix_summaries_subject_id", "summaries", "subject_id"),
    ("ix_summaries_topic_id", "summaries", "topic_id"),
    ("ix_flashcards_user_id", "flashcards", "user_id"),
    ("ix_flashcards_subject_id", "flashcards", "subject_id"),
    ("ix_flashcards_topic_id", "flashcards", "topic_id"),
    ("ix_quizzes_user_id", "quizzes", "user_id"),
    ("ix_quizzes_subject_id", "quizzes", "subject_id"),
    ("ix_quizzes_topic_id", "quizzes", "topic_id"),
    ("ix_quiz_questions_quiz_id", "quiz_questions", "quiz_id"),
    ("ix_quiz_attempts_user_id", "quiz_attempts", "user_id"),
    ("ix_quiz_attempts_quiz_id", "quiz_attempts", "quiz_id"),
    ("ix_quiz_responses_attempt_id", "quiz_responses", "attempt_id"),
    ("ix_quiz_responses_question_id", "quiz_responses", "question_id"),
    ("ix_topic_performances_user_id", "topic_performances", "user_id"),
    ("ix_topic_performances_subject_id", "topic_performances", "subject_id"),
    ("ix_topic_performances_topic_id", "topic_performances", "topic_id"),
    ("ix_study_calendars_user_id", "study_calendars", "user_id"),
    ("ix_study_tasks_calendar_id", "study_tasks", "calendar_id"),
    ("ix_study_tasks_user_id", "study_tasks", "user_id"),
    ("ix_study_tasks_subject_id", "study_tasks", "subject_id"),
    ("ix_study_tasks_topic_id", "study_tasks", "topic_id"),
    ("ix_study_tasks_scheduled_date", "study_tasks", "scheduled_date"),
    ("ix_ai_recommendations_user_id", "ai_recommendations", "user_id"),
    ("ix_ai_recommendations_subject_id", "ai_recommendations", "subject_id"),
    ("ix_calendar_audits_user_id", "calendar_audits", "user_id"),
    ("ix_youtube_study_records_subject_id", "youtube_study_records", "subject_id"),
    ("ix_youtube_study_records_topic_id", "youtube_study_records", "topic_id"),
]


def _resolve_sqlite_path(database_url: Optional[str] = None) -> Optional[Path]:
    """
    Resolve a SQLite file path from a SQLAlchemy DATABASE_URL or environment.
    Returns None for non-SQLite databases or in-memory SQLite URLs.
    """
    url = database_url
    if url is None:
        url = os.environ.get("DATABASE_URL")
    if url is None:
        try:
            from app.core.config import settings
            url = settings.DATABASE_URL
        except Exception:
            return DEFAULT_DB_PATH

    if not url or not url.startswith("sqlite"):
        return None

    if ":memory:" in url or url.rstrip("/") == "sqlite://":
        return None

    # Handle sqlite:////abs/path (Unix) and sqlite:///C:/abs/path or sqlite:///./rel.db
    if url.startswith("sqlite+pysqlite:///"):
        raw_path = url[len("sqlite+pysqlite:///"):]
    elif url.startswith("sqlite:///"):
        raw_path = url[len("sqlite:///"):]
    else:
        return None

    raw_path = unquote(raw_path.split("?", 1)[0])
    if not raw_path or raw_path == ":memory:":
        return None

    candidate = Path(raw_path)
    if candidate.is_absolute():
        return candidate
    return (BACKEND_DIR / candidate).resolve()


def _table_columns(cursor: sqlite3.Cursor, table_name: str) -> list[str]:
    cursor.execute(f'PRAGMA table_info("{table_name}")')
    return [row[1] for row in cursor.fetchall()]


def _ensure_migrations_table(cursor: sqlite3.Cursor) -> set[str]:
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            migration_id TEXT PRIMARY KEY,
            applied_at TEXT NOT NULL
        )
        """
    )
    cursor.execute("SELECT migration_id FROM schema_migrations")
    return {row[0] for row in cursor.fetchall()}


def _record_migration(cursor: sqlite3.Cursor, migration_id: str) -> None:
    cursor.execute(
        "INSERT OR IGNORE INTO schema_migrations (migration_id, applied_at) VALUES (?, ?)",
        (migration_id, datetime.now(timezone.utc).isoformat()),
    )


def migrate(database_url: Optional[str] = None) -> dict:
    """
    Apply additive, idempotent schema migrations to the configured SQLite database.

    Returns a summary dict with ``db_path``, ``columns_added``, ``indexes_ensured``,
    and ``migrations_applied``.
    """
    db_path = _resolve_sqlite_path(database_url)
    summary = {
        "db_path": str(db_path) if db_path else None,
        "skipped": False,
        "columns_added": [],
        "indexes_ensured": 0,
        "migrations_applied": [],
    }

    if db_path is None:
        summary["skipped"] = True
        logger.info("[Migration] Skipping SQLite file migration for non-file/non-SQLite URL.")
        return summary

    if not db_path.exists():
        summary["skipped"] = True
        logger.info("[Migration] %s does not exist yet; will be created by SQLAlchemy.", db_path)
        return summary

    conn = sqlite3.connect(str(db_path), timeout=30)
    try:
        cursor = conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA busy_timeout=5000")

        applied = _ensure_migrations_table(cursor)

        # 1. Additive column migrations (safe & idempotent via PRAGMA table_info)
        additive_columns = {
            "users": [
                ("preferred_session_duration_min", "INTEGER DEFAULT 45"),
                ("break_duration_min", "INTEGER DEFAULT 10"),
                ("education_level", "TEXT"),
                ("education_level_configured_at", "TIMESTAMP"),
            ],
            "topics": [
                ("unit_name", "TEXT"),
                ("subtopics", "JSON DEFAULT '[]'"),
            ],
            "summaries": [
                ("source_material_id", "INTEGER"),
                ("source_classification", "VARCHAR(32) DEFAULT 'UNKNOWN'"),
            ],
            "flashcards": [
                ("last_reviewed_at", "TIMESTAMP"),
                ("next_review_at", "TIMESTAMP"),
                ("source_type", "TEXT DEFAULT 'document'"),
                ("source_question_id", "INTEGER"),
                ("source_video_id", "TEXT"),
                ("source_video_url", "TEXT"),
                ("timestamp_start", "INTEGER"),
                ("timestamp_label", "TEXT"),
            ],
            "quizzes": [
                ("source_type", "TEXT DEFAULT 'document'"),
                ("source_video_id", "TEXT"),
                ("source_video_url", "TEXT"),
            ],
            "quiz_questions": [
                ("source_question_id", "INTEGER"),
                ("timestamp_start", "INTEGER"),
                ("timestamp_label", "TEXT"),
            ],
            "youtube_study_records": [
                ("knowledge_map", "JSON DEFAULT '{}'"),
                ("subject_id", "INTEGER"),
                ("topic_id", "INTEGER"),
            ],
        }

        for table_name, columns in additive_columns.items():
            existing_cols = _table_columns(cursor, table_name)
            if not existing_cols:
                continue
            for col_name, col_def in columns:
                if col_name not in existing_cols:
                    cursor.execute(f'ALTER TABLE "{table_name}" ADD COLUMN "{col_name}" {col_def}')
                    summary["columns_added"].append(f"{table_name}.{col_name}")

        # 2. One-time data normalization: unassessed topics (recorded in schema_migrations)
        m_unassessed = "2026_01_normalize_unassessed_topics"
        if m_unassessed not in applied:
            if _table_columns(cursor, "topics"):
                cursor.execute(
                    """
                    UPDATE topics
                    SET status = 'Not Assessed',
                        current_mastery_pct = NULL
                    WHERE total_questions_attempted = 0
                       OR total_questions_attempted IS NULL
                    """
                )
            _record_migration(cursor, m_unassessed)
            summary["migrations_applied"].append(m_unassessed)

        # NOTE: Removed destructive auto-overwrite that changed users.daily_hours_weekend
        # from 5.0 -> 6.0. Explicit user preferences must never be silently overwritten.

        # 3. Additive table for cached Class 10 AI Answer Intelligence outputs
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS school_generated_answers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                cache_key VARCHAR(128) NOT NULL UNIQUE,
                question_id VARCHAR(64) NOT NULL,
                subject VARCHAR(80) NOT NULL,
                chapter_id VARCHAR(64),
                marks INTEGER,
                source_version VARCHAR(64) NOT NULL,
                answer_case VARCHAR(32) NOT NULL,
                answer_text TEXT NOT NULL,
                textbook_supported_section TEXT,
                supplementary_explanation TEXT,
                provenance VARCHAR(48) NOT NULL,
                source_references JSON DEFAULT '[]',
                ai_contributions JSON DEFAULT '[]',
                model_name VARCHAR(80) NOT NULL,
                prompt_version VARCHAR(32) NOT NULL,
                validation_passed BOOLEAN NOT NULL DEFAULT 1,
                validation_issues JSON DEFAULT '[]',
                review_status VARCHAR(32) NOT NULL DEFAULT 'APPROVED',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        cursor.execute("CREATE INDEX IF NOT EXISTS ix_sga_question_id ON school_generated_answers (question_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS ix_sga_chapter_id ON school_generated_answers (chapter_id)")

        # 3b. Additive table for SM-2 flashcard review history (Phase 2E.2 / 2E.3)
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS flashcard_reviews (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                flashcard_id INTEGER REFERENCES flashcards(id) ON DELETE SET NULL,
                subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
                topic_id INTEGER REFERENCES topics(id) ON DELETE SET NULL,
                rating VARCHAR(20) NOT NULL,
                is_correct BOOLEAN NOT NULL,
                previous_interval_days INTEGER NOT NULL DEFAULT 1,
                new_interval_days INTEGER NOT NULL DEFAULT 1,
                previous_ease_factor FLOAT NOT NULL DEFAULT 2.5,
                new_ease_factor FLOAT NOT NULL DEFAULT 2.5,
                next_review_at TIMESTAMP,
                duration_seconds INTEGER,
                reviewed_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )

        # 3c. Upgrade existing Phase 2E.2 flashcard_reviews tables where flashcard_id was
        #     NOT NULL + ON DELETE CASCADE to nullable + ON DELETE SET NULL via safe SQLite rebuild.
        m_fc_set_null = "2026_03_flashcard_reviews_set_null"
        if m_fc_set_null not in applied:
            cursor.execute('PRAGMA table_info("flashcard_reviews")')
            fc_info = {row[1]: row for row in cursor.fetchall()}
            fc_id_notnull = bool(fc_info.get("flashcard_id", (None, None, None, 0))[3])

            cursor.execute('PRAGMA foreign_key_list("flashcard_reviews")')
            fk_rows = cursor.fetchall()
            fc_fk_needs_set_null = any(
                row[2] == "flashcards" and str(row[6] or "").upper() != "SET NULL"
                for row in fk_rows
            )

            if fc_id_notnull or fc_fk_needs_set_null:
                # Commit any pending DDL before toggling PRAGMA foreign_keys outside transaction
                conn.commit()
                cursor.execute("PRAGMA foreign_keys=OFF")
                try:
                    cursor.execute("BEGIN")
                    cursor.execute('DROP TABLE IF EXISTS "flashcard_reviews_new"')
                    cursor.execute(
                        """
                        CREATE TABLE flashcard_reviews_new (
                            id INTEGER PRIMARY KEY AUTOINCREMENT,
                            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                            flashcard_id INTEGER REFERENCES flashcards(id) ON DELETE SET NULL,
                            subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
                            topic_id INTEGER REFERENCES topics(id) ON DELETE SET NULL,
                            rating VARCHAR(20) NOT NULL,
                            is_correct BOOLEAN NOT NULL,
                            previous_interval_days INTEGER NOT NULL DEFAULT 1,
                            new_interval_days INTEGER NOT NULL DEFAULT 1,
                            previous_ease_factor FLOAT NOT NULL DEFAULT 2.5,
                            new_ease_factor FLOAT NOT NULL DEFAULT 2.5,
                            next_review_at TIMESTAMP,
                            duration_seconds INTEGER,
                            reviewed_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                        )
                        """
                    )
                    cursor.execute(
                        """
                        INSERT INTO flashcard_reviews_new (
                            id, user_id, flashcard_id, subject_id, topic_id,
                            rating, is_correct, previous_interval_days, new_interval_days,
                            previous_ease_factor, new_ease_factor, next_review_at,
                            duration_seconds, reviewed_at
                        )
                        SELECT
                            id, user_id, flashcard_id, subject_id, topic_id,
                            rating, is_correct, previous_interval_days, new_interval_days,
                            previous_ease_factor, new_ease_factor, next_review_at,
                            duration_seconds, reviewed_at
                        FROM flashcard_reviews
                        """
                    )
                    cursor.execute('DROP TABLE "flashcard_reviews"')
                    cursor.execute('ALTER TABLE "flashcard_reviews_new" RENAME TO "flashcard_reviews"')
                    _record_migration(cursor, m_fc_set_null)
                    conn.commit()
                    summary["migrations_applied"].append(m_fc_set_null)
                except Exception:
                    conn.rollback()
                    raise
                finally:
                    cursor.execute("PRAGMA foreign_keys=ON")

                cursor.execute('PRAGMA foreign_key_check("flashcard_reviews")')
                fk_violations = cursor.fetchall()
                if fk_violations:
                    raise RuntimeError(
                        f"Foreign key violations detected in flashcard_reviews after migration: {fk_violations}"
                    )
            else:
                _record_migration(cursor, m_fc_set_null)

        cursor.execute("CREATE INDEX IF NOT EXISTS ix_flashcard_reviews_user_id ON flashcard_reviews (user_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS ix_flashcard_reviews_flashcard_id ON flashcard_reviews (flashcard_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS ix_flashcard_reviews_subject_id ON flashcard_reviews (subject_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS ix_flashcard_reviews_topic_id ON flashcard_reviews (topic_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS ix_flashcard_reviews_reviewed_at ON flashcard_reviews (reviewed_at)")

        # 3d. Additive independent Question Bank table (Phase 2E.5)
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS question_bank (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
                topic_id INTEGER REFERENCES topics(id) ON DELETE SET NULL,
                source_material_id INTEGER REFERENCES study_materials(id) ON DELETE SET NULL,
                source_summary_id INTEGER REFERENCES summaries(id) ON DELETE SET NULL,
                source_youtube_record_id INTEGER REFERENCES youtube_study_records(id) ON DELETE SET NULL,
                question_text TEXT NOT NULL,
                normalized_hash VARCHAR(64) NOT NULL,
                question_type VARCHAR(50) NOT NULL DEFAULT 'short_answer',
                mark_allocation VARCHAR(32),
                marks_numeric INTEGER,
                difficulty VARCHAR(32) NOT NULL DEFAULT 'medium',
                options JSON DEFAULT '[]',
                correct_answer TEXT,
                explanation TEXT,
                source_reference VARCHAR(255),
                question_source_classification VARCHAR(32) NOT NULL DEFAULT 'SOURCE_VERIFIED',
                answer_source_classification VARCHAR(32) NOT NULL DEFAULT 'AI_ENRICHED',
                source_classification VARCHAR(32) NOT NULL DEFAULT 'AI_ENRICHED',
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        cursor.execute("CREATE INDEX IF NOT EXISTS ix_question_bank_user_id ON question_bank (user_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS ix_question_bank_subject_id ON question_bank (subject_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS ix_question_bank_topic_id ON question_bank (topic_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS ix_question_bank_normalized_hash ON question_bank (normalized_hash)")
        cursor.execute("CREATE INDEX IF NOT EXISTS ix_question_bank_mark_allocation ON question_bank (mark_allocation)")
        cursor.execute("CREATE INDEX IF NOT EXISTS ix_question_bank_source_summary_id ON question_bank (source_summary_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS ix_question_bank_source_material_id ON question_bank (source_material_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS ix_question_bank_source_youtube_id ON question_bank (source_youtube_record_id)")
        if "source_question_id" in _table_columns(cursor, "flashcards"):
            cursor.execute("CREATE INDEX IF NOT EXISTS ix_flashcards_source_question_id ON flashcards (source_question_id)")
        if "source_question_id" in _table_columns(cursor, "quiz_questions"):
            cursor.execute("CREATE INDEX IF NOT EXISTS ix_quiz_questions_source_question_id ON quiz_questions (source_question_id)")
        if "source_material_id" in _table_columns(cursor, "summaries"):
            cursor.execute("CREATE INDEX IF NOT EXISTS ix_summaries_source_material_id ON summaries (source_material_id)")

        # 3e. One-time idempotent normalization of legacy summary provenance (Phase 2E.5 correction)
        #     Ensures pre-existing summaries whose original provenance cannot be verified
        #     are classified as 'UNKNOWN' rather than silently defaulting to 'SOURCE_VERIFIED'.
        #     Recorded in schema_migrations so repeated runs never alter established classifications.
        m_legacy_summary_prov = "2026_04_normalize_legacy_summary_provenance"
        if m_legacy_summary_prov not in applied:
            sum_cols = _table_columns(cursor, "summaries")
            if "source_classification" in sum_cols:
                if "structured_data" in sum_cols:
                    cursor.execute(
                        """
                        UPDATE summaries
                        SET source_classification = 'UNKNOWN'
                        WHERE source_classification IS NULL
                           OR TRIM(source_classification) = ''
                           OR (
                               source_classification = 'SOURCE_VERIFIED'
                               AND (
                                   structured_data IS NULL
                                   OR structured_data NOT LIKE '%"_source_classification"%'
                               )
                           )
                        """
                    )
                else:
                    cursor.execute(
                        """
                        UPDATE summaries
                        SET source_classification = 'UNKNOWN'
                        WHERE source_classification IS NULL
                           OR TRIM(source_classification) = ''
                           OR source_classification = 'SOURCE_VERIFIED'
                        """
                    )
            _record_migration(cursor, m_legacy_summary_prov)
            summary["migrations_applied"].append(m_legacy_summary_prov)

        # 4. Justified College Mode FK indexes (idempotent, recorded in schema_migrations)
        m_indexes = "2026_02_college_fk_indexes"
        if m_indexes not in applied:
            for idx_name, table_name, col_name in COLLEGE_FK_INDEXES:
                if col_name in _table_columns(cursor, table_name):
                    cursor.execute(
                        f'CREATE INDEX IF NOT EXISTS "{idx_name}" ON "{table_name}" ("{col_name}")'
                    )
                    summary["indexes_ensured"] += 1
            _record_migration(cursor, m_indexes)
            summary["migrations_applied"].append(m_indexes)

        conn.commit()
        logger.info(
            "[Migration] Completed for %s (columns_added=%d, indexes_ensured=%d, migrations_applied=%s).",
            db_path,
            len(summary["columns_added"]),
            summary["indexes_ensured"],
            summary["migrations_applied"],
        )
        return summary
    except Exception:
        conn.rollback()
        logger.exception("[Migration] Failed for %s; transaction rolled back.", db_path)
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    migrate()
