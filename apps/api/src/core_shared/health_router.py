from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.config import get_settings
from core_shared.database import get_db_session
from core_shared.redis_client import get_redis_client
from core_shared.schemas import ApiResponse

router = APIRouter(tags=["Observability"])


@router.get("/health/live", response_model=ApiResponse[dict[str, str]])
async def liveness_probe() -> ApiResponse[dict[str, str]]:
    """Kiểm tra tiến trình API đang sống (Kubernetes/Docker healthcheck)."""
    settings = get_settings()
    return ApiResponse.ok(
        {
            "status": "alive",
            "service": settings.app_name,
            "version": settings.app_version,
            "timestamp": datetime.now(UTC).isoformat(),
        }
    )


@router.get("/health/ready", response_model=ApiResponse[dict[str, str]])
async def readiness_probe(
    response: Response,
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, str]]:
    """Kiểm tra kết nối sẵn sàng tới PostgreSQL và Redis trước khi nhận traffic."""
    checks: dict[str, str] = {"database": "down", "redis": "down"}

    try:
        await session.execute(text("SELECT 1"))
        checks["database"] = "up"
    except Exception:
        checks["database"] = "down"

    redis_client = get_redis_client()
    if redis_client is not None:
        try:
            if await redis_client.ping():
                checks["redis"] = "up"
        except Exception:
            checks["redis"] = "down"

    all_ready = checks["database"] == "up" and checks["redis"] == "up"
    if not all_ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return ApiResponse.ok({"status": "ready" if all_ready else "degraded", **checks})


@router.get("/metrics", include_in_schema=False)
async def prometheus_metrics() -> Response:
    """Endpoint Prometheus exposition cơ bản cho Phase 0 monitoring."""
    settings = get_settings()
    body = (
        "# HELP vyro_app_info VYRO API build information\n"
        "# TYPE vyro_app_info gauge\n"
        f'vyro_app_info{{app="{settings.app_name}",'
        f'version="{settings.app_version}",env="{settings.app_env}"}} 1\n'
    )
    return Response(content=body, media_type="text/plain; version=0.0.4")
