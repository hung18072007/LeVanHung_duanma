import base64
import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode

import httpx
import jwt
from sqlalchemy import and_, delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.auth_crypto import (
    create_access_token,
    generate_otp_code,
    generate_secure_token,
    hash_password,
    sha256_hex,
    verify_password,
)
from core_shared.config import get_settings
from core_shared.database import generate_uuid7
from core_shared.email_sender import OutboundEmail, email_sender
from core_shared.event_bus import DomainEvent, event_bus
from core_shared.exceptions import (
    AccountLockedError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    UnauthorizedError,
    ValidationAppError,
)
from core_shared.logging import request_id_ctx
from core_shared.models import AuditLog
from modules.media_pipeline.facade import MediaFacade
from modules.privacy_security.crypto import (
    decrypt_totp_secret,
    summarize_device,
    verify_totp_code,
)
from modules.privacy_security.models import (
    AccountSecurityEvent,
    MfaRecoveryCode,
    MfaSetting,
    PrivacyAuditLog,
)
from modules.users_auth.dependencies import get_role_permissions
from modules.users_auth.facade import UsersFacade
from modules.users_auth.models import (
    AuthSession,
    OAuthAccount,
    User,
    UserBlock,
    UserFollow,
    UserPrivacySetting,
    UserProfile,
    VerificationToken,
)
from modules.users_auth.schemas import (
    AuthSessionOut,
    AuthTokenOut,
    ChangePasswordRequest,
    DeleteAccountRequest,
    FollowActionOut,
    FollowRequestItemOut,
    FollowStatusOut,
    GoogleOAuthUrlOut,
    LoginRequest,
    PrivacySettingsOut,
    RegisterRequest,
    RegisterResponse,
    ResetPasswordRequest,
    SecurityOverviewOut,
    UpdatePrivacySettingsRequest,
    UpdateProfileRequest,
    UserProfileOut,
    UserSummaryOut,
    VerifyEmailRequest,
)


def _as_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def _summarize_device(user_agent: str | None) -> str | None:
    if not user_agent:
        return None
    ua = user_agent.lower()
    os_name = "Unknown OS"
    if "windows" in ua:
        os_name = "Windows"
    elif "iphone" in ua or "ipad" in ua or "ios" in ua:
        os_name = "iOS"
    elif "android" in ua:
        os_name = "Android"
    elif "mac os" in ua or "macintosh" in ua:
        os_name = "macOS"
    elif "linux" in ua:
        os_name = "Linux"

    browser = "Client"
    if "edg/" in ua:
        browser = "Edge"
    elif "chrome/" in ua and "chromium" not in ua:
        browser = "Chrome"
    elif "firefox/" in ua:
        browser = "Firefox"
    elif "safari/" in ua and "chrome/" not in ua:
        browser = "Safari"
    elif "python" in ua or "httpx" in ua or "curl" in ua:
        browser = "API Client"
    return f"{os_name} · {browser}"[:255]


class UsersAuthService:
    """Service nghiệp vụ cho Đăng ký, Đăng nhập, OAuth, Hồ sơ, Follow, Block & Privacy."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._facade = UsersFacade(session)

    def _record_audit(
        self,
        *,
        actor_id: uuid.UUID | None,
        action: str,
        target_type: str,
        target_id: str,
        diff_json: dict[str, object] | None = None,
        reason: str | None = None,
        ip_address: str | None = None,
    ) -> None:
        self._session.add(
            AuditLog(
                id=generate_uuid7(),
                actor_id=actor_id,
                action=action,
                target_type=target_type,
                target_id=target_id,
                diff_json=diff_json or {},
                reason=reason,
                ip_address=ip_address,
            )
        )

    def _record_security_event(
        self,
        *,
        user_id: uuid.UUID,
        event_type: str,
        severity: str = "INFO",
        outcome: str = "SUCCESS",
        device_info: str | None = None,
        ip_address: str | None = None,
        metadata: dict[str, object] | None = None,
    ) -> None:
        self._session.add(
            AccountSecurityEvent(
                id=generate_uuid7(),
                user_id=user_id,
                event_type=event_type,
                severity=severity,
                outcome=outcome,
                device_summary=summarize_device(device_info),
                ip_address=ip_address,
                metadata_json=metadata or {},
            )
        )
        self._session.add(
            PrivacyAuditLog(
                id=generate_uuid7(),
                actor_id=user_id,
                target_id=str(user_id),
                action=event_type,
                outcome=outcome,
                request_id=request_id_ctx.get(),
                ip_address=ip_address,
                metadata_json=metadata or {},
            )
        )

    async def _verify_mfa_code_for_user(self, user_id: uuid.UUID, raw_code: str) -> bool:
        mfa_row = (
            await self._session.execute(select(MfaSetting).where(MfaSetting.user_id == user_id))
        ).scalar_one_or_none()
        if mfa_row is None or not mfa_row.is_enabled or not mfa_row.totp_secret_encrypted:
            return True
        secret = decrypt_totp_secret(mfa_row.totp_secret_encrypted)
        now = datetime.now(UTC)
        if secret and verify_totp_code(secret, raw_code):
            mfa_row.last_verified_at = now
            return True
        # Thử mã khôi phục dùng 1 lần (chuẩn hóa bỏ dấu gạch/khoảng trắng)
        clean = raw_code.strip().upper().replace(" ", "")
        candidates = (
            (
                await self._session.execute(
                    select(MfaRecoveryCode).where(
                        MfaRecoveryCode.user_id == user_id,
                        MfaRecoveryCode.used_at.is_(None),
                    )
                )
            )
            .scalars()
            .all()
        )
        code_hash = sha256_hex(clean)
        for rec in candidates:
            if secrets.compare_digest(rec.code_hash, code_hash):
                rec.used_at = now
                mfa_row.last_verified_at = now
                return True
        return False

    @staticmethod
    def _to_user_summary(user: User, profile: UserProfile) -> UserSummaryOut:
        return UserSummaryOut(
            id=user.id,
            username=user.username,
            display_name=profile.display_name,
            avatar_url=profile.avatar_url,
            is_verified=profile.is_verified,
            role=user.role,
        )

    async def _issue_session_tokens(
        self,
        *,
        user: User,
        profile: UserProfile,
        device_info: str | None = None,
        ip_address: str | None = None,
        family_id: uuid.UUID | None = None,
        remember_me: bool = True,
        mfa_verified: bool = True,
    ) -> AuthTokenOut:
        settings = get_settings()
        session_id = generate_uuid7()
        access_token, expires_in = create_access_token(
            user_id=user.id, role=user.role, session_id=session_id
        )
        raw_refresh = generate_secure_token(32)
        refresh_hash = sha256_hex(raw_refresh)
        now = datetime.now(UTC)
        expire_days = settings.refresh_token_expire_days if remember_me else 7
        label = summarize_device(device_info)

        # Kiểm tra đăng nhập thiết bị mới (chỉ ghi event khi đã login trước đó & tạo phiên mới)
        if family_id is None:
            prior_same = (
                await self._session.execute(
                    select(AuthSession.id)
                    .where(
                        AuthSession.user_id == user.id,
                        AuthSession.device_label == label,
                    )
                    .limit(1)
                )
            ).scalar_one_or_none()
            is_new_device = user.last_login_at is not None and prior_same is None
            self._record_security_event(
                user_id=user.id,
                event_type="NEW_DEVICE_LOGIN" if is_new_device else "LOGIN",
                severity="WARNING" if is_new_device else "INFO",
                device_info=device_info,
                ip_address=ip_address,
                metadata={"device_label": label},
            )

        session_row = AuthSession(
            id=session_id,
            user_id=user.id,
            refresh_token_hash=refresh_hash,
            token_family_id=family_id or generate_uuid7(),
            device_info=_summarize_device(device_info),
            device_label=label,
            user_agent=device_info[:512] if device_info else None,
            ip_address=ip_address,
            mfa_verified=mfa_verified,
            last_used_at=now,
            expires_at=now + timedelta(days=expire_days),
        )
        self._session.add(session_row)
        user.last_login_at = now
        await self._session.commit()

        return AuthTokenOut(
            access_token=access_token,
            expires_in=expires_in,
            refresh_token=raw_refresh,
            user=self._to_user_summary(user, profile),
        )

    async def _create_verification_token(
        self, user_id: uuid.UUID, purpose: str, raw_code: str
    ) -> None:
        # Vô hiệu hóa token cũ cùng mục đích trước khi tạo mới
        existing = (
            (
                await self._session.execute(
                    select(VerificationToken).where(
                        VerificationToken.user_id == user_id,
                        VerificationToken.purpose == purpose,
                        VerificationToken.consumed_at.is_(None),
                    )
                )
            )
            .scalars()
            .all()
        )
        now = datetime.now(UTC)
        for item in existing:
            item.consumed_at = now

        row = VerificationToken(
            id=generate_uuid7(),
            user_id=user_id,
            purpose=purpose,
            token_hash=sha256_hex(f"{purpose}:{raw_code}"),
            expires_at=now + timedelta(minutes=15),
        )
        self._session.add(row)

    async def register(self, payload: RegisterRequest) -> RegisterResponse:
        existing_email = (
            await self._session.execute(select(User).where(User.email == payload.email))
        ).scalar_one_or_none()
        if existing_email is not None:
            raise ConflictError(code="EMAIL_ALREADY_EXISTS", message="Email đã được đăng ký.")

        existing_username = (
            await self._session.execute(select(User).where(User.username == payload.username))
        ).scalar_one_or_none()
        if existing_username is not None:
            raise ConflictError(code="USERNAME_TAKEN", message="Username này đã có người sử dụng.")

        now = datetime.now(UTC)
        user = User(
            id=generate_uuid7(),
            email=payload.email,
            username=payload.username,
            full_name=(
                payload.full_name.strip() if payload.full_name else payload.display_name.strip()
            ),
            password_hash=hash_password(payload.password),
            role="USER",
            status="PENDING_VERIFY",
            accepted_terms_at=now,
        )
        profile = UserProfile(user_id=user.id, display_name=payload.display_name.strip())
        privacy = UserPrivacySetting(user_id=user.id)

        self._session.add_all([user, profile, privacy])
        otp = generate_otp_code(6)
        await self._create_verification_token(user.id, "EMAIL_VERIFY", otp)
        self._record_audit(
            actor_id=user.id,
            action="USER_REGISTERED",
            target_type="USER",
            target_id=str(user.id),
            diff_json={"username": user.username},
        )
        await self._session.commit()

        await email_sender.send(
            OutboundEmail(
                to_email=user.email,
                subject="[VYRO] Mã xác thực tài khoản",
                body_text=f"Mã xác thực của bạn là {otp} (hết hạn sau 15 phút).",
                code=otp,
            )
        )
        await event_bus.publish(
            DomainEvent(event_name="user.registered", payload={"user_id": str(user.id)})
        )
        return RegisterResponse(
            user_id=user.id,
            email=user.email,
            username=user.username,
            status=user.status,
            verification_sent=True,
            dev_otp_preview=otp if get_settings().app_env == "development" else None,
        )

    async def resend_verification(self, email_or_username: str) -> tuple[str | None, str | None]:
        ident = email_or_username.strip().lower().lstrip("@")
        user = (
            await self._session.execute(
                select(User).where(
                    or_(User.email == ident, User.username == ident),
                    User.deleted_at.is_(None),
                )
            )
        ).scalar_one_or_none()
        if user is None or user.status != "PENDING_VERIFY":
            return None, None
        otp = generate_otp_code(6)
        await self._create_verification_token(user.id, "EMAIL_VERIFY", otp)
        await self._session.commit()
        await email_sender.send(
            OutboundEmail(
                to_email=user.email,
                subject="[VYRO] Gửi lại mã xác thực",
                body_text=f"Mã xác thực mới của bạn là {otp} (hết hạn sau 15 phút).",
                code=otp,
            )
        )
        dev_otp = otp if get_settings().app_env == "development" else None
        return user.email, dev_otp

    async def verify_email(
        self,
        payload: VerifyEmailRequest,
        *,
        device_info: str | None = None,
        ip_address: str | None = None,
    ) -> AuthTokenOut:
        user = (
            await self._session.execute(
                select(User).where(User.email == payload.email, User.deleted_at.is_(None))
            )
        ).scalar_one_or_none()
        if user is None:
            raise ValidationAppError(
                code="TOKEN_INVALID_OR_EXPIRED",
                message="Mã xác thực không đúng hoặc đã hết hạn.",
            )

        token_hash = sha256_hex(f"EMAIL_VERIFY:{payload.token.strip()}")
        verif = (
            await self._session.execute(
                select(VerificationToken).where(
                    VerificationToken.user_id == user.id,
                    VerificationToken.purpose == "EMAIL_VERIFY",
                    VerificationToken.token_hash == token_hash,
                    VerificationToken.consumed_at.is_(None),
                )
            )
        ).scalar_one_or_none()
        now = datetime.now(UTC)
        if verif is None or _as_utc(verif.expires_at) < now:
            raise ValidationAppError(
                code="TOKEN_INVALID_OR_EXPIRED",
                message="Mã xác thực không đúng hoặc đã hết hạn.",
            )

        verif.consumed_at = now
        user.email_verified_at = now
        user.status = "ACTIVE"
        self._record_audit(
            actor_id=user.id,
            action="EMAIL_VERIFIED",
            target_type="USER",
            target_id=str(user.id),
            ip_address=ip_address,
        )
        profile = (
            await self._session.execute(select(UserProfile).where(UserProfile.user_id == user.id))
        ).scalar_one()
        return await self._issue_session_tokens(
            user=user,
            profile=profile,
            device_info=device_info,
            ip_address=ip_address,
        )

    async def login(
        self,
        payload: LoginRequest,
        *,
        device_info: str | None = None,
        ip_address: str | None = None,
    ) -> AuthTokenOut:
        settings = get_settings()
        now = datetime.now(UTC)
        ident = payload.identifier.strip().lower().lstrip("@")
        user = (
            await self._session.execute(
                select(User).where(
                    or_(User.email == ident, User.username == ident),
                    User.deleted_at.is_(None),
                )
            )
        ).scalar_one_or_none()

        if user is not None and user.locked_until is not None and _as_utc(user.locked_until) > now:
            until_iso = _as_utc(user.locked_until).isoformat()
            raise AccountLockedError(
                message=(
                    "Tài khoản tạm thời bị khóa do nhập sai mật khẩu quá nhiều lần. "
                    "Vui lòng thử lại sau."
                ),
                locked_until=until_iso,
            )

        if user is None or user.password_hash is None:
            raise UnauthorizedError(
                code="INVALID_CREDENTIALS",
                message="Email/username hoặc mật khẩu không chính xác.",
            )

        if not verify_password(payload.password, user.password_hash):
            user.failed_login_attempts += 1
            if user.failed_login_attempts >= settings.auth_max_failed_attempts:
                lock_until = now + timedelta(minutes=settings.auth_lockout_minutes)
                user.locked_until = lock_until
                self._record_audit(
                    actor_id=user.id,
                    action="ACCOUNT_LOCKED",
                    target_type="USER",
                    target_id=str(user.id),
                    diff_json={"failed_attempts": user.failed_login_attempts},
                    ip_address=ip_address,
                )
                await self._session.commit()
                raise AccountLockedError(
                    message=(
                        f"Tài khoản đã bị tạm khóa {settings.auth_lockout_minutes} phút "
                        "do nhập sai mật khẩu nhiều lần."
                    ),
                    locked_until=lock_until.isoformat(),
                )
            self._record_audit(
                actor_id=user.id,
                action="LOGIN_FAILED",
                target_type="USER",
                target_id=str(user.id),
                diff_json={"failed_attempts": user.failed_login_attempts},
                ip_address=ip_address,
            )
            await self._session.commit()
            raise UnauthorizedError(
                code="INVALID_CREDENTIALS",
                message="Email/username hoặc mật khẩu không chính xác.",
            )

        if user.status == "PENDING_VERIFY":
            raise ForbiddenError(
                code="EMAIL_NOT_VERIFIED",
                message="Tài khoản chưa xác thực email.",
            )
        if user.status == "BANNED":
            raise ForbiddenError(code="ACCOUNT_BANNED", message="Tài khoản đã bị khóa vĩnh viễn.")
        if user.status == "SUSPENDED":
            if user.suspended_until and _as_utc(user.suspended_until) <= now:
                user.status = "ACTIVE"
                user.suspended_until = None
            else:
                raise ForbiddenError(
                    code="ACCOUNT_SUSPENDED",
                    message="Tài khoản đang bị tạm khóa.",
                )
        if user.status == "DEACTIVATED":
            raise ForbiddenError(
                code="ACCOUNT_DEACTIVATED",
                message=(
                    "Tài khoản đang ở trạng thái tạm vô hiệu hóa. "
                    "Vui lòng kích hoạt lại để đăng nhập."
                ),
            )

        # Kiểm tra MFA nếu người dùng đã bật TOTP
        mfa_row = (
            await self._session.execute(select(MfaSetting).where(MfaSetting.user_id == user.id))
        ).scalar_one_or_none()
        if mfa_row is not None and mfa_row.is_enabled:
            if not payload.mfa_code:
                challenge = jwt.encode(
                    {
                        "sub": str(user.id),
                        "purpose": "mfa_challenge",
                        "remember_me": payload.remember_me,
                        "exp": int((now + timedelta(minutes=5)).timestamp()),
                    },
                    settings.jwt_secret_key,
                    algorithm=settings.jwt_algorithm,
                )
                raise ForbiddenError(
                    code="MFA_REQUIRED",
                    message="Tài khoản yêu cầu nhập mã xác thực 2 bước (MFA).",
                    details={"mfa_required": True, "challenge_token": challenge},
                )
            ok_mfa = await self._verify_mfa_code_for_user(user.id, payload.mfa_code)
            if not ok_mfa:
                self._record_security_event(
                    user_id=user.id,
                    event_type="MFA_CHALLENGE_FAILED",
                    severity="HIGH",
                    outcome="FAILED",
                    device_info=device_info,
                    ip_address=ip_address,
                )
                await self._session.commit()
                raise UnauthorizedError(
                    code="INVALID_MFA_CODE",
                    message="Mã xác thực 2 bước hoặc mã khôi phục không hợp lệ.",
                )

        user.failed_login_attempts = 0
        user.locked_until = None
        self._record_audit(
            actor_id=user.id,
            action="LOGIN_SUCCESS",
            target_type="USER",
            target_id=str(user.id),
            diff_json={"device": _summarize_device(device_info)},
            ip_address=ip_address,
        )

        profile = (
            await self._session.execute(select(UserProfile).where(UserProfile.user_id == user.id))
        ).scalar_one()
        return await self._issue_session_tokens(
            user=user,
            profile=profile,
            device_info=device_info,
            ip_address=ip_address,
            remember_me=payload.remember_me,
        )

    async def refresh(
        self,
        raw_refresh_token: str,
        *,
        device_info: str | None = None,
        ip_address: str | None = None,
    ) -> AuthTokenOut:
        token_hash = sha256_hex(raw_refresh_token)
        session_row = (
            await self._session.execute(
                select(AuthSession).where(AuthSession.refresh_token_hash == token_hash)
            )
        ).scalar_one_or_none()

        now = datetime.now(UTC)
        if session_row is None:
            raise UnauthorizedError(
                code="INVALID_REFRESH_TOKEN",
                message="Phiên làm việc không hợp lệ.",
            )

        # Token Reuse Detection: nếu token đã từng bị thu hồi mà bị gửi lại -> thu hồi cả family
        if session_row.revoked_at is not None:
            family_rows = (
                (
                    await self._session.execute(
                        select(AuthSession).where(
                            AuthSession.token_family_id == session_row.token_family_id,
                            AuthSession.revoked_at.is_(None),
                        )
                    )
                )
                .scalars()
                .all()
            )
            for row in family_rows:
                row.revoked_at = now
            self._record_audit(
                actor_id=session_row.user_id,
                action="TOKEN_REUSE_DETECTED",
                target_type="AUTH_SESSION",
                target_id=str(session_row.token_family_id),
                ip_address=ip_address,
            )
            await self._session.commit()
            raise UnauthorizedError(
                code="TOKEN_REUSE_DETECTED",
                message="Phát hiện tái sử dụng phiên bất thường, vui lòng đăng nhập lại.",
            )

        if _as_utc(session_row.expires_at) < now:
            raise UnauthorizedError(
                code="REFRESH_TOKEN_EXPIRED",
                message="Phiên đăng nhập đã hết hạn.",
            )

        user = (
            await self._session.execute(
                select(User).where(User.id == session_row.user_id, User.deleted_at.is_(None))
            )
        ).scalar_one_or_none()
        if user is None or user.status != "ACTIVE":
            raise UnauthorizedError(code="ACCOUNT_UNAVAILABLE", message="Tài khoản không khả dụng.")

        session_row.revoked_at = now
        session_row.last_used_at = now
        profile = (
            await self._session.execute(select(UserProfile).where(UserProfile.user_id == user.id))
        ).scalar_one()
        return await self._issue_session_tokens(
            user=user,
            profile=profile,
            device_info=device_info,
            ip_address=ip_address,
            family_id=session_row.token_family_id,
        )

    async def logout(
        self,
        *,
        user_id: uuid.UUID,
        raw_refresh_token: str | None,
        all_devices: bool,
        ip_address: str | None = None,
    ) -> None:
        now = datetime.now(UTC)
        if all_devices:
            rows = (
                (
                    await self._session.execute(
                        select(AuthSession).where(
                            AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None)
                        )
                    )
                )
                .scalars()
                .all()
            )
            for row in rows:
                row.revoked_at = now
            self._record_audit(
                actor_id=user_id,
                action="LOGOUT_ALL",
                target_type="USER",
                target_id=str(user_id),
                diff_json={"revoked_count": len(rows)},
                ip_address=ip_address,
            )
            await self._session.commit()
            return

        if raw_refresh_token:
            token_hash = sha256_hex(raw_refresh_token)
            sess_row = (
                await self._session.execute(
                    select(AuthSession).where(
                        AuthSession.user_id == user_id,
                        AuthSession.refresh_token_hash == token_hash,
                    )
                )
            ).scalar_one_or_none()
            if sess_row is not None and sess_row.revoked_at is None:
                sess_row.revoked_at = now
                self._record_audit(
                    actor_id=user_id,
                    action="LOGOUT",
                    target_type="AUTH_SESSION",
                    target_id=str(sess_row.id),
                    ip_address=ip_address,
                )
                await self._session.commit()

    async def change_password(
        self,
        user_id: uuid.UUID,
        payload: ChangePasswordRequest,
        *,
        ip_address: str | None = None,
    ) -> None:
        user = (
            await self._session.execute(
                select(User).where(User.id == user_id, User.deleted_at.is_(None))
            )
        ).scalar_one()
        if user.password_hash is not None and not verify_password(
            payload.current_password, user.password_hash
        ):
            raise UnauthorizedError(
                code="INVALID_CURRENT_PASSWORD",
                message="Mật khẩu hiện tại không chính xác.",
            )
        if payload.current_password == payload.new_password:
            raise ValidationAppError(
                code="SAME_PASSWORD",
                message="Mật khẩu mới không được trùng mật khẩu hiện tại.",
            )

        now = datetime.now(UTC)
        user.password_hash = hash_password(payload.new_password)
        user.failed_login_attempts = 0
        user.locked_until = None

        sessions = (
            (
                await self._session.execute(
                    select(AuthSession).where(
                        AuthSession.user_id == user.id, AuthSession.revoked_at.is_(None)
                    )
                )
            )
            .scalars()
            .all()
        )
        for sess in sessions:
            sess.revoked_at = now

        self._record_audit(
            actor_id=user.id,
            action="PASSWORD_CHANGED",
            target_type="USER",
            target_id=str(user.id),
            diff_json={"revoked_sessions": len(sessions)},
            ip_address=ip_address,
        )
        self._record_security_event(
            user_id=user.id,
            event_type="PASSWORD_CHANGED",
            severity="WARNING",
            ip_address=ip_address,
            metadata={"revoked_sessions": len(sessions)},
        )
        await self._session.commit()
        await event_bus.publish(
            DomainEvent(
                event_name="account.security_alert",
                payload={
                    "user_id": str(user.id),
                    "action": "PASSWORD_CHANGED",
                    "text": "Mật khẩu tài khoản VYRO của bạn vừa được thay đổi.",
                },
            )
        )

    async def list_sessions(
        self,
        user_id: uuid.UUID,
        *,
        current_refresh_token: str | None = None,
        current_session_id: uuid.UUID | None = None,
    ) -> list[AuthSessionOut]:
        now = datetime.now(UTC)
        current_hash = sha256_hex(current_refresh_token) if current_refresh_token else None
        rows = (
            (
                await self._session.execute(
                    select(AuthSession)
                    .where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
                    .order_by(AuthSession.created_at.desc())
                )
            )
            .scalars()
            .all()
        )
        result: list[AuthSessionOut] = []
        for row in rows:
            is_active = row.revoked_at is None and _as_utc(row.expires_at) > now
            if not is_active:
                continue
            is_curr = (current_session_id is not None and row.id == current_session_id) or (
                current_hash is not None and row.refresh_token_hash == current_hash
            )
            result.append(
                AuthSessionOut(
                    id=row.id,
                    device_info=row.device_info,
                    device_label=row.device_label or row.device_info,
                    user_agent=row.user_agent,
                    ip_address=row.ip_address,
                    mfa_verified=row.mfa_verified,
                    created_at=row.created_at,
                    last_used_at=row.last_used_at,
                    expires_at=row.expires_at,
                    is_current=is_curr,
                    is_active=True,
                )
            )
        return result

    async def revoke_session(
        self,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        *,
        ip_address: str | None = None,
    ) -> None:
        sess_row = (
            await self._session.execute(
                select(AuthSession).where(
                    AuthSession.id == session_id,
                    AuthSession.user_id == user_id,
                )
            )
        ).scalar_one_or_none()
        if sess_row is None:
            raise NotFoundError(
                code="SESSION_NOT_FOUND",
                message="Không tìm thấy phiên đăng nhập này.",
            )
        now = datetime.now(UTC)
        if sess_row.revoked_at is None:
            sess_row.revoked_at = now
            self._record_audit(
                actor_id=user_id,
                action="SESSION_REVOKED",
                target_type="AUTH_SESSION",
                target_id=str(sess_row.id),
                ip_address=ip_address,
            )
            self._record_security_event(
                user_id=user_id,
                event_type="SESSION_REVOKED",
                ip_address=ip_address,
                metadata={"revoked_session_id": str(sess_row.id)},
            )
            await self._session.commit()

    async def get_security_overview(self, user_id: uuid.UUID) -> SecurityOverviewOut:
        now = datetime.now(UTC)
        user = (await self._session.execute(select(User).where(User.id == user_id))).scalar_one()
        active_sessions = await self.list_sessions(user_id)
        mfa_row = (
            await self._session.execute(select(MfaSetting).where(MfaSetting.user_id == user_id))
        ).scalar_one_or_none()
        oauth_rows = (
            (
                await self._session.execute(
                    select(OAuthAccount.provider).where(OAuthAccount.user_id == user_id)
                )
            )
            .scalars()
            .all()
        )
        return SecurityOverviewOut(
            email=user.email,
            email_verified=user.email_verified_at is not None and user.status != "PENDING_VERIFY",
            has_password=user.password_hash is not None,
            mfa_enabled=bool(mfa_row is not None and mfa_row.is_enabled),
            role=user.role,
            permissions=sorted(get_role_permissions(user.role)),
            active_sessions_count=len([s for s in active_sessions if _as_utc(s.expires_at) > now]),
            oauth_providers=sorted(set(oauth_rows)),
            last_login_at=user.last_login_at,
        )

    async def forgot_password(self, email: str) -> None:
        user = (
            await self._session.execute(
                select(User).where(User.email == email, User.deleted_at.is_(None))
            )
        ).scalar_one_or_none()
        if user is None or user.status in ("BANNED", "DELETED"):
            return
        raw_token = generate_secure_token(24)
        await self._create_verification_token(user.id, "PASSWORD_RESET", raw_token)
        await self._session.commit()
        await email_sender.send(
            OutboundEmail(
                to_email=user.email,
                subject="[VYRO] Đặt lại mật khẩu",
                body_text=f"Mã đặt lại mật khẩu của bạn là: {raw_token} (hết hạn sau 15 phút).",
                code=raw_token,
            )
        )

    async def reset_password(self, payload: ResetPasswordRequest) -> None:
        token_hash = sha256_hex(f"PASSWORD_RESET:{payload.token.strip()}")
        verif = (
            await self._session.execute(
                select(VerificationToken).where(
                    VerificationToken.purpose == "PASSWORD_RESET",
                    VerificationToken.token_hash == token_hash,
                    VerificationToken.consumed_at.is_(None),
                )
            )
        ).scalar_one_or_none()
        now = datetime.now(UTC)
        if verif is None or _as_utc(verif.expires_at) < now:
            raise ValidationAppError(
                code="TOKEN_INVALID_OR_EXPIRED",
                message="Token đặt lại mật khẩu không hợp lệ hoặc đã hết hạn.",
            )

        user = (
            await self._session.execute(select(User).where(User.id == verif.user_id))
        ).scalar_one()
        user.password_hash = hash_password(payload.new_password)
        user.failed_login_attempts = 0
        user.locked_until = None
        verif.consumed_at = now

        # Thu hồi toàn bộ phiên cũ khi đổi mật khẩu
        sessions = (
            (
                await self._session.execute(
                    select(AuthSession).where(
                        AuthSession.user_id == user.id, AuthSession.revoked_at.is_(None)
                    )
                )
            )
            .scalars()
            .all()
        )
        for sess in sessions:
            sess.revoked_at = now
        self._record_audit(
            actor_id=user.id,
            action="PASSWORD_RESET",
            target_type="USER",
            target_id=str(user.id),
            diff_json={"revoked_sessions": len(sessions)},
        )
        await self._session.commit()
        await event_bus.publish(
            DomainEvent(
                event_name="account.security_alert",
                payload={
                    "user_id": str(user.id),
                    "action": "PASSWORD_RESET",
                    "text": "Mật khẩu tài khoản VYRO của bạn vừa được đặt lại.",
                },
            )
        )

    def build_google_oauth_url(self, code_challenge: str) -> GoogleOAuthUrlOut:
        settings = get_settings()
        if not settings.google_client_id:
            raise ValidationAppError(
                code="OAUTH_NOT_CONFIGURED",
                message="Google OAuth chưa được cấu hình trên máy chủ.",
            )
        # Dùng signed short-lived state JWT kèm purpose rõ ràng
        if not settings.google_redirect_uri.startswith(("http://", "https://")):
            raise ValidationAppError(
                code="INVALID_REDIRECT_URI",
                message="Redirect URI OAuth không hợp lệ.",
            )
        state = jwt.encode(
            {
                "purpose": "oauth_state",
                "nonce": secrets.token_hex(12),
                "exp": int((datetime.now(UTC) + timedelta(minutes=10)).timestamp()),
            },
            settings.jwt_secret_key,
            algorithm=settings.jwt_algorithm,
        )
        params = urlencode(
            {
                "client_id": settings.google_client_id,
                "redirect_uri": settings.google_redirect_uri,
                "response_type": "code",
                "scope": "openid email profile",
                "state": state,
                "code_challenge": code_challenge,
                "code_challenge_method": "S256",
                "access_type": "offline",
                "prompt": "select_account",
            }
        )
        return GoogleOAuthUrlOut(
            auth_url=f"https://accounts.google.com/o/oauth2/v2/auth?{params}",
            state=state,
        )

    async def google_oauth_callback(
        self,
        *,
        code: str,
        state: str,
        code_verifier: str,
        device_info: str | None = None,
        ip_address: str | None = None,
    ) -> AuthTokenOut:
        settings = get_settings()
        if not settings.google_client_id or not settings.google_client_secret:
            raise ValidationAppError(
                code="OAUTH_NOT_CONFIGURED",
                message="Google OAuth chưa được cấu hình.",
            )
        try:
            state_claims = jwt.decode(
                state, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm]
            )
            if state_claims.get("purpose") != "oauth_state":
                raise ValueError("Invalid OAuth state purpose")
        except (jwt.PyJWTError, ValueError) as exc:
            raise ValidationAppError(
                code="INVALID_OAUTH_STATE",
                message="Trạng thái OAuth không hợp lệ hoặc đã hết hạn.",
            ) from exc

        async with httpx.AsyncClient(timeout=15.0) as client:
            token_resp = await client.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "client_id": settings.google_client_id,
                    "client_secret": settings.google_client_secret,
                    "code": code,
                    "code_verifier": code_verifier,
                    "grant_type": "authorization_code",
                    "redirect_uri": settings.google_redirect_uri,
                },
            )
            if token_resp.status_code != 200:
                raise UnauthorizedError(
                    code="OAUTH_EXCHANGE_FAILED",
                    message="Không thể trao đổi mã đăng nhập Google.",
                )
            token_data = token_resp.json()
            access_tok = token_data.get("access_token")
            userinfo_resp = await client.get(
                "https://www.googleapis.com/oauth2/v3/userinfo",
                headers={"Authorization": f"Bearer {access_tok}"},
            )
            if userinfo_resp.status_code != 200:
                raise UnauthorizedError(
                    code="OAUTH_USERINFO_FAILED",
                    message="Không thể lấy thông tin tài khoản Google.",
                )
            info = userinfo_resp.json()

        if not info.get("email_verified") or not info.get("email"):
            raise UnauthorizedError(
                code="OAUTH_EMAIL_UNVERIFIED",
                message="Tài khoản Google chưa xác thực email.",
            )

        provider_sub = str(info["sub"])
        email = str(info["email"]).strip().lower()
        display_name = str(info.get("name") or email.split("@")[0])[:60]

        oauth_link = (
            await self._session.execute(
                select(OAuthAccount).where(
                    OAuthAccount.provider == "google",
                    OAuthAccount.provider_user_id == provider_sub,
                )
            )
        ).scalar_one_or_none()

        if oauth_link is not None:
            user = (
                await self._session.execute(select(User).where(User.id == oauth_link.user_id))
            ).scalar_one()
        else:
            existing_user = (
                await self._session.execute(
                    select(User).where(User.email == email, User.deleted_at.is_(None))
                )
            ).scalar_one_or_none()
            if existing_user is None:
                base_handle = (
                    "".join(ch for ch in email.split("@")[0] if ch.isalnum() or ch in "_.")[:20]
                    or "vyro"
                )
                candidate = base_handle if len(base_handle) >= 3 else f"u_{base_handle}"
                while (
                    await self._session.execute(select(User.id).where(User.username == candidate))
                ).scalar_one_or_none() is not None:
                    candidate = f"{base_handle[:22]}_{secrets.token_hex(2)}"

                user = User(
                    id=generate_uuid7(),
                    email=email,
                    email_verified_at=datetime.now(UTC),
                    username=candidate,
                    password_hash=None,
                    role="USER",
                    status="ACTIVE",
                )
                profile = UserProfile(
                    user_id=user.id,
                    display_name=display_name,
                    avatar_url=info.get("picture"),
                )
                privacy = UserPrivacySetting(user_id=user.id)
                self._session.add_all([user, profile, privacy])
            else:
                user = existing_user
            self._session.add(
                OAuthAccount(
                    id=generate_uuid7(),
                    user_id=user.id,
                    provider="google",
                    provider_user_id=provider_sub,
                    provider_email=email,
                )
            )
            await self._session.flush()

        if user.status == "BANNED":
            raise ForbiddenError(code="ACCOUNT_BANNED", message="Tài khoản đã bị khóa vĩnh viễn.")
        self._record_audit(
            actor_id=user.id,
            action="OAUTH_LOGIN",
            target_type="USER",
            target_id=str(user.id),
            diff_json={"provider": "google"},
            ip_address=ip_address,
        )
        profile = (
            await self._session.execute(select(UserProfile).where(UserProfile.user_id == user.id))
        ).scalar_one()
        return await self._issue_session_tokens(
            user=user,
            profile=profile,
            device_info=device_info,
            ip_address=ip_address,
        )

    async def get_profile(self, username: str, viewer_id: uuid.UUID | None) -> UserProfileOut:
        clean_username = username.strip().lower().lstrip("@")
        row = (
            await self._session.execute(
                select(User, UserProfile, UserPrivacySetting)
                .join(UserProfile, User.id == UserProfile.user_id)
                .join(UserPrivacySetting, User.id == UserPrivacySetting.user_id)
                .where(User.username == clean_username, User.deleted_at.is_(None))
            )
        ).one_or_none()
        if row is None:
            raise NotFoundError(code="USER_NOT_FOUND", message="Không tìm thấy người dùng.")

        user, profile, privacy = row
        if user.status in ("BANNED", "DEACTIVATED", "DELETED") and viewer_id != user.id:
            raise NotFoundError(code="USER_NOT_FOUND", message="Không tìm thấy người dùng.")

        is_blocked = await self._facade.is_blocked_pair(viewer_id, user.id)
        if is_blocked:
            raise ForbiddenError(code="USER_BLOCKED", message="Bạn không thể xem hồ sơ này.")

        following_status: str = "NONE"
        is_followed_by = False
        is_muted, is_restricted = await self._facade.get_safety_flags(viewer_id, user.id)
        if viewer_id is not None and viewer_id != user.id:
            f_row = (
                await self._session.execute(
                    select(UserFollow.status).where(
                        UserFollow.follower_id == viewer_id,
                        UserFollow.following_id == user.id,
                    )
                )
            ).scalar_one_or_none()
            if f_row is not None:
                following_status = f_row
            is_followed_by = await self._facade.is_following(user.id, viewer_id)
            if viewer_id != user.id and not is_blocked:
                from modules.analytics.ingestion import AnalyticsIngestionService

                bucket_5m = int(datetime.now(UTC).timestamp()) // 300
                await AnalyticsIngestionService(self._session).record_internal_event(
                    event_type="PROFILE_VISIT",
                    user_id=viewer_id,
                    creator_id=user.id,
                    surface="PROFILE",
                    dedup_key=f"pvisit:{viewer_id}:{user.id}:{bucket_5m}",
                )
                await self._session.commit()

        return UserProfileOut(
            id=user.id,
            username=user.username,
            full_name=user.full_name,
            display_name=profile.display_name,
            bio=profile.bio,
            creator_category=profile.creator_category,
            website_url=profile.website_url,
            avatar_url=profile.avatar_url,
            cover_url=profile.cover_url,
            is_verified=profile.is_verified,
            is_private_account=privacy.is_private_account,
            followers_count=profile.followers_count,
            following_count=profile.following_count,
            posts_count=profile.posts_count,
            likes_received_count=profile.likes_received_count,
            following_status=following_status,  # type: ignore[arg-type]
            is_followed_by=is_followed_by,
            is_blocked=is_blocked,
            is_muted=is_muted,
            is_restricted=is_restricted,
            is_own_profile=(viewer_id == user.id),
        )

    async def update_profile(
        self, user_id: uuid.UUID, payload: UpdateProfileRequest
    ) -> UserProfileOut:
        user = (await self._session.execute(select(User).where(User.id == user_id))).scalar_one()
        profile = (
            await self._session.execute(select(UserProfile).where(UserProfile.user_id == user_id))
        ).scalar_one()
        media_facade = MediaFacade(self._session)

        if payload.full_name is not None:
            user.full_name = payload.full_name.strip() or None
        if payload.display_name is not None:
            profile.display_name = payload.display_name.strip()
        if payload.bio is not None:
            profile.bio = payload.bio.strip()
        if payload.creator_category is not None or "creator_category" in payload.model_fields_set:
            profile.creator_category = (
                payload.creator_category.strip() if payload.creator_category else None
            )
        if payload.website_url is not None or "website_url" in payload.model_fields_set:
            profile.website_url = payload.website_url

        if payload.avatar_media_id is not None:
            media = await media_facade.require_owned_ready_media(
                owner_id=user_id,
                media_id=payload.avatar_media_id,
                allowed_kinds=("AVATAR", "IMAGE"),
            )
            profile.avatar_media_id = media.id
            profile.avatar_url = media.public_url or media.thumbnail_url

        if payload.cover_media_id is not None:
            media = await media_facade.require_owned_ready_media(
                owner_id=user_id,
                media_id=payload.cover_media_id,
                allowed_kinds=("COVER", "IMAGE"),
            )
            profile.cover_media_id = media.id
            profile.cover_url = media.public_url or media.thumbnail_url

        await self._session.commit()
        from modules.discovery_search.cache import search_cache

        await search_cache.invalidate_prefixes("search:", "suggest:")
        return await self.get_profile(user.username, user.id)

    async def follow_user(self, follower_id: uuid.UUID, target_id: uuid.UUID) -> FollowActionOut:
        if follower_id == target_id:
            raise ValidationAppError(
                code="CANNOT_FOLLOW_SELF",
                message="Bạn không thể tự theo dõi chính mình.",
            )
        if await self._facade.is_blocked_pair(follower_id, target_id):
            raise ForbiddenError(
                code="BLOCKED_RELATION",
                message="Không thể theo dõi do có quan hệ chặn.",
            )

        target_row = (
            await self._session.execute(
                select(User, UserProfile, UserPrivacySetting)
                .join(UserProfile, User.id == UserProfile.user_id)
                .join(UserPrivacySetting, User.id == UserPrivacySetting.user_id)
                .where(User.id == target_id, User.deleted_at.is_(None), User.status == "ACTIVE")
            )
        ).one_or_none()
        if target_row is None:
            raise NotFoundError(code="USER_NOT_FOUND", message="Không tìm thấy người dùng.")

        _, target_profile, target_privacy = target_row
        existing = (
            await self._session.execute(
                select(UserFollow).where(
                    UserFollow.follower_id == follower_id,
                    UserFollow.following_id == target_id,
                )
            )
        ).scalar_one_or_none()

        if existing is not None:
            return FollowActionOut(
                following_status=existing.status,  # type: ignore[arg-type]
                followers_count=target_profile.followers_count,
            )

        if target_privacy.who_can_follow in ("NO_ONE", "NOBODY"):
            raise ForbiddenError(
                code="FOLLOW_DISABLED",
                message="Người dùng này hiện không nhận lượt theo dõi mới.",
            )

        follow_status = "PENDING" if target_privacy.is_private_account else "ACCEPTED"
        self._session.add(
            UserFollow(follower_id=follower_id, following_id=target_id, status=follow_status)
        )
        if follow_status == "ACCEPTED":
            target_profile.followers_count += 1
            follower_profile = (
                await self._session.execute(
                    select(UserProfile).where(UserProfile.user_id == follower_id)
                )
            ).scalar_one()
            follower_profile.following_count += 1

        await self._session.commit()
        if follow_status == "ACCEPTED":
            from modules.analytics.ingestion import AnalyticsIngestionService

            await AnalyticsIngestionService(self._session).record_internal_event(
                event_type="FOLLOW",
                user_id=follower_id,
                creator_id=target_id,
                surface="PROFILE",
            )
            await self._session.commit()
            await event_bus.publish(
                DomainEvent(
                    event_name="user.followed",
                    payload={"follower_id": str(follower_id), "following_id": str(target_id)},
                )
            )
        return FollowActionOut(
            following_status=follow_status,  # type: ignore[arg-type]
            followers_count=target_profile.followers_count,
        )

    async def unfollow_user(self, follower_id: uuid.UUID, target_id: uuid.UUID) -> FollowActionOut:
        existing = (
            await self._session.execute(
                select(UserFollow).where(
                    UserFollow.follower_id == follower_id,
                    UserFollow.following_id == target_id,
                )
            )
        ).scalar_one_or_none()

        target_profile = (
            await self._session.execute(select(UserProfile).where(UserProfile.user_id == target_id))
        ).scalar_one_or_none()
        if target_profile is None:
            raise NotFoundError(code="USER_NOT_FOUND", message="Không tìm thấy người dùng.")

        if existing is not None:
            was_accepted = existing.status == "ACCEPTED"
            await self._session.delete(existing)
            if was_accepted:
                target_profile.followers_count = max(0, target_profile.followers_count - 1)
                follower_profile = (
                    await self._session.execute(
                        select(UserProfile).where(UserProfile.user_id == follower_id)
                    )
                ).scalar_one()
                follower_profile.following_count = max(0, follower_profile.following_count - 1)
                from modules.analytics.ingestion import AnalyticsIngestionService

                await AnalyticsIngestionService(self._session).record_internal_event(
                    event_type="UNFOLLOW",
                    user_id=follower_id,
                    creator_id=target_id,
                    surface="PROFILE",
                )
            await self._session.commit()

        return FollowActionOut(
            following_status="NONE",
            followers_count=target_profile.followers_count,
        )

    async def list_follow_requests(self, user_id: uuid.UUID) -> list[FollowRequestItemOut]:
        rows = (
            await self._session.execute(
                select(UserFollow, User, UserProfile)
                .join(User, UserFollow.follower_id == User.id)
                .join(UserProfile, User.id == UserProfile.user_id)
                .where(UserFollow.following_id == user_id, UserFollow.status == "PENDING")
                .order_by(UserFollow.created_at.desc())
            )
        ).all()
        return [
            FollowRequestItemOut(
                follower=self._to_user_summary(u, p),
                created_at=f.created_at,
            )
            for f, u, p in rows
        ]

    async def resolve_follow_request(
        self, user_id: uuid.UUID, follower_id: uuid.UUID, approve: bool
    ) -> None:
        req = (
            await self._session.execute(
                select(UserFollow).where(
                    UserFollow.follower_id == follower_id,
                    UserFollow.following_id == user_id,
                    UserFollow.status == "PENDING",
                )
            )
        ).scalar_one_or_none()
        if req is None:
            raise NotFoundError(code="FOLLOW_REQUEST_NOT_FOUND", message="Không tìm thấy yêu cầu.")

        if approve:
            req.status = "ACCEPTED"
            my_profile = (
                await self._session.execute(
                    select(UserProfile).where(UserProfile.user_id == user_id)
                )
            ).scalar_one()
            follower_profile = (
                await self._session.execute(
                    select(UserProfile).where(UserProfile.user_id == follower_id)
                )
            ).scalar_one()
            my_profile.followers_count += 1
            follower_profile.following_count += 1
        else:
            await self._session.delete(req)
        await self._session.commit()

    async def list_followers(
        self,
        target_id: uuid.UUID,
        viewer_id: uuid.UUID | None,
        *,
        limit: int = 20,
        offset: int = 0,
    ) -> list[UserSummaryOut]:
        target = (
            await self._session.execute(
                select(User).where(User.id == target_id, User.deleted_at.is_(None))
            )
        ).scalar_one_or_none()
        if target is None or target.status in ("BANNED", "DEACTIVATED", "DELETED"):
            raise NotFoundError(code="USER_NOT_FOUND", message="Không tìm thấy người dùng.")
        if await self._facade.is_blocked_pair(viewer_id, target_id):
            raise ForbiddenError(code="USER_BLOCKED", message="Bạn không thể xem thông tin này.")
        if not await self._facade.can_view_follow_list(viewer_id, target_id, kind="followers"):
            raise ForbiddenError(
                code="FOLLOWERS_LIST_PRIVATE",
                message="Danh sách người theo dõi đang được ẩn.",
            )

        blocked = await self._facade.get_blocked_user_ids(viewer_id)
        stmt = (
            select(User, UserProfile)
            .join(UserFollow, User.id == UserFollow.follower_id)
            .join(UserProfile, User.id == UserProfile.user_id)
            .where(
                UserFollow.following_id == target_id,
                UserFollow.status == "ACCEPTED",
                User.deleted_at.is_(None),
                User.status == "ACTIVE",
            )
            .order_by(UserFollow.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        if blocked:
            stmt = stmt.where(~User.id.in_(blocked))
        rows = (await self._session.execute(stmt)).all()
        return [self._to_user_summary(u, p) for u, p in rows]

    async def list_following(
        self,
        target_id: uuid.UUID,
        viewer_id: uuid.UUID | None,
        *,
        limit: int = 20,
        offset: int = 0,
    ) -> list[UserSummaryOut]:
        target = (
            await self._session.execute(
                select(User).where(User.id == target_id, User.deleted_at.is_(None))
            )
        ).scalar_one_or_none()
        if target is None or target.status in ("BANNED", "DEACTIVATED", "DELETED"):
            raise NotFoundError(code="USER_NOT_FOUND", message="Không tìm thấy người dùng.")
        if await self._facade.is_blocked_pair(viewer_id, target_id):
            raise ForbiddenError(code="USER_BLOCKED", message="Bạn không thể xem thông tin này.")
        if not await self._facade.can_view_follow_list(viewer_id, target_id, kind="following"):
            raise ForbiddenError(
                code="FOLLOWING_LIST_PRIVATE",
                message="Danh sách đang theo dõi đang được ẩn.",
            )

        blocked = await self._facade.get_blocked_user_ids(viewer_id)
        stmt = (
            select(User, UserProfile)
            .join(UserFollow, User.id == UserFollow.following_id)
            .join(UserProfile, User.id == UserProfile.user_id)
            .where(
                UserFollow.follower_id == target_id,
                UserFollow.status == "ACCEPTED",
                User.deleted_at.is_(None),
                User.status == "ACTIVE",
            )
            .order_by(UserFollow.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        if blocked:
            stmt = stmt.where(~User.id.in_(blocked))
        rows = (await self._session.execute(stmt)).all()
        return [self._to_user_summary(u, p) for u, p in rows]

    async def get_follow_status(
        self, target_id: uuid.UUID, viewer_id: uuid.UUID
    ) -> FollowStatusOut:
        profile = (
            await self._session.execute(select(UserProfile).where(UserProfile.user_id == target_id))
        ).scalar_one_or_none()
        if profile is None:
            raise NotFoundError(code="USER_NOT_FOUND", message="Không tìm thấy người dùng.")
        if await self._facade.is_blocked_pair(viewer_id, target_id):
            raise ForbiddenError(code="USER_BLOCKED", message="Bạn không thể xem trạng thái này.")

        f_status = (
            await self._session.execute(
                select(UserFollow.status).where(
                    UserFollow.follower_id == viewer_id,
                    UserFollow.following_id == target_id,
                )
            )
        ).scalar_one_or_none()
        is_followed_by = await self._facade.is_following(target_id, viewer_id)
        return FollowStatusOut(
            following_status=f_status or "NONE",  # type: ignore[arg-type]
            is_followed_by=is_followed_by,
            followers_count=profile.followers_count,
            following_count=profile.following_count,
        )

    async def get_suggested_users(
        self, viewer_id: uuid.UUID | None, *, limit: int = 6
    ) -> list[UserSummaryOut]:
        excluded: set[uuid.UUID] = set()
        if viewer_id is not None:
            excluded.add(viewer_id)
            excluded |= await self._facade.get_following_ids(viewer_id)
            excluded |= await self._facade.get_blocked_user_ids(viewer_id)

        stmt = (
            select(User, UserProfile)
            .join(UserProfile, User.id == UserProfile.user_id)
            .join(UserPrivacySetting, User.id == UserPrivacySetting.user_id)
            .where(
                User.deleted_at.is_(None),
                User.status == "ACTIVE",
                UserPrivacySetting.allow_profile_discovery.is_(True),
            )
            .order_by(UserProfile.followers_count.desc(), User.created_at.desc())
            .limit(limit)
        )
        if excluded:
            stmt = stmt.where(~User.id.in_(excluded))
        rows = (await self._session.execute(stmt)).all()
        return [self._to_user_summary(u, p) for u, p in rows]

    async def block_user(self, blocker_id: uuid.UUID, target_id: uuid.UUID) -> None:
        if blocker_id == target_id:
            raise ValidationAppError(
                code="CANNOT_BLOCK_SELF",
                message="Bạn không thể tự chặn chính mình.",
            )
        target = (
            await self._session.execute(
                select(User).where(User.id == target_id, User.deleted_at.is_(None))
            )
        ).scalar_one_or_none()
        if target is None:
            raise NotFoundError(code="USER_NOT_FOUND", message="Không tìm thấy người dùng.")

        existing = (
            await self._session.execute(
                select(UserBlock).where(
                    UserBlock.blocker_id == blocker_id, UserBlock.blocked_id == target_id
                )
            )
        ).scalar_one_or_none()
        if existing is None:
            self._session.add(UserBlock(blocker_id=blocker_id, blocked_id=target_id))

        # Tự động gỡ bỏ Follow 2 chiều khi chặn
        for f_id, t_id in ((blocker_id, target_id), (target_id, blocker_id)):
            f_row = (
                await self._session.execute(
                    select(UserFollow).where(
                        UserFollow.follower_id == f_id, UserFollow.following_id == t_id
                    )
                )
            ).scalar_one_or_none()
            if f_row is not None:
                if f_row.status == "ACCEPTED":
                    p1 = (
                        await self._session.execute(
                            select(UserProfile).where(UserProfile.user_id == f_id)
                        )
                    ).scalar_one()
                    p2 = (
                        await self._session.execute(
                            select(UserProfile).where(UserProfile.user_id == t_id)
                        )
                    ).scalar_one()
                    p1.following_count = max(0, p1.following_count - 1)
                    p2.followers_count = max(0, p2.followers_count - 1)
                await self._session.delete(f_row)

        await self._session.commit()
        from modules.discovery_search.cache import search_cache

        await search_cache.invalidate_prefixes(
            f"search:u:{blocker_id}:",
            f"search:u:{target_id}:",
            f"suggest:u:{blocker_id}:",
            f"suggest:u:{target_id}:",
            "explore:",
            "trending:",
        )
        await event_bus.publish(
            DomainEvent(
                event_name="user.blocked",
                payload={"blocker_id": str(blocker_id), "blocked_id": str(target_id)},
            )
        )

    async def unblock_user(self, blocker_id: uuid.UUID, target_id: uuid.UUID) -> None:
        await self._session.execute(
            delete(UserBlock).where(
                and_(UserBlock.blocker_id == blocker_id, UserBlock.blocked_id == target_id)
            )
        )
        await self._session.commit()

    async def list_blocked_users(self, blocker_id: uuid.UUID) -> list[UserSummaryOut]:
        rows = (
            await self._session.execute(
                select(User, UserProfile)
                .join(UserBlock, User.id == UserBlock.blocked_id)
                .join(UserProfile, User.id == UserProfile.user_id)
                .where(UserBlock.blocker_id == blocker_id)
                .order_by(UserBlock.created_at.desc())
            )
        ).all()
        return [self._to_user_summary(u, p) for u, p in rows]

    async def get_privacy(self, user_id: uuid.UUID) -> PrivacySettingsOut:
        row = (
            await self._session.execute(
                select(UserPrivacySetting).where(UserPrivacySetting.user_id == user_id)
            )
        ).scalar_one()
        return PrivacySettingsOut(
            is_private_account=row.is_private_account,
            who_can_comment=row.who_can_comment,  # type: ignore[arg-type]
            who_can_message=row.who_can_message,  # type: ignore[arg-type]
            who_can_mention=row.who_can_mention,  # type: ignore[arg-type]
            who_can_tag=row.who_can_tag,  # type: ignore[arg-type]
            who_can_follow=row.who_can_follow,  # type: ignore[arg-type]
            who_can_add_to_group=row.who_can_add_to_group,  # type: ignore[arg-type]
            show_liked_posts=row.show_liked_posts,
            show_online_status=row.show_online_status,
            show_activity_status=row.show_activity_status,
            show_followers_list=row.show_followers_list,
            show_following_list=row.show_following_list,
            allow_profile_discovery=row.allow_profile_discovery,
            default_post_visibility=row.default_post_visibility,  # type: ignore[arg-type]
            allow_ai_memory=row.allow_ai_memory,
            allow_personalized_feed=row.allow_personalized_feed,
        )

    async def update_privacy(
        self, user_id: uuid.UUID, payload: UpdatePrivacySettingsRequest
    ) -> PrivacySettingsOut:
        row = (
            await self._session.execute(
                select(UserPrivacySetting).where(UserPrivacySetting.user_id == user_id)
            )
        ).scalar_one()
        updates = payload.model_dump(exclude_none=True)
        for field_name, val in updates.items():
            setattr(row, field_name, val)
        if updates:
            self._session.add(
                PrivacyAuditLog(
                    id=generate_uuid7(),
                    actor_id=user_id,
                    target_id=str(user_id),
                    action="PRIVACY_SETTINGS_UPDATED",
                    outcome="SUCCESS",
                    request_id=request_id_ctx.get(),
                    metadata_json={"changed_fields": sorted(updates.keys())},
                )
            )
        await self._session.commit()
        if any(
            k in updates
            for k in (
                "is_private_account",
                "allow_profile_discovery",
                "allow_personalized_feed",
            )
        ):
            from modules.discovery_search.cache import search_cache

            await search_cache.invalidate_prefixes("search:", "suggest:", "explore:", "recs:")
        return await self.get_privacy(user_id)

    async def deactivate_account(self, user_id: uuid.UUID) -> None:
        user = (await self._session.execute(select(User).where(User.id == user_id))).scalar_one()
        now = datetime.now(UTC)
        user.status = "DEACTIVATED"
        user.deactivated_at = now
        self._record_audit(
            actor_id=user.id,
            action="ACCOUNT_DEACTIVATED",
            target_type="USER",
            target_id=str(user.id),
        )
        await self.logout(user_id=user_id, raw_refresh_token=None, all_devices=True)

    async def request_account_deletion(
        self, user_id: uuid.UUID, payload: DeleteAccountRequest
    ) -> datetime:
        user = (await self._session.execute(select(User).where(User.id == user_id))).scalar_one()
        if user.password_hash is not None and (
            not payload.password or not verify_password(payload.password, user.password_hash)
        ):
            raise UnauthorizedError(
                code="INVALID_PASSWORD",
                message="Mật khẩu xác nhận không chính xác.",
            )
        now = datetime.now(UTC)
        user.status = "DEACTIVATED"
        user.deactivated_at = now
        user.deletion_requested_at = now
        self._record_audit(
            actor_id=user.id,
            action="ACCOUNT_DELETION_REQUESTED",
            target_type="USER",
            target_id=str(user.id),
            reason=payload.reason,
        )
        await self.logout(user_id=user_id, raw_refresh_token=None, all_devices=True)
        return now + timedelta(days=30)

    @staticmethod
    def build_pkce_challenge(verifier: str) -> str:
        digest = hashlib.sha256(verifier.encode("ascii")).digest()
        return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
