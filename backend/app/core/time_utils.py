"""
Centralized UTC datetime helpers for EduLearn AI.

Replaces deprecated ``datetime.utcnow()`` calls with explicit timezone-aware
``datetime.now(timezone.utc)`` derivation while preserving compatibility with
existing SQLite naive UTC ``DateTime`` columns.
"""
from datetime import datetime, timezone


def utc_now() -> datetime:
    """Return the current timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


def utc_now_naive() -> datetime:
    """
    Return the current UTC datetime as a naive ``datetime`` (derived from
    timezone-aware UTC). Safe for SQLite ``DateTime`` columns and comparisons
    against existing stored UTC records without raising naive/aware TypeErrors.
    """
    return datetime.now(timezone.utc).replace(tzinfo=None)
