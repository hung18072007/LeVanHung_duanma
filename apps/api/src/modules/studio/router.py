import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.database import get_db_session
from core_shared.rate_limit import rate_limiter
from core_shared.schemas import ApiResponse
from modules.studio.schemas import (
    CreateEditorProjectRequest,
    EditorProjectOut,
    RenderProjectOut,
    UpdateEditorProjectRequest,
    VideoTemplateOut,
)
from modules.studio.service import StudioService
from modules.users_auth.dependencies import AuthenticatedUser, get_current_user

router = APIRouter(prefix="/studio", tags=["Creative Studio"])


@router.get("/templates", response_model=ApiResponse[list[VideoTemplateOut]])
async def list_video_templates(
    category: str | None = Query(default=None),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[VideoTemplateOut]]:
    return ApiResponse.ok(await StudioService(session).list_templates(category))


@router.post("/projects", status_code=201, response_model=ApiResponse[EditorProjectOut])
async def create_studio_project(
    payload: CreateEditorProjectRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[EditorProjectOut]:
    return ApiResponse.ok(await StudioService(session).create_project(current_user.id, payload))


@router.get("/projects", response_model=ApiResponse[list[EditorProjectOut]])
async def list_studio_projects(
    project_type: str | None = Query(default=None),
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[EditorProjectOut]]:
    return ApiResponse.ok(await StudioService(session).list_projects(current_user.id, project_type))


@router.get("/projects/{project_id}", response_model=ApiResponse[EditorProjectOut])
async def get_studio_project(
    project_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[EditorProjectOut]:
    return ApiResponse.ok(await StudioService(session).get_project(current_user.id, project_id))


@router.patch("/projects/{project_id}", response_model=ApiResponse[EditorProjectOut])
async def update_studio_project(
    project_id: uuid.UUID,
    payload: UpdateEditorProjectRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[EditorProjectOut]:
    return ApiResponse.ok(
        await StudioService(session).update_project(current_user.id, project_id, payload)
    )


@router.delete("/projects/{project_id}", response_model=ApiResponse[dict[str, bool]])
async def delete_studio_project(
    project_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, bool]]:
    await StudioService(session).delete_project(current_user.id, project_id)
    return ApiResponse.ok({"deleted": True})


@router.post(
    "/projects/{project_id}/render", status_code=202, response_model=ApiResponse[RenderProjectOut]
)
async def render_studio_project(
    project_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[RenderProjectOut]:
    await rate_limiter.check(f"rl:studio:render:{current_user.id}", limit=10, window_seconds=3600)
    res = await StudioService(session).trigger_server_render(
        user_id=current_user.id,
        project_id=project_id,
        background_tasks=background_tasks,
    )
    return ApiResponse.ok(res)
