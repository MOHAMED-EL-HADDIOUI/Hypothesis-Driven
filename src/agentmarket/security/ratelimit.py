"""Token-bucket rate limiting (memory default; Redis for multi-worker)."""

from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from typing import Any

from agentmarket.security.errors import PersistenceError, RateLimitError


@dataclass
class _Bucket:
    tokens: float
    updated: float


@dataclass
class MemoryRateLimiter:
    """Per-key token bucket. Single-process; use RedisRateLimiter across workers."""

    calls: int = 60
    per_seconds: float = 60.0
    _buckets: dict[str, _Bucket] = field(default_factory=dict, init=False)

    def check(self, key: str, now: float | None = None) -> None:
        """Consume one token or raise RateLimitError."""
        stamp = now if now is not None else time.monotonic()
        bucket = self._buckets.get(key)
        if bucket is None:
            bucket = _Bucket(tokens=float(self.calls), updated=stamp)
            self._buckets[key] = bucket
        elapsed = max(0.0, stamp - bucket.updated)
        bucket.tokens = min(
            float(self.calls), bucket.tokens + elapsed * (self.calls / self.per_seconds)
        )
        bucket.updated = stamp
        if bucket.tokens < 1.0:
            raise RateLimitError(f"rate limit exceeded for {key}")
        bucket.tokens -= 1.0

    def reset(self) -> None:
        """Clear all buckets (tests)."""
        self._buckets.clear()


default_limiter = MemoryRateLimiter()


def configure_limits(calls: int | None = None, per_seconds: float | None = None) -> None:
    """Set the shared limiter budget (env RATE_LIMIT_* wins when set)."""
    env_calls = os.environ.get("RATE_LIMIT_CALLS")
    env_secs = os.environ.get("RATE_LIMIT_SECONDS")
    default_limiter.calls = int(env_calls) if env_calls else (calls if calls is not None else 60)
    default_limiter.per_seconds = (
        float(env_secs) if env_secs else (per_seconds if per_seconds is not None else 60.0)
    )
    default_limiter.reset()


class RedisRateLimiter:
    """Redis-backed fixed window (multi-worker deployments).

    Requires a configured redis client; raises PersistenceError when Redis
    is unreachable so failures are explicit, never silent.
    """

    def __init__(self, client: object, calls: int = 60, per_seconds: int = 60) -> None:
        self._client = client
        self.calls = calls
        self.per_seconds = per_seconds

    def check(self, key: str, now: float | None = None) -> None:
        """Fixed-window counter via INCR+EXPIRE."""
        window = int((now if now is not None else time.time()) // self.per_seconds)
        redis_key = f"rl:{key}:{window}"
        client: Any = self._client
        try:
            count = client.incr(redis_key)
            if count == 1:
                client.expire(redis_key, self.per_seconds)
        except Exception as exc:
            raise PersistenceError(f"rate limiter unavailable: {exc}") from exc
        if count > self.calls:
            raise RateLimitError(f"rate limit exceeded for {key}")
