import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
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
from modules.system_configs.router import router as system_router

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncGenerator[None, None]:
    settings = get_settings()
    configure_logging("DEBUG" if settings.app_env == "development" else "INFO")
    try:
        await init_redis()
    except Exception:
        logger.warning("Redis không sẵn sàng khi khởi động API — health/ready sẽ báo degraded.")
    yield
    await close_redis()


def create_app() -> FastAPI:
    """App Factory khởi tạo FastAPI Modular Monolith."""
    settings = get_settings()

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
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "X-Request-ID"],
    )

    # Exception handlers chuẩn Envelope
    @app.exception_handler(AppError)
    async def app_error_handler(_: Request, exc: AppError) -> JSONResponse:
        body = ApiResponse.fail(code=exc.code, message=exc.message, details=exc.details)
        return JSONResponse(status_code=exc.status_code, content=body.model_dump(mode="json"))

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
        body = ApiResponse.fail(
            code="VALIDATION_ERROR",
            message="Dữ liệu đầu vào không hợp lệ.",
            details={"errors": exc.errors()},
        )
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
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

    return app


app = create_app()
