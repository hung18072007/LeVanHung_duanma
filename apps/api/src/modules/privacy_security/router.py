from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.config import get_settings
from core_shared.database import get_db_session
from core_shared.rate_limit import rate_limiter
from core_shared.schemas import ApiResponse
from modules.privacy_security.data_lifecycle import DataLifecycleService
from modules.privacy_security.schemas import (
    AccountDeactivateRequest,
    AccountDeletionCreateRequest,
    AccountDeletionStatusOut,
    AccountReactivateRequest,
    AIPrivacySummaryOut,
    ChangeEmailRequest,
    ChangeEmailResponse,
    ChangeUsernameRequest,
    DataExportCreateRequest,
    DataExportOut,
    MfaDisableRequest,
    MfaLoginChallengeRequest,
    MfaRecoveryRegenerateRequest,
    MfaSetupOut,
    MfaSetupRequest,
    MfaStatusOut,
    MfaVerifySetupOut,
    MfaVerifySetupRequest,
    PrivacyAuditLogOut,
    RetentionCleanupSummaryOut,
    RetentionPolicyOut,
    RevokeAllSessionsRequest,
    SecurityEventOut,
    VerifyEmailChangeRequest,
)
from modules.privacy_security.security_service import AccountSecurityService
from modules.users_auth.dependencies import (
    AuthenticatedUser,
    get_current_user,
    require_roles,
)
from modules.users_auth.router import REFRESH_COOKIE_NAME, _client_ip, _set_refresh_cookie
from modules.users_auth.schemas import AuthTokenOut, ChangePasswordRequest
from modules.users_auth.service import UsersAuthService

privacy_auth_router = APIRouter(prefix="/auth", tags=["Auth & MFA"])
privacy_users_router = APIRouter(prefix="/users", tags=["Privacy, Security & Account Control"])
privacy_admin_router = APIRouter(prefix="/admin", tags=["Admin — Privacy & Retention"])


# ============================================================
# 1. MFA Login Challenge & Account Reactivation
# ============================================================


@privacy_auth_router.post("/mfa/verify", response_model=ApiResponse[AuthTokenOut])
async def verify_mfa_login_challenge(
    payload: MfaLoginChallengeRequest,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[AuthTokenOut]:
    ip = _client_ip(request) or "unknown"
    await rate_limiter.check(f"rl:auth:mfa:{ip}", limit=15, window_seconds=300)
    tokens = await AccountSecurityService(session).verify_login_challenge(
        challenge_token=payload.challenge_token,
        code=payload.code,
        device_info=request.headers.get("User-Agent"),
        ip_address=_client_ip(request),
    )
    _set_refresh_cookie(response, tokens.refresh_token)
    return ApiResponse.ok(tokens)


@privacy_auth_router.post("/reactivate", response_model=ApiResponse[AuthTokenOut])
@privacy_users_router.post("/me/reactivate", response_model=ApiResponse[AuthTokenOut])
async def reactivate_account(
    payload: AccountReactivateRequest,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[AuthTokenOut]:
    ip = _client_ip(request) or "unknown"
    await rate_limiter.check(f"rl:auth:reactivate:{ip}", limit=10, window_seconds=600)
    tokens = await DataLifecycleService(session).reactivate_account(
        payload,
        device_info=request.headers.get("User-Agent"),
        ip_address=_client_ip(request),
    )
    _set_refresh_cookie(response, tokens.refresh_token)
    return ApiResponse.ok(tokens)


# ============================================================
# 2. Sessions & Follow Control Extras
# ============================================================


@privacy_users_router.post("/me/sessions/revoke-all", response_model=ApiResponse[dict[str, int]])
async def revoke_all_sessions(
    request: Request,
    response: Response,
    payload: RevokeAllSessionsRequest | None = None,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, int]]:
    keep_current = payload.keep_current if payload is not None else True
    count = await AccountSecurityService(session).revoke_all_sessions(
        current_user.id,
        current_session_id=current_user.session_id,
        keep_current=keep_current,
        ip_address=_client_ip(request),
    )
    if not keep_current:
        response.delete_cookie(REFRESH_COOKIE_NAME, path="/")
    return ApiResponse.ok({"revoked_count": count})


@privacy_users_router.delete(
    "/me/followers/{follower_id}", response_model=ApiResponse[dict[str, bool]]
)
async def remove_follower(
    follower_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, bool]]:
    await AccountSecurityService(session).remove_follower(current_user.id, follower_id)
    return ApiResponse.ok({"removed": True})


@privacy_users_router.post(
    "/me/follow-requests/{follower_id}/accept", response_model=ApiResponse[dict[str, bool]]
)
async def accept_follow_request_alias(
    follower_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, bool]]:
    await UsersAuthService(session).resolve_follow_request(
        current_user.id, follower_id, approve=True
    )
    return ApiResponse.ok({"resolved": True, "approved": True})


# ============================================================
# 3. MFA / TOTP Management
# ============================================================


@privacy_users_router.get("/me/mfa", response_model=ApiResponse[MfaStatusOut])
async def get_mfa_status(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[MfaStatusOut]:
    return ApiResponse.ok(await AccountSecurityService(session).get_mfa_status(current_user.id))


@privacy_users_router.post("/me/mfa/setup", response_model=ApiResponse[MfaSetupOut])
async def setup_mfa(
    payload: MfaSetupRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[MfaSetupOut]:
    return ApiResponse.ok(await AccountSecurityService(session).setup_mfa(current_user.id, payload))


@privacy_users_router.post("/me/mfa/verify", response_model=ApiResponse[MfaVerifySetupOut])
async def verify_and_enable_mfa(
    payload: MfaVerifySetupRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[MfaVerifySetupOut]:
    return ApiResponse.ok(
        await AccountSecurityService(session).verify_and_enable_mfa(
            current_user.id, payload.code, ip_address=_client_ip(request)
        )
    )


@privacy_users_router.delete("/me/mfa", response_model=ApiResponse[dict[str, bool]])
async def disable_mfa(
    payload: MfaDisableRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, bool]]:
    await AccountSecurityService(session).disable_mfa(
        current_user.id, payload, ip_address=_client_ip(request)
    )
    return ApiResponse.ok({"disabled": True})


@privacy_users_router.post(
    "/me/mfa/recovery-codes/regenerate", response_model=ApiResponse[dict[str, list[str]]]
)
async def regenerate_mfa_recovery_codes(
    payload: MfaRecoveryRegenerateRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, list[str]]]:
    codes = await AccountSecurityService(session).regenerate_recovery_codes(
        current_user.id, payload, ip_address=_client_ip(request)
    )
    return ApiResponse.ok({"recovery_codes": codes})


# ============================================================
# 4. Sensitive Account Changes & Security Activity
# ============================================================


@privacy_users_router.post("/me/change-password", response_model=ApiResponse[dict[str, bool]])
async def change_password_under_users_me(
    payload: ChangePasswordRequest,
    request: Request,
    response: Response,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, bool]]:
    await UsersAuthService(session).change_password(
        current_user.id, payload, ip_address=_client_ip(request)
    )
    response.delete_cookie(REFRESH_COOKIE_NAME, path="/")
    return ApiResponse.ok({"changed": True})


@privacy_users_router.post("/me/change-email", response_model=ApiResponse[ChangeEmailResponse])
async def request_email_change(
    payload: ChangeEmailRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[ChangeEmailResponse]:
    res = await AccountSecurityService(session).request_email_change(
        current_user.id, payload, ip_address=_client_ip(request)
    )
    if get_settings().app_env not in ("development", "test"):
        res.dev_otp_preview = None
    return ApiResponse.ok(res)


@privacy_users_router.post("/me/change-email/verify", response_model=ApiResponse[dict[str, str]])
async def verify_email_change(
    payload: VerifyEmailChangeRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, str]]:
    email = await AccountSecurityService(session).verify_email_change(
        current_user.id, payload.token, ip_address=_client_ip(request)
    )
    return ApiResponse.ok({"email": email})


@privacy_users_router.post("/me/change-username", response_model=ApiResponse[dict[str, str]])
async def change_username(
    payload: ChangeUsernameRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, str]]:
    username = await AccountSecurityService(session).change_username(
        current_user.id, payload, ip_address=_client_ip(request)
    )
    return ApiResponse.ok({"username": username})


@privacy_users_router.get("/me/security-events", response_model=ApiResponse[list[SecurityEventOut]])
async def list_my_security_events(
    limit: int = Query(default=30, ge=1, le=100),
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[SecurityEventOut]]:
    return ApiResponse.ok(
        await AccountSecurityService(session).list_security_events(current_user.id, limit=limit)
    )


# ============================================================
# 5. Personal Data Export
# ============================================================


@privacy_users_router.post("/me/data-export", response_model=ApiResponse[DataExportOut])
async def create_data_export(
    payload: DataExportCreateRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[DataExportOut]:
    return ApiResponse.ok(
        await DataLifecycleService(session).create_export_request(
            current_user.id, payload, ip_address=_client_ip(request)
        )
    )


@privacy_users_router.get("/me/data-export", response_model=ApiResponse[list[DataExportOut]])
async def list_data_exports(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[DataExportOut]]:
    return ApiResponse.ok(await DataLifecycleService(session).list_exports(current_user.id))


@privacy_users_router.get("/me/data-export/{export_id}", response_model=ApiResponse[DataExportOut])
async def get_data_export_detail(
    export_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[DataExportOut]:
    return ApiResponse.ok(
        await DataLifecycleService(session).get_export_detail(current_user.id, export_id)
    )


@privacy_users_router.get("/me/data-export/{export_id}/download")
async def download_data_export(
    export_id: uuid.UUID,
    request: Request,
    expires: int = Query(...),
    sig: str = Query(...),
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> Response:
    return await DataLifecycleService(session).download_export_bytes(
        user_id=current_user.id,
        export_id=export_id,
        expires=expires,
        sig=sig,
        ip_address=_client_ip(request),
    )


@privacy_users_router.delete(
    "/me/data-export/{export_id}", response_model=ApiResponse[dict[str, bool]]
)
async def delete_data_export(
    export_id: uuid.UUID,
    request: Request,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, bool]]:
    await DataLifecycleService(session).delete_export(
        current_user.id, export_id, ip_address=_client_ip(request)
    )
    return ApiResponse.ok({"deleted": True})


# ============================================================
# 6. Account Deactivation, Permanent Deletion & AI Data Control
# ============================================================


@privacy_users_router.post("/me/deactivation", response_model=ApiResponse[dict[str, bool]])
async def deactivate_account_with_reauth(
    payload: AccountDeactivateRequest,
    request: Request,
    response: Response,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, bool]]:
    await DataLifecycleService(session).deactivate_account(
        current_user.id, payload, ip_address=_client_ip(request)
    )
    response.delete_cookie(REFRESH_COOKIE_NAME, path="/")
    return ApiResponse.ok({"deactivated": True})


@privacy_users_router.post("/me/deletion", response_model=ApiResponse[AccountDeletionStatusOut])
async def request_permanent_account_deletion(
    payload: AccountDeletionCreateRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[AccountDeletionStatusOut]:
    return ApiResponse.ok(
        await DataLifecycleService(session).request_account_deletion(
            current_user.id, payload, ip_address=_client_ip(request)
        )
    )


@privacy_users_router.post(
    "/me/deletion/cancel", response_model=ApiResponse[AccountDeletionStatusOut]
)
async def cancel_permanent_account_deletion(
    request: Request,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[AccountDeletionStatusOut]:
    return ApiResponse.ok(
        await DataLifecycleService(session).cancel_account_deletion(
            current_user.id, ip_address=_client_ip(request)
        )
    )


@privacy_users_router.get(
    "/me/deletion", response_model=ApiResponse[AccountDeletionStatusOut | None]
)
async def get_account_deletion_status(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[AccountDeletionStatusOut | None]:
    return ApiResponse.ok(await DataLifecycleService(session).get_deletion_status(current_user.id))


@privacy_users_router.get("/me/ai-privacy", response_model=ApiResponse[AIPrivacySummaryOut])
async def get_ai_privacy_summary(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[AIPrivacySummaryOut]:
    return ApiResponse.ok(
        await DataLifecycleService(session).get_ai_privacy_summary(current_user.id)
    )


@privacy_users_router.delete("/me/ai-data", response_model=ApiResponse[dict[str, int]])
async def delete_ai_personal_data(
    request: Request,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, int]]:
    deleted = await DataLifecycleService(session).delete_ai_personal_data(
        current_user.id, ip_address=_client_ip(request)
    )
    return ApiResponse.ok({"deleted_records": deleted})


# ============================================================
# 7. Data Retention & Privacy Audit Logs
# ============================================================


@privacy_users_router.get(
    "/me/retention-policies", response_model=ApiResponse[list[RetentionPolicyOut]]
)
async def list_my_retention_policies(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[RetentionPolicyOut]]:
    _ = current_user
    return ApiResponse.ok(await DataLifecycleService(session).ensure_default_policies())


@privacy_users_router.get(
    "/me/privacy-audit-logs", response_model=ApiResponse[list[PrivacyAuditLogOut]]
)
async def list_my_privacy_audit_logs(
    limit: int = Query(default=40, ge=1, le=100),
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[PrivacyAuditLogOut]]:
    return ApiResponse.ok(
        await AccountSecurityService(session).list_privacy_audit_logs(
            actor_id=current_user.id, limit=limit
        )
    )


@privacy_admin_router.get(
    "/retention/policies", response_model=ApiResponse[list[RetentionPolicyOut]]
)
async def admin_list_retention_policies(
    _: AuthenticatedUser = Depends(require_roles("ADMIN", "SUPER_ADMIN")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[RetentionPolicyOut]]:
    return ApiResponse.ok(await DataLifecycleService(session).ensure_default_policies())


@privacy_admin_router.post(
    "/retention/cleanup", response_model=ApiResponse[RetentionCleanupSummaryOut]
)
async def admin_run_retention_cleanup(
    request: Request,
    admin: AuthenticatedUser = Depends(require_roles("ADMIN", "SUPER_ADMIN")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[RetentionCleanupSummaryOut]:
    return ApiResponse.ok(
        await DataLifecycleService(session).run_retention_cleanup(
            actor_id=admin.id, ip_address=_client_ip(request)
        )
    )


@privacy_admin_router.get(
    "/privacy/audit-logs", response_model=ApiResponse[list[PrivacyAuditLogOut]]
)
async def admin_list_privacy_audit_logs(
    limit: int = Query(default=60, ge=1, le=200),
    _: AuthenticatedUser = Depends(require_roles("ADMIN", "SUPER_ADMIN")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[PrivacyAuditLogOut]]:
    return ApiResponse.ok(
        await AccountSecurityService(session).list_privacy_audit_logs(actor_id=None, limit=limit)
    )


@privacy_admin_router.post(
    "/deletions/{deletion_request_id}/execute",
    response_model=ApiResponse[AccountDeletionStatusOut],
)
async def admin_execute_account_deletion(
    deletion_request_id: uuid.UUID,
    request: Request,
    admin: AuthenticatedUser = Depends(require_roles("ADMIN", "SUPER_ADMIN")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[AccountDeletionStatusOut]:
    return ApiResponse.ok(
        await DataLifecycleService(session).execute_account_deletion(
            deletion_request_id, actor_id=admin.id, ip_address=_client_ip(request)
        )
    )
