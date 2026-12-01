import logging
from typing import Any

from arq.connections import RedisSettings

from core_shared.config import get_settings
from core_shared.logging import configure_logging

logger = logging.getLogger(__name__)


async def ping_worker(ctx: dict[str, Any]) -> str:
    """Task kiểm tra sức khỏe worker ARQ."""
    logger.info("ARQ worker heartbeat executed")
    return "pong"


class MediaWorkerSettings:
    """Cấu hình cho vyro-media-worker (FFmpeg transcoding, EXIF strip, cleanup)."""

    functions = [ping_worker]
    queue_name = "q:media"
    max_jobs = 2
    job_timeout = 180

    @staticmethod
    def redis_settings() -> RedisSettings:
        return RedisSettings.from_dsn(get_settings().redis_url)

    @staticmethod
    async def on_startup(ctx: dict[str, Any]) -> None:
        configure_logging()
        logger.info("vyro-media-worker started")


class AIWorkerSettings:
    """Cấu hình cho vyro-ai-worker (AI Agents, RAG embeddings, Analytics rollups)."""

    functions = [ping_worker]
    queue_name = "q:ai"
    max_jobs = 8
    job_timeout = 120

    @staticmethod
    def redis_settings() -> RedisSettings:
        return RedisSettings.from_dsn(get_settings().redis_url)

    @staticmethod
    async def on_startup(ctx: dict[str, Any]) -> None:
        configure_logging()
        logger.info("vyro-ai-worker started")
