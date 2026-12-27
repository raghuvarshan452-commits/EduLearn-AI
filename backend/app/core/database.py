import logging
from sqlalchemy import create_engine, event
from sqlalchemy.orm import declarative_base, sessionmaker
from app.core.config import settings

logger = logging.getLogger(__name__)

is_sqlite = settings.DATABASE_URL.startswith("sqlite")
is_in_memory_sqlite = is_sqlite and (
    ":memory:" in settings.DATABASE_URL or settings.DATABASE_URL.rstrip("/") == "sqlite://"
)
connect_args = {"check_same_thread": False, "timeout": 30} if is_sqlite else {}

engine = create_engine(
    settings.DATABASE_URL,
    connect_args=connect_args,
    pool_pre_ping=True,
    echo=False,
)


def configure_sqlite_connection(dbapi_connection, enable_wal: bool = True) -> None:
    """Apply SQLite reliability PRAGMAs on a new DB-API connection."""
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA busy_timeout=5000")
        if enable_wal:
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA synchronous=NORMAL")
    finally:
        cursor.close()


if is_sqlite:
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record):
        configure_sqlite_connection(dbapi_connection, enable_wal=not is_in_memory_sqlite)


SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def init_db(target_engine=None, database_url: str | None = None) -> None:
    """
    Initialize application database schema and run idempotent migrations.

    Called from FastAPI lifespan startup (never at module import time) so that
    importing ``app.main`` has no side effects and startup failures surface cleanly.
    """
    # Ensure all ORM models are registered on Base.metadata before create_all
    import app.models.models  # noqa: F401
    import app.models.school_models  # noqa: F401
    from migrate_db import migrate

    bind_engine = target_engine or engine
    effective_url = database_url if database_url is not None else str(bind_engine.url)

    Base.metadata.create_all(bind=bind_engine)
    migrate(database_url=effective_url)


def get_db():
    db = SessionLocal()
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
