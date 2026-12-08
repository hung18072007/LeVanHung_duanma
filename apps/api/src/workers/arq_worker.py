import logging
import uuid
from datetime import UTC, datetime
from typing import Any

from arq.connections import RedisSettings
from sqlalchemy import select

from core_shared.config import get_settings
from core_shared.database import create_engine_and_sessionmaker
from core_shared.logging import configure_logging
from core_shared.storage import StorageAdapter
from modules.media_pipeline.models import MediaAsset, MediaVariant
from modules.media_pipeline.processor import process_media_asset
from modules.studio.renderer import render_studio_project, run_video_export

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


async def render_video_export_job(ctx: dict[str, Any], export_id_str: str) -> str:
    """Task ARQ xuất VideoExport (Prompt 08) sang MP4 H.264/AAC qua FFmpeg."""
    engine, factory = create_engine_and_sessionmaker()
    try:
        async with factory() as session:
            await run_video_export(session, uuid.UUID(export_id_str))
        return "done"
    finally:
        await engine.dispose()


async def cleanup_expired_uploads_job(ctx: dict[str, Any]) -> int:
    """Dọn dẹp các phiên upload hết hạn (24h) trong vùng cách ly."""
    engine, factory = create_engine_and_sessionmaker()
    storage = StorageAdapter()
    cleaned = 0
    try:
        async with factory() as session:
            now = datetime.now(UTC)
            rows = (
                (
                    await session.execute(
                        select(MediaAsset).where(
                            MediaAsset.status.in_(("INITIATED", "PENDING_UPLOAD", "UPLOADING")),
                            MediaAsset.expires_at.is_not(None),
                            MediaAsset.expires_at < now,
                        )
                    )
                )
                .scalars()
                .all()
            )
            for asset in rows:
                if asset.quarantine_key:
                    storage.abort_multipart_upload(
                        bucket=storage.quarantine_bucket,
                        object_key=asset.quarantine_key,
                        upload_id=asset.s3_upload_id or "",
                    )
                asset.status = "DELETED"
                asset.deleted_at = now
                cleaned += 1
            await session.commit()
        return cleaned
    finally:
        await engine.dispose()


async def delete_media_objects_job(ctx: dict[str, Any], media_id_str: str) -> int:
    """Xóa toàn bộ object storage của các variant sau khi media bị soft delete."""
    engine, factory = create_engine_and_sessionmaker()
    storage = StorageAdapter()
    deleted_count = 0
    try:
        async with factory() as session:
            mid = uuid.UUID(media_id_str)
            asset = (
                await session.execute(select(MediaAsset).where(MediaAsset.id == mid))
            ).scalar_one_or_none()
            if asset is None:
                return 0
            bucket = storage.bucket_for_visibility(asset.visibility)
            variants = (
                (await session.execute(select(MediaVariant).where(MediaVariant.media_id == mid)))
                .scalars()
                .all()
            )
            for v in variants:
                storage.delete_object(bucket, v.storage_key)
                deleted_count += 1
            if asset.quarantine_key:
                storage.abort_multipart_upload(
                    bucket=storage.quarantine_bucket,
                    object_key=asset.quarantine_key,
                    upload_id=asset.s3_upload_id or "",
                )
        return deleted_count
    finally:
        await engine.dispose()


class MediaWorkerSettings:
    """Cấu hình cho vyro-media-worker (FFmpeg transcoding, EXIF strip, cleanup)."""

    functions = [
        ping_worker,
        process_media_job,
        render_studio_project_job,
        render_video_export_job,
        cleanup_expired_uploads_job,
        delete_media_objects_job,
    ]
    queue_name = "q:media"
    max_jobs = 2
    job_timeout = 180
    retry_jobs = True
    max_tries = 3

    @staticmethod
    def redis_settings() -> RedisSettings:
        return RedisSettings.from_dsn(get_settings().redis_url)

    @staticmethod
    async def on_startup(ctx: dict[str, Any]) -> None:
        configure_logging()
        logger.info("vyro-media-worker started")


async def run_agent_task_job(ctx: dict[str, Any], task_id_str: str, user_role: str = "USER") -> str:
    """Task ARQ thực thi AI Agent Workflow đa bước có persistence & checkpoint."""
    from modules.ai_agents.engine import AgentOrchestrator

    engine, factory = create_engine_and_sessionmaker()
    try:
        async with factory() as session:
            await AgentOrchestrator(session).execute_task_until_pause_or_done(
                uuid.UUID(task_id_str), user_role=user_role
            )
        return "done"
    finally:
        await engine.dispose()


async def run_retention_cleanup_job(ctx: dict[str, Any]) -> dict[str, int]:
    """Task ARQ dọn dẹp dữ liệu hết hạn & xử lý yêu cầu xóa tài khoản quá ân hạn."""
    from modules.privacy_security.data_lifecycle import DataLifecycleService

    engine, factory = create_engine_and_sessionmaker()
    try:
        async with factory() as session:
            res = await DataLifecycleService(session).run_retention_cleanup()
        return {
            "expired_exports_cleaned": res.expired_exports_cleaned,
            "expired_tokens_cleaned": res.expired_tokens_cleaned,
            "expired_email_changes_cleaned": res.expired_email_changes_cleaned,
            "due_deletions_processed": res.due_deletions_processed,
        }
    finally:
        await engine.dispose()


async def run_account_deletion_job(ctx: dict[str, Any], deletion_request_id_str: str) -> str:
    """Task ARQ thực thi xóa tài khoản vĩnh viễn trên toàn bộ các phân hệ."""
    from modules.privacy_security.data_lifecycle import DataLifecycleService

    engine, factory = create_engine_and_sessionmaker()
    try:
        async with factory() as session:
            await DataLifecycleService(session).execute_account_deletion(
                uuid.UUID(deletion_request_id_str)
            )
        return "completed"
    finally:
        await engine.dispose()


async def run_analytics_aggregation_job(
    ctx: dict[str, Any], creator_id_str: str, days: int = 30
) -> dict[str, Any]:
    """Task ARQ tổng hợp Creator Analytics theo ngày, giờ & nội dung (idempotent)."""
    from modules.analytics.aggregation import AnalyticsAggregationService

    engine, factory = create_engine_and_sessionmaker()
    try:
        async with factory() as session:
            job = await AnalyticsAggregationService(session).run_creator_rollup(
                uuid.UUID(creator_id_str), days=days
            )
        return {"job_id": str(job.id), "status": job.status, "records": job.records_processed}
    finally:
        await engine.dispose()


async def run_platform_analytics_job(ctx: dict[str, Any], days: int = 30) -> dict[str, Any]:
    """Task ARQ tổng hợp Platform Daily Stats (DAU/WAU/MAU, Volume, Ingestion Errors)."""
    from modules.analytics.aggregation import AnalyticsAggregationService

    engine, factory = create_engine_and_sessionmaker()
    try:
        async with factory() as session:
            job = await AnalyticsAggregationService(session).run_platform_rollup(days=days)
        return {"job_id": str(job.id), "status": job.status, "records": job.records_processed}
    finally:
        await engine.dispose()


class AIWorkerSettings:
    """Cấu hình cho vyro-ai-worker (AI Agents, RAG embeddings, Privacy Retention, Analytics)."""

    functions = [
        ping_worker,
        run_agent_task_job,
        run_retention_cleanup_job,
        run_account_deletion_job,
        run_analytics_aggregation_job,
        run_platform_analytics_job,
    ]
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
