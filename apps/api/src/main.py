import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from core_shared.config import get_settings
from core_shared.exceptions import AppError
from core_shared.health_router import router as health_router
from core_shared.logging import configure_logging
from core_shared.redis_client import close_redis, init_redis
from core_shared.schemas import ApiResponse
from core_shared.security import RequestContextMiddleware, SecurityHeadersMiddleware
from core_shared.ws_manager import ws_manager
from modules.admin_panel.router import router as admin_router
from modules.ai_agents.router import admin_agents_router
from modules.ai_agents.router import router as ai_agents_router
from modules.ai_studio.router import router as ai_router
from modules.analytics.router import (
    admin_analytics_router,
    analytics_ingest_router,
    creator_analytics_router,
)
from modules.creator_economy.router import router as creator_router
from modules.discovery_search.router import discovery_router, discovery_users_router
from modules.media_pipeline.router import router as media_router
from modules.media_pipeline.router import users_media_router
from modules.messaging.router import router as messaging_router
from modules.messaging.ws_router import ws_router
from modules.notifications.handlers import register_notification_handlers
from modules.notifications.router import router as notifications_router
from modules.privacy_security.router import (
    privacy_admin_router,
    privacy_auth_router,
    privacy_users_router,
)
from modules.recommendations.router import router as recommendations_router
from modules.social_feed.router import router as feed_router
from modules.studio.router import router as studio_router
from modules.studio.video_editor_router import (
    video_exports_router,
    video_projects_router,
)
from modules.system_configs.router import router as system_router
from modules.trust_safety.router import safety_router, safety_users_router
from modules.users_auth.router import auth_router, users_router

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncGenerator[None, None]:
    settings = get_settings()
    configure_logging("DEBUG" if settings.app_env == "development" else "INFO")
    register_notification_handlers()
    try:
        await init_redis()
        await ws_manager.start_pubsub_listener()
    except Exception:
        logger.warning("Redis không sẵn sàng khi khởi động API — health/ready sẽ báo degraded.")
    yield
    await ws_manager.stop_pubsub_listener()
    await close_redis()


def _validate_production_secrets() -> None:
    settings = get_settings()
    if settings.app_env != "production":
        return
    if settings.jwt_secret_key.startswith("dev-only") or len(settings.jwt_secret_key) < 32:
        raise RuntimeError(
            "Không thể khởi chạy production với JWT_SECRET_KEY mặc định hoặc ngắn hơn 32 ký tự."
        )
    if settings.storage_backend == "s3" and settings.s3_secret_key == "vyro_minio_secret_123":
        raise RuntimeError("Không thể khởi chạy production với S3_SECRET_KEY mặc định.")


def create_app() -> FastAPI:
    """App Factory khởi tạo FastAPI Modular Monolith."""
    settings = get_settings()
    _validate_production_secrets()

    app = FastAPI(
        title="VYRO Social Ecosystem API",
        version=settings.app_version,
        docs_url="/docs" if settings.app_env != "production" else None,
        redoc_url="/redoc" if settings.app_env != "production" else None,
        lifespan=lifespan,
    )

    # Middlewares (thứ tự ngoài -> trong)
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "Idempotency-Key",
            "X-Request-ID",
            "X-Refresh-Token",
        ],
    )

    # Exception handlers chuẩn Envelope
    @app.exception_handler(AppError)
    async def app_error_handler(_: Request, exc: AppError) -> JSONResponse:
        body = ApiResponse.fail(code=exc.code, message=exc.message, details=exc.details)
        return JSONResponse(status_code=exc.status_code, content=body.model_dump(mode="json"))

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
        safe_errors = jsonable_encoder(
            exc.errors(),
            custom_encoder={Exception: lambda e: str(e)},
        )
        body = ApiResponse.fail(
            code="VALIDATION_ERROR",
            message="Dữ liệu đầu vào không hợp lệ.",
            details={"errors": safe_errors},
        )
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content=body.model_dump(mode="json"),
        )

    @app.exception_handler(Exception)
    async def unhandled_error_handler(_: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled exception: %s", exc)
        body = ApiResponse.fail(
            code="INTERNAL_SERVER_ERROR",
            message="Đã xảy ra lỗi hệ thống, vui lòng thử lại sau.",
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=body.model_dump(mode="json"),
        )

    # Routers
    app.include_router(health_router)
    app.include_router(system_router, prefix=settings.api_prefix)
    app.include_router(auth_router, prefix=settings.api_prefix)
    app.include_router(privacy_auth_router, prefix=settings.api_prefix)
    app.include_router(users_media_router, prefix=settings.api_prefix)
    app.include_router(safety_users_router, prefix=settings.api_prefix)
    app.include_router(discovery_users_router, prefix=settings.api_prefix)
    app.include_router(privacy_users_router, prefix=settings.api_prefix)
    app.include_router(privacy_admin_router, prefix=settings.api_prefix)
    app.include_router(users_router, prefix=settings.api_prefix)
    app.include_router(safety_router, prefix=settings.api_prefix)
    app.include_router(media_router, prefix=settings.api_prefix)
    app.include_router(studio_router, prefix=settings.api_prefix)
    app.include_router(video_projects_router, prefix=settings.api_prefix)
    app.include_router(video_exports_router, prefix=settings.api_prefix)
    app.include_router(feed_router, prefix=settings.api_prefix)
    app.include_router(discovery_router, prefix=settings.api_prefix)
    app.include_router(recommendations_router, prefix=settings.api_prefix)
    app.include_router(messaging_router, prefix=settings.api_prefix)
    app.include_router(notifications_router, prefix=settings.api_prefix)
    app.include_router(ai_agents_router, prefix=settings.api_prefix)
    app.include_router(ai_router, prefix=settings.api_prefix)
    app.include_router(creator_router, prefix=settings.api_prefix)
    app.include_router(analytics_ingest_router, prefix=settings.api_prefix)
    app.include_router(creator_analytics_router, prefix=settings.api_prefix)
    app.include_router(admin_analytics_router, prefix=settings.api_prefix)
    app.include_router(admin_agents_router, prefix=settings.api_prefix)
    app.include_router(admin_router, prefix=settings.api_prefix)
    app.include_router(ws_router)

    return app


app = create_app()
