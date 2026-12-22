"""Thread-safe bounded sliding-window rate limiter & FastAPI dependency factory."""

from __future__ import annotations

import ipaddress
import math
import threading
import time
from collections import defaultdict, deque
from typing import Callable

from fastapi import HTTPException, Request

from backend.config import get_settings

_PRUNE_THRESHOLD = 10_000
_MAX_KEYS = 50_000


class SlidingWindowLimiter:
    """Thread-safe sliding window counter keyed by (bucket, key) with window-aware pruning."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._hits: dict[tuple[str, str], deque[float]] = defaultdict(deque)
        self._expiries: dict[tuple[str, str], float] = {}

    def _prune_locked(self, now: float) -> None:
        if len(self._hits) <= _PRUNE_THRESHOLD:
            return
        expired = [k for k, exp in self._expiries.items() if exp <= now]
        for k in expired:
            self._hits.pop(k, None)
            self._expiries.pop(k, None)
        if len(self._hits) > _MAX_KEYS:
            # Evict oldest-expiring keys to keep memory strictly bounded
            excess = len(self._hits) - _MAX_KEYS
            oldest = sorted(self._expiries.items(), key=lambda item: item[1])[:excess]
            for k, _ in oldest:
                self._hits.pop(k, None)
                self._expiries.pop(k, None)

    def check(self, bucket: str, key: str, max_requests: int, window_seconds: int) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - window_seconds
        full_key = (bucket, key)
        with self._lock:
            self._prune_locked(now)
            dq = self._hits[full_key]
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if len(dq) >= max_requests:
                retry_after = max(1, int(math.ceil(window_seconds - (now - dq[0]))))
                self._expiries[full_key] = now + window_seconds
                return False, retry_after
            dq.append(now)
            self._expiries[full_key] = now + window_seconds
            return True, 0

    def reset(self, bucket: str | None = None) -> None:
        with self._lock:
            if bucket is None:
                self._hits.clear()
                self._expiries.clear()
            else:
                for k in [k for k in self._hits if k[0] == bucket]:
                    self._hits.pop(k, None)
                    self._expiries.pop(k, None)


limiter = SlidingWindowLimiter()


def _parse_valid_ip(raw: str | None) -> str | None:
    if not raw:
        return None
    candidate = raw.strip()
    if not candidate:
        return None
    if candidate.startswith("[") and "]" in candidate:
        candidate = candidate[1 : candidate.index("]")]
    elif candidate.count(":") == 1 and "." in candidate:
        candidate = candidate.split(":", 1)[0]
    try:
        return str(ipaddress.ip_address(candidate))
    except ValueError:
        return None


def get_client_ip(request: Request) -> str:
    """Extract validated client IP, trusting CF-Connecting-IP only when explicitly enabled."""
    if get_settings().trust_cloudflare_headers:
        cf_ip = _parse_valid_ip(request.headers.get("CF-Connecting-IP"))
        if cf_ip:
            return cf_ip

    xff = (request.headers.get("X-Forwarded-For") or "").strip()
    if xff:
        first_valid = _parse_valid_ip(xff.split(",")[0])
        if first_valid:
            return first_valid

    if request.client and request.client.host:
        direct_valid = _parse_valid_ip(str(request.client.host))
        if direct_valid:
            return direct_valid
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
