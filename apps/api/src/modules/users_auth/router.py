import uuid

from fastapi import APIRouter, Body, Cookie, Depends, Header, Query, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.config import get_settings
from core_shared.database import get_db_session
from core_shared.rate_limit import rate_limiter
from core_shared.schemas import ApiResponse
from core_shared.ws_manager import ws_manager
from modules.trust_safety.schemas import CreateReportRequest
from modules.trust_safety.service import TrustSafetyService
from modules.users_auth.dependencies import (
    AuthenticatedUser,
    get_current_user,
    get_optional_user,
    require_permission,
)
from modules.users_auth.schemas import (
    AuthSessionOut,
    AuthTokenOut,
    ChangePasswordRequest,
    DeleteAccountRequest,
    FollowActionOut,
    FollowRequestItemOut,
    FollowStatusOut,
    ForgotPasswordRequest,
    GoogleOAuthCallbackRequest,
    GoogleOAuthUrlOut,
    LoginRequest,
    PrivacySettingsOut,
    RefreshRequest,
    RegisterRequest,
    RegisterResponse,
    ReportUserRequest,
    ResendVerificationRequest,
    ResetPasswordRequest,
    SecurityOverviewOut,
    UpdatePrivacySettingsRequest,
    UpdateProfileRequest,
    UserProfileOut,
    UserSummaryOut,
    VerifyEmailRequest,
)
from modules.users_auth.service import UsersAuthService

auth_router = APIRouter(prefix="/auth", tags=["Auth"])
users_router = APIRouter(prefix="/users", tags=["Users"])

REFRESH_COOKIE_NAME = "vyro_refresh_token"


def _set_refresh_cookie(response: Response, refresh_token: str | None) -> None:
    if not refresh_token:
        return
    settings = get_settings()
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=refresh_token,
        httponly=True,
        secure=settings.app_env == "production",
        samesite="lax",
        max_age=settings.refresh_token_expire_days * 86400,
        path="/",
    )


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@auth_router.post("/register", status_code=201, response_model=ApiResponse[RegisterResponse])
async def register(
    payload: RegisterRequest,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[RegisterResponse]:
    ip = _client_ip(request) or "unknown"
    await rate_limiter.check(f"rl:auth:reg:{ip}", limit=10, window_seconds=900)
    result = await UsersAuthService(session).register(payload)
    return ApiResponse.ok(result)


@auth_router.post("/resend-verification", response_model=ApiResponse[dict[str, object]])
async def resend_verification(
    payload: ResendVerificationRequest,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, object]]:
    ip = _client_ip(request) or "unknown"
    await rate_limiter.check(f"rl:auth:resend:{ip}", limit=5, window_seconds=900)
    settings = get_settings()
    resolved_email, dev_otp = await UsersAuthService(session).resend_verification(payload.email)
    return ApiResponse.ok(
        {
            "sent": True,
            "email": resolved_email,
            "dev_otp_preview": dev_otp if settings.app_env in ("development", "test") else None,
        }
    )


@auth_router.post("/verify-email", response_model=ApiResponse[AuthTokenOut])
async def verify_email(
    payload: VerifyEmailRequest,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[AuthTokenOut]:
    ip = _client_ip(request)
    await rate_limiter.check(f"rl:auth:verify:{ip or 'unknown'}", limit=15, window_seconds=900)
    tokens = await UsersAuthService(session).verify_email(
        payload,
        device_info=request.headers.get("User-Agent"),
        ip_address=ip,
    )
    _set_refresh_cookie(response, tokens.refresh_token)
    return ApiResponse.ok(tokens)


@auth_router.post("/login", response_model=ApiResponse[AuthTokenOut])
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[AuthTokenOut]:
    ip = _client_ip(request)
    await rate_limiter.check(f"rl:auth:login:{ip or 'unknown'}", limit=20, window_seconds=900)
    tokens = await UsersAuthService(session).login(
        payload,
        device_info=request.headers.get("User-Agent"),
        ip_address=ip,
    )
    _set_refresh_cookie(response, tokens.refresh_token)
    return ApiResponse.ok(tokens)


@auth_router.post("/refresh", response_model=ApiResponse[AuthTokenOut])
async def refresh_tokens(
    request: Request,
    response: Response,
    payload: RefreshRequest | None = None,
    cookie_refresh: str | None = Cookie(default=None, alias=REFRESH_COOKIE_NAME),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[AuthTokenOut]:
    # Chống CSRF cho cookie-only refresh khi browser gửi kèm Origin/Referer khác allowlist
    origin = request.headers.get("Origin")
    if origin and origin not in get_settings().allowed_origins:
        from core_shared.exceptions import ForbiddenError

        raise ForbiddenError(code="CSRF_ORIGIN_DENIED", message="Nguồn yêu cầu không được phép.")
    raw_token = (payload.refresh_token if payload else None) or cookie_refresh or ""
    tokens = await UsersAuthService(session).refresh(
        raw_token,
        device_info=request.headers.get("User-Agent"),
        ip_address=_client_ip(request),
    )
    _set_refresh_cookie(response, tokens.refresh_token)
    return ApiResponse.ok(tokens)


@auth_router.post("/logout", response_model=ApiResponse[dict[str, bool]])
async def logout(
    request: Request,
    response: Response,
    all_devices: bool = Query(default=False),
    payload: RefreshRequest | None = None,
    cookie_refresh: str | None = Cookie(default=None, alias=REFRESH_COOKIE_NAME),
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, bool]]:
    raw_token = (payload.refresh_token if payload else None) or cookie_refresh
    await UsersAuthService(session).logout(
        user_id=current_user.id,
        raw_refresh_token=raw_token,
        all_devices=all_devices,
        ip_address=_client_ip(request),
    )
    response.delete_cookie(REFRESH_COOKIE_NAME, path="/")
    return ApiResponse.ok({"revoked": True})


@auth_router.post("/logout-all", response_model=ApiResponse[dict[str, bool]])
async def logout_all(
    request: Request,
    response: Response,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, bool]]:
    await UsersAuthService(session).logout(
        user_id=current_user.id,
        raw_refresh_token=None,
        all_devices=True,
        ip_address=_client_ip(request),
    )
    response.delete_cookie(REFRESH_COOKIE_NAME, path="/")
    return ApiResponse.ok({"revoked": True})


@auth_router.post("/change-password", response_model=ApiResponse[dict[str, bool]])
async def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    response: Response,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, bool]]:
    await UsersAuthService(session).change_password(
        current_user.id,
        payload,
        ip_address=_client_ip(request),
    )
    response.delete_cookie(REFRESH_COOKIE_NAME, path="/")
    return ApiResponse.ok({"changed": True})


@auth_router.post("/forgot-password", response_model=ApiResponse[dict[str, str]])
async def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, str]]:
    ip = _client_ip(request) or "unknown"
    await rate_limiter.check(f"rl:auth:forgot:{ip}", limit=5, window_seconds=900)
    await UsersAuthService(session).forgot_password(payload.email)
    return ApiResponse.ok({"message": "Nếu email tồn tại, hướng dẫn đặt lại mật khẩu đã được gửi."})


@auth_router.post("/reset-password", response_model=ApiResponse[dict[str, bool]])
async def reset_password(
    payload: ResetPasswordRequest,
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, bool]]:
    await UsersAuthService(session).reset_password(payload)
    return ApiResponse.ok({"reset": True})


@auth_router.get("/oauth/google/url", response_model=ApiResponse[GoogleOAuthUrlOut])
async def google_oauth_url(
    code_challenge: str = Query(min_length=32),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[GoogleOAuthUrlOut]:
    return ApiResponse.ok(UsersAuthService(session).build_google_oauth_url(code_challenge))


@auth_router.post("/oauth/google/callback", response_model=ApiResponse[AuthTokenOut])
async def google_oauth_callback(
    payload: GoogleOAuthCallbackRequest,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[AuthTokenOut]:
    tokens = await UsersAuthService(session).google_oauth_callback(
        code=payload.code,
        state=payload.state,
        code_verifier=payload.code_verifier,
        device_info=request.headers.get("User-Agent"),
        ip_address=_client_ip(request),
    )
    _set_refresh_cookie(response, tokens.refresh_token)
    return ApiResponse.ok(tokens)


@auth_router.get("/google/login", response_model=ApiResponse[GoogleOAuthUrlOut])
async def google_login_alias(
    code_challenge: str = Query(min_length=32),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[GoogleOAuthUrlOut]:
    return ApiResponse.ok(UsersAuthService(session).build_google_oauth_url(code_challenge))


@auth_router.get("/google/callback", response_model=ApiResponse[AuthTokenOut])
async def google_callback_alias(
    code: str,
    state: str,
    code_verifier: str,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[AuthTokenOut]:
    tokens = await UsersAuthService(session).google_oauth_callback(
        code=code,
        state=state,
        code_verifier=code_verifier,
        device_info=request.headers.get("User-Agent"),
        ip_address=_client_ip(request),
    )
    _set_refresh_cookie(response, tokens.refresh_token)
    return ApiResponse.ok(tokens)


@auth_router.post("/ws-ticket", response_model=ApiResponse[dict[str, object]])
async def create_ws_ticket(
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> ApiResponse[dict[str, object]]:
    """Cấp vé kết nối WebSocket dùng 1 lần (30s) để không truyền JWT lên URL."""
    ticket, expires_in = await ws_manager.issue_ws_ticket(current_user.id)
    return ApiResponse.ok({"ticket": ticket, "expires_in": expires_in})


@users_router.get("/me", response_model=ApiResponse[UserProfileOut])
async def get_my_profile(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[UserProfileOut]:
    profile = await UsersAuthService(session).get_profile(current_user.username, current_user.id)
    return ApiResponse.ok(profile)


@users_router.patch("/me", response_model=ApiResponse[UserProfileOut])
async def update_me_alias(
    payload: UpdateProfileRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[UserProfileOut]:
    profile = await UsersAuthService(session).update_profile(current_user.id, payload)
    return ApiResponse.ok(profile)


@users_router.patch("/me/profile", response_model=ApiResponse[UserProfileOut])
async def update_my_profile(
    payload: UpdateProfileRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[UserProfileOut]:
    profile = await UsersAuthService(session).update_profile(current_user.id, payload)
    return ApiResponse.ok(profile)


@users_router.get("/me/security", response_model=ApiResponse[SecurityOverviewOut])
async def get_my_security_overview(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[SecurityOverviewOut]:
    return ApiResponse.ok(await UsersAuthService(session).get_security_overview(current_user.id))


@users_router.get("/me/sessions", response_model=ApiResponse[list[AuthSessionOut]])
async def list_my_sessions(
    cookie_refresh: str | None = Cookie(default=None, alias=REFRESH_COOKIE_NAME),
    header_refresh: str | None = Header(default=None, alias="X-Refresh-Token"),
    current_user: AuthenticatedUser = Depends(require_permission("session:manage_own")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[AuthSessionOut]]:
    return ApiResponse.ok(
        await UsersAuthService(session).list_sessions(
            current_user.id,
            current_refresh_token=header_refresh or cookie_refresh,
            current_session_id=current_user.session_id,
        )
    )


@users_router.delete("/me/sessions/{session_id}", response_model=ApiResponse[dict[str, bool]])
async def revoke_my_session(
    session_id: uuid.UUID,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission("session:manage_own")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, bool]]:
    await UsersAuthService(session).revoke_session(
        current_user.id,
        session_id,
        ip_address=_client_ip(request),
    )
    return ApiResponse.ok({"revoked": True})


@users_router.get("/me/privacy", response_model=ApiResponse[PrivacySettingsOut])
async def get_my_privacy(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[PrivacySettingsOut]:
    return ApiResponse.ok(await UsersAuthService(session).get_privacy(current_user.id))


@users_router.patch("/me/privacy", response_model=ApiResponse[PrivacySettingsOut])
async def update_my_privacy(
    payload: UpdatePrivacySettingsRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[PrivacySettingsOut]:
    return ApiResponse.ok(await UsersAuthService(session).update_privacy(current_user.id, payload))


@users_router.get("/me/follow-requests", response_model=ApiResponse[list[FollowRequestItemOut]])
async def list_my_follow_requests(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[FollowRequestItemOut]]:
    return ApiResponse.ok(await UsersAuthService(session).list_follow_requests(current_user.id))


@users_router.post(
    "/me/follow-requests/{follower_id}/approve", response_model=ApiResponse[dict[str, bool]]
)
async def approve_follow_request(
    follower_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, bool]]:
    await UsersAuthService(session).resolve_follow_request(current_user.id, follower_id, True)
    return ApiResponse.ok({"approved": True})


@users_router.post(
    "/me/follow-requests/{follower_id}/reject", response_model=ApiResponse[dict[str, bool]]
)
async def reject_follow_request(
    follower_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, bool]]:
    await UsersAuthService(session).resolve_follow_request(current_user.id, follower_id, False)
    return ApiResponse.ok({"rejected": True})


@users_router.get("/me/blocked", response_model=ApiResponse[list[UserSummaryOut]])
async def list_blocked_users(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[UserSummaryOut]]:
    return ApiResponse.ok(await UsersAuthService(session).list_blocked_users(current_user.id))


@users_router.post("/me/deactivate", response_model=ApiResponse[dict[str, str]])
async def deactivate_my_account(
    response: Response,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, str]]:
    await UsersAuthService(session).deactivate_account(current_user.id)
    response.delete_cookie(REFRESH_COOKIE_NAME, path="/")
    return ApiResponse.ok({"status": "DEACTIVATED"})


@users_router.post("/me/delete-request", response_model=ApiResponse[dict[str, str]])
async def delete_my_account_request(
    payload: DeleteAccountRequest,
    response: Response,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, str]]:
    scheduled = await UsersAuthService(session).request_account_deletion(current_user.id, payload)
    response.delete_cookie(REFRESH_COOKIE_NAME, path="/")
    return ApiResponse.ok({"deletion_scheduled_at": scheduled.isoformat()})


@users_router.delete("/me/account", response_model=ApiResponse[dict[str, str]])
async def delete_my_account_alias(
    response: Response,
    payload: DeleteAccountRequest | None = Body(default=None),
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, str]]:
    req = payload or DeleteAccountRequest()
    scheduled = await UsersAuthService(session).request_account_deletion(current_user.id, req)
    response.delete_cookie(REFRESH_COOKIE_NAME, path="/")
    return ApiResponse.ok({"status": "DEACTIVATED", "deletion_scheduled_at": scheduled.isoformat()})


@users_router.get("/suggestions", response_model=ApiResponse[list[UserSummaryOut]])
async def get_user_suggestions(
    limit: int = Query(default=6, ge=1, le=20),
    viewer: AuthenticatedUser | None = Depends(get_optional_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[UserSummaryOut]]:
    return ApiResponse.ok(
        await UsersAuthService(session).get_suggested_users(
            viewer.id if viewer else None, limit=limit
        )
    )


@users_router.get("/{username}", response_model=ApiResponse[UserProfileOut])
async def get_user_profile(
    username: str,
    viewer: AuthenticatedUser | None = Depends(get_optional_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[UserProfileOut]:
    profile = await UsersAuthService(session).get_profile(username, viewer.id if viewer else None)
    return ApiResponse.ok(profile)


@users_router.post("/{user_id}/follow", response_model=ApiResponse[FollowActionOut])
async def follow_user(
    user_id: uuid.UUID,
    request: Request,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[FollowActionOut]:
    await rate_limiter.check(
        f"rl:follow:{current_user.id}:{_client_ip(request) or 'na'}",
        limit=60,
        window_seconds=60,
    )
    return ApiResponse.ok(await UsersAuthService(session).follow_user(current_user.id, user_id))


@users_router.delete("/{user_id}/follow", response_model=ApiResponse[FollowActionOut])
async def unfollow_user(
    user_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[FollowActionOut]:
    return ApiResponse.ok(await UsersAuthService(session).unfollow_user(current_user.id, user_id))


@users_router.get("/{user_id}/followers", response_model=ApiResponse[list[UserSummaryOut]])
async def list_user_followers(
    user_id: uuid.UUID,
    limit: int = Query(default=20, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
    viewer: AuthenticatedUser | None = Depends(get_optional_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[UserSummaryOut]]:
    return ApiResponse.ok(
        await UsersAuthService(session).list_followers(
            user_id, viewer.id if viewer else None, limit=limit, offset=offset
        )
    )


@users_router.get("/{user_id}/following", response_model=ApiResponse[list[UserSummaryOut]])
async def list_user_following(
    user_id: uuid.UUID,
    limit: int = Query(default=20, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
    viewer: AuthenticatedUser | None = Depends(get_optional_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[UserSummaryOut]]:
    return ApiResponse.ok(
        await UsersAuthService(session).list_following(
            user_id, viewer.id if viewer else None, limit=limit, offset=offset
        )
    )


@users_router.get("/{user_id}/follow-status", response_model=ApiResponse[FollowStatusOut])
async def get_user_follow_status(
    user_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[FollowStatusOut]:
    return ApiResponse.ok(
        await UsersAuthService(session).get_follow_status(user_id, current_user.id)
    )


@users_router.post("/{user_id}/block", response_model=ApiResponse[dict[str, bool]])
async def block_user(
    user_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, bool]]:
    await UsersAuthService(session).block_user(current_user.id, user_id)
    return ApiResponse.ok({"blocked": True})


@users_router.delete("/{user_id}/block", response_model=ApiResponse[dict[str, bool]])
async def unblock_user(
    user_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, bool]]:
    await UsersAuthService(session).unblock_user(current_user.id, user_id)
    return ApiResponse.ok({"blocked": False})


@users_router.post("/{user_id}/report", status_code=201, response_model=ApiResponse[dict[str, str]])
async def report_user(
    user_id: uuid.UUID,
    payload: ReportUserRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, str]]:
    cat = "SEXUAL_EXPLOITATION" if payload.reason_code == "NSFW" else payload.reason_code
    report = await TrustSafetyService(session).create_report(
        current_user.id,
        CreateReportRequest(
            target_type="USER",
            target_id=user_id,
            category=cat,  # type: ignore[arg-type]
            description=payload.description,
        ),
        request=request,
    )
    return ApiResponse.ok({"report_id": str(report.id), "status": report.status})
