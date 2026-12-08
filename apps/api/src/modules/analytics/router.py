from __future__ import annotations

import uuid
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.database import get_db_session
from core_shared.schemas import ApiResponse
from modules.analytics.aggregation import AnalyticsAggregationService
from modules.analytics.export_service import AnalyticsExportService
from modules.analytics.ingestion import AnalyticsIngestionService
from modules.analytics.schemas import (
    AdminPlatformAnalyticsOut,
    AnalyticsAggregationJobOut,
    AnalyticsExportOut,
    AnalyticsGranularity,
    AnalyticsRangeKey,
    ContentSortKey,
    CreateAnalyticsExportRequest,
    CreatorAudienceInsightsOut,
    CreatorContentDetailOut,
    CreatorContentListOut,
    CreatorTimeSeriesOut,
    IngestAnalyticsEventsOut,
    IngestAnalyticsEventsRequest,
)
from modules.analytics.service import AdminAnalyticsService, CreatorAnalyticsQueryService
from modules.users_auth.dependencies import (
    AuthenticatedUser,
    get_current_user,
    get_optional_user,
    require_permission,
)

analytics_ingest_router = APIRouter(prefix="/analytics", tags=["Analytics Ingestion"])
creator_analytics_router = APIRouter(prefix="/creator/analytics", tags=["Creator Analytics"])
admin_analytics_router = APIRouter(prefix="/admin/analytics", tags=["Admin Analytics"])


@analytics_ingest_router.post("/events", response_model=ApiResponse[IngestAnalyticsEventsOut])
async def ingest_analytics_events(
    payload: IngestAnalyticsEventsRequest,
    viewer: AuthenticatedUser | None = Depends(get_optional_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[IngestAnalyticsEventsOut]:
    res = await AnalyticsIngestionService(session).ingest_batch(
        viewer_id=viewer.id if viewer else None,
        payload=payload,
    )
    return ApiResponse.ok(res)


@creator_analytics_router.get("/timeseries", response_model=ApiResponse[CreatorTimeSeriesOut])
async def get_creator_timeseries(
    granularity: AnalyticsGranularity = Query(default="daily"),
    range: AnalyticsRangeKey = Query(default="28d"),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    tz_offset: int = Query(default=0, ge=-720, le=840),
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[CreatorTimeSeriesOut]:
    data = await CreatorAnalyticsQueryService(session).get_timeseries(
        current_user.id,
        granularity=granularity,
        range_key=range,
        start_date=start_date,
        end_date=end_date,
        tz_offset_minutes=tz_offset,
    )
    return ApiResponse.ok(data)


@creator_analytics_router.get("/content", response_model=ApiResponse[CreatorContentListOut])
async def list_creator_analytics_content(
    range: AnalyticsRangeKey = Query(default="28d"),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    type: Literal["VIDEO", "IMAGE", "TEXT", "MIXED"] | None = Query(default=None),
    sort: ContentSortKey = Query(default="views"),
    q: str | None = Query(default=None, max_length=80),
    cursor: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=50),
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[CreatorContentListOut]:
    data = await CreatorAnalyticsQueryService(session).list_content(
        current_user.id,
        range_key=range,
        start_date=start_date,
        end_date=end_date,
        post_type=type,
        sort=sort,
        q=q,
        cursor=cursor,
        limit=limit,
    )
    return ApiResponse.ok(data, next_cursor=data.next_cursor, has_more=data.has_more)


@creator_analytics_router.get(
    "/content/{content_id}", response_model=ApiResponse[CreatorContentDetailOut]
)
async def get_creator_content_analytics_detail(
    content_id: uuid.UUID,
    range: AnalyticsRangeKey = Query(default="28d"),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[CreatorContentDetailOut]:
    data = await CreatorAnalyticsQueryService(session).get_content_detail(
        current_user.id,
        content_id,
        range_key=range,
        start_date=start_date,
        end_date=end_date,
    )
    return ApiResponse.ok(data)


@creator_analytics_router.get("/audience", response_model=ApiResponse[CreatorAudienceInsightsOut])
async def get_creator_audience_insights(
    range: AnalyticsRangeKey = Query(default="28d"),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    tz_offset: int = Query(default=0, ge=-720, le=840),
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[CreatorAudienceInsightsOut]:
    data = await CreatorAnalyticsQueryService(session).get_audience_insights(
        current_user.id,
        range_key=range,
        start_date=start_date,
        end_date=end_date,
        tz_offset_minutes=tz_offset,
    )
    return ApiResponse.ok(data)


@creator_analytics_router.post("/export", response_model=ApiResponse[AnalyticsExportOut])
async def create_creator_analytics_export(
    payload: CreateAnalyticsExportRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[AnalyticsExportOut]:
    return ApiResponse.ok(
        await AnalyticsExportService(session).create_export(current_user.id, payload)
    )


@creator_analytics_router.get("/export", response_model=ApiResponse[list[AnalyticsExportOut]])
async def list_creator_analytics_exports(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[AnalyticsExportOut]]:
    return ApiResponse.ok(await AnalyticsExportService(session).list_exports(current_user.id))


@creator_analytics_router.get("/export/{export_id}/download")
async def download_creator_analytics_export(
    export_id: uuid.UUID,
    expires: int = Query(...),
    sig: str = Query(...),
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> Response:
    return await AnalyticsExportService(session).download_export(
        viewer_id=current_user.id,
        export_id=export_id,
        expires=expires,
        sig=sig,
    )


@admin_analytics_router.get("/overview", response_model=ApiResponse[AdminPlatformAnalyticsOut])
async def admin_analytics_overview(
    days: int = Query(default=14, ge=1, le=90),
    refresh: bool = Query(default=False),
    _: AuthenticatedUser = Depends(require_permission("admin:overview")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[AdminPlatformAnalyticsOut]:
    return ApiResponse.ok(
        await AdminAnalyticsService(session).get_platform_overview(days=days, refresh=refresh)
    )


@admin_analytics_router.post("/aggregate", response_model=ApiResponse[AnalyticsAggregationJobOut])
async def admin_trigger_platform_aggregation(
    days: int = Query(default=30, ge=1, le=90),
    _: AuthenticatedUser = Depends(require_permission("admin:overview")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[AnalyticsAggregationJobOut]:
    return ApiResponse.ok(await AnalyticsAggregationService(session).run_platform_rollup(days=days))


@admin_analytics_router.get("/jobs", response_model=ApiResponse[list[AnalyticsAggregationJobOut]])
async def admin_list_analytics_jobs(
    limit: int = Query(default=30, ge=1, le=100),
    _: AuthenticatedUser = Depends(require_permission("admin:overview")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[AnalyticsAggregationJobOut]]:
    return ApiResponse.ok(await AdminAnalyticsService(session).list_jobs(limit=limit))
