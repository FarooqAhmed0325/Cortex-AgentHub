"""Tiny fixed-window rate limiter backed by Redis. Fails open if Redis is unavailable."""

import logging

import redis

from app.core.config import get_settings
from app.core.errors import AppError

logger = logging.getLogger("agenthub")
_client: redis.Redis | None = None


def _redis() -> redis.Redis:
    global _client
    if _client is None:
        _client = redis.Redis.from_url(get_settings().redis_url, socket_timeout=0.5, socket_connect_timeout=0.5)
    return _client


def check_rate_limit(bucket: str, identity: str, limit: int, window_seconds: int) -> None:
    settings = get_settings()
    if not settings.rate_limit_enabled:
        return
    key = f"rl:{bucket}:{identity}"
    try:
        r = _redis()
        count = r.incr(key)
        if count == 1:
            r.expire(key, window_seconds)
    except redis.RedisError:
        logger.warning("Rate limiter unavailable; allowing request")
        return
    if count > limit:
        raise AppError(429, "rate_limited", "Too many attempts. Please try again later.")
