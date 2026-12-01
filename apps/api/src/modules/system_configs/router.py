from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.database import get_db_session
from core_shared.schemas import ApiResponse
from modules.system_configs.service import PublicMediaLimits, SystemConfigService

router = APIRouter(prefix="/system", tags=["System"])


@router.get("/public-config", response_model=ApiResponse[PublicMediaLimits])
async def get_public_config(
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[PublicMediaLimits]:
    """Trả về cấu hình giới hạn upload công khai cho Client."""
    service = SystemConfigService(session)
    limits = await service.get_public_media_limits()
    return ApiResponse.ok(limits)
