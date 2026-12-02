import re
import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import BackgroundTasks
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.config import get_settings
from core_shared.database import create_engine_and_sessionmaker, generate_uuid7
from core_shared.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    RateLimitedError,
    ValidationAppError,
)
from core_shared.storage import StorageAdapter
from modules.media_pipeline.facade import MediaFacade
from modules.media_pipeline.models import MediaAsset
from modules.media_pipeline.video_service import resolve_ffmpeg_bin
from modules.studio.models import EditorProject, VideoExport, VideoProjectAsset, VideoTemplate
from modules.studio.renderer import render_studio_project, run_video_export
from modules.studio.schemas import (
    AttachProjectAssetRequest,
    CreateEditorProjectRequest,
    CreateVideoExportRequest,
    EditorProjectOut,
    ProjectGraphPayload,
    RenderProjectOut,
    UpdateEditorProjectRequest,
    VideoExportOut,
    VideoProjectAssetOut,
    VideoTemplateOut,
)


def _sanitize_filename(name: str) -> str:
    clean = re.sub(r"[^a-zA-Z0-9._-]+", "_", name.strip())
    if not clean.lower().endswith(".mp4"):
        clean = f"{clean}.mp4"
    return clean[:120] or "vyro_export.mp4"


def _compute_duration_ms(graph: dict[str, Any]) -> int:
    ends: list[int] = [0]
    for key in ("tracks_video", "tracks_overlay", "tracks_audio", "overlays"):
        for item in graph.get(key, []):
            if isinstance(item, dict) and "end_ms" in item:
                ends.append(int(item["end_ms"]))
    return max(ends)


class StudioService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._media = MediaFacade(session)
        self._storage = StorageAdapter()

    @staticmethod
    def _to_project_out(row: EditorProject) -> EditorProjectOut:
        return EditorProjectOut(
            id=row.id,
            user_id=row.user_id,
            project_type=row.project_type,
            title=row.title,
            description=row.description,
            canvas_width=row.canvas_width,
            canvas_height=row.canvas_height,
            fps=row.fps,
            aspect_ratio=row.aspect_ratio,
            duration_ms=row.duration_ms,
            timeline_json=row.timeline_json,
            template_id=row.template_id,
            render_status=row.render_status,
            rendered_media_id=row.rendered_media_id,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )

    async def _validate_referenced_media(
        self, user_id: uuid.UUID, graph_dict: dict[str, Any]
    ) -> None:
        ref_ids: list[uuid.UUID] = []
        for key in ("tracks_video", "tracks_overlay", "tracks_audio"):
            for clip in graph_dict.get(key, []):
                if isinstance(clip, dict) and clip.get("source_media_id"):
                    ref_ids.append(uuid.UUID(str(clip["source_media_id"])))
        if ref_ids:
            await self._media.verify_owned_media_ids(owner_id=user_id, media_ids=ref_ids)

    async def create_project(
        self, user_id: uuid.UUID, payload: CreateEditorProjectRequest
    ) -> EditorProjectOut:
        graph_dict = payload.timeline_json.model_dump(mode="json")
        await self._validate_referenced_media(user_id, graph_dict)

        if payload.template_id is not None:
            tmpl = (
                await self._session.execute(
                    select(VideoTemplate).where(
                        VideoTemplate.id == payload.template_id, VideoTemplate.is_active.is_(True)
                    )
                )
            ).scalar_one_or_none()
            if tmpl is None:
                raise NotFoundError(code="TEMPLATE_NOT_FOUND", message="Không tìm thấy mẫu video.")
            tmpl.usage_count += 1

        project = EditorProject(
            id=generate_uuid7(),
            user_id=user_id,
            project_type=payload.project_type,
            title=payload.title.strip(),
            description=payload.description.strip() if payload.description else None,
            canvas_width=payload.canvas_width,
            canvas_height=payload.canvas_height,
            fps=payload.fps,
            aspect_ratio=payload.aspect_ratio,
            duration_ms=_compute_duration_ms(graph_dict),
            timeline_json=graph_dict,
            template_id=payload.template_id,
            render_status="DRAFT",
        )
        self._session.add(project)
        await self._session.commit()
        return self._to_project_out(project)

    async def list_projects(
        self, user_id: uuid.UUID, project_type: str | None = None
    ) -> list[EditorProjectOut]:
        stmt = select(EditorProject).where(EditorProject.user_id == user_id)
        if project_type in ("PHOTO", "VIDEO", "CAMERA_DRAFT"):
            stmt = stmt.where(EditorProject.project_type == project_type)
        rows = (
            (await self._session.execute(stmt.order_by(EditorProject.updated_at.desc()).limit(50)))
            .scalars()
            .all()
        )
        return [self._to_project_out(r) for r in rows]

    async def _require_owned_project(
        self, user_id: uuid.UUID, project_id: uuid.UUID
    ) -> EditorProject:
        row = (
            await self._session.execute(select(EditorProject).where(EditorProject.id == project_id))
        ).scalar_one_or_none()
        if row is None:
            raise NotFoundError(code="PROJECT_NOT_FOUND", message="Không tìm thấy dự án video.")
        if row.user_id != user_id:
            raise ForbiddenError(code="FORBIDDEN", message="Bạn không sở hữu dự án video này.")
        return row

    async def get_project(self, user_id: uuid.UUID, project_id: uuid.UUID) -> EditorProjectOut:
        return self._to_project_out(await self._require_owned_project(user_id, project_id))

    async def update_project(
        self,
        user_id: uuid.UUID,
        project_id: uuid.UUID,
        payload: UpdateEditorProjectRequest,
    ) -> EditorProjectOut:
        row = await self._require_owned_project(user_id, project_id)
        if payload.title is not None:
            row.title = payload.title.strip()
        if payload.description is not None:
            row.description = payload.description.strip()
        if payload.aspect_ratio is not None:
            row.aspect_ratio = payload.aspect_ratio
        if payload.canvas_width is not None:
            row.canvas_width = payload.canvas_width
        if payload.canvas_height is not None:
            row.canvas_height = payload.canvas_height
        if payload.fps is not None:
            row.fps = payload.fps
        if payload.timeline_json is not None:
            graph_dict = payload.timeline_json.model_dump(mode="json")
            await self._validate_referenced_media(user_id, graph_dict)
            row.timeline_json = graph_dict
            row.duration_ms = _compute_duration_ms(graph_dict)
        row.updated_at = datetime.now(UTC)
        await self._session.commit()
        return self._to_project_out(row)

    async def delete_project(self, user_id: uuid.UUID, project_id: uuid.UUID) -> None:
        row = await self._require_owned_project(user_id, project_id)
        await self._session.delete(row)
        await self._session.commit()

    async def duplicate_project(
        self, user_id: uuid.UUID, project_id: uuid.UUID
    ) -> EditorProjectOut:
        src = await self._require_owned_project(user_id, project_id)
        copy_proj = EditorProject(
            id=generate_uuid7(),
            user_id=user_id,
            project_type=src.project_type,
            title=f"{src.title[:105]} (Bản sao)",
            description=src.description,
            canvas_width=src.canvas_width,
            canvas_height=src.canvas_height,
            fps=src.fps,
            aspect_ratio=src.aspect_ratio,
            duration_ms=src.duration_ms,
            timeline_json=dict(src.timeline_json),
            template_id=src.template_id,
            render_status="DRAFT",
        )
        self._session.add(copy_proj)
        await self._session.commit()

        # Sao chép tham chiếu asset thuộc project
        assets = (
            (
                await self._session.execute(
                    select(VideoProjectAsset).where(VideoProjectAsset.project_id == src.id)
                )
            )
            .scalars()
            .all()
        )
        for a in assets:
            self._session.add(
                VideoProjectAsset(
                    id=generate_uuid7(),
                    project_id=copy_proj.id,
                    user_id=user_id,
                    media_id=a.media_id,
                    asset_type=a.asset_type,
                    title=a.title,
                    metadata_json=dict(a.metadata_json),
                )
            )
        await self._session.commit()
        return self._to_project_out(copy_proj)

    async def get_timeline(self, user_id: uuid.UUID, project_id: uuid.UUID) -> dict[str, Any]:
        row = await self._require_owned_project(user_id, project_id)
        return dict(row.timeline_json)

    async def update_timeline(
        self, user_id: uuid.UUID, project_id: uuid.UUID, payload: ProjectGraphPayload
    ) -> EditorProjectOut:
        row = await self._require_owned_project(user_id, project_id)
        graph_dict = payload.model_dump(mode="json")
        await self._validate_referenced_media(user_id, graph_dict)
        row.timeline_json = graph_dict
        row.duration_ms = _compute_duration_ms(graph_dict)
        row.updated_at = datetime.now(UTC)
        await self._session.commit()
        return self._to_project_out(row)

    async def attach_asset(
        self, user_id: uuid.UUID, project_id: uuid.UUID, payload: AttachProjectAssetRequest
    ) -> VideoProjectAssetOut:
        await self._require_owned_project(user_id, project_id)
        await self._media.verify_owned_media_ids(owner_id=user_id, media_ids=[payload.media_id])

        asset_media = (
            await self._session.execute(select(MediaAsset).where(MediaAsset.id == payload.media_id))
        ).scalar_one()

        existing = (
            await self._session.execute(
                select(VideoProjectAsset).where(
                    VideoProjectAsset.project_id == project_id,
                    VideoProjectAsset.media_id == payload.media_id,
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            return VideoProjectAssetOut(
                id=existing.id,
                project_id=existing.project_id,
                media_id=existing.media_id,
                asset_type=existing.asset_type,
                title=existing.title,
                metadata_json=existing.metadata_json,
                public_url=asset_media.public_url,
                thumbnail_url=asset_media.thumbnail_url,
                media_status=asset_media.status,
                created_at=existing.created_at,
            )

        row = VideoProjectAsset(
            id=generate_uuid7(),
            project_id=project_id,
            user_id=user_id,
            media_id=payload.media_id,
            asset_type=payload.asset_type,
            title=(payload.title or asset_media.original_filename)[:255],
            metadata_json=payload.metadata_json
            or {
                "duration_ms": asset_media.duration_ms,
                "width": asset_media.width,
                "height": asset_media.height,
                "size_bytes": asset_media.size_bytes,
                "mime_type": asset_media.detected_mime or asset_media.declared_mime,
            },
        )
        self._session.add(row)
        await self._session.commit()
        return VideoProjectAssetOut(
            id=row.id,
            project_id=row.project_id,
            media_id=row.media_id,
            asset_type=row.asset_type,
            title=row.title,
            metadata_json=row.metadata_json,
            public_url=asset_media.public_url,
            thumbnail_url=asset_media.thumbnail_url,
            media_status=asset_media.status,
            created_at=row.created_at,
        )

    async def list_assets(
        self, user_id: uuid.UUID, project_id: uuid.UUID
    ) -> list[VideoProjectAssetOut]:
        await self._require_owned_project(user_id, project_id)
        rows = (
            (
                await self._session.execute(
                    select(VideoProjectAsset)
                    .where(VideoProjectAsset.project_id == project_id)
                    .order_by(VideoProjectAsset.created_at.desc())
                )
            )
            .scalars()
            .all()
        )
        media_ids = [r.media_id for r in rows]
        media_map: dict[uuid.UUID, MediaAsset] = {}
        if media_ids:
            m_rows = (
                (
                    await self._session.execute(
                        select(MediaAsset).where(MediaAsset.id.in_(media_ids))
                    )
                )
                .scalars()
                .all()
            )
            media_map = {m.id: m for m in m_rows}
        out: list[VideoProjectAssetOut] = []
        for r in rows:
            m = media_map.get(r.media_id)
            out.append(
                VideoProjectAssetOut(
                    id=r.id,
                    project_id=r.project_id,
                    media_id=r.media_id,
                    asset_type=r.asset_type,
                    title=r.title,
                    metadata_json=r.metadata_json,
                    public_url=m.public_url if m else None,
                    thumbnail_url=m.thumbnail_url if m else None,
                    media_status=m.status if m else None,
                    created_at=r.created_at,
                )
            )
        return out

    async def delete_asset(
        self, user_id: uuid.UUID, project_id: uuid.UUID, asset_id: uuid.UUID
    ) -> None:
        await self._require_owned_project(user_id, project_id)
        row = (
            await self._session.execute(
                select(VideoProjectAsset).where(
                    VideoProjectAsset.id == asset_id,
                    VideoProjectAsset.project_id == project_id,
                )
            )
        ).scalar_one_or_none()
        if row is None:
            raise NotFoundError(code="ASSET_NOT_FOUND", message="Không tìm thấy asset trong dự án.")
        await self._session.delete(row)
        await self._session.commit()

    async def _to_export_out(self, row: VideoExport) -> VideoExportOut:
        out_url: str | None = None
        thumb_url: str | None = None
        if row.output_media_id is not None:
            m = (
                await self._session.execute(
                    select(MediaAsset).where(MediaAsset.id == row.output_media_id)
                )
            ).scalar_one_or_none()
            if m is not None and m.status == "READY":
                out_url = m.mp4_fallback_url or m.public_url
                thumb_url = m.thumbnail_url

        return VideoExportOut(
            id=row.id,
            project_id=row.project_id,
            user_id=row.user_id,
            status=row.status,
            progress=row.progress,
            output_media_id=row.output_media_id,
            output_format=row.output_format,
            resolution=row.resolution,
            fps=row.fps,
            quality=row.quality,
            aspect_ratio=row.aspect_ratio,
            filename=row.filename,
            output_url=out_url,
            thumbnail_url=thumb_url,
            error_message=row.error_message,
            ffmpeg_available=resolve_ffmpeg_bin() is not None,
            started_at=row.started_at,
            completed_at=row.completed_at,
            created_at=row.created_at,
        )

    async def create_export(
        self,
        *,
        user_id: uuid.UUID,
        project_id: uuid.UUID,
        payload: CreateVideoExportRequest,
        background_tasks: BackgroundTasks,
    ) -> VideoExportOut:
        proj = await self._require_owned_project(user_id, project_id)
        active_count = (
            await self._session.execute(
                select(func.count(VideoExport.id)).where(
                    VideoExport.user_id == user_id,
                    VideoExport.status.in_(("QUEUED", "VALIDATING", "PROCESSING", "UPLOADING")),
                )
            )
        ).scalar_one()
        if active_count >= 2:
            raise RateLimitedError(
                message="Bạn chỉ được chạy tối đa 2 tác vụ xuất video cùng lúc.",
                retry_after_seconds=30,
            )

        graph = proj.timeline_json
        if not graph.get("tracks_video"):
            raise ValidationAppError(
                code="EMPTY_TIMELINE",
                message="Timeline chưa có video/ảnh để xuất.",
            )
        await self._validate_referenced_media(user_id, graph)

        out_media_id = await self._media.create_render_target_asset(
            owner_id=user_id, title=proj.title
        )
        export_row = VideoExport(
            id=generate_uuid7(),
            project_id=proj.id,
            user_id=user_id,
            status="QUEUED",
            progress=0,
            output_media_id=out_media_id,
            output_format=payload.output_format,
            resolution=payload.resolution,
            fps=payload.fps,
            quality=payload.quality,
            aspect_ratio=payload.aspect_ratio or proj.aspect_ratio,
            filename=_sanitize_filename(payload.filename),
        )
        proj.render_status = "RENDERING"
        proj.rendered_media_id = out_media_id
        self._session.add(export_row)
        await self._session.commit()

        settings = get_settings()
        if settings.app_env != "test":
            bind = self._session.get_bind()
            db_url = str(getattr(bind, "url", settings.database_url))
            background_tasks.add_task(_run_video_export_bg, export_row.id, db_url)

        return await self._to_export_out(export_row)

    async def list_project_exports(
        self, user_id: uuid.UUID, project_id: uuid.UUID
    ) -> list[VideoExportOut]:
        await self._require_owned_project(user_id, project_id)
        rows = (
            (
                await self._session.execute(
                    select(VideoExport)
                    .where(VideoExport.project_id == project_id)
                    .order_by(VideoExport.created_at.desc())
                    .limit(20)
                )
            )
            .scalars()
            .all()
        )
        return [await self._to_export_out(r) for r in rows]

    async def _require_owned_export(self, user_id: uuid.UUID, export_id: uuid.UUID) -> VideoExport:
        row = (
            await self._session.execute(select(VideoExport).where(VideoExport.id == export_id))
        ).scalar_one_or_none()
        if row is None:
            raise NotFoundError(
                code="EXPORT_NOT_FOUND", message="Không tìm thấy tác vụ xuất video."
            )
        if row.user_id != user_id:
            raise ForbiddenError(
                code="FORBIDDEN", message="Bạn không có quyền truy cập export này."
            )
        return row

    async def get_export(self, user_id: uuid.UUID, export_id: uuid.UUID) -> VideoExportOut:
        return await self._to_export_out(await self._require_owned_export(user_id, export_id))

    async def cancel_export(self, user_id: uuid.UUID, export_id: uuid.UUID) -> VideoExportOut:
        row = await self._require_owned_export(user_id, export_id)
        if row.status in ("COMPLETED", "FAILED", "CANCELED"):
            raise ConflictError(
                code="EXPORT_ALREADY_TERMINAL",
                message="Tác vụ xuất video đã kết thúc, không thể hủy.",
            )
        row.status = "CANCELED"
        row.completed_at = datetime.now(UTC)
        row.error_message = "Người dùng đã hủy xuất video."
        await self._session.commit()
        return await self._to_export_out(row)

    async def resolve_export_download(
        self, user_id: uuid.UUID, export_id: uuid.UUID
    ) -> dict[str, str]:
        row = await self._require_owned_export(user_id, export_id)
        if row.status != "COMPLETED" or row.output_media_id is None:
            raise ConflictError(
                code="EXPORT_NOT_READY",
                message="Video xuất chưa hoàn tất hoặc không có tệp đầu ra.",
            )
        key = f"media/{row.user_id}/{row.output_media_id}/video.mp4"
        if not self._storage.object_exists(self._storage.public_bucket, key):
            raise NotFoundError(
                code="EXPORT_FILE_MISSING",
                message="Không tìm thấy tệp MP4 trên bộ nhớ.",
            )
        if self._storage.backend == "s3":
            presigned = self._storage.generate_presigned_download_url(
                bucket=self._storage.public_bucket,
                object_key=key,
                expires_in=600,
            )
            return {"mode": "redirect", "url": presigned.url, "filename": row.filename}
        return {
            "mode": "local",
            "path": str(self._storage.local_path(self._storage.public_bucket, key)),
            "filename": row.filename,
        }

    async def list_templates(self, category: str | None = None) -> list[VideoTemplateOut]:
        stmt = select(VideoTemplate).where(VideoTemplate.is_active.is_(True))
        if category:
            stmt = stmt.where(VideoTemplate.category == category)
        rows = (
            (await self._session.execute(stmt.order_by(VideoTemplate.usage_count.desc()).limit(30)))
            .scalars()
            .all()
        )
        return [
            VideoTemplateOut(
                id=t.id,
                title=t.title,
                category=t.category,
                slot_count=t.slot_count,
                duration_ms=t.duration_ms,
                template_graph_json=t.template_graph_json,
                usage_count=t.usage_count,
            )
            for t in rows
        ]

    async def trigger_server_render(
        self,
        *,
        user_id: uuid.UUID,
        project_id: uuid.UUID,
        background_tasks: BackgroundTasks,
    ) -> RenderProjectOut:
        row = await self._require_owned_project(user_id, project_id)
        if row.render_status == "RENDERING":
            raise ConflictError(
                code="RENDER_ALREADY_IN_PROGRESS",
                message="Project đang được kết xuất trên máy chủ.",
            )

        out_media_id = await self._media.create_render_target_asset(
            owner_id=user_id, title=row.title
        )
        row.render_status = "RENDERING"
        row.rendered_media_id = out_media_id
        await self._session.commit()

        settings = get_settings()
        if settings.app_env != "test":
            bind = self._session.get_bind()
            db_url = str(getattr(bind, "url", settings.database_url))
            background_tasks.add_task(_run_studio_render_bg, row.id, db_url)

        return RenderProjectOut(
            project_id=row.id,
            render_status="RENDERING",
            output_media_id=out_media_id,
        )


async def _run_studio_render_bg(project_id: uuid.UUID, database_url: str) -> None:
    engine, factory = create_engine_and_sessionmaker(database_url)
    try:
        async with factory() as session:
            await render_studio_project(session, project_id)
    finally:
        await engine.dispose()


async def _run_video_export_bg(export_id: uuid.UUID, database_url: str) -> None:
    engine, factory = create_engine_and_sessionmaker(database_url)
    try:
        async with factory() as session:
            await run_video_export(session, export_id)
    finally:
        await engine.dispose()
