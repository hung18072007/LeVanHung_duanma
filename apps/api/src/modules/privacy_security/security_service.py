import re
import secrets
import uuid
from datetime import UTC, datetime, timedelta

import jwt
from sqlalchemy import delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.auth_crypto import (
    generate_otp_code,
    sha256_hex,
    verify_password,
)
from core_shared.config import get_settings
from core_shared.database import generate_uuid7
from core_shared.email_sender import OutboundEmail, email_sender
from core_shared.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    UnauthorizedError,
    ValidationAppError,
)
from core_shared.logging import request_id_ctx
from modules.discovery_search.cache import search_cache
from modules.privacy_security.crypto import (
    build_otpauth_uri,
    decrypt_totp_secret,
    encrypt_totp_secret,
    generate_recovery_codes,
    generate_totp_secret,
    summarize_device,
    verify_totp_code,
)
from modules.privacy_security.models import (
    AccountSecurityEvent,
    EmailChangeRequest,
    MfaRecoveryCode,
    MfaSetting,
    PrivacyAuditLog,
)
from modules.privacy_security.schemas import (
    ChangeEmailRequest,
    ChangeEmailResponse,
    ChangeUsernameRequest,
    MfaDisableRequest,
    MfaRecoveryRegenerateRequest,
    MfaSetupOut,
    MfaSetupRequest,
    MfaStatusOut,
    MfaVerifySetupOut,
    PrivacyAuditLogOut,
    SecurityEventOut,
)
from modules.users_auth.models import (
    AuthSession,
    User,
    UserFollow,
    UserProfile,
)
from modules.users_auth.schemas import AuthTokenOut
from modules.users_auth.service import UsersAuthService

_USERNAME_RE = re.compile(r"^[a-zA-Z0-9_]{3,30}$")


def _as_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


class AccountSecurityService:
    """Quản lý MFA TOTP, Recovery Codes, đổi Email/Username, thu hồi Session & Security Events."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def _log_event(
        self,
        *,
        user_id: uuid.UUID,
        event_type: str,
        severity: str = "INFO",
        outcome: str = "SUCCESS",
        device_info: str | None = None,
        ip_address: str | None = None,
        target_id: str | None = None,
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
                target_id=target_id or str(user_id),
                action=event_type,
                outcome=outcome,
                request_id=request_id_ctx.get(),
                ip_address=ip_address,
                metadata_json=metadata or {},
            )
        )

    async def _require_reauth(self, user: User, password: str | None) -> None:
        if user.password_hash is not None and (
            not password or not verify_password(password, user.password_hash)
        ):
            raise UnauthorizedError(
                code="REAUTH_REQUIRED",
                message="Vui lòng nhập đúng mật khẩu hiện tại để xác nhận thao tác.",
            )

    async def get_mfa_status(self, user_id: uuid.UUID) -> MfaStatusOut:
        row = (
            await self._session.execute(select(MfaSetting).where(MfaSetting.user_id == user_id))
        ).scalar_one_or_none()
        if row is None:
            return MfaStatusOut(is_enabled=False, recovery_codes_remaining=0)
        unused_codes = (
            (
                await self._session.execute(
                    select(MfaRecoveryCode.id).where(
                        MfaRecoveryCode.user_id == user_id,
                        MfaRecoveryCode.used_at.is_(None),
                    )
                )
            )
            .scalars()
            .all()
        )
        return MfaStatusOut(
            is_enabled=bool(row.is_enabled),
            enabled_at=row.enabled_at,
            last_verified_at=row.last_verified_at,
            recovery_codes_remaining=len(unused_codes),
        )

    async def setup_mfa(self, user_id: uuid.UUID, payload: MfaSetupRequest) -> MfaSetupOut:
        user = (
            await self._session.execute(
                select(User).where(User.id == user_id, User.deleted_at.is_(None))
            )
        ).scalar_one()
        await self._require_reauth(user, payload.password)

        secret = generate_totp_secret()
        encrypted = encrypt_totp_secret(secret)
        now = datetime.now(UTC)

        row = (
            await self._session.execute(select(MfaSetting).where(MfaSetting.user_id == user_id))
        ).scalar_one_or_none()
        if row is None:
            row = MfaSetting(
                user_id=user_id,
                pending_secret_encrypted=encrypted,
                pending_created_at=now,
                is_enabled=False,
            )
            self._session.add(row)
        else:
            row.pending_secret_encrypted = encrypted
            row.pending_created_at = now

        await self._session.commit()
        return MfaSetupOut(
            secret=secret,
            otpauth_uri=build_otpauth_uri(secret=secret, account_name=user.email, issuer="VYRO"),
        )

    async def _replace_recovery_codes(self, user_id: uuid.UUID) -> list[str]:
        await self._session.execute(
            delete(MfaRecoveryCode).where(MfaRecoveryCode.user_id == user_id)
        )
        raw_codes = generate_recovery_codes(8)
        for code in raw_codes:
            self._session.add(
                MfaRecoveryCode(
                    id=generate_uuid7(),
                    user_id=user_id,
                    code_hash=sha256_hex(code),
                )
            )
        return raw_codes

    async def verify_and_enable_mfa(
        self, user_id: uuid.UUID, raw_code: str, *, ip_address: str | None = None
    ) -> MfaVerifySetupOut:
        row = (
            await self._session.execute(select(MfaSetting).where(MfaSetting.user_id == user_id))
        ).scalar_one_or_none()
        if row is None or not row.pending_secret_encrypted:
            raise ValidationAppError(
                code="MFA_SETUP_NOT_STARTED",
                message="Vui lòng khởi tạo thiết lập MFA trước khi xác minh.",
            )
        now = datetime.now(UTC)
        if (
            row.pending_created_at
            and (_as_utc(row.pending_created_at) + timedelta(minutes=15)) < now
        ):
            raise ValidationAppError(
                code="MFA_SETUP_EXPIRED",
                message="Phiên thiết lập MFA đã hết hạn, vui lòng khởi tạo lại.",
            )
        secret = decrypt_totp_secret(row.pending_secret_encrypted)
        if not secret or not verify_totp_code(secret, raw_code):
            raise UnauthorizedError(
                code="INVALID_TOTP_CODE",
                message="Mã OTP 6 chữ số không chính xác.",
            )

        row.totp_secret_encrypted = row.pending_secret_encrypted
        row.pending_secret_encrypted = None
        row.pending_created_at = None
        row.is_enabled = True
        row.enabled_at = now
        row.last_verified_at = now

        recovery_codes = await self._replace_recovery_codes(user_id)
        self._log_event(
            user_id=user_id,
            event_type="MFA_ENABLED",
            severity="WARNING",
            ip_address=ip_address,
        )
        await self._session.commit()
        return MfaVerifySetupOut(enabled=True, recovery_codes=recovery_codes)

    async def _verify_totp_or_recovery(self, user_id: uuid.UUID, raw_code: str) -> bool:
        row = (
            await self._session.execute(select(MfaSetting).where(MfaSetting.user_id == user_id))
        ).scalar_one_or_none()
        if row is None or not row.is_enabled or not row.totp_secret_encrypted:
            raise ValidationAppError(code="MFA_NOT_ENABLED", message="Tài khoản chưa bật MFA.")
        secret = decrypt_totp_secret(row.totp_secret_encrypted)
        now = datetime.now(UTC)
        if secret and verify_totp_code(secret, raw_code):
            row.last_verified_at = now
            return True
        clean = raw_code.strip().upper().replace(" ", "")
        rec_rows = (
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
        for rec in rec_rows:
            if secrets.compare_digest(rec.code_hash, code_hash):
                rec.used_at = now
                row.last_verified_at = now
                return True
        return False

    async def disable_mfa(
        self,
        user_id: uuid.UUID,
        payload: MfaDisableRequest,
        *,
        ip_address: str | None = None,
    ) -> None:
        user = (await self._session.execute(select(User).where(User.id == user_id))).scalar_one()
        await self._require_reauth(user, payload.password)
        if not await self._verify_totp_or_recovery(user_id, payload.code):
            raise UnauthorizedError(
                code="INVALID_MFA_CODE",
                message="Mã TOTP hoặc mã khôi phục không chính xác.",
            )
        row = (
            await self._session.execute(select(MfaSetting).where(MfaSetting.user_id == user_id))
        ).scalar_one()
        row.is_enabled = False
        row.totp_secret_encrypted = None
        row.pending_secret_encrypted = None
        await self._session.execute(
            delete(MfaRecoveryCode).where(MfaRecoveryCode.user_id == user_id)
        )
        self._log_event(
            user_id=user_id,
            event_type="MFA_DISABLED",
            severity="HIGH",
            ip_address=ip_address,
        )
        await self._session.commit()

    async def regenerate_recovery_codes(
        self,
        user_id: uuid.UUID,
        payload: MfaRecoveryRegenerateRequest,
        *,
        ip_address: str | None = None,
    ) -> list[str]:
        user = (await self._session.execute(select(User).where(User.id == user_id))).scalar_one()
        await self._require_reauth(user, payload.password)
        row = (
            await self._session.execute(select(MfaSetting).where(MfaSetting.user_id == user_id))
        ).scalar_one_or_none()
        if row is None or not row.is_enabled or not row.totp_secret_encrypted:
            raise ValidationAppError(code="MFA_NOT_ENABLED", message="Tài khoản chưa bật MFA.")
        secret = decrypt_totp_secret(row.totp_secret_encrypted)
        if not secret or not verify_totp_code(secret, payload.code):
            raise UnauthorizedError(
                code="INVALID_TOTP_CODE", message="Mã TOTP 6 chữ số không chính xác."
            )
        codes = await self._replace_recovery_codes(user_id)
        self._log_event(
            user_id=user_id,
            event_type="MFA_RECOVERY_REGENERATED",
            severity="WARNING",
            ip_address=ip_address,
        )
        await self._session.commit()
        return codes

    async def verify_user_mfa_or_recovery(self, user_id: uuid.UUID, raw_code: str) -> bool:
        return await self._verify_totp_or_recovery(user_id, raw_code)

    async def verify_login_challenge(
        self,
        *,
        challenge_token: str,
        code: str,
        device_info: str | None = None,
        ip_address: str | None = None,
    ) -> AuthTokenOut:
        settings = get_settings()
        try:
            claims = jwt.decode(
                challenge_token,
                settings.jwt_secret_key,
                algorithms=[settings.jwt_algorithm],
            )
            if claims.get("purpose") != "mfa_challenge":
                raise ValueError("Invalid challenge purpose")
            user_id = uuid.UUID(str(claims["sub"]))
            remember_me = bool(claims.get("remember_me", True))
        except (jwt.PyJWTError, ValueError, KeyError) as exc:
            raise UnauthorizedError(
                code="INVALID_MFA_CHALLENGE",
                message="Phiên xác thực MFA không hợp lệ hoặc đã hết hạn.",
            ) from exc

        ok = await self._verify_totp_or_recovery(user_id, code)
        if not ok:
            self._log_event(
                user_id=user_id,
                event_type="MFA_CHALLENGE_FAILED",
                severity="HIGH",
                outcome="FAILED",
                device_info=device_info,
                ip_address=ip_address,
            )
            await self._session.commit()
            raise UnauthorizedError(
                code="INVALID_MFA_CODE",
                message="Mã xác thực 2 bước hoặc mã khôi phục không chính xác.",
            )

        user = (
            await self._session.execute(
                select(User).where(User.id == user_id, User.deleted_at.is_(None))
            )
        ).scalar_one_or_none()
        if user is None or user.status != "ACTIVE":
            raise ForbiddenError(code="ACCOUNT_UNAVAILABLE", message="Tài khoản không khả dụng.")
        user.failed_login_attempts = 0
        user.locked_until = None
        profile = (
            await self._session.execute(select(UserProfile).where(UserProfile.user_id == user.id))
        ).scalar_one()
        return await UsersAuthService(self._session)._issue_session_tokens(
            user=user,
            profile=profile,
            device_info=device_info,
            ip_address=ip_address,
            remember_me=remember_me,
            mfa_verified=True,
        )

    async def revoke_all_sessions(
        self,
        user_id: uuid.UUID,
        *,
        current_session_id: uuid.UUID | None,
        keep_current: bool,
        ip_address: str | None = None,
    ) -> int:
        now = datetime.now(UTC)
        stmt = select(AuthSession).where(
            AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None)
        )
        if keep_current and current_session_id is not None:
            stmt = stmt.where(AuthSession.id != current_session_id)
        rows = list((await self._session.execute(stmt)).scalars().all())
        for row in rows:
            row.revoked_at = now
        self._log_event(
            user_id=user_id,
            event_type="REVOKE_ALL_SESSIONS",
            severity="WARNING",
            ip_address=ip_address,
            metadata={"revoked_count": len(rows), "keep_current": keep_current},
        )
        await self._session.commit()
        return len(rows)

    async def remove_follower(self, user_id: uuid.UUID, follower_id: uuid.UUID) -> None:
        rel = (
            await self._session.execute(
                select(UserFollow).where(
                    UserFollow.follower_id == follower_id,
                    UserFollow.following_id == user_id,
                )
            )
        ).scalar_one_or_none()
        if rel is None:
            raise NotFoundError(code="FOLLOW_NOT_FOUND", message="Không tìm thấy người theo dõi.")
        was_accepted = rel.status == "ACCEPTED"
        await self._session.delete(rel)
        if was_accepted:
            me_prof = (
                await self._session.execute(
                    select(UserProfile).where(UserProfile.user_id == user_id)
                )
            ).scalar_one_or_none()
            other_prof = (
                await self._session.execute(
                    select(UserProfile).where(UserProfile.user_id == follower_id)
                )
            ).scalar_one_or_none()
            if me_prof is not None:
                me_prof.followers_count = max(0, me_prof.followers_count - 1)
            if other_prof is not None:
                other_prof.following_count = max(0, other_prof.following_count - 1)
        self._log_event(
            user_id=user_id,
            event_type="FOLLOWER_REMOVED",
            target_id=str(follower_id),
        )
        await self._session.commit()

    async def request_email_change(
        self,
        user_id: uuid.UUID,
        payload: ChangeEmailRequest,
        *,
        ip_address: str | None = None,
    ) -> ChangeEmailResponse:
        settings = get_settings()
        user = (await self._session.execute(select(User).where(User.id == user_id))).scalar_one()
        await self._require_reauth(user, payload.current_password)
        new_email = str(payload.new_email).strip().lower()
        if new_email == user.email.lower():
            raise ValidationAppError(
                code="SAME_EMAIL", message="Email mới không được trùng email hiện tại."
            )
        conflict = (
            await self._session.execute(
                select(User.id).where(
                    User.email == new_email,
                    User.id != user_id,
                    User.deleted_at.is_(None),
                )
            )
        ).scalar_one_or_none()
        if conflict is not None:
            raise ConflictError(code="EMAIL_ALREADY_IN_USE", message="Email này đã được sử dụng.")

        now = datetime.now(UTC)
        # Thu hồi các yêu cầu đổi email chưa xác nhận trước đó
        old_reqs = (
            (
                await self._session.execute(
                    select(EmailChangeRequest).where(
                        EmailChangeRequest.user_id == user_id,
                        EmailChangeRequest.verified_at.is_(None),
                        EmailChangeRequest.revoked_at.is_(None),
                    )
                )
            )
            .scalars()
            .all()
        )
        for req in old_reqs:
            req.revoked_at = now

        otp = generate_otp_code(6)
        expires_at = now + timedelta(minutes=15)
        self._session.add(
            EmailChangeRequest(
                id=generate_uuid7(),
                user_id=user_id,
                new_email=new_email,
                token_hash=sha256_hex(otp),
                expires_at=expires_at,
            )
        )
        self._log_event(
            user_id=user_id,
            event_type="EMAIL_CHANGE_REQUESTED",
            severity="WARNING",
            ip_address=ip_address,
            metadata={"new_email_domain": new_email.split("@")[-1]},
        )
        await self._session.commit()
        await email_sender.send(
            OutboundEmail(
                to_email=new_email,
                subject="Xác thực thay đổi email tài khoản VYRO",
                body_text=(f"Mã xác nhận đổi email VYRO của bạn là: {otp} (hết hạn sau 15 phút)."),
                code=otp,
            )
        )
        return ChangeEmailResponse(
            verification_sent=True,
            new_email=new_email,
            expires_at=expires_at,
            dev_otp_preview=otp if settings.app_env in ("development", "test") else None,
        )

    async def verify_email_change(
        self,
        user_id: uuid.UUID,
        token: str,
        *,
        ip_address: str | None = None,
    ) -> str:
        now = datetime.now(UTC)
        token_hash = sha256_hex(token.strip())
        req = (
            await self._session.execute(
                select(EmailChangeRequest)
                .where(
                    EmailChangeRequest.user_id == user_id,
                    EmailChangeRequest.token_hash == token_hash,
                    EmailChangeRequest.verified_at.is_(None),
                    EmailChangeRequest.revoked_at.is_(None),
                )
                .order_by(EmailChangeRequest.created_at.desc())
            )
        ).scalar_one_or_none()
        if req is None or _as_utc(req.expires_at) < now:
            raise ValidationAppError(
                code="INVALID_OR_EXPIRED_OTP",
                message="Mã xác thực đổi email không hợp lệ hoặc đã hết hạn.",
            )
        conflict = (
            await self._session.execute(
                select(User.id).where(
                    User.email == req.new_email,
                    User.id != user_id,
                    User.deleted_at.is_(None),
                )
            )
        ).scalar_one_or_none()
        if conflict is not None:
            raise ConflictError(code="EMAIL_ALREADY_IN_USE", message="Email này đã được sử dụng.")

        user = (await self._session.execute(select(User).where(User.id == user_id))).scalar_one()
        user.email = req.new_email
        user.email_verified_at = now
        req.verified_at = now
        self._log_event(
            user_id=user_id,
            event_type="EMAIL_CHANGED",
            severity="HIGH",
            ip_address=ip_address,
            metadata={"new_email_domain": req.new_email.split("@")[-1]},
        )
        await self._session.commit()
        return user.email

    async def change_username(
        self,
        user_id: uuid.UUID,
        payload: ChangeUsernameRequest,
        *,
        ip_address: str | None = None,
    ) -> str:
        user = (await self._session.execute(select(User).where(User.id == user_id))).scalar_one()
        await self._require_reauth(user, payload.current_password)
        new_username = payload.new_username.strip().lower().lstrip("@")
        if not _USERNAME_RE.match(new_username):
            raise ValidationAppError(
                code="INVALID_USERNAME",
                message="Username chỉ gồm chữ cái, số hoặc dấu gạch dưới (3–30 ký tự).",
            )
        if new_username == user.username:
            return user.username
        conflict = (
            await self._session.execute(
                select(User.id).where(
                    or_(User.username == new_username, User.email == new_username),
                    User.id != user_id,
                )
            )
        ).scalar_one_or_none()
        if conflict is not None:
            raise ConflictError(code="USERNAME_TAKEN", message="Username này đã được sử dụng.")

        old_username = user.username
        user.username = new_username
        self._log_event(
            user_id=user_id,
            event_type="USERNAME_CHANGED",
            severity="WARNING",
            ip_address=ip_address,
            metadata={"old_username": old_username, "new_username": new_username},
        )
        await self._session.commit()
        await search_cache.invalidate_prefixes("search:", "suggest:")
        return new_username

    async def list_security_events(
        self, user_id: uuid.UUID, *, limit: int = 30
    ) -> list[SecurityEventOut]:
        rows = (
            (
                await self._session.execute(
                    select(AccountSecurityEvent)
                    .where(AccountSecurityEvent.user_id == user_id)
                    .order_by(AccountSecurityEvent.created_at.desc())
                    .limit(limit)
                )
            )
            .scalars()
            .all()
        )
        return [
            SecurityEventOut(
                id=r.id,
                event_type=r.event_type,
                severity=r.severity,
                outcome=r.outcome,
                device_summary=r.device_summary,
                ip_address=r.ip_address,
                metadata=r.metadata_json,
                created_at=r.created_at,
            )
            for r in rows
        ]

    async def list_privacy_audit_logs(
        self, *, actor_id: uuid.UUID | None = None, limit: int = 40
    ) -> list[PrivacyAuditLogOut]:
        stmt = select(PrivacyAuditLog).order_by(PrivacyAuditLog.created_at.desc()).limit(limit)
        if actor_id is not None:
            stmt = stmt.where(PrivacyAuditLog.actor_id == actor_id)
        rows = (await self._session.execute(stmt)).scalars().all()
        return [
            PrivacyAuditLogOut(
                id=r.id,
                actor_id=r.actor_id,
                target_id=r.target_id,
                action=r.action,
                outcome=r.outcome,
                request_id=r.request_id,
                ip_address=r.ip_address,
                metadata=r.metadata_json,
                created_at=r.created_at,
            )
            for r in rows
        ]
