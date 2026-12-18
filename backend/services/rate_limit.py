"""Thread-safe in-memory sliding-window rate limiter & FastAPI dependency factory."""

from __future__ import annotations

import math
import threading
import time
from collections import defaultdict, deque
from typing import Callable

from fastapi import HTTPException, Request

from backend.config import get_settings


class SlidingWindowLimiter:
    """Thread-safe sliding window counter keyed by (bucket, key)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._hits: dict[tuple[str, str], deque[float]] = defaultdict(deque)

    def check(self, bucket: str, key: str, max_requests: int, window_seconds: int) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - window_seconds
        full_key = (bucket, key)
        with self._lock:
            dq = self._hits[full_key]
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if len(dq) >= max_requests:
                retry_after = max(1, int(math.ceil(window_seconds - (now - dq[0]))))
                return False, retry_after
            dq.append(now)
            return True, 0

    def reset(self, bucket: str | None = None) -> None:
        with self._lock:
            if bucket is None:
                self._hits.clear()
            else:
                for k in [k for k in self._hits if k[0] == bucket]:
                    del self._hits[k]


limiter = SlidingWindowLimiter()


def get_client_ip(request: Request) -> str:
    """Extract client IP safely honoring X-Forwarded-For left-most entry."""
    xff = (request.headers.get("X-Forwarded-For") or "").strip()
    if xff:
        first = xff.split(",")[0].strip()
        if first:
            return first[:64]
    if request.client and request.client.host:
        return str(request.client.host)[:64]
    return "unknown"


def enforce_rate_limit(bucket: str, key: str, max_requests: int, window_seconds: int) -> None:
    """Check rate limit synchronously and raise HTTP 429 with Retry-After when exceeded."""
    if not get_settings().rate_limit_enabled:
        return
    allowed, retry_after = limiter.check(bucket, key, max_requests, window_seconds)
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail="Rate limit exceeded. Please wait before trying again.",
            headers={"Retry-After": str(retry_after)},
        )


def require_rate_limit(
    bucket: str,
    max_requests: int,
    window_seconds: int,
    key_fn: Callable[[Request], str] | None = None,
):
    """FastAPI dependency enforcing sliding-window rate limits per request."""

    def _dep(request: Request) -> None:
        key = key_fn(request) if key_fn else get_client_ip(request)
        enforce_rate_limit(bucket, key, max_requests, window_seconds)

    return _dep
