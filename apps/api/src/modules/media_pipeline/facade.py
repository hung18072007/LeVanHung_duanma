import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.database import generate_uuid7
from core_shared.exceptions import ForbiddenError, NotFoundError, ValidationAppError
from modules.media_pipeline.models import MediaAsset


@dataclass(frozen=True, slots=True)
class MediaSummary:
    id: uuid.UUID
    owner_id: uuid.UUID
    media_kind: str
    status: str
    hls_manifest_url: str | None
    mp4_fallback_url: str | None
    public_url: str | None
    thumbnail_url: str | None
    width: int | None
    height: int | None
    duration_ms: int | None
    original_filename: str | None = None
    mime_type: str | None = None
    size_bytes: int = 0


class MediaFacade:
    """Public internal interface của media_pipeline cho social_feed và users_auth."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @staticmethod
    def _to_summary(row: MediaAsset) -> MediaSummary:
        return MediaSummary(
            id=row.id,
            owner_id=row.owner_id,
            media_kind=row.media_kind,
            status=row.status,
            hls_manifest_url=row.hls_manifest_url,
            mp4_fallback_url=row.mp4_fallback_url,
            public_url=row.public_url,
            thumbnail_url=row.thumbnail_url,
            width=row.width,
            height=row.height,
            duration_ms=row.duration_ms,
            original_filename=row.original_filename,
            mime_type=row.detected_mime or row.declared_mime,
            size_bytes=row.processed_size_bytes or row.size_bytes or 0,
        )

    async def require_owned_ready_media(
        self,
        *,
        owner_id: uuid.UUID,
        media_id: uuid.UUID,
        allowed_kinds: tuple[str, ...],
    ) -> MediaSummary:
        row = (
            await self._session.execute(select(MediaAsset).where(MediaAsset.id == media_id))
        ).scalar_one_or_none()
        if row is None or row.status == "DELETED":
            raise NotFoundError(code="MEDIA_NOT_FOUND", message="Không tìm thấy tệp media.")
        if row.owner_id != owner_id:
            raise ForbiddenError(
                code="FORBIDDEN_MEDIA_ACCESS",
                message="Bạn không có quyền sử dụng tệp media này.",
            )
        if row.status != "READY":
            raise ValidationAppError(
                code="MEDIA_NOT_READY",
                message="Tệp media chưa xử lý xong hoặc đã thất bại.",
                details={"status": row.status},
            )
        if row.media_kind not in allowed_kinds:
            raise ValidationAppError(
                code="MEDIA_KIND_MISMATCH",
                message="Loại tệp media không phù hợp với bài đăng.",
            )
        return self._to_summary(row)

    async def get_media_map(self, media_ids: list[uuid.UUID]) -> dict[uuid.UUID, MediaSummary]:
        if not media_ids:
            return {}
        unique_ids = list(set(media_ids))
        rows = (
            (
                await self._session.execute(
                    select(MediaAsset).where(
                        MediaAsset.id.in_(unique_ids), MediaAsset.status == "READY"
                    )
                )
            )
            .scalars()
            .all()
        )
        return {row.id: self._to_summary(row) for row in rows}

    async def verify_owned_media_ids(
        self, *, owner_id: uuid.UUID, media_ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, MediaSummary]:
        if not media_ids:
            return {}
        unique_ids = list(set(media_ids))
        rows = (
            (
                await self._session.execute(
                    select(MediaAsset).where(
                        MediaAsset.id.in_(unique_ids), MediaAsset.status != "DELETED"
                    )
                )
            )
            .scalars()
            .all()
        )
        found = {r.id: r for r in rows}
        for mid in unique_ids:
            row = found.get(mid)
            if row is None:
                raise NotFoundError(
                    code="MEDIA_NOT_FOUND", message="Không tìm thấy media tham chiếu."
                )
            if row.owner_id != owner_id:
                raise ForbiddenError(
                    code="FORBIDDEN_MEDIA_REF",
                    message="Bạn không sở hữu media được tham chiếu trong project.",
                )
        return {mid: self._to_summary(r) for mid, r in found.items()}

    async def create_render_target_asset(self, *, owner_id: uuid.UUID, title: str) -> uuid.UUID:
        media_id = generate_uuid7()
        asset = MediaAsset(
            id=media_id,
            owner_id=owner_id,
            media_kind="VIDEO",
            status="PROCESSING",
            original_filename=f"{title[:40]}.mp4",
            declared_mime="video/mp4",
            size_bytes=0,
        )
        self._session.add(asset)
        await self._session.flush()
        return media_id

    async def complete_render_target_asset(
        self,
        *,
        media_id: uuid.UUID,
        public_url: str,
        mp4_fallback_url: str,
        hls_manifest_url: str | None,
        thumbnail_url: str | None,
        duration_ms: int,
        width: int,
        height: int,
        size_bytes: int,
    ) -> None:
        asset = (
            await self._session.execute(select(MediaAsset).where(MediaAsset.id == media_id))
        ).scalar_one()
        asset.status = "READY"
        asset.detected_mime = "video/mp4"
        asset.public_url = public_url
        asset.mp4_fallback_url = mp4_fallback_url
        asset.hls_manifest_url = hls_manifest_url
        asset.thumbnail_url = thumbnail_url
        asset.duration_ms = duration_ms
        asset.width = width
        asset.height = height
        asset.processed_size_bytes = size_bytes
        asset.size_bytes = size_bytes

    async def fail_render_target_asset(self, *, media_id: uuid.UUID, reason: str) -> None:
        asset = (
            await self._session.execute(select(MediaAsset).where(MediaAsset.id == media_id))
        ).scalar_one_or_none()
        if asset is not None:
            asset.status = "FAILED"
            asset.failure_reason = reason
