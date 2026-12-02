import hashlib
import logging
import math
import re
import uuid
from datetime import UTC, datetime, timedelta
from typing import Literal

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
from modules.media_pipeline.cdn import CDNDeliveryService
from modules.media_pipeline.models import MediaAsset, MediaUploadPart, MediaVariant
from modules.media_pipeline.processor import process_media_asset
from modules.media_pipeline.schemas import (
    MediaDeliveryOut,
    MediaStatusOut,
    MediaVariantOut,
    UploadCompleteOut,
    UploadCompleteRequest,
    UploadInitOut,
    UploadInitRequest,
    UploadPartCheckpointRequest,
    UploadPartUrlOut,
    UploadResumeOut,
)
from modules.media_pipeline.validation import (
    ALLOWED_AUDIO_MIMES,
    ALLOWED_DOCUMENT_MIMES,
    is_safe_document_filename,
)
from modules.social_feed.models import Post, PostMedia
from modules.system_configs.service import SystemConfigService

logger = logging.getLogger(__name__)

DAILY_UPLOAD_QUOTA_BYTES = 5 * 1024 * 1024 * 1024  # 5 GB / ngày
SAFE_FILENAME_RE = re.compile(r"[^a-zA-Z0-9._-]")


def _sanitize_filename(name: str) -> str:
    clean = SAFE_FILENAME_RE.sub("_", name.strip().split("/")[-1].split("\\")[-1])
    return clean[:120] or "upload.bin"


def _as_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


class MediaPipelineService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._storage = StorageAdapter()
        self._cdn = CDNDeliveryService(self._storage)

    async def init_upload(self, owner_id: uuid.UUID, payload: UploadInitRequest) -> UploadInitOut:
        settings = get_settings()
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
        elif payload.media_kind == "AUDIO":
            max_bytes = 20 * 1024 * 1024
            if payload.declared_mime not in ALLOWED_AUDIO_MIMES:
                raise AppError(
                    status_code=415,
                    code="UNSUPPORTED_MEDIA_TYPE",
                    message="Chỉ hỗ trợ tệp âm thanh WebM, OGG, MP3, WAV hoặc M4A.",
                )
            if payload.size_bytes > max_bytes:
                raise AppError(
                    status_code=413,
                    code="FILE_TOO_LARGE",
                    message="Tin nhắn thoại/âm thanh vượt quá giới hạn 20MB.",
                    details={"max_bytes": max_bytes},
                )
        elif payload.media_kind == "DOCUMENT":
            max_bytes = 25 * 1024 * 1024
            if not is_safe_document_filename(payload.filename):
                raise AppError(
                    status_code=415,
                    code="DANGEROUS_FILE_TYPE",
                    message="Định dạng tên tệp không được phép hoặc có nguy cơ bảo mật.",
                )
            if payload.declared_mime not in ALLOWED_DOCUMENT_MIMES:
                raise AppError(
                    status_code=415,
                    code="UNSUPPORTED_MEDIA_TYPE",
                    message="Chỉ hỗ trợ tệp PDF, TXT, CSV, MD, JSON, ZIP hoặc Office.",
                )
            if payload.size_bytes > max_bytes:
                raise AppError(
                    status_code=413,
                    code="FILE_TOO_LARGE",
                    message="Tệp đính kèm vượt quá giới hạn 25MB.",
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

        # Kiểm tra giới hạn concurrent active uploads của user
        active_uploads = (
            await self._session.execute(
                select(func.count(MediaAsset.id)).where(
                    MediaAsset.owner_id == owner_id,
                    MediaAsset.status.in_(("INITIATED", "PENDING_UPLOAD", "UPLOADING")),
                )
            )
        ).scalar_one()
        if int(active_uploads) >= settings.media_max_concurrent_uploads_per_user * 4:
            raise RateLimitedError(
                message="Bạn có quá nhiều phiên tải lên đang chờ hoàn tất.",
                retry_after_seconds=60,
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
        expires_at = datetime.now(UTC) + timedelta(hours=24)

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
            visibility=payload.visibility,
            scan_status="PENDING",
            original_filename=safe_name,
            declared_mime=payload.declared_mime,
            size_bytes=payload.size_bytes,
            sha256_hash=payload.sha256_hash,
            quarantine_key=quarantine_key,
            s3_upload_id=upload_id,
            expires_at=expires_at,
        )
        self._session.add(asset)
        await self._session.commit()

        urls = [self._build_part_url(asset, part_num) for part_num in range(1, total_parts + 1)]
        method: Literal["multipart_presigned", "local_chunk"] = (
            "multipart_presigned" if self._storage.backend == "s3" else "local_chunk"
        )
        return UploadInitOut(
            media_id=media_id,
            upload_session_id=media_id,
            upload_id=upload_id,
            upload_method=method,
            chunk_size_bytes=chunk_size,
            total_parts=total_parts,
            expires_at=expires_at,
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
        if asset.expires_at is not None and _as_utc(asset.expires_at) < datetime.now(UTC):
            raise AppError(
                status_code=410,
                code="UPLOAD_SESSION_EXPIRED",
                message="Phiên upload đã hết hạn (24h).",
            )
        if not chunk_bytes:
            raise ValidationAppError(code="EMPTY_CHUNK", message="Chunk không được rỗng.")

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
        if asset.status != "UPLOADING":
            raise ConflictError(code="INVALID_UPLOAD_STATE", message="Phiên upload đã kết thúc.")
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
        if asset.expires_at is not None and _as_utc(asset.expires_at) < datetime.now(UTC):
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

    async def abort_upload(self, owner_id: uuid.UUID, media_id: uuid.UUID) -> None:
        asset = await self._require_owned_asset(owner_id, media_id)
        if asset.status in ("READY", "PROCESSING"):
            raise ConflictError(
                code="CANNOT_ABORT_PROCESSED_MEDIA",
                message="Không thể hủy media đang xử lý hoặc đã hoàn tất.",
            )
        if asset.quarantine_key:
            self._storage.abort_multipart_upload(
                bucket=self._storage.quarantine_bucket,
                object_key=asset.quarantine_key,
                upload_id=asset.s3_upload_id or "",
            )
        asset.status = "DELETED"
        asset.deleted_at = datetime.now(UTC)
        await self._session.commit()

    async def complete_upload(
        self,
        *,
        owner_id: uuid.UUID,
        media_id: uuid.UUID,
        payload: UploadCompleteRequest,
        background_tasks: BackgroundTasks,
    ) -> UploadCompleteOut:
        asset = await self._require_owned_asset(owner_id, media_id)
        if asset.expires_at is not None and _as_utc(asset.expires_at) < datetime.now(UTC):
            raise AppError(
                status_code=410,
                code="UPLOAD_SESSION_EXPIRED",
                message="Phiên upload đã hết hạn (24h).",
            )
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

        # Xác minh object đã tồn tại thực tế trong Quarantine sau khi ghép multipart
        if asset.quarantine_key and not self._storage.object_exists(
            self._storage.quarantine_bucket, asset.quarantine_key
        ):
            raise ValidationAppError(
                code="QUARANTINE_OBJECT_MISSING",
                message="Không tìm thấy tệp sau khi ghép upload.",
            )

        asset.status = "QUEUED"
        await self._session.commit()

        settings = get_settings()
        if settings.app_env != "test":
            bind = self._session.get_bind()
            db_url = str(getattr(bind, "url", settings.database_url))
            background_tasks.add_task(_run_processing_in_background, asset.id, db_url)

        return UploadCompleteOut(
            media_id=asset.id,
            status="QUEUED",
            poll_url=f"{settings.api_prefix}/media/{asset.id}/status",
        )

    async def _build_status_out(self, asset: MediaAsset) -> MediaStatusOut:
        pct_map = {
            "INITIATED": 5,
            "PENDING_UPLOAD": 10,
            "UPLOADING": 25,
            "UPLOADED": 45,
            "QUEUED": 50,
            "VALIDATING": 65,
            "PROCESSING": 75,
            "READY": 100,
        }
        variant_rows = (
            (
                await self._session.execute(
                    select(MediaVariant)
                    .where(MediaVariant.media_id == asset.id)
                    .order_by(MediaVariant.created_at.asc())
                )
            )
            .scalars()
            .all()
        )
        variant_items: list[MediaVariantOut] = []
        for v in variant_rows:
            delivery = self._cdn.build_variant_delivery(asset=asset, variant=v)
            if asset.visibility == "PRIVATE" and self._storage.backend == "local":
                url = f"{get_settings().api_prefix}/media/{asset.id}/private/{v.variant_type}"
            elif delivery is not None:
                url = delivery.url
            else:
                url = ""
            variant_items.append(
                MediaVariantOut(
                    variant_type=v.variant_type,
                    mime_type=v.mime_type,
                    file_size=v.file_size,
                    width=v.width,
                    height=v.height,
                    bitrate_kbps=v.bitrate_kbps,
                    codec=v.codec,
                    url=url,
                )
            )

        return MediaStatusOut(
            media_id=asset.id,
            media_kind=asset.media_kind,
            status=asset.status,
            visibility=asset.visibility,
            scan_status=asset.scan_status,
            progress_pct=pct_map.get(asset.status, 0),
            size_bytes=asset.size_bytes,
            hls_manifest_url=asset.hls_manifest_url,
            mp4_fallback_url=asset.mp4_fallback_url,
            public_url=asset.public_url,
            thumbnail_url=asset.thumbnail_url,
            duration_ms=asset.duration_ms,
            width=asset.width,
            height=asset.height,
            aspect_ratio=asset.aspect_ratio,
            variants=asset.variants_json,
            variant_items=variant_items,
            failure_reason=asset.failure_reason,
            created_at=asset.created_at,
        )

    async def get_status(self, owner_id: uuid.UUID, media_id: uuid.UUID) -> MediaStatusOut:
        asset = await self._require_owned_asset(owner_id, media_id)
        return await self._build_status_out(asset)

    async def get_media_detail(
        self, viewer_id: uuid.UUID | None, media_id: uuid.UUID
    ) -> MediaStatusOut:
        asset = (
            await self._session.execute(select(MediaAsset).where(MediaAsset.id == media_id))
        ).scalar_one_or_none()
        if asset is None or asset.status == "DELETED":
            raise NotFoundError(code="MEDIA_NOT_FOUND", message="Không tìm thấy tệp media.")
        if asset.owner_id != viewer_id and (
            asset.visibility == "PRIVATE" or asset.status != "READY"
        ):
            raise ForbiddenError(
                code="FORBIDDEN_MEDIA_ACCESS",
                message="Bạn không có quyền truy cập tệp media này.",
            )
        return await self._build_status_out(asset)

    async def _can_access_private_media(
        self, viewer_id: uuid.UUID | None, asset: MediaAsset
    ) -> bool:
        if viewer_id is None:
            return False
        if asset.owner_id == viewer_id:
            return True
        from modules.messaging.models import ConversationMember, Message, MessageAttachment

        shared = (
            await self._session.execute(
                select(ConversationMember.user_id)
                .join(Message, Message.conversation_id == ConversationMember.conversation_id)
                .join(MessageAttachment, MessageAttachment.message_id == Message.id)
                .where(
                    MessageAttachment.media_id == asset.id,
                    ConversationMember.user_id == viewer_id,
                    ConversationMember.left_at.is_(None),
                    Message.deleted_at.is_(None),
                    Message.unsent_at.is_(None),
                )
                .limit(1)
            )
        ).scalar_one_or_none()
        return shared is not None

    async def get_delivery(
        self, viewer_id: uuid.UUID | None, media_id: uuid.UUID
    ) -> MediaDeliveryOut:
        asset = (
            await self._session.execute(select(MediaAsset).where(MediaAsset.id == media_id))
        ).scalar_one_or_none()
        if asset is None or asset.status == "DELETED":
            raise NotFoundError(code="MEDIA_NOT_FOUND", message="Không tìm thấy tệp media.")
        if asset.status != "READY":
            raise ForbiddenError(
                code="MEDIA_NOT_READY",
                message="Không thể phân phối tệp media chưa qua kiểm tra.",
            )
        if asset.visibility == "PRIVATE" and not await self._can_access_private_media(
            viewer_id, asset
        ):
            raise ForbiddenError(
                code="FORBIDDEN_MEDIA_ACCESS",
                message="Media riêng tư chỉ dành cho chủ sở hữu hoặc thành viên hội thoại.",
            )

        variants = (
            (
                await self._session.execute(
                    select(MediaVariant).where(MediaVariant.media_id == asset.id)
                )
            )
            .scalars()
            .all()
        )
        primary_variant = next(
            (v for v in variants if v.variant_type in ("hls", "large", "webp", "original")),
            variants[0] if variants else None,
        )
        desc = self._cdn.build_variant_delivery(asset=asset, variant=primary_variant)
        if desc is None:
            raise NotFoundError(code="MEDIA_DELIVERY_MISSING", message="Chưa có đường dẫn phát.")

        url = desc.url
        if asset.visibility == "PRIVATE" and self._storage.backend == "local" and primary_variant:
            prefix = get_settings().api_prefix
            url = f"{prefix}/media/{asset.id}/private/{primary_variant.variant_type}"

        return MediaDeliveryOut(
            media_id=asset.id,
            visibility=asset.visibility,
            url=url,
            thumbnail_url=asset.thumbnail_url,
            hls_manifest_url=asset.hls_manifest_url,
            mp4_fallback_url=asset.mp4_fallback_url,
            cache_control=desc.cache_control,
            is_signed=desc.is_signed,
            expires_in=desc.expires_in,
        )

    async def get_private_variant_key(
        self, viewer_id: uuid.UUID, media_id: uuid.UUID, variant_type: str
    ) -> tuple[str, str]:
        asset = (
            await self._session.execute(select(MediaAsset).where(MediaAsset.id == media_id))
        ).scalar_one_or_none()
        if asset is None or asset.status == "DELETED":
            raise NotFoundError(code="MEDIA_NOT_FOUND", message="Không tìm thấy tệp media.")
        if not await self._can_access_private_media(viewer_id, asset):
            raise ForbiddenError(
                code="FORBIDDEN", message="Bạn không có quyền truy cập tệp media này."
            )
        if asset.status != "READY":
            raise ForbiddenError(code="MEDIA_NOT_READY", message="Media chưa sẵn sàng.")
        variant = (
            await self._session.execute(
                select(MediaVariant).where(
                    MediaVariant.media_id == asset.id,
                    MediaVariant.variant_type == variant_type,
                )
            )
        ).scalar_one_or_none()
        if variant is None:
            raise NotFoundError(code="VARIANT_NOT_FOUND", message="Không tìm thấy phiên bản media.")
        return variant.storage_key, variant.mime_type

    async def list_user_media(
        self,
        owner_id: uuid.UUID,
        *,
        media_kind: str | None = None,
        status: str | None = None,
        sort: str = "desc",
        limit: int = 20,
        offset: int = 0,
    ) -> list[MediaStatusOut]:
        stmt = select(MediaAsset).where(
            MediaAsset.owner_id == owner_id,
            MediaAsset.status != "DELETED",
        )
        if media_kind:
            stmt = stmt.where(MediaAsset.media_kind == media_kind.upper())
        if status:
            stmt = stmt.where(MediaAsset.status == status.upper())
        stmt = (
            stmt.order_by(MediaAsset.created_at.asc())
            if sort == "asc"
            else stmt.order_by(MediaAsset.created_at.desc())
        )
        rows = (await self._session.execute(stmt.offset(offset).limit(limit))).scalars().all()
        return [await self._build_status_out(r) for r in rows]

    async def delete_media(
        self, actor_id: uuid.UUID, media_id: uuid.UUID, *, is_admin: bool = False
    ) -> None:
        asset = (
            await self._session.execute(select(MediaAsset).where(MediaAsset.id == media_id))
        ).scalar_one_or_none()
        if asset is None or asset.status == "DELETED":
            raise NotFoundError(code="MEDIA_NOT_FOUND", message="Không tìm thấy tệp media.")
        if asset.owner_id != actor_id and not is_admin:
            raise ForbiddenError(code="FORBIDDEN", message="Bạn không sở hữu tệp media này.")

        # Kiểm tra xem media có đang gắn vào bài viết chưa xóa không
        in_use = (
            await self._session.execute(
                select(PostMedia.post_id)
                .join(Post, PostMedia.post_id == Post.id)
                .where(PostMedia.media_id == asset.id, Post.deleted_at.is_(None))
                .limit(1)
            )
        ).scalar_one_or_none()
        if in_use is not None:
            raise ConflictError(
                code="MEDIA_IN_USE",
                message="Không thể xóa media đang được sử dụng trong bài viết.",
            )

        bucket = self._storage.bucket_for_visibility(asset.visibility)
        variants = (
            (
                await self._session.execute(
                    select(MediaVariant).where(MediaVariant.media_id == asset.id)
                )
            )
            .scalars()
            .all()
        )
        for v in variants:
            self._storage.delete_object(bucket, v.storage_key)

        if asset.quarantine_key:
            self._storage.abort_multipart_upload(
                bucket=self._storage.quarantine_bucket,
                object_key=asset.quarantine_key,
                upload_id=asset.s3_upload_id or "",
            )

        asset.status = "DELETED"
        asset.deleted_at = datetime.now(UTC)
        await self._session.commit()


async def _run_processing_in_background(media_id: uuid.UUID, database_url: str) -> None:
    engine, factory = create_engine_and_sessionmaker(database_url)
    try:
        async with factory() as session:
            await process_media_asset(session, media_id)
    finally:
        await engine.dispose()
