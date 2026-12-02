import uuid
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, Query
from fastapi.responses import FileResponse, RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.database import get_db_session
from core_shared.rate_limit import rate_limiter
from core_shared.schemas import ApiResponse
from modules.studio.schemas import (
    AttachProjectAssetRequest,
    CreateEditorProjectRequest,
    CreateVideoExportRequest,
    EditorProjectOut,
    ProjectGraphPayload,
    UpdateEditorProjectRequest,
    VideoExportOut,
    VideoProjectAssetOut,
)
from modules.studio.service import StudioService
from modules.users_auth.dependencies import AuthenticatedUser, get_current_user

video_projects_router = APIRouter(prefix="/video-projects", tags=["Video Editor Projects"])
video_exports_router = APIRouter(prefix="/video-exports", tags=["Video Editor Exports"])


@video_projects_router.post("", status_code=201, response_model=ApiResponse[EditorProjectOut])
async def create_video_project(
    payload: CreateEditorProjectRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[EditorProjectOut]:
    await rate_limiter.check(f"rl:vproj:create:{current_user.id}", limit=30, window_seconds=3600)
    return ApiResponse.ok(await StudioService(session).create_project(current_user.id, payload))


@video_projects_router.get("", response_model=ApiResponse[list[EditorProjectOut]])
async def list_video_projects(
    project_type: str | None = Query(default=None),
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[EditorProjectOut]]:
    return ApiResponse.ok(await StudioService(session).list_projects(current_user.id, project_type))


@video_projects_router.get("/{project_id}", response_model=ApiResponse[EditorProjectOut])
async def get_video_project(
    project_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[EditorProjectOut]:
    return ApiResponse.ok(await StudioService(session).get_project(current_user.id, project_id))


@video_projects_router.patch("/{project_id}", response_model=ApiResponse[EditorProjectOut])
async def update_video_project(
    project_id: uuid.UUID,
    payload: UpdateEditorProjectRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[EditorProjectOut]:
    return ApiResponse.ok(
        await StudioService(session).update_project(current_user.id, project_id, payload)
    )


@video_projects_router.delete("/{project_id}", response_model=ApiResponse[dict[str, bool]])
async def delete_video_project(
    project_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, bool]]:
    await StudioService(session).delete_project(current_user.id, project_id)
    return ApiResponse.ok({"deleted": True})


@video_projects_router.post(
    "/{project_id}/duplicate", status_code=201, response_model=ApiResponse[EditorProjectOut]
)
async def duplicate_video_project(
    project_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[EditorProjectOut]:
    return ApiResponse.ok(
        await StudioService(session).duplicate_project(current_user.id, project_id)
    )


@video_projects_router.get("/{project_id}/timeline", response_model=ApiResponse[dict[str, Any]])
async def get_project_timeline(
    project_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, Any]]:
    return ApiResponse.ok(await StudioService(session).get_timeline(current_user.id, project_id))


@video_projects_router.put("/{project_id}/timeline", response_model=ApiResponse[EditorProjectOut])
async def put_project_timeline(
    project_id: uuid.UUID,
    payload: ProjectGraphPayload,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[EditorProjectOut]:
    return ApiResponse.ok(
        await StudioService(session).update_timeline(current_user.id, project_id, payload)
    )


@video_projects_router.post(
    "/{project_id}/assets", status_code=201, response_model=ApiResponse[VideoProjectAssetOut]
)
async def attach_project_asset(
    project_id: uuid.UUID,
    payload: AttachProjectAssetRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[VideoProjectAssetOut]:
    return ApiResponse.ok(
        await StudioService(session).attach_asset(current_user.id, project_id, payload)
    )


@video_projects_router.get(
    "/{project_id}/assets", response_model=ApiResponse[list[VideoProjectAssetOut]]
)
async def list_project_assets(
    project_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[VideoProjectAssetOut]]:
    return ApiResponse.ok(await StudioService(session).list_assets(current_user.id, project_id))


@video_projects_router.delete(
    "/{project_id}/assets/{asset_id}", response_model=ApiResponse[dict[str, bool]]
)
async def delete_project_asset(
    project_id: uuid.UUID,
    asset_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, bool]]:
    await StudioService(session).delete_asset(current_user.id, project_id, asset_id)
    return ApiResponse.ok({"deleted": True})


@video_projects_router.post(
    "/{project_id}/exports", status_code=202, response_model=ApiResponse[VideoExportOut]
)
async def create_project_export(
    project_id: uuid.UUID,
    payload: CreateVideoExportRequest,
    background_tasks: BackgroundTasks,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[VideoExportOut]:
    await rate_limiter.check(f"rl:studio:export:{current_user.id}", limit=10, window_seconds=3600)
    res = await StudioService(session).create_export(
        user_id=current_user.id,
        project_id=project_id,
        payload=payload,
        background_tasks=background_tasks,
    )
    return ApiResponse.ok(res)


@video_projects_router.get(
    "/{project_id}/exports", response_model=ApiResponse[list[VideoExportOut]]
)
async def list_project_exports(
    project_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[VideoExportOut]]:
    return ApiResponse.ok(
        await StudioService(session).list_project_exports(current_user.id, project_id)
    )


@video_exports_router.get("/{export_id}", response_model=ApiResponse[VideoExportOut])
async def get_video_export(
    export_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[VideoExportOut]:
    return ApiResponse.ok(await StudioService(session).get_export(current_user.id, export_id))


@video_exports_router.post("/{export_id}/cancel", response_model=ApiResponse[VideoExportOut])
async def cancel_video_export(
    export_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[VideoExportOut]:
    return ApiResponse.ok(await StudioService(session).cancel_export(current_user.id, export_id))


@video_exports_router.get("/{export_id}/download")
async def download_video_export(
    export_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
):
    info = await StudioService(session).resolve_export_download(current_user.id, export_id)
    if info["mode"] == "redirect":
        return RedirectResponse(url=info["url"])
    return FileResponse(
        path=info["path"],
        media_type="video/mp4",
        filename=info["filename"],
    )
