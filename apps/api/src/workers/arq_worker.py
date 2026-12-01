import logging
import uuid
from typing import Any

from arq.connections import RedisSettings

from core_shared.config import get_settings
from core_shared.database import create_engine_and_sessionmaker
from core_shared.logging import configure_logging
from modules.media_pipeline.processor import process_media_asset
from modules.studio.renderer import render_studio_project

logger = logging.getLogger(__name__)


async def ping_worker(ctx: dict[str, Any]) -> str:
    """Task kiểm tra sức khỏe worker ARQ."""
    logger.info("ARQ worker heartbeat executed")
    return "pong"


async def process_media_job(ctx: dict[str, Any], media_id_str: str) -> str:
    """Task ARQ xử lý FFmpeg transcoding / EXIF strip cho MediaAsset."""
    engine, factory = create_engine_and_sessionmaker()
    try:
        async with factory() as session:
            await process_media_asset(session, uuid.UUID(media_id_str))
        return "done"
    finally:
        await engine.dispose()


async def render_studio_project_job(ctx: dict[str, Any], project_id_str: str) -> str:
    """Task ARQ kết xuất Video Editor Project Graph bằng FFmpeg."""
    engine, factory = create_engine_and_sessionmaker()
    try:
        async with factory() as session:
            await render_studio_project(session, uuid.UUID(project_id_str))
        return "done"
    finally:
        await engine.dispose()


class MediaWorkerSettings:
    """Cấu hình cho vyro-media-worker (FFmpeg transcoding, EXIF strip, cleanup)."""

    functions = [ping_worker, process_media_job, render_studio_project_job]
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
