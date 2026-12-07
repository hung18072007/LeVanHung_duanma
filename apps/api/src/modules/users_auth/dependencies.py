import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.auth_crypto import decode_access_token
from core_shared.database import get_db_session
from core_shared.exceptions import ForbiddenError, UnauthorizedError
from modules.trust_safety.policies import expire_due_enforcements
from modules.users_auth.models import AuthSession, User

_bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True, slots=True)
class AuthenticatedUser:
    id: uuid.UUID
    username: str
    email: str
    role: str
    status: str
    session_id: uuid.UUID | None = None


async def _load_active_user(
    session: AsyncSession,
    user_id: uuid.UUID,
    session_id: uuid.UUID | None = None,
) -> AuthenticatedUser:
    stmt = select(User).where(User.id == user_id, User.deleted_at.is_(None))
    user = (await session.execute(stmt)).scalar_one_or_none()
    if user is None:
        raise UnauthorizedError(code="USER_NOT_FOUND", message="Tài khoản không tồn tại.")
    if user.status == "BANNED":
        raise ForbiddenError(code="ACCOUNT_BANNED", message="Tài khoản đã bị khóa vĩnh viễn.")
    if user.status == "SUSPENDED":
        if user.suspended_until is not None:
            sup_until = (
                user.suspended_until
                if user.suspended_until.tzinfo is not None
                else user.suspended_until.replace(tzinfo=UTC)
            )
            if sup_until <= datetime.now(UTC):
                await expire_due_enforcements(session, user_id=user.id)
                await session.commit()
                await session.refresh(user)
        if user.status == "SUSPENDED":
            raise ForbiddenError(code="ACCOUNT_SUSPENDED", message="Tài khoản đang bị tạm khóa.")
    if user.status not in ("ACTIVE", "PENDING_VERIFY"):
        raise UnauthorizedError(code="ACCOUNT_INACTIVE", message="Tài khoản chưa sẵn sàng.")
    if session_id is not None:
        sess_row = (
            await session.execute(
                select(AuthSession).where(
                    AuthSession.id == session_id,
                    AuthSession.user_id == user.id,
                )
            )
        ).scalar_one_or_none()
        now = datetime.now(UTC)
        exp = (
            (
                sess_row.expires_at
                if sess_row.expires_at.tzinfo is not None
                else sess_row.expires_at.replace(tzinfo=UTC)
            )
            if sess_row is not None
            else None
        )
        if sess_row is None or sess_row.revoked_at is not None or (exp is not None and exp <= now):
            raise UnauthorizedError(
                code="SESSION_REVOKED",
                message="Phiên đăng nhập đã bị thu hồi hoặc hết hạn.",
            )
    return AuthenticatedUser(
        id=user.id,
        username=user.username,
        email=user.email,
        role=user.role,
        status=user.status,
        session_id=session_id,
    )


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    session: AsyncSession = Depends(get_db_session),
) -> AuthenticatedUser:
    if credentials is None or not credentials.credentials:
        raise UnauthorizedError()
    claims = decode_access_token(credentials.credentials)
    user = await _load_active_user(session, claims.user_id, session_id=claims.session_id)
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
        user = await _load_active_user(session, claims.user_id, session_id=claims.session_id)
        return user if user.status == "ACTIVE" else None
    except Exception:
        return None


ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "USER": frozenset(
        {
            "post:create",
            "post:edit_own",
            "post:delete_own",
            "comment:create",
            "comment:delete_own",
            "message:send",
            "ai:use",
            "profile:edit_own",
            "session:manage_own",
        }
    ),
    "CREATOR": frozenset(
        {
            "post:create",
            "post:edit_own",
            "post:delete_own",
            "comment:create",
            "comment:delete_own",
            "message:send",
            "ai:use",
            "profile:edit_own",
            "session:manage_own",
            "creator:monetize",
            "creator:analytics",
        }
    ),
    "MODERATOR": frozenset(
        {
            "post:create",
            "post:edit_own",
            "post:delete_own",
            "comment:create",
            "comment:delete_own",
            "message:send",
            "ai:use",
            "profile:edit_own",
            "session:manage_own",
            "admin:overview",
            "moderation:review",
            "moderation:suspend_user",
            "moderation:delete_content",
        }
    ),
    "ADMIN": frozenset(
        {
            "post:create",
            "post:edit_own",
            "post:delete_own",
            "comment:create",
            "comment:delete_own",
            "message:send",
            "ai:use",
            "profile:edit_own",
            "session:manage_own",
            "creator:monetize",
            "creator:analytics",
            "admin:overview",
            "moderation:review",
            "moderation:suspend_user",
            "moderation:delete_content",
            "admin:users_manage",
            "admin:config_manage",
            "admin:audit_read",
            "admin:payout_manage",
            "admin:ai_manage",
        }
    ),
    "SUPER_ADMIN": frozenset({"*"}),
}


def normalize_role(role: str) -> str:
    return role.strip().upper()


def get_role_permissions(role: str) -> frozenset[str]:
    return ROLE_PERMISSIONS.get(normalize_role(role), frozenset())


def has_permission(role: str, permission: str) -> bool:
    perms = get_role_permissions(role)
    return "*" in perms or permission in perms


def require_roles(*allowed_roles: str):
    normalized_allowed = {normalize_role(r) for r in allowed_roles}

    async def _guard(
        current_user: AuthenticatedUser = Depends(get_current_user),
    ) -> AuthenticatedUser:
        if normalize_role(current_user.role) not in normalized_allowed:
            raise ForbiddenError(
                code="INSUFFICIENT_ROLE",
                message="Bạn không có quyền truy cập khu vực quản trị.",
            )
        return current_user

    return _guard


def require_permission(*required_permissions: str):
    async def _guard(
        current_user: AuthenticatedUser = Depends(get_current_user),
    ) -> AuthenticatedUser:
        for perm in required_permissions:
            if not has_permission(current_user.role, perm):
                raise ForbiddenError(
                    code="INSUFFICIENT_PERMISSION",
                    message=f"Thiếu quyền thực hiện thao tác: {perm}",
                )
        return current_user

    return _guard
