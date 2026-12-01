from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.database import get_db_session
from core_shared.schemas import ApiResponse
from modules.recommendations.schemas import RebuildProfileOut, RecommendationFeedOut
from modules.recommendations.service import RecommendationService
from modules.users_auth.dependencies import AuthenticatedUser, get_current_user, get_optional_user

router = APIRouter(prefix="/recommendations", tags=["Recommendations ML (Two-Tower)"])


@router.get("/for-you", response_model=ApiResponse[RecommendationFeedOut])
async def get_personalized_for_you(
    limit: int = Query(default=20, ge=1, le=50),
    post_type: str | None = Query(default=None),
    viewer: AuthenticatedUser | None = Depends(get_optional_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[RecommendationFeedOut]:
    res = await RecommendationService(session).get_personalized_for_you(
        viewer_id=viewer.id if viewer else None,
        limit=limit,
        post_type=post_type,
    )
    return ApiResponse.ok(res)


@router.post("/rebuild", response_model=ApiResponse[RebuildProfileOut])
async def rebuild_interest_profile(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[RebuildProfileOut]:
    res = await RecommendationService(session).rebuild_user_profile(current_user.id)
    return ApiResponse.ok(res)
