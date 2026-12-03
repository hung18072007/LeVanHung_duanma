import uuid

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.database import get_db_session
from core_shared.rate_limit import rate_limiter
from core_shared.schemas import ApiResponse
from modules.trust_safety.schemas import (
    AccountSafetyStatusOut,
    AdminReportDetailOut,
    AppealDecisionRequest,
    AppealOut,
    AssignReportRequest,
    CommunityPolicyOut,
    CopyrightComplaintOut,
    CopyrightDecisionRequest,
    CreateAppealRequest,
    CreateCopyrightComplaintRequest,
    CreateReportRequest,
    CreateRestrictionViolationRequest,
    CreateSuspensionRequest,
    LiftSuspensionRequest,
    ModerationActionRequest,
    ModerationAnalyzeRequest,
    ModerationAuditLogOut,
    ModerationDashboardOverviewOut,
    ModerationEvaluationOut,
    ModerationReviewRequest,
    ModerationTaskOut,
    MutedUserItemOut,
    MuteUserOut,
    MuteUserRequest,
    ReportDecisionRequest,
    ReportEvidenceOut,
    ReportItemOut,
    ReportNoteRequest,
    RestrictedUserItemOut,
    RestrictUserOut,
    RestrictUserRequest,
    SafetyRelationshipOut,
    SpamEventOut,
    UserSafetySummaryAdminOut,
    UserViolationOut,
)
from modules.trust_safety.service import TrustSafetyService
from modules.users_auth.dependencies import (
    AuthenticatedUser,
    get_current_user,
    require_roles,
)

# Mount before users_router trong main.py để /users/me/* không bị match bởi /users/{username}
safety_users_router = APIRouter(prefix="/users", tags=["Trust & Safety — User Controls"])
safety_router = APIRouter(tags=["Trust & Safety"])


# ============================================================
# 1. Mute, Restrict & Safety Status
# ============================================================


@safety_users_router.get("/me/muted", response_model=ApiResponse[list[MutedUserItemOut]])
async def list_my_muted_users(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[MutedUserItemOut]]:
    return ApiResponse.ok(await TrustSafetyService(session).list_muted_users(current_user.id))


@safety_users_router.get("/me/restricted", response_model=ApiResponse[list[RestrictedUserItemOut]])
async def list_my_restricted_users(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[RestrictedUserItemOut]]:
    return ApiResponse.ok(await TrustSafetyService(session).list_restricted_users(current_user.id))


@safety_users_router.get("/me/violations", response_model=ApiResponse[list[UserViolationOut]])
async def list_my_violations(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[UserViolationOut]]:
    return ApiResponse.ok(await TrustSafetyService(session).list_my_violations(current_user.id))


@safety_users_router.get(
    "/me/account-safety-status", response_model=ApiResponse[AccountSafetyStatusOut]
)
async def get_my_account_safety_status(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[AccountSafetyStatusOut]:
    return ApiResponse.ok(
        await TrustSafetyService(session).get_account_safety_status(current_user.id)
    )


@safety_users_router.post("/{user_id}/mute", response_model=ApiResponse[MuteUserOut])
async def mute_user(
    user_id: uuid.UUID,
    payload: MuteUserRequest | None = None,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[MuteUserOut]:
    return ApiResponse.ok(
        await TrustSafetyService(session).mute_user(
            current_user.id, user_id, payload or MuteUserRequest()
        )
    )


@safety_users_router.delete("/{user_id}/mute", response_model=ApiResponse[MuteUserOut])
async def unmute_user(
    user_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[MuteUserOut]:
    return ApiResponse.ok(await TrustSafetyService(session).unmute_user(current_user.id, user_id))


@safety_users_router.post("/{user_id}/restrict", response_model=ApiResponse[RestrictUserOut])
async def restrict_user(
    user_id: uuid.UUID,
    payload: RestrictUserRequest | None = None,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[RestrictUserOut]:
    return ApiResponse.ok(
        await TrustSafetyService(session).restrict_user(
            current_user.id, user_id, payload or RestrictUserRequest()
        )
    )


@safety_users_router.delete("/{user_id}/restrict", response_model=ApiResponse[RestrictUserOut])
async def unrestrict_user(
    user_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[RestrictUserOut]:
    return ApiResponse.ok(
        await TrustSafetyService(session).unrestrict_user(current_user.id, user_id)
    )


@safety_users_router.get(
    "/{user_id}/safety-status", response_model=ApiResponse[SafetyRelationshipOut]
)
async def get_safety_relationship(
    user_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[SafetyRelationshipOut]:
    return ApiResponse.ok(
        await TrustSafetyService(session).get_relationship_status(current_user.id, user_id)
    )


# ============================================================
# 2. Community Policies & Reporting
# ============================================================


@safety_router.get("/safety/policies", response_model=ApiResponse[list[CommunityPolicyOut]])
async def list_community_policies(
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[CommunityPolicyOut]]:
    return ApiResponse.ok(await TrustSafetyService(session).list_policies())


@safety_router.post("/reports", status_code=201, response_model=ApiResponse[ReportItemOut])
async def create_safety_report(
    payload: CreateReportRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[ReportItemOut]:
    await rate_limiter.check(f"rl:report:create:{current_user.id}", limit=25, window_seconds=3600)
    return ApiResponse.ok(
        await TrustSafetyService(session).create_report(current_user.id, payload, request=request)
    )


@safety_router.get("/reports/me", response_model=ApiResponse[list[ReportItemOut]])
async def list_my_reports(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[ReportItemOut]]:
    return ApiResponse.ok(await TrustSafetyService(session).list_my_reports(current_user.id))


# ============================================================
# 3. Moderator Reports & Evidence Access Control
# ============================================================


@safety_router.get(
    "/admin/moderation/reports", response_model=ApiResponse[list[AdminReportDetailOut]]
)
async def admin_list_moderation_reports(
    status: str | None = Query(default=None),
    priority: str | None = Query(default=None),
    category: str | None = Query(default=None),
    q: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    _: AuthenticatedUser = Depends(require_roles("MODERATOR", "ADMIN", "SUPER_ADMIN")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[AdminReportDetailOut]]:
    return ApiResponse.ok(
        await TrustSafetyService(session).admin_list_reports(
            status=status, priority=priority, category=category, q=q, limit=limit
        )
    )


@safety_router.get("/admin/reports/{report_id}", response_model=ApiResponse[AdminReportDetailOut])
async def admin_get_report_detail(
    report_id: uuid.UUID,
    _: AuthenticatedUser = Depends(require_roles("MODERATOR", "ADMIN", "SUPER_ADMIN")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[AdminReportDetailOut]:
    return ApiResponse.ok(await TrustSafetyService(session).admin_get_report(report_id))


@safety_router.patch(
    "/admin/reports/{report_id}/assign", response_model=ApiResponse[AdminReportDetailOut]
)
async def admin_assign_report(
    report_id: uuid.UUID,
    payload: AssignReportRequest,
    request: Request,
    actor: AuthenticatedUser = Depends(require_roles("MODERATOR", "ADMIN", "SUPER_ADMIN")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[AdminReportDetailOut]:
    return ApiResponse.ok(
        await TrustSafetyService(session).admin_assign_report(
            report_id, payload, actor_id=actor.id, actor_role=actor.role, request=request
        )
    )


@safety_router.post(
    "/admin/reports/{report_id}/notes", response_model=ApiResponse[AdminReportDetailOut]
)
async def admin_add_report_note(
    report_id: uuid.UUID,
    payload: ReportNoteRequest,
    request: Request,
    actor: AuthenticatedUser = Depends(require_roles("MODERATOR", "ADMIN", "SUPER_ADMIN")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[AdminReportDetailOut]:
    return ApiResponse.ok(
        await TrustSafetyService(session).admin_add_report_note(
            report_id, payload, actor_id=actor.id, actor_role=actor.role, request=request
        )
    )


@safety_router.post(
    "/admin/reports/{report_id}/decision", response_model=ApiResponse[AdminReportDetailOut]
)
async def admin_decide_report(
    report_id: uuid.UUID,
    payload: ReportDecisionRequest,
    request: Request,
    actor: AuthenticatedUser = Depends(require_roles("MODERATOR", "ADMIN", "SUPER_ADMIN")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[AdminReportDetailOut]:
    return ApiResponse.ok(
        await TrustSafetyService(session).admin_decide_report(
            report_id, payload, actor_id=actor.id, actor_role=actor.role, request=request
        )
    )


@safety_router.get(
    "/moderation/evidence/{evidence_id}", response_model=ApiResponse[ReportEvidenceOut]
)
async def get_signed_report_evidence(
    evidence_id: uuid.UUID,
    expires: int = Query(...),
    token: str = Query(..., min_length=16),
    _: AuthenticatedUser = Depends(require_roles("MODERATOR", "ADMIN", "SUPER_ADMIN")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[ReportEvidenceOut]:
    return ApiResponse.ok(
        await TrustSafetyService(session).get_signed_evidence(
            evidence_id, expires=expires, token=token
        )
    )


# ============================================================
# 4. Content Moderation Engine & Dashboard
# ============================================================


@safety_router.get(
    "/admin/moderation/overview", response_model=ApiResponse[ModerationDashboardOverviewOut]
)
async def admin_moderation_overview(
    _: AuthenticatedUser = Depends(require_roles("MODERATOR", "ADMIN", "SUPER_ADMIN")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[ModerationDashboardOverviewOut]:
    return ApiResponse.ok(await TrustSafetyService(session).admin_dashboard_overview())


@safety_router.get("/admin/moderation/queue", response_model=ApiResponse[list[ModerationTaskOut]])
async def admin_moderation_queue(
    status: str | None = Query(default=None),
    priority: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    _: AuthenticatedUser = Depends(require_roles("MODERATOR", "ADMIN", "SUPER_ADMIN")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[ModerationTaskOut]]:
    return ApiResponse.ok(
        await TrustSafetyService(session).admin_list_queue(
            status=status, priority=priority, limit=limit
        )
    )


@safety_router.post(
    "/admin/moderation/analyze", response_model=ApiResponse[ModerationEvaluationOut]
)
async def admin_analyze_content(
    payload: ModerationAnalyzeRequest,
    actor: AuthenticatedUser = Depends(require_roles("MODERATOR", "ADMIN", "SUPER_ADMIN")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[ModerationEvaluationOut]:
    return ApiResponse.ok(
        await TrustSafetyService(session).evaluate_content(actor_id=actor.id, payload=payload)
    )


@safety_router.post(
    "/admin/moderation/{task_id}/review", response_model=ApiResponse[ModerationTaskOut]
)
async def admin_review_moderation_task(
    task_id: uuid.UUID,
    payload: ModerationReviewRequest,
    request: Request,
    actor: AuthenticatedUser = Depends(require_roles("MODERATOR", "ADMIN", "SUPER_ADMIN")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[ModerationTaskOut]:
    return ApiResponse.ok(
        await TrustSafetyService(session).admin_review_task(
            task_id, payload, actor_id=actor.id, actor_role=actor.role, request=request
        )
    )


@safety_router.post(
    "/admin/moderation/{task_id}/action", response_model=ApiResponse[ModerationTaskOut]
)
async def admin_execute_moderation_action(
    task_id: uuid.UUID,
    payload: ModerationActionRequest,
    request: Request,
    actor: AuthenticatedUser = Depends(require_roles("MODERATOR", "ADMIN", "SUPER_ADMIN")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[ModerationTaskOut]:
    return ApiResponse.ok(
        await TrustSafetyService(session).admin_execute_task_action(
            task_id, payload, actor_id=actor.id, actor_role=actor.role, request=request
        )
    )


@safety_router.get("/admin/moderation/spam-events", response_model=ApiResponse[list[SpamEventOut]])
async def admin_list_spam_events(
    limit: int = Query(default=50, ge=1, le=200),
    _: AuthenticatedUser = Depends(require_roles("MODERATOR", "ADMIN", "SUPER_ADMIN")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[SpamEventOut]]:
    return ApiResponse.ok(await TrustSafetyService(session).admin_list_spam_events(limit=limit))


@safety_router.get(
    "/admin/moderation/audit-logs", response_model=ApiResponse[list[ModerationAuditLogOut]]
)
async def admin_list_moderation_audits(
    limit: int = Query(default=80, ge=1, le=200),
    _: AuthenticatedUser = Depends(require_roles("MODERATOR", "ADMIN", "SUPER_ADMIN")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[ModerationAuditLogOut]]:
    return ApiResponse.ok(await TrustSafetyService(session).admin_list_audit_logs(limit=limit))


# ============================================================
# 5. User Violations, Suspensions & Appeals
# ============================================================


@safety_router.get(
    "/admin/users/{user_id}/violations", response_model=ApiResponse[UserSafetySummaryAdminOut]
)
async def admin_get_user_violations(
    user_id: uuid.UUID,
    _: AuthenticatedUser = Depends(require_roles("MODERATOR", "ADMIN", "SUPER_ADMIN")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[UserSafetySummaryAdminOut]:
    return ApiResponse.ok(await TrustSafetyService(session).admin_user_safety_summary(user_id))


@safety_router.post(
    "/admin/users/{user_id}/restrictions", response_model=ApiResponse[UserViolationOut]
)
async def admin_create_user_restriction(
    user_id: uuid.UUID,
    payload: CreateRestrictionViolationRequest,
    request: Request,
    actor: AuthenticatedUser = Depends(require_roles("MODERATOR", "ADMIN", "SUPER_ADMIN")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[UserViolationOut]:
    return ApiResponse.ok(
        await TrustSafetyService(session).admin_apply_user_restriction(
            user_id, payload, actor_id=actor.id, actor_role=actor.role, request=request
        )
    )


@safety_router.post(
    "/admin/users/{user_id}/suspensions", response_model=ApiResponse[UserSafetySummaryAdminOut]
)
async def admin_create_user_suspension(
    user_id: uuid.UUID,
    payload: CreateSuspensionRequest,
    request: Request,
    actor: AuthenticatedUser = Depends(require_roles("MODERATOR", "ADMIN", "SUPER_ADMIN")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[UserSafetySummaryAdminOut]:
    return ApiResponse.ok(
        await TrustSafetyService(session).admin_suspend_user(
            user_id, payload, actor_id=actor.id, actor_role=actor.role, request=request
        )
    )


@safety_router.post(
    "/admin/users/{user_id}/suspensions/lift",
    response_model=ApiResponse[UserSafetySummaryAdminOut],
)
async def admin_lift_user_suspension(
    user_id: uuid.UUID,
    payload: LiftSuspensionRequest,
    request: Request,
    actor: AuthenticatedUser = Depends(require_roles("MODERATOR", "ADMIN", "SUPER_ADMIN")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[UserSafetySummaryAdminOut]:
    return ApiResponse.ok(
        await TrustSafetyService(session).admin_lift_suspension(
            user_id, payload, actor_id=actor.id, actor_role=actor.role, request=request
        )
    )


@safety_router.post("/appeals", status_code=201, response_model=ApiResponse[AppealOut])
async def submit_appeal(
    payload: CreateAppealRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[AppealOut]:
    await rate_limiter.check(f"rl:appeal:create:{current_user.id}", limit=10, window_seconds=3600)
    return ApiResponse.ok(
        await TrustSafetyService(session).create_appeal(current_user.id, payload, request=request)
    )


@safety_router.get("/appeals/me", response_model=ApiResponse[list[AppealOut]])
async def list_my_appeals(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[AppealOut]]:
    return ApiResponse.ok(await TrustSafetyService(session).list_my_appeals(current_user.id))


@safety_router.get("/admin/appeals", response_model=ApiResponse[list[AppealOut]])
async def admin_list_appeals(
    status: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    _: AuthenticatedUser = Depends(require_roles("MODERATOR", "ADMIN", "SUPER_ADMIN")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[AppealOut]]:
    return ApiResponse.ok(
        await TrustSafetyService(session).admin_list_appeals(status=status, limit=limit)
    )


@safety_router.post("/admin/appeals/{appeal_id}/decision", response_model=ApiResponse[AppealOut])
async def admin_decide_appeal(
    appeal_id: uuid.UUID,
    payload: AppealDecisionRequest,
    request: Request,
    actor: AuthenticatedUser = Depends(require_roles("MODERATOR", "ADMIN", "SUPER_ADMIN")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[AppealOut]:
    return ApiResponse.ok(
        await TrustSafetyService(session).admin_decide_appeal(
            appeal_id, payload, reviewer_id=actor.id, reviewer_role=actor.role, request=request
        )
    )


# ============================================================
# 6. Copyright Complaints
# ============================================================


@safety_router.post(
    "/copyright/complaints", status_code=201, response_model=ApiResponse[CopyrightComplaintOut]
)
async def create_copyright_complaint(
    payload: CreateCopyrightComplaintRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[CopyrightComplaintOut]:
    await rate_limiter.check(f"rl:copyright:{current_user.id}", limit=15, window_seconds=3600)
    return ApiResponse.ok(
        await TrustSafetyService(session).create_copyright_complaint(
            current_user.id, payload, request=request
        )
    )


@safety_router.get(
    "/copyright/complaints/me", response_model=ApiResponse[list[CopyrightComplaintOut]]
)
async def list_my_copyright_complaints(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[CopyrightComplaintOut]]:
    return ApiResponse.ok(
        await TrustSafetyService(session).list_my_copyright_complaints(current_user.id)
    )


@safety_router.get(
    "/admin/copyright/complaints", response_model=ApiResponse[list[CopyrightComplaintOut]]
)
async def admin_list_copyright_complaints(
    status: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    _: AuthenticatedUser = Depends(require_roles("MODERATOR", "ADMIN", "SUPER_ADMIN")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[CopyrightComplaintOut]]:
    return ApiResponse.ok(
        await TrustSafetyService(session).admin_list_copyright_complaints(
            status=status, limit=limit
        )
    )


@safety_router.post(
    "/admin/copyright/complaints/{complaint_id}/decision",
    response_model=ApiResponse[CopyrightComplaintOut],
)
async def admin_decide_copyright_complaint(
    complaint_id: uuid.UUID,
    payload: CopyrightDecisionRequest,
    request: Request,
    actor: AuthenticatedUser = Depends(require_roles("MODERATOR", "ADMIN", "SUPER_ADMIN")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[CopyrightComplaintOut]:
    return ApiResponse.ok(
        await TrustSafetyService(session).admin_decide_copyright(
            complaint_id, payload, actor_id=actor.id, actor_role=actor.role, request=request
        )
    )
