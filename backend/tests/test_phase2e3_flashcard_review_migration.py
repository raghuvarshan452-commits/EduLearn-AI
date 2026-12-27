"""
Focused Verification Tests for Phase 2E.3 FlashcardReview Table-Rebuild Migration.

Tests exclusively on isolated temporary SQLite databases (never touches
backend/edufusion.db or corpus_engine/data/database/tn_class10_corpus.db).
"""
import asyncio
from datetime import timedelta
import sqlite3

import httpx
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.core.database import Base, configure_sqlite_connection, get_db
from app.core.security import create_access_token, get_password_hash
from app.core.time_utils import utc_now_naive
from app.main import app
from app.models import Flashcard, Subject, Topic, User
from migrate_db import migrate


class _SyncClient:
    def __init__(self, asgi_app):
        self._app = asgi_app

    def request(self, method: str, url: str, **kwargs) -> httpx.Response:
        async def _run():
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=self._app),
                base_url="http://testserver",
            ) as ac:
                return await ac.request(method, url, **kwargs)
        return asyncio.run(_run())

    def get(self, url: str, **kw): return self.request("GET", url, **kw)
    def delete(self, url: str, **kw): return self.request("DELETE", url, **kw)


def test_upgrade_from_phase2e2_flashcard_reviews_schema_preserves_records_and_enforces_set_null(tmp_path):
    """
    Start from the EXACT Phase 2E.2 flashcard_reviews schema
    (flashcard_id INTEGER NOT NULL REFERENCES flashcards(id) ON DELETE CASCADE),
    seed historical records, run migrate(), and verify:
      1. Schema upgrades to nullable flashcard_id + ON DELETE SET NULL + all 5 indexes.
      2. Every existing row and all 14 column values are preserved verbatim.
      3. Repeated migrate() runs are idempotent (0 duplicates, 0 errors).
      4. Deleting a flashcard (both via raw SQL ON DELETE SET NULL and via API)
         sets flashcard_id=NULL while preserving review history, accuracy, and streak.
      5. PRAGMA foreign_key_check and PRAGMA integrity_check pass with zero errors.
    """
    db_file = tmp_path / "phase2e2_legacy.db"
    db_url = f"sqlite:///{db_file}"

    # Step 1: Create full schema, then replace flashcard_reviews with exact OLD Phase 2E.2 DDL
    eng = create_engine(db_url, connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng)

    Sess = sessionmaker(autocommit=False, autoflush=False, bind=eng)
    db = Sess()
    now = utc_now_naive()
    yesterday = now - timedelta(days=1)
    try:
        user = User(
            email="mig_fc@example.com",
            hashed_password=get_password_hash("StrongPass123!"),
            full_name="Migration Student",
        )
        db.add(user)
        db.flush()
        sub = Subject(user_id=user.id, name="Biology")
        db.add(sub)
        db.flush()
        topic = Topic(user_id=user.id, subject_id=sub.id, name="Genetics")
        db.add(topic)
        db.flush()
        c1 = Flashcard(user_id=user.id, subject_id=sub.id, topic_id=topic.id, question="DNA?", answer="Deoxyribonucleic acid")
        c2 = Flashcard(user_id=user.id, subject_id=sub.id, topic_id=topic.id, question="RNA?", answer="Ribonucleic acid")
        db.add_all([c1, c2])
        db.commit()
        user_id, sub_id, topic_id, c1_id, c2_id = user.id, sub.id, topic.id, c1.id, c2.id
    finally:
        db.close()
        eng.dispose()

    # Recreate flashcard_reviews with the exact OLD Phase 2E.2 NOT NULL + ON DELETE CASCADE schema
    conn = sqlite3.connect(str(db_file))
    try:
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("DROP TABLE flashcard_reviews")
        conn.execute(
            """
            CREATE TABLE flashcard_reviews (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                flashcard_id INTEGER NOT NULL REFERENCES flashcards(id) ON DELETE CASCADE,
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
        seed_rows = [
            (1, user_id, c1_id, sub_id, topic_id, "good", 1, 1, 2, 2.5, 2.5, (now + timedelta(days=2)).isoformat(), 22, yesterday.isoformat()),
            (2, user_id, c1_id, sub_id, topic_id, "again", 0, 2, 1, 2.5, 2.3, (now + timedelta(days=1)).isoformat(), None, now.isoformat()),
            (3, user_id, c2_id, sub_id, topic_id, "easy", 1, 1, 4, 2.5, 2.65, (now + timedelta(days=4)).isoformat(), 18, now.isoformat()),
        ]
        conn.executemany(
            """
            INSERT INTO flashcard_reviews (
                id, user_id, flashcard_id, subject_id, topic_id,
                rating, is_correct, previous_interval_days, new_interval_days,
                previous_ease_factor, new_ease_factor, next_review_at,
                duration_seconds, reviewed_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            seed_rows,
        )
        conn.commit()

        # Verify BEFORE migration: NOT NULL + ON DELETE CASCADE
        ti_before = {r[1]: r for r in conn.execute('PRAGMA table_info("flashcard_reviews")').fetchall()}
        assert ti_before["flashcard_id"][3] == 1, "Pre-migration flashcard_id should be NOT NULL"
        fk_before = [r for r in conn.execute('PRAGMA foreign_key_list("flashcard_reviews")').fetchall() if r[2] == "flashcards"]
        assert fk_before and fk_before[0][6].upper() == "CASCADE"
        rows_before = conn.execute("SELECT * FROM flashcard_reviews ORDER BY id ASC").fetchall()
    finally:
        conn.close()

    # Step 2: Run migrate()
    res1 = migrate(database_url=db_url)
    assert "2026_03_flashcard_reviews_set_null" in res1["migrations_applied"]

    # Step 3: Verify upgraded schema + exact record preservation + FK integrity
    conn = sqlite3.connect(str(db_file))
    try:
        conn.execute("PRAGMA foreign_keys=ON")
        ti_after = {r[1]: r for r in conn.execute('PRAGMA table_info("flashcard_reviews")').fetchall()}
        assert ti_after["flashcard_id"][3] == 0, "Post-migration flashcard_id MUST be nullable"

        fk_after = [r for r in conn.execute('PRAGMA foreign_key_list("flashcard_reviews")').fetchall() if r[2] == "flashcards"]
        assert fk_after and fk_after[0][6].upper() == "SET NULL"

        idx_names = {r[1] for r in conn.execute('PRAGMA index_list("flashcard_reviews")').fetchall()}
        for expected in (
            "ix_flashcard_reviews_user_id",
            "ix_flashcard_reviews_flashcard_id",
            "ix_flashcard_reviews_subject_id",
            "ix_flashcard_reviews_topic_id",
            "ix_flashcard_reviews_reviewed_at",
        ):
            assert expected in idx_names, f"Missing index {expected}"

        rows_after = conn.execute("SELECT * FROM flashcard_reviews ORDER BY id ASC").fetchall()
        assert rows_after == rows_before, "Every existing FlashcardReview row & column must be preserved verbatim"
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    finally:
        conn.close()

    # Step 4: Idempotency check (2nd and 3rd runs must be no-ops)
    res2 = migrate(database_url=db_url)
    res3 = migrate(database_url=db_url)
    assert res2["migrations_applied"] == []
    assert res3["migrations_applied"] == []

    # Step 5: Verify SQL-level ON DELETE SET NULL directly (deleting c1 sets flashcard_id=NULL, preserves rows 1 & 2)
    conn = sqlite3.connect(str(db_file))
    try:
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("DELETE FROM flashcards WHERE id = ?", (c1_id,))
        conn.commit()
        r12 = conn.execute("SELECT id, flashcard_id, rating, is_correct FROM flashcard_reviews WHERE id IN (1, 2) ORDER BY id").fetchall()
        assert r12 == [(1, None, "good", 1), (2, None, "again", 0)]
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
    finally:
        conn.close()

    # Step 6: Verify API-level delete of c2 + Analytics accuracy & study streak remain intact
    eng2 = create_engine(db_url, connect_args={"check_same_thread": False})

    @event.listens_for(eng2, "connect")
    def _cfg(c, _rec):
        configure_sqlite_connection(c, enable_wal=True)

    Sess2 = sessionmaker(autocommit=False, autoflush=False, bind=eng2)

    def _override_db():
        s = Sess2()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = _override_db
    try:
        client = _SyncClient(app)
        hdr = {"Authorization": f"Bearer {create_access_token(user_id)}"}
        assert client.delete(f"/api/v1/flashcards/{c2_id}", headers=hdr).status_code == 204

        ana = client.get("/api/v1/analytics/overview", headers=hdr).json()
        dash = client.get("/api/v1/dashboard/summary", headers=hdr).json()
        assert ana["flashcard_stats"]["total_reviews"] == 3
        assert ana["flashcard_stats"]["correct_reviews"] == 2
        assert ana["flashcard_stats"]["flashcard_review_accuracy_pct"] == 66.7
        assert ana["study_streak_days"] == 2
        assert dash["study_streak_days"] == 2
        assert dash["flashcard_review_accuracy_pct"] == 66.7
    finally:
        app.dependency_overrides.pop(get_db, None)
        eng2.dispose()
