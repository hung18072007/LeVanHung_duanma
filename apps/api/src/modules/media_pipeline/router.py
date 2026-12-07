import mimetypes
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Request, Response
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.database import get_db_session
from core_shared.exceptions import ForbiddenError, NotFoundError
from core_shared.rate_limit import rate_limiter
from core_shared.schemas import ApiResponse
from core_shared.storage import StorageAdapter
from modules.media_pipeline.cdn import CDNDeliveryService
from modules.media_pipeline.schemas import (
    MediaDeliveryOut,
    MediaStatusOut,
    UploadCompleteOut,
    UploadCompleteRequest,
    UploadInitOut,
    UploadInitRequest,
    UploadPartCheckpointRequest,
    UploadResumeOut,
)
from modules.media_pipeline.service import MediaPipelineService
from modules.system_configs.service import PublicMediaLimits, SystemConfigService
from modules.users_auth.dependencies import (
    AuthenticatedUser,
    get_current_user,
    get_optional_user,
    has_permission,
)

router = APIRouter(prefix="/media", tags=["Media Pipeline"])
users_media_router = APIRouter(prefix="/users", tags=["Media Pipeline"])


@users_media_router.get("/me/media", response_model=ApiResponse[list[MediaStatusOut]])
async def list_my_media(
    media_type: str | None = Query(default=None),
    status: str | None = Query(default=None),
    sort: str = Query(default="desc", pattern="^(asc|desc)$"),
    limit: int = Query(default=20, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[MediaStatusOut]]:
    return ApiResponse.ok(
        await MediaPipelineService(session).list_user_media(
            current_user.id,
            media_kind=media_type,
            status=status,
            sort=sort,
            limit=limit,
            offset=offset,
        )
    )


@router.get("/config", response_model=ApiResponse[PublicMediaLimits])
async def get_media_config(
    _: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[PublicMediaLimits]:
    return ApiResponse.ok(await SystemConfigService(session).get_public_media_limits())


@router.post("/uploads/init", status_code=201, response_model=ApiResponse[UploadInitOut])
async def init_upload(
    payload: UploadInitRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[UploadInitOut]:
    await rate_limiter.check(f"rl:upload:init:{current_user.id}", limit=30, window_seconds=600)
    res = await MediaPipelineService(session).init_upload(current_user.id, payload)
    return ApiResponse.ok(res)


@router.post("/upload/initiate", status_code=201, response_model=ApiResponse[UploadInitOut])
async def initiate_upload_alias(
    payload: UploadInitRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[UploadInitOut]:
    await rate_limiter.check(f"rl:upload:init:{current_user.id}", limit=30, window_seconds=600)
    res = await MediaPipelineService(session).init_upload(current_user.id, payload)
    return ApiResponse.ok(res)


@router.put(
    "/uploads/{media_id}/chunks/{part_number}", response_model=ApiResponse[dict[str, object]]
)
async def upload_local_chunk(
    media_id: uuid.UUID,
    part_number: int,
    request: Request,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, object]]:
    body = await request.body()
    cp = await MediaPipelineService(session).upload_local_chunk(
        owner_id=current_user.id,
        media_id=media_id,
        part_number=part_number,
        chunk_bytes=body,
    )
    return ApiResponse.ok(
        {"part_number": cp.part_number, "etag": cp.etag, "size_bytes": cp.size_bytes}
    )


@router.patch("/uploads/{media_id}/parts", response_model=ApiResponse[dict[str, bool]])
async def checkpoint_part(
    media_id: uuid.UUID,
    payload: UploadPartCheckpointRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, bool]]:
    await MediaPipelineService(session).record_part_checkpoint(current_user.id, media_id, payload)
    return ApiResponse.ok({"recorded": True})


@router.get("/uploads/{media_id}/resume", response_model=ApiResponse[UploadResumeOut])
async def resume_upload(
    media_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[UploadResumeOut]:
    res = await MediaPipelineService(session).get_resume_info(current_user.id, media_id)
    return ApiResponse.ok(res)


@router.post(
    "/{media_id}/multipart/initiate",
    response_model=ApiResponse[UploadResumeOut],
)
async def multipart_initiate_or_resume(
    media_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[UploadResumeOut]:
    return ApiResponse.ok(
        await MediaPipelineService(session).get_resume_info(current_user.id, media_id)
    )


@router.get("/{media_id}/multipart/parts", response_model=ApiResponse[UploadResumeOut])
async def multipart_parts(
    media_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[UploadResumeOut]:
    return ApiResponse.ok(
        await MediaPipelineService(session).get_resume_info(current_user.id, media_id)
    )


@router.post(
    "/{media_id}/multipart/complete",
    status_code=202,
    response_model=ApiResponse[UploadCompleteOut],
)
async def multipart_complete(
    media_id: uuid.UUID,
    payload: UploadCompleteRequest,
    background_tasks: BackgroundTasks,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[UploadCompleteOut]:
    res = await MediaPipelineService(session).complete_upload(
        owner_id=current_user.id,
        media_id=media_id,
        payload=payload,
        background_tasks=background_tasks,
    )
    return ApiResponse.ok(res)


@router.post("/{media_id}/multipart/abort", response_model=ApiResponse[dict[str, bool]])
async def multipart_abort(
    media_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, bool]]:
    await MediaPipelineService(session).abort_upload(current_user.id, media_id)
    return ApiResponse.ok({"aborted": True})


@router.post(
    "/uploads/{media_id}/complete", status_code=202, response_model=ApiResponse[UploadCompleteOut]
)
async def complete_upload(
    media_id: uuid.UUID,
    payload: UploadCompleteRequest,
    background_tasks: BackgroundTasks,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[UploadCompleteOut]:
    res = await MediaPipelineService(session).complete_upload(
        owner_id=current_user.id,
        media_id=media_id,
        payload=payload,
        background_tasks=background_tasks,
    )
    return ApiResponse.ok(res)


@router.post("/{media_id}/complete", status_code=202, response_model=ApiResponse[UploadCompleteOut])
async def complete_media_alias(
    media_id: uuid.UUID,
    payload: UploadCompleteRequest,
    background_tasks: BackgroundTasks,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[UploadCompleteOut]:
    res = await MediaPipelineService(session).complete_upload(
        owner_id=current_user.id,
        media_id=media_id,
        payload=payload,
        background_tasks=background_tasks,
    )
    return ApiResponse.ok(res)


@router.get("/{media_id}/status", response_model=ApiResponse[MediaStatusOut])
async def get_media_status(
    media_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[MediaStatusOut]:
    res = await MediaPipelineService(session).get_status(current_user.id, media_id)
    return ApiResponse.ok(res)


@router.get("/{media_id}/delivery", response_model=ApiResponse[MediaDeliveryOut])
async def get_media_delivery(
    media_id: uuid.UUID,
    viewer: AuthenticatedUser | None = Depends(get_optional_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[MediaDeliveryOut]:
    return ApiResponse.ok(
        await MediaPipelineService(session).get_delivery(viewer.id if viewer else None, media_id)
    )


@router.get("/{media_id}/private/{variant_type}", include_in_schema=False)
async def serve_private_media(
    media_id: uuid.UUID,
    variant_type: str,
    expires: int | None = Query(default=None),
    sig: str | None = Query(default=None),
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> FileResponse:
    if expires is not None or sig is not None:
        from modules.privacy_security.crypto import verify_local_media_token

        if (
            expires is None
            or sig is None
            or not verify_local_media_token(
                media_id=str(media_id),
                variant_type=variant_type,
                expires_ts=expires,
                signature=sig,
            )
        ):
            raise ForbiddenError(
                code="INVALID_MEDIA_SIGNATURE",
                message="Liên kết tải media riêng tư đã hết hạn hoặc không hợp lệ.",
            )
    storage_key, mime = await MediaPipelineService(session).get_private_variant_key(
        current_user.id, media_id, variant_type
    )
    storage = StorageAdapter()
    file_path = storage.local_path(storage.private_bucket, storage_key)
    if not file_path.exists() or not file_path.is_file():
        raise NotFoundError(code="FILE_NOT_FOUND", message="Không tìm thấy tệp.")
    return FileResponse(
        path=file_path,
        media_type=mime,
        headers={
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": CDNDeliveryService.PRIVATE_NO_STORE_CACHE,
        },
    )


@router.get("/files/{object_key:path}", include_in_schema=False)
async def serve_local_public_file(object_key: str, response: Response) -> FileResponse:
    """Phục vụ tệp Public Bucket cho local storage (không trả Quarantine/Private)."""
    storage = StorageAdapter()
    file_path = storage.local_path(storage.public_bucket, object_key)
    if not file_path.exists() or not file_path.is_file():
        raise NotFoundError(code="FILE_NOT_FOUND", message="Không tìm thấy tệp.")

    mime, _ = mimetypes.guess_type(str(file_path))
    if file_path.suffix == ".m3u8":
        mime = "application/vnd.apple.mpegurl"
    elif file_path.suffix == ".ts":
        mime = "video/mp2t"

    headers = {
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": CDNDeliveryService.PUBLIC_IMMUTABLE_CACHE,
    }
    if mime is None or not (mime.startswith(("image/", "video/", "audio/")) or "mpegurl" in mime):
        headers["Content-Disposition"] = f'attachment; filename="{file_path.name}"'

    return FileResponse(
        path=file_path,
        media_type=mime or "application/octet-stream",
        headers=headers,
    )


@router.get("/{media_id}", response_model=ApiResponse[MediaStatusOut])
async def get_media_detail(
    media_id: uuid.UUID,
    viewer: AuthenticatedUser | None = Depends(get_optional_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[MediaStatusOut]:
    return ApiResponse.ok(
        await MediaPipelineService(session).get_media_detail(
            viewer.id if viewer else None, media_id
        )
    )


@router.delete("/{media_id}", response_model=ApiResponse[dict[str, bool]])
async def delete_media(
    media_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, bool]]:
    is_admin = has_permission(current_user.role, "moderation:delete_content")
    await MediaPipelineService(session).delete_media(current_user.id, media_id, is_admin=is_admin)
    return ApiResponse.ok({"deleted": True})
