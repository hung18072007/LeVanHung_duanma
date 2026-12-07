from typing import Any


class AppError(Exception):
    """Base exception cho mọi lỗi nghiệp vụ và hệ thống có kiểm soát."""

    def __init__(
        self,
        *,
        status_code: int,
        code: str,
        message: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details
        super().__init__(message)


class ValidationAppError(AppError):
    def __init__(self, code: str, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(status_code=422, code=code, message=message, details=details)


class UnauthorizedError(AppError):
    def __init__(self, code: str = "UNAUTHORIZED", message: str = "Yêu cầu xác thực.") -> None:
        super().__init__(status_code=401, code=code, message=message)


class ForbiddenError(AppError):
    def __init__(
        self,
        code: str = "FORBIDDEN",
        message: str = "Bạn không có quyền thực hiện thao tác này.",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(status_code=403, code=code, message=message, details=details)


class NotFoundError(AppError):
    def __init__(
        self,
        code: str = "NOT_FOUND",
        message: str = "Không tìm thấy tài nguyên.",
    ) -> None:
        super().__init__(status_code=404, code=code, message=message)


class ConflictError(AppError):
    def __init__(self, code: str = "CONFLICT", message: str = "Xung đột dữ liệu.") -> None:
        super().__init__(status_code=409, code=code, message=message)


class RateLimitedError(AppError):
    def __init__(
        self,
        message: str = "Bạn thao tác quá nhanh, vui lòng thử lại sau.",
        retry_after_seconds: int = 60,
    ) -> None:
        super().__init__(
            status_code=429,
            code="RATE_LIMITED",
            message=message,
            details={"retry_after_seconds": retry_after_seconds},
        )


class AccountLockedError(AppError):
    def __init__(
        self,
        message: str = "Tài khoản tạm thời bị khóa do nhập sai mật khẩu quá nhiều lần.",
        locked_until: str | None = None,
    ) -> None:
        super().__init__(
            status_code=423,
            code="ACCOUNT_LOCKED",
            message=message,
            details={"locked_until": locked_until} if locked_until else None,
        )
