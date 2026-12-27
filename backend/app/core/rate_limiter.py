"""
Phase 2A: Thread-Safe In-Memory Sliding-Window Rate Limiter.

IMPORTANT DEPLOYMENT LIMITATION:
  This limiter stores request timestamps in process memory. It protects single-worker
  FastAPI deployments cleanly, but is NOT distributed across multiple Gunicorn/Uvicorn
  workers or horizontally scaled containers. Production multi-worker deployments must
  replace or back this store with Redis (or an API gateway rate limiter).

Separate limit buckets:
  - `auth_rate_limiter`: 15 requests / 300 seconds (5 min) per client IP on login/register.
  - `ai_generation_rate_limiter`: 25 requests / 600 seconds (10 min) per user_id on
    College Mode & YouTube Studio Gemini AI endpoints (independent of School Mode's
    existing `answer_rate_limiter` in `school_answer_intelligence_service.py`).
"""
from collections import defaultdict, deque
import threading
import time
from typing import Deque, Dict, Tuple

from fastapi import HTTPException, Request, status

from app.core.config import settings


class SlidingWindowRateLimiter:
    def __init__(self, max_requests: int, window_seconds: int, scope_name: str):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.scope_name = scope_name
        self._lock = threading.Lock()
        self._events: Dict[str, Deque[float]] = defaultdict(deque)

    def check_and_record(self, key: str) -> Tuple[bool, int]:
        """Return (allowed, retry_after_seconds)."""
        if not settings.RATE_LIMIT_ENABLED:
            return True, 0
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            dq = self._events[key]
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if len(dq) >= self.max_requests:
                retry_after = max(1, int(self.window_seconds - (now - dq[0])))
                return False, retry_after
            dq.append(now)
            return True, 0

    def reset(self) -> None:
        with self._lock:
            self._events.clear()


# Separate limit buckets for authentication vs AI generation
auth_rate_limiter = SlidingWindowRateLimiter(
    max_requests=15,
    window_seconds=300,
    scope_name="auth",
)

ai_generation_rate_limiter = SlidingWindowRateLimiter(
    max_requests=25,
    window_seconds=600,
    scope_name="ai_generation",
)


def _extract_client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        first_ip = forwarded.split(",")[0].strip()
        if first_ip:
            return first_ip
    return request.client.host if request.client else "unknown"


def enforce_auth_rate_limit(request: Request) -> None:
    """FastAPI dependency enforcing rate limits on /auth/login and /auth/register."""
    client_ip = _extract_client_ip(request)
    allowed, retry_after = auth_rate_limiter.check_and_record(f"ip:{client_ip}")
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many authentication attempts. Please try again in {retry_after} seconds.",
            headers={"Retry-After": str(retry_after)},
        )


def enforce_ai_rate_limit(user_id: int, endpoint_tag: str = "ai") -> None:
    """Enforce per-user rate limiting on expensive Gemini AI endpoints."""
    allowed, retry_after = ai_generation_rate_limiter.check_and_record(f"user:{user_id}")
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"AI generation rate limit reached. Please retry after {retry_after} seconds.",
            headers={"Retry-After": str(retry_after)},
        )
