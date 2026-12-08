import asyncio
import json
from typing import Any

from core_shared.redis_client import get_redis_client


class AnalyticsCache:
    """Cache nhẹ cho Analytics Dashboard với TTL ngắn, invalidation & fallback."""

    def __init__(self) -> None:
        self._memory: dict[str, tuple[float, dict[str, Any]]] = {}

    async def get_json(self, key: str) -> dict[str, Any] | None:
        try:
            redis = get_redis_client()
            if redis is not None:
                raw = await redis.get(key)
                if isinstance(raw, (str, bytes)):
                    return json.loads(raw)  # type: ignore[no-any-return]
        except Exception:
            pass
        import time

        hit = self._memory.get(key)
        if hit is None:
            return None
        exp, val = hit
        if time.monotonic() > exp:
            self._memory.pop(key, None)
            return None
        return val

    async def set_json(self, key: str, value: dict[str, Any], *, ttl_seconds: int = 60) -> None:
        import time

        self._memory[key] = (time.monotonic() + ttl_seconds, value)
        try:
            redis = get_redis_client()
            if redis is not None:
                await redis.set(key, json.dumps(value, default=str), ex=ttl_seconds)
        except Exception:
            pass

    async def invalidate_prefixes(self, *prefixes: str) -> None:
        for k in [key for key in self._memory if key.startswith(prefixes)]:
            self._memory.pop(k, None)
        try:
            redis = get_redis_client()
            if redis is None:
                return
            for prefix in prefixes:
                scan_fn = getattr(redis, "scan_iter", None)
                if scan_fn is None:
                    continue
                it = scan_fn(match=f"{prefix}*", count=200)
                if asyncio.iscoroutine(it):
                    it.close()
                elif hasattr(it, "__aiter__"):
                    async for key in it:
                        await redis.delete(key)
        except Exception:
            pass


analytics_cache = AnalyticsCache()
