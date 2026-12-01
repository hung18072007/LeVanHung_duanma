import uuid

from fastapi import BackgroundTasks
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.config import get_settings
from core_shared.database import create_engine_and_sessionmaker, generate_uuid7
from core_shared.exceptions import ConflictError, ForbiddenError, NotFoundError
from modules.media_pipeline.facade import MediaFacade
from modules.studio.models import EditorProject, VideoTemplate
from modules.studio.renderer import render_studio_project
from modules.studio.schemas import (
    CreateEditorProjectRequest,
    EditorProjectOut,
    RenderProjectOut,
    UpdateEditorProjectRequest,
    VideoTemplateOut,
)


class StudioService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._media = MediaFacade(session)

    @staticmethod
    def _to_project_out(row: EditorProject) -> EditorProjectOut:
        return EditorProjectOut(
            id=row.id,
            user_id=row.user_id,
            project_type=row.project_type,
            title=row.title,
            aspect_ratio=row.aspect_ratio,
            timeline_json=row.timeline_json,
            template_id=row.template_id,
            render_status=row.render_status,
            rendered_media_id=row.rendered_media_id,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )

    async def _validate_referenced_media(
        self, user_id: uuid.UUID, graph_dict: dict[str, object]
    ) -> None:
        ref_ids: list[uuid.UUID] = []
        for clip in graph_dict.get("tracks_video", []):  # type: ignore[attr-defined]
            if isinstance(clip, dict) and clip.get("source_media_id"):
                ref_ids.append(uuid.UUID(str(clip["source_media_id"])))
        for clip in graph_dict.get("tracks_audio", []):  # type: ignore[attr-defined]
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
            aspect_ratio=payload.aspect_ratio,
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
            raise NotFoundError(code="PROJECT_NOT_FOUND", message="Không tìm thấy bản nháp studio.")
        if row.user_id != user_id:
            raise ForbiddenError(code="FORBIDDEN", message="Bạn không sở hữu bản nháp này.")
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
        if payload.aspect_ratio is not None:
            row.aspect_ratio = payload.aspect_ratio
        if payload.timeline_json is not None:
            graph_dict = payload.timeline_json.model_dump(mode="json")
            await self._validate_referenced_media(user_id, graph_dict)
            row.timeline_json = graph_dict
        await self._session.commit()
        return self._to_project_out(row)

    async def delete_project(self, user_id: uuid.UUID, project_id: uuid.UUID) -> None:
        row = await self._require_owned_project(user_id, project_id)
        await self._session.delete(row)
        await self._session.commit()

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
