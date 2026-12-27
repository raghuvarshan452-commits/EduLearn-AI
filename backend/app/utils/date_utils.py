from datetime import datetime, date, timedelta, timezone
from typing import Optional, Union

def get_now() -> datetime:
    """Returns current UTC datetime without deprecated utcnow()."""
    return datetime.now(timezone.utc).replace(tzinfo=None)

def get_today_date() -> date:
    """Returns current UTC date object."""
    return get_now().date()

def get_today_str() -> str:
    """Returns today's date formatted as YYYY-MM-DD."""
    return get_today_date().strftime("%Y-%m-%d")

def parse_date(date_val: Union[str, datetime, date]) -> Optional[datetime]:
    """Parses various date representations into a naive datetime."""
    if isinstance(date_val, datetime):
        return date_val.replace(tzinfo=None) if date_val.tzinfo else date_val
    if isinstance(date_val, date):
        return datetime.combine(date_val, datetime.min.time())
    if not isinstance(date_val, str) or not date_val.strip():
        return None

    clean_str = date_val.strip()
    # Try ISO formats first
    for fmt in (
        "%Y-%m-%d",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%dT%H:%M:%S.%f",
        "%d-%m-%Y",
        "%d/%m/%Y",
        "%Y/%m/%d",
        "%d %b %Y",
        "%b %d, %Y",
        "%B %d, %Y",
        "%d %B %Y"
    ):
        try:
            return datetime.strptime(clean_str, fmt)
        except ValueError:
            continue

    try:
        return datetime.fromisoformat(clean_str).replace(tzinfo=None)
    except Exception:
        return None

def calculate_days_remaining(exam_date_val: Union[str, datetime, date]) -> int:
    """Calculates days remaining from current date to the target date."""
    target_dt = parse_date(exam_date_val)
    if not target_dt:
        return 0
    now_d = get_today_date()
    target_d = target_dt.date()
    diff = (target_d - now_d).days
    return max(0, diff)

def format_date_human(date_val: Union[str, datetime, date]) -> str:
    """Formats date in human-readable academic format (e.g. 15 Sep 2026)."""
    dt = parse_date(date_val)
    if not dt:
        return ""
    return dt.strftime("%d %b %Y")

