import contextlib
from collections.abc import AsyncGenerator

import redis.asyncio as aioredis

from core_shared.config import get_settings

_redis_pool: aioredis.Redis | None = None


async def init_redis() -> aioredis.Redis | None:
    global _redis_pool
    if _redis_pool is None:
        settings = get_settings()
        pool = aioredis.from_url(
            settings.redis_url,
            encoding="utf-8",
            decode_responses=True,
            max_connections=50,
            socket_connect_timeout=0.5,
            socket_timeout=1.0,
        )
        try:
            await pool.ping()
            _redis_pool = pool
        except Exception:
            with contextlib.suppress(Exception):
                await pool.aclose()
            _redis_pool = None
            raise
    return _redis_pool


async def close_redis() -> None:
    global _redis_pool
    if _redis_pool is not None:
        with contextlib.suppress(Exception):
            await _redis_pool.aclose()
        _redis_pool = None


async def get_redis() -> AsyncGenerator[aioredis.Redis | None, None]:
    yield _redis_pool


def get_redis_client() -> aioredis.Redis | None:
    return _redis_pool
