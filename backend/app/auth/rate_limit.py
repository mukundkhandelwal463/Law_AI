"""Rate limiting service supporting Redis in production and in-memory fallback in dev/test."""

import time
from collections import defaultdict, deque
from threading import Lock

import redis
from redis.exceptions import RedisError

from app.core.config import get_settings
from app.core.errors import AppError


class RateLimiter:
    """Sliding-window rate limiter over Redis with local thread-safe fallback."""

    def __init__(self, redis_url: str, max_requests: int, window_seconds: int) -> None:
        self.redis_url = redis_url
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._lock = Lock()
        self._local_buckets: dict[str, deque[float]] = defaultdict(deque)

    def reset(self) -> None:
        """Clear in-memory rate limit buckets (used in tests)."""
        with self._lock:
            self._local_buckets.clear()

    def check(self, key: str) -> None:
        """Raise AppError(429) if the caller exceeds max_requests within window_seconds."""
        if self._try_redis_check(key):
            return
        self._memory_check(key)

    def _try_redis_check(self, key: str) -> bool:
        if not self.redis_url or self.redis_url.startswith("memory://"):
            return False
        client: redis.Redis[bytes] | None = None
        try:
            client = redis.from_url(
                self.redis_url,
                socket_connect_timeout=0.5,
                socket_timeout=0.5,
            )
            redis_key = f"bharatlaw:ratelimit:{key}"
            count = int(client.incr(redis_key))
            if count == 1:
                client.expire(redis_key, self.window_seconds)
            if count > self.max_requests:
                raise AppError(
                    code="rate_limited",
                    message="Too many requests. Please wait before trying again.",
                    status_code=429,
                )
            return True
        except RedisError:
            return False
        finally:
            if client is not None:
                client.close()

    def _memory_check(self, key: str) -> None:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            bucket = self._local_buckets[key]
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= self.max_requests:
                raise AppError(
                    code="rate_limited",
                    message="Too many requests. Please wait before trying again.",
                    status_code=429,
                )
            bucket.append(now)


_rate_limiter_singleton: RateLimiter | None = None


def get_rate_limiter() -> RateLimiter:
    """Return shared rate limiter instance."""
    global _rate_limiter_singleton
    if _rate_limiter_singleton is None:
        settings = get_settings()
        _rate_limiter_singleton = RateLimiter(
            redis_url=settings.REDIS_URL,
            max_requests=settings.AUTH_RATE_LIMIT_MAX,
            window_seconds=settings.AUTH_RATE_LIMIT_WINDOW_SECONDS,
        )
    return _rate_limiter_singleton
