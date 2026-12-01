import time
from collections import defaultdict, deque

from core_shared.exceptions import RateLimitedError
from core_shared.redis_client import get_redis_client


class RateLimiter:
    """Bộ giới hạn tốc độ trượt (Sliding Window) dùng Redis, fallback bộ nhớ khi dev."""

    def __init__(self) -> None:
        self._local_buckets: dict[str, deque[float]] = defaultdict(deque)

    async def check(self, key: str, *, limit: int, window_seconds: int) -> None:
        redis = get_redis_client()
        now = time.time()
        window_start = now - window_seconds

        if redis is not None:
            try:
                member = f"{now}:{time.monotonic_ns()}"
                pipe = redis.pipeline()
                pipe.zremrangebyscore(key, 0, window_start)
                pipe.zadd(key, {member: now})
                pipe.zcard(key)
                pipe.expire(key, window_seconds)
                results = await pipe.execute()
                count = int(results[2])
                if count > limit:
                    raise RateLimitedError(retry_after_seconds=window_seconds)
                return
            except RateLimitedError:
                raise
            except Exception:
                pass

        bucket = self._local_buckets[key]
        while bucket and bucket[0] <= window_start:
            bucket.popleft()
        if len(bucket) >= limit:
            raise RateLimitedError(retry_after_seconds=window_seconds)
        bucket.append(now)


rate_limiter = RateLimiter()
