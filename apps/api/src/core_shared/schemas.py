from typing import Any

from pydantic import BaseModel, Field

from core_shared.logging import request_id_ctx


class MetaInfo(BaseModel):
    request_id: str = Field(default_factory=lambda: request_id_ctx.get())
    next_cursor: str | None = None
    has_more: bool | None = None


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: dict[str, Any] | None = None


class ApiResponse[T](BaseModel):
    """Envelope phản hồi API thống nhất toàn hệ thống VYRO."""

    success: bool = True
    data: T | None = None
    error: ErrorDetail | None = None
    meta: MetaInfo = Field(default_factory=MetaInfo)

    @classmethod
    def ok(
        cls,
        data: T,
        *,
        next_cursor: str | None = None,
        has_more: bool | None = None,
    ) -> "ApiResponse[T]":
        return cls(
            success=True,
            data=data,
            meta=MetaInfo(next_cursor=next_cursor, has_more=has_more),
        )

    @classmethod
    def fail(
        cls,
        code: str,
        message: str,
        details: dict[str, Any] | None = None,
    ) -> "ApiResponse[None]":
        return ApiResponse[None](
            success=False,
            data=None,
            error=ErrorDetail(code=code, message=message, details=details),
            meta=MetaInfo(),
        )
