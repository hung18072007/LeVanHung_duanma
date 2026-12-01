import uuid
from dataclasses import dataclass

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.auth_crypto import decode_access_token
from core_shared.database import get_db_session
from core_shared.exceptions import ForbiddenError, UnauthorizedError
from modules.users_auth.models import User

_bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True, slots=True)
class AuthenticatedUser:
    id: uuid.UUID
    username: str
    email: str
    role: str
    status: str


async def _load_active_user(session: AsyncSession, user_id: uuid.UUID) -> AuthenticatedUser:
    stmt = select(User).where(User.id == user_id, User.deleted_at.is_(None))
    user = (await session.execute(stmt)).scalar_one_or_none()
    if user is None:
        raise UnauthorizedError(code="USER_NOT_FOUND", message="Tài khoản không tồn tại.")
    if user.status == "BANNED":
        raise ForbiddenError(code="ACCOUNT_BANNED", message="Tài khoản đã bị khóa vĩnh viễn.")
    if user.status == "SUSPENDED":
        raise ForbiddenError(code="ACCOUNT_SUSPENDED", message="Tài khoản đang bị tạm khóa.")
    if user.status not in ("ACTIVE", "PENDING_VERIFY"):
        raise UnauthorizedError(code="ACCOUNT_INACTIVE", message="Tài khoản chưa sẵn sàng.")
    return AuthenticatedUser(
        id=user.id,
        username=user.username,
        email=user.email,
        role=user.role,
        status=user.status,
    )


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    session: AsyncSession = Depends(get_db_session),
) -> AuthenticatedUser:
    if credentials is None or not credentials.credentials:
        raise UnauthorizedError()
    claims = decode_access_token(credentials.credentials)
    user = await _load_active_user(session, claims.user_id)
    if user.status != "ACTIVE":
        raise ForbiddenError(
            code="EMAIL_NOT_VERIFIED",
            message="Vui lòng xác thực email trước khi sử dụng tính năng này.",
        )
    return user


async def get_optional_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    session: AsyncSession = Depends(get_db_session),
) -> AuthenticatedUser | None:
    if credentials is None or not credentials.credentials:
        return None
    try:
        claims = decode_access_token(credentials.credentials)
        user = await _load_active_user(session, claims.user_id)
        return user if user.status == "ACTIVE" else None
    except Exception:
        return None


def require_roles(*allowed_roles: str):
    async def _guard(
        current_user: AuthenticatedUser = Depends(get_current_user),
    ) -> AuthenticatedUser:
        if current_user.role not in allowed_roles:
            raise ForbiddenError(
                code="INSUFFICIENT_ROLE",
                message="Bạn không có quyền truy cập khu vực quản trị.",
            )
        return current_user

    return _guard
