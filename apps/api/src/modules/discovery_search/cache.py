import json
import time
from typing import Any

from core_shared.redis_client import get_redis_client


class SearchCache:
    """Cache Redis cho Search/Trending kèm fallback TTL bộ nhớ và invalidation."""

    def __init__(self) -> None:
        self._mem: dict[str, tuple[float, str]] = {}

    async def get_json(self, key: str) -> Any | None:
        redis = get_redis_client()
        if redis is not None:
            try:
                raw = await redis.get(key)
                if raw is not None:
                    return json.loads(raw)
            except Exception:
                pass
        entry = self._mem.get(key)
        if entry is None:
            return None
        expires_at, raw = entry
        if expires_at <= time.time():
            self._mem.pop(key, None)
            return None
        return json.loads(raw)

    async def set_json(self, key: str, value: Any, *, ttl_seconds: int = 45) -> None:
        payload = json.dumps(value, default=str)
        redis = get_redis_client()
        if redis is not None:
            try:
                await redis.set(key, payload, ex=ttl_seconds)
                return
            except Exception:
                pass
        if len(self._mem) > 512:
            # Xóa bớt khóa cũ nhất khi vượt ngưỡng bộ nhớ dev
            oldest_key = next(iter(self._mem))
            self._mem.pop(oldest_key, None)
        self._mem[key] = (time.time() + ttl_seconds, payload)

    async def invalidate_prefixes(self, *prefixes: str) -> None:
        for k in list(self._mem.keys()):
            if any(k.startswith(p) for p in prefixes):
                self._mem.pop(k, None)
        redis = get_redis_client()
        if redis is not None:
            try:
                for pref in prefixes:
                    keys = await redis.keys(f"{pref}*")
                    if keys:
                        await redis.delete(*keys)
            except Exception:
                pass


search_cache = SearchCache()
