"""
Phase 2B Regression Tests: Backend Stability and Database Reliability.

All database tests run against isolated temporary SQLite databases (never
mutating backend/edufusion.db or corpus_engine/data/database/tn_class10_corpus.db).
"""
import asyncio
import importlib
from pathlib import Path
import sqlite3
from unittest.mock import patch

import httpx
import pytest
from sqlalchemy import create_engine, event, text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import sessionmaker

from app.core.database import Base, configure_sqlite_connection, get_db, init_db
from app.core.time_utils import utc_now, utc_now_naive
from app.main import app, lifespan, sqlalchemy_exception_handler
from migrate_db import _resolve_sqlite_path, migrate


def test_direct_schema_imports_and_exam_schema_fix():
    """P0 fix: direct import of app.schemas.exam and all schema modules must succeed cleanly."""
    import app.schemas.exam as exam_schema

    assert hasattr(exam_schema, "ExamResponse")
    assert hasattr(exam_schema, "TimetableConfirmResponse")
    assert hasattr(exam_schema, "SubjectResponse")

    # Verify TimetableConfirmResponse references ExamResponse cleanly (no forward-ref NameError)
    fields = exam_schema.TimetableConfirmResponse.model_fields
    assert "exams" in fields
    assert "sessions_generated" in fields

    schema_dir = Path(__file__).resolve().parents[1] / "app" / "schemas"
    for py_file in sorted(schema_dir.glob("*.py")):
        if py_file.name == "__init__.py":
            continue
        mod = importlib.import_module(f"app.schemas.{py_file.stem}")
        assert mod is not None


def test_requirements_txt_declares_all_phase2b_dependencies():
    """Verify requirements.txt declares previously missing runtime dependencies and they import."""
    req_path = Path(__file__).resolve().parents[1] / "requirements.txt"
    req_text = req_path.read_text(encoding="utf-8").lower()

    for pkg in ("pydantic-settings", "sympy", "openpyxl", "pymupdf"):
        assert pkg in req_text, f"Missing {pkg} in backend/requirements.txt"

    for mod_name in ("pydantic_settings", "sympy", "openpyxl", "fitz"):
        assert importlib.import_module(mod_name) is not None


def test_fastapi_lifespan_initializes_db_and_propagates_startup_errors(tmp_path):
    """Lifespan must run init_db on startup and never silently swallow startup errors."""
    temp_db = tmp_path / "lifespan_test.db"
    temp_url = f"sqlite:///{temp_db}"
    temp_engine = create_engine(temp_url, connect_args={"check_same_thread": False})

    @event.listens_for(temp_engine, "connect")
    def _cfg(conn, _rec):
        configure_sqlite_connection(conn, enable_wal=True)

    # 1. Normal lifespan startup initializes schema & migrations on target DB
    with patch("app.main.init_db", side_effect=lambda: init_db(target_engine=temp_engine, database_url=temp_url)):
        async def _run_ok():
            async with lifespan(app):
                pass
        asyncio.run(_run_ok())

    assert temp_db.exists()
    conn = sqlite3.connect(str(temp_db))
    try:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        assert "users" in tables
        assert "school_profiles" in tables
        assert "schema_migrations" in tables
    finally:
        conn.close()
        temp_engine.dispose()

    # 2. Startup error must propagate visibly (never silently swallowed)
    with patch("app.main.init_db", side_effect=RuntimeError("simulated startup failure")):
        async def _run_fail():
            async with lifespan(app):
                pass
        with pytest.raises(RuntimeError, match="simulated startup failure"):
            asyncio.run(_run_fail())


def test_migration_preserves_user_preferences_and_is_idempotent(tmp_path):
    """
    Migration must:
      - Respect DATABASE_URL (not hardcoded edufusion.db).
      - NEVER overwrite explicit daily_hours_weekend = 5.0 -> 6.0.
      - Be idempotent across repeated invocations via schema_migrations.
    """
    temp_db = tmp_path / "mig_safety.db"
    temp_url = f"sqlite:///{temp_db}"
    temp_engine = create_engine(temp_url, connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=temp_engine)

    Sess = sessionmaker(bind=temp_engine)
    db = Sess()
    try:
        from app.models import User
        u = User(
            email="pref_check@example.com",
            hashed_password="bcrypt_sha256$dummyhash",
            full_name="Pref Student",
            daily_hours_weekday=3.0,
            daily_hours_weekend=5.0,
        )
        db.add(u)
        db.commit()
    finally:
        db.close()
        temp_engine.dispose()

    assert _resolve_sqlite_path(temp_url) == temp_db
    assert _resolve_sqlite_path("sqlite:///:memory:") is None
    assert _resolve_sqlite_path("postgresql://user:pass@localhost/db") is None

    # First migration run
    res1 = migrate(database_url=temp_url)
    assert res1["skipped"] is False
    assert "2026_01_normalize_unassessed_topics" in res1["migrations_applied"]
    assert "2026_02_college_fk_indexes" in res1["migrations_applied"]

    # Second migration run must be an idempotent no-op
    res2 = migrate(database_url=temp_url)
    assert res2["columns_added"] == []
    assert res2["migrations_applied"] == []
    assert res2["indexes_ensured"] == 0

    # Verify explicit daily_hours_weekend = 5.0 was NOT overwritten to 6.0
    conn = sqlite3.connect(str(temp_db))
    try:
        val = conn.execute("SELECT daily_hours_weekend FROM users WHERE email='pref_check@example.com'").fetchone()[0]
        assert val == 5.0

        # Verify justified College Mode FK indexes exist
        idx_names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='index'").fetchall()}
        for expected_idx in (
            "ix_subjects_user_id",
            "ix_topics_subject_id",
            "ix_study_tasks_scheduled_date",
            "ix_quiz_attempts_user_id",
        ):
            assert expected_idx in idx_names, f"Missing expected index {expected_idx}"
    finally:
        conn.close()


def test_sqlite_reliability_pragmas_fk_enforcement_and_rollback(tmp_path):
    """Verify WAL mode, busy_timeout, foreign key enforcement, and session rollback."""
    temp_db = tmp_path / "sqlite_rel.db"
    temp_url = f"sqlite:///{temp_db}"
    temp_engine = create_engine(temp_url, connect_args={"check_same_thread": False, "timeout": 30})

    @event.listens_for(temp_engine, "connect")
    def _cfg(conn, _rec):
        configure_sqlite_connection(conn, enable_wal=True)

    Base.metadata.create_all(bind=temp_engine)

    with temp_engine.connect() as conn:
        assert conn.execute(text("PRAGMA foreign_keys")).scalar() == 1
        assert conn.execute(text("PRAGMA busy_timeout")).scalar() == 5000
        assert conn.execute(text("PRAGMA journal_mode")).scalar().lower() == "wal"

    # Foreign-key enforcement: inserting Subject with non-existent user_id must fail
    Sess = sessionmaker(autocommit=False, autoflush=False, bind=temp_engine)
    db = Sess()
    try:
        from app.models import Subject
        db.add(Subject(user_id=999999, name="Ghost Subject"))
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
    finally:
        db.close()

    # Verify get_db() rolls back on unhandled exception
    with patch("app.core.database.SessionLocal", Sess):
        gen = get_db()
        session = next(gen)
        from app.models import User
        session.add(User(email="rollback_test@example.com", hashed_password="x", full_name="Rollback"))
        session.flush()
        with pytest.raises(RuntimeError):
            gen.throw(RuntimeError("boom"))

    verify_db = Sess()
    try:
        from app.models import User
        assert verify_db.query(User).filter(User.email == "rollback_test@example.com").first() is None
    finally:
        verify_db.close()
        temp_engine.dispose()


def test_orm_relationships_exports_and_non_destructive_topic_delete(tmp_path):
    """
    Verify:
      - app.models exports YouTubeStudyRecord and all School Mode models.
      - Topic <-> Quiz bidirectional relationship works and deleting Topic preserves Quiz (SET NULL).
      - User <-> YouTubeStudyRecord and SchoolProfile relationships work cleanly.
    """
    from app.models import (
        Quiz,
        SchoolChapterProgress,
        SchoolExamSchedule,
        SchoolGeneratedAnswer,
        SchoolProfile,
        SchoolQuestionProgress,
        SchoolStudySession,
        Subject,
        Topic,
        User,
        YouTubeStudyRecord,
    )

    assert all(
        cls is not None
        for cls in (
            YouTubeStudyRecord,
            SchoolProfile,
            SchoolChapterProgress,
            SchoolQuestionProgress,
            SchoolExamSchedule,
            SchoolStudySession,
            SchoolGeneratedAnswer,
        )
    )

    temp_db = tmp_path / "orm_rel.db"
    temp_engine = create_engine(f"sqlite:///{temp_db}", connect_args={"check_same_thread": False})

    @event.listens_for(temp_engine, "connect")
    def _cfg(conn, _rec):
        configure_sqlite_connection(conn, enable_wal=True)

    Base.metadata.create_all(bind=temp_engine)
    Sess = sessionmaker(bind=temp_engine)
    db = Sess()
    try:
        user = User(email="orm@example.com", hashed_password="h", full_name="ORM User")
        db.add(user)
        db.flush()

        subj = Subject(user_id=user.id, name="Math")
        db.add(subj)
        db.flush()

        topic = Topic(user_id=user.id, subject_id=subj.id, name="Algebra")
        db.add(topic)
        db.flush()

        quiz = Quiz(user_id=user.id, subject_id=subj.id, topic_id=topic.id, title="Algebra Quiz 1")
        db.add(quiz)

        yt = YouTubeStudyRecord(
            user_id=user.id,
            video_id="dQw4w9WgXcQ",
            video_url="https://youtu.be/dQw4w9WgXcQ",
            title="Algebra Lecture",
            transcript_text="Sample transcript",
        )
        db.add(yt)

        profile = SchoolProfile(user_id=user.id, student_name="ORM Student", medium="English")
        db.add(profile)
        db.commit()

        # Bidirectional assertions
        db.refresh(user)
        db.refresh(topic)
        assert len(topic.quizzes) == 1
        assert topic.quizzes[0].id == quiz.id
        assert len(user.youtube_records) == 1
        assert user.school_profile.student_name == "ORM Student"

        # Deleting Topic must NOT delete Quiz (topic_id becomes NULL via DB FK)
        quiz_id = quiz.id
        db.delete(topic)
        db.commit()
        db.expire_all()

        surviving_quiz = db.query(Quiz).filter(Quiz.id == quiz_id).first()
        assert surviving_quiz is not None
        assert surviving_quiz.topic_id is None
    finally:
        db.close()
        temp_engine.dispose()


def test_utc_helpers_and_sqlalchemy_error_handler():
    """Verify timezone-aware UTC helpers and sanitized SQLAlchemyError handler."""
    aware = utc_now()
    naive = utc_now_naive()
    assert aware.tzinfo is not None
    assert naive.tzinfo is None
    assert abs((aware.replace(tzinfo=None) - naive).total_seconds()) < 2.0

    # Global SQLAlchemyError handler must not leak SQL or table internals
    fake_exc = OperationalError("SELECT * FROM secret_table WHERE token='xyz'", {}, Exception("no such table"))
    resp = asyncio.run(sqlalchemy_exception_handler(None, fake_exc))
    assert resp.status_code == 500
    body = resp.body.decode("utf-8")
    assert "secret_table" not in body
    assert "SELECT" not in body
    assert "database error" in body.lower()


def test_real_db_integrity_and_readonly_corpus_preservation():
    """Read-only verification that real edufusion.db and tn_class10_corpus.db remain healthy & intact."""
    app_db = Path(__file__).resolve().parents[1] / "edufusion.db"
    if app_db.exists():
        conn = sqlite3.connect(f"file:{app_db}?mode=ro", uri=True)
        try:
            assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            user_count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            assert user_count >= 1
        finally:
            conn.close()

    corpus_db = Path(__file__).resolve().parents[2] / "corpus_engine" / "data" / "database" / "tn_class10_corpus.db"
    if corpus_db.exists():
        conn = sqlite3.connect(f"file:{corpus_db}?mode=ro", uri=True)
        try:
            assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        finally:
            conn.close()
