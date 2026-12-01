import math
import re
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import BackgroundTasks
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.config import get_settings
from core_shared.database import create_engine_and_sessionmaker, generate_uuid7
from core_shared.exceptions import (
    AppError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    RateLimitedError,
    ValidationAppError,
)
from core_shared.storage import StorageAdapter
from modules.media_pipeline.models import MediaAsset, MediaUploadPart
from modules.media_pipeline.processor import process_media_asset
from modules.media_pipeline.schemas import (
    MediaStatusOut,
    UploadCompleteOut,
    UploadCompleteRequest,
    UploadInitOut,
    UploadInitRequest,
    UploadPartCheckpointRequest,
    UploadPartUrlOut,
    UploadResumeOut,
)
from modules.system_configs.service import SystemConfigService

DAILY_UPLOAD_QUOTA_BYTES = 5 * 1024 * 1024 * 1024  # 5 GB / ngày
SAFE_FILENAME_RE = re.compile(r"[^a-zA-Z0-9._-]")


def _sanitize_filename(name: str) -> str:
    clean = SAFE_FILENAME_RE.sub("_", name.strip().split("/")[-1].split("\\")[-1])
    return clean[:120] or "upload.bin"


class MediaPipelineService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._storage = StorageAdapter()

    async def init_upload(self, owner_id: uuid.UUID, payload: UploadInitRequest) -> UploadInitOut:
        cfg_service = SystemConfigService(self._session)
        limits = await cfg_service.get_public_media_limits()

        if payload.media_kind == "VIDEO":
            max_bytes = limits.video_max_size_mb * 1024 * 1024
            if payload.declared_mime not in limits.allowed_video_mimes:
                raise AppError(
                    status_code=415,
                    code="UNSUPPORTED_MEDIA_TYPE",
                    message="Chỉ hỗ trợ video MP4, MOV hoặc WebM.",
                )
            if payload.size_bytes > max_bytes:
                raise AppError(
                    status_code=413,
                    code="FILE_TOO_LARGE",
                    message=f"Video vượt quá giới hạn {limits.video_max_size_mb}MB.",
                    details={"max_bytes": max_bytes},
                )
        elif payload.media_kind in ("IMAGE", "AVATAR", "COVER"):
            max_bytes = limits.image_max_size_mb * 1024 * 1024
            if payload.declared_mime not in limits.allowed_image_mimes:
                raise AppError(
                    status_code=415,
                    code="UNSUPPORTED_MEDIA_TYPE",
                    message="Chỉ hỗ trợ ảnh JPG, PNG hoặc WEBP.",
                )
            if payload.size_bytes > max_bytes:
                raise AppError(
                    status_code=413,
                    code="FILE_TOO_LARGE",
                    message=f"Ảnh vượt quá giới hạn {limits.image_max_size_mb}MB.",
                    details={"max_bytes": max_bytes},
                )

        # Kiểm tra quota dung lượng tải lên trong 24h gần nhất (chống spam upload)
        since = datetime.now(UTC) - timedelta(hours=24)
        used_bytes = (
            await self._session.execute(
                select(func.coalesce(func.sum(MediaAsset.size_bytes), 0)).where(
                    MediaAsset.owner_id == owner_id,
                    MediaAsset.created_at >= since,
                    MediaAsset.status != "DELETED",
                )
            )
        ).scalar_one()
        if int(used_bytes) + payload.size_bytes > DAILY_UPLOAD_QUOTA_BYTES:
            raise RateLimitedError(
                message="Bạn đã vượt hạn mức dung lượng tải lên trong ngày (5GB).",
                retry_after_seconds=3600,
            )

        chunk_size = limits.chunk_size_bytes
        total_parts = max(1, math.ceil(payload.size_bytes / chunk_size))
        media_id = generate_uuid7()
        safe_name = _sanitize_filename(payload.filename)
        quarantine_key = f"raw/{owner_id}/{media_id}/{safe_name}"

        upload_id = self._storage.create_multipart_upload(
            bucket=self._storage.quarantine_bucket,
            object_key=quarantine_key,
            content_type=payload.declared_mime,
        )

        asset = MediaAsset(
            id=media_id,
            owner_id=owner_id,
            media_kind=payload.media_kind,
            status="UPLOADING",
            original_filename=safe_name,
            declared_mime=payload.declared_mime,
            size_bytes=payload.size_bytes,
            sha256_hash=payload.sha256_hash,
            quarantine_key=quarantine_key,
            s3_upload_id=upload_id,
            expires_at=datetime.now(UTC) + timedelta(hours=24),
        )
        self._session.add(asset)
        await self._session.commit()

        urls = [self._build_part_url(asset, part_num) for part_num in range(1, total_parts + 1)]
        return UploadInitOut(
            media_id=media_id,
            chunk_size_bytes=chunk_size,
            total_parts=total_parts,
            upload_urls=urls,
        )

    def _build_part_url(self, asset: MediaAsset, part_number: int) -> UploadPartUrlOut:
        res = self._storage.create_presigned_part_url(
            media_id=str(asset.id),
            bucket=self._storage.quarantine_bucket,
            object_key=asset.quarantine_key or "",
            upload_id=asset.s3_upload_id or "",
            part_number=part_number,
        )
        return UploadPartUrlOut(part_number=part_number, url=res.url, expires_in=res.expires_in)

    async def _require_owned_asset(self, owner_id: uuid.UUID, media_id: uuid.UUID) -> MediaAsset:
        asset = (
            await self._session.execute(select(MediaAsset).where(MediaAsset.id == media_id))
        ).scalar_one_or_none()
        if asset is None or asset.status == "DELETED":
            raise NotFoundError(
                code="UPLOAD_SESSION_NOT_FOUND", message="Không tìm thấy phiên upload."
            )
        if asset.owner_id != owner_id:
            raise ForbiddenError(code="FORBIDDEN", message="Bạn không sở hữu tệp media này.")
        return asset

    async def upload_local_chunk(
        self,
        *,
        owner_id: uuid.UUID,
        media_id: uuid.UUID,
        part_number: int,
        chunk_bytes: bytes,
    ) -> UploadPartCheckpointRequest:
        asset = await self._require_owned_asset(owner_id, media_id)
        if asset.status != "UPLOADING":
            raise ConflictError(code="INVALID_UPLOAD_STATE", message="Phiên upload đã kết thúc.")
        if not chunk_bytes:
            raise ValidationAppError(code="EMPTY_CHUNK", message="Chunk không được rỗng.")

        import hashlib

        etag = hashlib.md5(chunk_bytes).hexdigest()  # noqa: S324 - chuẩn ETag S3
        self._storage.write_local_bytes(
            self._storage.quarantine_bucket,
            f"{asset.quarantine_key}.part.{part_number}",
            chunk_bytes,
        )
        checkpoint = UploadPartCheckpointRequest(
            part_number=part_number,
            etag=etag,
            size_bytes=len(chunk_bytes),
        )
        await self.record_part_checkpoint(owner_id, media_id, checkpoint)
        return checkpoint

    async def record_part_checkpoint(
        self,
        owner_id: uuid.UUID,
        media_id: uuid.UUID,
        payload: UploadPartCheckpointRequest,
    ) -> None:
        asset = await self._require_owned_asset(owner_id, media_id)
        existing = (
            await self._session.execute(
                select(MediaUploadPart).where(
                    MediaUploadPart.media_id == asset.id,
                    MediaUploadPart.part_number == payload.part_number,
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            existing.etag = payload.etag
            existing.size_bytes = payload.size_bytes
        else:
            self._session.add(
                MediaUploadPart(
                    media_id=asset.id,
                    part_number=payload.part_number,
                    etag=payload.etag,
                    size_bytes=payload.size_bytes,
                )
            )
        await self._session.commit()

    async def get_resume_info(self, owner_id: uuid.UUID, media_id: uuid.UUID) -> UploadResumeOut:
        asset = await self._require_owned_asset(owner_id, media_id)
        if asset.expires_at is not None:
            exp = (
                asset.expires_at
                if asset.expires_at.tzinfo
                else asset.expires_at.replace(tzinfo=UTC)
            )
            if exp < datetime.now(UTC):
                raise AppError(
                    status_code=410,
                    code="UPLOAD_SESSION_EXPIRED",
                    message="Phiên upload đã hết hạn (24h).",
                )

        limits = await SystemConfigService(self._session).get_public_media_limits()
        total_parts = max(1, math.ceil(asset.size_bytes / limits.chunk_size_bytes))
        done_parts = set(
            (
                await self._session.execute(
                    select(MediaUploadPart.part_number).where(MediaUploadPart.media_id == asset.id)
                )
            )
            .scalars()
            .all()
        )
        missing_urls = [
            self._build_part_url(asset, part_num)
            for part_num in range(1, total_parts + 1)
            if part_num not in done_parts
        ]
        return UploadResumeOut(
            media_id=asset.id,
            status=asset.status,
            uploaded_parts=sorted(done_parts),
            missing_part_urls=missing_urls,
        )

    async def complete_upload(
        self,
        *,
        owner_id: uuid.UUID,
        media_id: uuid.UUID,
        payload: UploadCompleteRequest,
        background_tasks: BackgroundTasks,
    ) -> UploadCompleteOut:
        asset = await self._require_owned_asset(owner_id, media_id)
        if asset.status in ("QUEUED", "PROCESSING", "READY"):
            raise ConflictError(
                code="ALREADY_COMPLETED", message="Upload đã được hoàn tất trước đó."
            )

        limits = await SystemConfigService(self._session).get_public_media_limits()
        expected_parts = max(1, math.ceil(asset.size_bytes / limits.chunk_size_bytes))
        provided_nums = {p.part_number for p in payload.parts}
        if len(provided_nums) != expected_parts or provided_nums != set(
            range(1, expected_parts + 1)
        ):
            raise ValidationAppError(
                code="INCOMPLETE_PARTS",
                message="Thiếu chunk hoặc danh sách part không khớp tổng dung lượng.",
                details={"expected_parts": expected_parts, "received_parts": len(provided_nums)},
            )

        s3_parts = [
            {"PartNumber": p.part_number, "ETag": p.etag}
            for p in sorted(payload.parts, key=lambda x: x.part_number)
        ]
        self._storage.complete_multipart_upload(
            bucket=self._storage.quarantine_bucket,
            object_key=asset.quarantine_key or "",
            upload_id=asset.s3_upload_id or "",
            parts=s3_parts,
        )

        asset.status = "QUEUED"
        await self._session.commit()

        settings = get_settings()
        # Khi chạy dev/local không có worker rời, xử lý nền qua BackgroundTasks
        if settings.app_env != "test":
            bind = self._session.get_bind()
            db_url = str(getattr(bind, "url", settings.database_url))
            background_tasks.add_task(_run_processing_in_background, asset.id, db_url)

        return UploadCompleteOut(
            media_id=asset.id,
            status="QUEUED",
            poll_url=f"{settings.api_prefix}/media/{asset.id}/status",
        )

    async def get_status(self, owner_id: uuid.UUID, media_id: uuid.UUID) -> MediaStatusOut:
        asset = await self._require_owned_asset(owner_id, media_id)
        pct_map = {"INITIATED": 5, "UPLOADING": 25, "QUEUED": 50, "PROCESSING": 75, "READY": 100}
        return MediaStatusOut(
            media_id=asset.id,
            media_kind=asset.media_kind,
            status=asset.status,
            progress_pct=pct_map.get(asset.status, 0),
            hls_manifest_url=asset.hls_manifest_url,
            mp4_fallback_url=asset.mp4_fallback_url,
            public_url=asset.public_url,
            thumbnail_url=asset.thumbnail_url,
            duration_ms=asset.duration_ms,
            width=asset.width,
            height=asset.height,
            variants=asset.variants_json,
            failure_reason=asset.failure_reason,
        )

    async def delete_media(self, owner_id: uuid.UUID, media_id: uuid.UUID) -> None:
        asset = await self._require_owned_asset(owner_id, media_id)
        if asset.quarantine_key:
            self._storage.delete_object(self._storage.quarantine_bucket, asset.quarantine_key)
        asset.status = "DELETED"
        await self._session.commit()


async def _run_processing_in_background(media_id: uuid.UUID, database_url: str) -> None:
    engine, factory = create_engine_and_sessionmaker(database_url)
    try:
        async with factory() as session:
            await process_media_asset(session, media_id)
    finally:
        await engine.dispose()
