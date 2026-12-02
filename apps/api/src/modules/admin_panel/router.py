import contextlib
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Body, Depends, Query, Request
from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.config import get_settings
from core_shared.database import generate_uuid7, get_db_session
from core_shared.exceptions import ConflictError, ForbiddenError, NotFoundError
from core_shared.models import AuditLog, SystemConfig
from core_shared.schemas import ApiResponse
from core_shared.storage import StorageAdapter
from modules.admin_panel.models import ContentReport
from modules.admin_panel.schemas import (
    AdminAIOverviewOut,
    AdminDeleteReasonRequest,
    AdminOverviewOut,
    AdminPayoutItemOut,
    AdminReportItemOut,
    AdminResolvePayoutRequest,
    AdminStorageCleanupOut,
    AdminStorageCleanupRequest,
    AdminStorageSummaryOut,
    AdminUpdateAIConfigRequest,
    AdminUserItemOut,
    AuditLogItemOut,
    ResolveReportRequest,
    SystemConfigItemOut,
    UpdateSystemConfigRequest,
    UpdateUserStatusRequest,
)
from modules.ai_studio.models import AIPendingAction, AIUsageLog
from modules.creator_economy.models import CreatorWallet, PayoutRequest, WalletLedgerEntry
from modules.media_pipeline.models import MediaAsset
from modules.social_feed.models import Comment, Post
from modules.users_auth.dependencies import (
    AuthenticatedUser,
    require_permission,
    require_roles,
)
from modules.users_auth.models import User, UserProfile

router = APIRouter(prefix="/admin", tags=["Admin Panel"])


def _write_audit(
    session: AsyncSession,
    *,
    actor_id: uuid.UUID,
    action: str,
    target_type: str,
    target_id: str,
    diff_json: dict[str, object],
    reason: str,
    request: Request,
) -> None:
    session.add(
        AuditLog(
            id=generate_uuid7(),
            actor_id=actor_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            diff_json=diff_json,
            reason=reason,
            ip_address=request.client.host if request.client else None,
        )
    )


@router.get("/stats/overview", response_model=ApiResponse[AdminOverviewOut])
async def admin_overview(
    _: AuthenticatedUser = Depends(require_permission("admin:overview")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[AdminOverviewOut]:
    total_users = (
        await session.execute(select(func.count(User.id)).where(User.deleted_at.is_(None)))
    ).scalar_one()
    total_posts = (
        await session.execute(select(func.count(Post.id)).where(Post.deleted_at.is_(None)))
    ).scalar_one()
    open_reports = (
        await session.execute(
            select(func.count(ContentReport.id)).where(ContentReport.status == "OPEN")
        )
    ).scalar_one()
    media_stats = (
        await session.execute(
            select(
                func.count(MediaAsset.id),
                func.coalesce(func.sum(MediaAsset.size_bytes), 0),
            ).where(MediaAsset.status != "DELETED")
        )
    ).one()

    return ApiResponse.ok(
        AdminOverviewOut(
            total_users=int(total_users),
            total_posts=int(total_posts),
            open_reports=int(open_reports),
            total_media_assets=int(media_stats[0]),
            total_media_bytes=int(media_stats[1]),
        )
    )


@router.get("/users", response_model=ApiResponse[list[AdminUserItemOut]])
async def admin_list_users(
    q: str | None = Query(default=None),
    status: str | None = Query(default=None),
    limit: int = Query(default=30, ge=1, le=100),
    _: AuthenticatedUser = Depends(require_roles("MODERATOR", "ADMIN", "SUPER_ADMIN")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[AdminUserItemOut]]:
    stmt = (
        select(User, UserProfile)
        .join(UserProfile, User.id == UserProfile.user_id)
        .where(User.deleted_at.is_(None))
    )
    if q:
        pat = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                User.username.ilike(pat), User.email.ilike(pat), UserProfile.display_name.ilike(pat)
            )
        )
    if status:
        stmt = stmt.where(User.status == status)
    rows = (await session.execute(stmt.order_by(User.created_at.desc()).limit(limit))).all()
    return ApiResponse.ok(
        [
            AdminUserItemOut(
                id=u.id,
                email=u.email,
                username=u.username,
                display_name=p.display_name,
                role=u.role,
                status=u.status,
                is_verified=p.is_verified,
                created_at=u.created_at,
            )
            for u, p in rows
        ]
    )


@router.patch("/users/{user_id}/status", response_model=ApiResponse[AdminUserItemOut])
async def admin_update_user_status(
    user_id: uuid.UUID,
    payload: UpdateUserStatusRequest,
    request: Request,
    actor: AuthenticatedUser = Depends(require_roles("MODERATOR", "ADMIN", "SUPER_ADMIN")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[AdminUserItemOut]:
    if payload.status == "BANNED" and actor.role == "MODERATOR":
        raise ForbiddenError(
            code="ADMIN_REQUIRED",
            message="Chỉ ADMIN/SUPER_ADMIN mới được cấm vĩnh viễn tài khoản.",
        )

    row = (
        await session.execute(
            select(User, UserProfile)
            .join(UserProfile, User.id == UserProfile.user_id)
            .where(User.id == user_id, User.deleted_at.is_(None))
        )
    ).one_or_none()
    if row is None:
        raise NotFoundError(code="USER_NOT_FOUND", message="Không tìm thấy tài khoản.")

    user, profile = row
    before = {"status": user.status, "is_verified": profile.is_verified}
    user.status = payload.status
    user.suspended_until = (
        datetime.now(UTC) + timedelta(days=payload.suspended_days or 7)
        if payload.status == "SUSPENDED"
        else None
    )
    if payload.is_verified is not None:
        profile.is_verified = payload.is_verified

    _write_audit(
        session,
        actor_id=actor.id,
        action=f"USER_STATUS_{payload.status}",
        target_type="USER",
        target_id=str(user.id),
        diff_json={
            "before": before,
            "after": {"status": user.status, "is_verified": profile.is_verified},
        },
        reason=payload.reason,
        request=request,
    )
    await session.commit()
    return ApiResponse.ok(
        AdminUserItemOut(
            id=user.id,
            email=user.email,
            username=user.username,
            display_name=profile.display_name,
            role=user.role,
            status=user.status,
            is_verified=profile.is_verified,
            created_at=user.created_at,
        )
    )


@router.get("/reports", response_model=ApiResponse[list[AdminReportItemOut]])
async def admin_list_reports(
    status: str = Query(default="OPEN"),
    limit: int = Query(default=50, ge=1, le=100),
    _: AuthenticatedUser = Depends(require_roles("MODERATOR", "ADMIN", "SUPER_ADMIN")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[AdminReportItemOut]]:
    rows = (
        (
            await session.execute(
                select(ContentReport)
                .where(ContentReport.status == status)
                .order_by(ContentReport.created_at.asc())
                .limit(limit)
            )
        )
        .scalars()
        .all()
    )
    return ApiResponse.ok(
        [
            AdminReportItemOut(
                id=r.id,
                reporter_id=r.reporter_id,
                source=r.source,
                target_type=r.target_type,
                target_id=r.target_id,
                reason_code=r.reason_code,
                description=r.description,
                status=r.status,
                resolution_note=r.resolution_note,
                created_at=r.created_at,
            )
            for r in rows
        ]
    )


@router.post("/reports/{report_id}/resolve", response_model=ApiResponse[AdminReportItemOut])
async def admin_resolve_report(
    report_id: uuid.UUID,
    payload: ResolveReportRequest,
    request: Request,
    actor: AuthenticatedUser = Depends(require_roles("MODERATOR", "ADMIN", "SUPER_ADMIN")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[AdminReportItemOut]:
    report = (
        await session.execute(select(ContentReport).where(ContentReport.id == report_id))
    ).scalar_one_or_none()
    if report is None:
        raise NotFoundError(code="REPORT_NOT_FOUND", message="Không tìm thấy báo cáo.")

    now = datetime.now(UTC)
    if payload.decision == "DISMISSED":
        report.status = "DISMISSED"
    else:
        report.status = "RESOLVED_ACTIONED"
        if payload.decision == "REMOVE_TARGET":
            if report.target_type == "POST":
                post = (
                    await session.execute(select(Post).where(Post.id == report.target_id))
                ).scalar_one_or_none()
                if post is not None:
                    post.moderation_status = "REMOVED"
                    post.deleted_at = now
            elif report.target_type == "COMMENT":
                comment = (
                    await session.execute(select(Comment).where(Comment.id == report.target_id))
                ).scalar_one_or_none()
                if comment is not None:
                    comment.deleted_at = now
        elif payload.decision in ("SUSPEND_TARGET_USER", "BAN_TARGET_USER"):
            target_user_id: uuid.UUID | None = None
            if report.target_type == "USER":
                target_user_id = report.target_id
            elif report.target_type == "POST":
                post = (
                    await session.execute(select(Post).where(Post.id == report.target_id))
                ).scalar_one_or_none()
                if post is not None:
                    target_user_id = post.author_id
                    post.moderation_status = "REMOVED"
                    post.deleted_at = now
            if target_user_id is not None:
                user = (
                    await session.execute(select(User).where(User.id == target_user_id))
                ).scalar_one_or_none()
                if user is not None:
                    user.status = "BANNED" if payload.decision == "BAN_TARGET_USER" else "SUSPENDED"

    report.assigned_moderator_id = actor.id
    report.resolution_note = payload.resolution_note
    report.resolved_at = now

    _write_audit(
        session,
        actor_id=actor.id,
        action=f"REPORT_RESOLVE_{payload.decision}",
        target_type="REPORT",
        target_id=str(report.id),
        diff_json={"target_type": report.target_type, "target_id": str(report.target_id)},
        reason=payload.resolution_note,
        request=request,
    )
    await session.commit()
    return ApiResponse.ok(
        AdminReportItemOut(
            id=report.id,
            reporter_id=report.reporter_id,
            source=report.source,
            target_type=report.target_type,
            target_id=report.target_id,
            reason_code=report.reason_code,
            description=report.description,
            status=report.status,
            resolution_note=report.resolution_note,
            created_at=report.created_at,
        )
    )


@router.delete("/posts/{post_id}", response_model=ApiResponse[dict[str, bool]])
async def admin_remove_post(
    post_id: uuid.UUID,
    payload: AdminDeleteReasonRequest,
    request: Request,
    actor: AuthenticatedUser = Depends(require_roles("MODERATOR", "ADMIN", "SUPER_ADMIN")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, bool]]:
    post = (
        await session.execute(select(Post).where(Post.id == post_id, Post.deleted_at.is_(None)))
    ).scalar_one_or_none()
    if post is None:
        raise NotFoundError(code="POST_NOT_FOUND", message="Không tìm thấy bài đăng.")
    post.moderation_status = "REMOVED"
    post.deleted_at = datetime.now(UTC)
    _write_audit(
        session,
        actor_id=actor.id,
        action="POST_REMOVE",
        target_type="POST",
        target_id=str(post.id),
        diff_json={"author_id": str(post.author_id)},
        reason=payload.reason,
        request=request,
    )
    await session.commit()
    return ApiResponse.ok({"removed": True})


@router.get("/configs", response_model=ApiResponse[list[SystemConfigItemOut]])
async def admin_list_configs(
    _: AuthenticatedUser = Depends(require_roles("ADMIN", "SUPER_ADMIN")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[SystemConfigItemOut]]:
    rows = (
        (await session.execute(select(SystemConfig).order_by(SystemConfig.config_key.asc())))
        .scalars()
        .all()
    )
    return ApiResponse.ok(
        [
            SystemConfigItemOut(
                config_key=c.config_key,
                config_value_json=c.config_value_json,
                description=c.description,
                updated_at=c.updated_at,
            )
            for c in rows
        ]
    )


@router.put("/configs/{config_key}", response_model=ApiResponse[SystemConfigItemOut])
async def admin_update_config(
    config_key: str,
    payload: UpdateSystemConfigRequest,
    request: Request,
    actor: AuthenticatedUser = Depends(require_roles("ADMIN", "SUPER_ADMIN")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[SystemConfigItemOut]:
    row = (
        await session.execute(select(SystemConfig).where(SystemConfig.config_key == config_key))
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError(code="CONFIG_NOT_FOUND", message="Không tìm thấy khóa cấu hình.")

    before = row.config_value_json
    row.config_value_json = payload.config_value_json
    row.updated_by = actor.id
    _write_audit(
        session,
        actor_id=actor.id,
        action="CONFIG_UPDATE",
        target_type="SYSTEM_CONFIG",
        target_id=config_key,
        diff_json={"before": before, "after": payload.config_value_json},
        reason=payload.reason,
        request=request,
    )
    await session.commit()
    return ApiResponse.ok(
        SystemConfigItemOut(
            config_key=row.config_key,
            config_value_json=row.config_value_json,
            description=row.description,
            updated_at=row.updated_at,
        )
    )


@router.get("/audit-logs", response_model=ApiResponse[list[AuditLogItemOut]])
async def admin_list_audit_logs(
    limit: int = Query(default=50, ge=1, le=200),
    _: AuthenticatedUser = Depends(require_permission("admin:audit_read")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[AuditLogItemOut]]:
    rows = (
        (await session.execute(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit)))
        .scalars()
        .all()
    )
    return ApiResponse.ok(
        [
            AuditLogItemOut(
                id=a.id,
                actor_id=a.actor_id,
                action=a.action,
                target_type=a.target_type,
                target_id=a.target_id,
                diff_json=a.diff_json,
                reason=a.reason,
                ip_address=a.ip_address,
                created_at=a.created_at,
            )
            for a in rows
        ]
    )


async def _build_ai_overview(session: AsyncSession) -> AdminAIOverviewOut:
    settings = get_settings()
    enabled_row = (
        await session.execute(select(SystemConfig).where(SystemConfig.config_key == "ai.enabled"))
    ).scalar_one_or_none()
    ai_enabled = (
        True if enabled_row is None else bool(enabled_row.config_value_json.get("enabled", True))
    )

    limit_row = (
        await session.execute(
            select(SystemConfig).where(SystemConfig.config_key == "ai.daily_request_limit")
        )
    ).scalar_one_or_none()
    daily_limit = (
        int(limit_row.config_value_json["limit"])
        if limit_row is not None and isinstance(limit_row.config_value_json.get("limit"), int)
        else settings.ai_daily_request_limit
    )

    since = datetime.now(UTC) - timedelta(hours=24)
    usage_rows = (
        (await session.execute(select(AIUsageLog).where(AIUsageLog.created_at >= since)))
        .scalars()
        .all()
    )
    by_agent: dict[str, int] = {}
    total_tokens = 0
    total_cost = 0.0
    for row in usage_rows:
        by_agent[row.agent_name] = by_agent.get(row.agent_name, 0) + 1
        total_tokens += row.tokens_in + row.tokens_out
        total_cost += float(row.estimated_cost_usd)

    pending_count = int(
        (
            await session.execute(
                select(func.count(AIPendingAction.id)).where(
                    AIPendingAction.status == "AWAITING_CONFIRMATION"
                )
            )
        ).scalar_one()
        or 0
    )

    return AdminAIOverviewOut(
        ai_enabled=ai_enabled,
        daily_request_limit=daily_limit,
        total_requests_24h=len(usage_rows),
        total_tokens_24h=total_tokens,
        estimated_cost_usd_24h=round(total_cost, 4),
        pending_actions_count=pending_count,
        by_agent=by_agent,
    )


@router.get("/ai/overview", response_model=ApiResponse[AdminAIOverviewOut])
async def admin_ai_overview(
    _: AuthenticatedUser = Depends(require_roles("ADMIN", "SUPER_ADMIN")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[AdminAIOverviewOut]:
    return ApiResponse.ok(await _build_ai_overview(session))


@router.patch("/ai/config", response_model=ApiResponse[AdminAIOverviewOut])
async def admin_update_ai_config(
    payload: AdminUpdateAIConfigRequest,
    request: Request,
    actor: AuthenticatedUser = Depends(require_roles("ADMIN", "SUPER_ADMIN")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[AdminAIOverviewOut]:
    diff: dict[str, object] = {}

    if payload.enabled is not None:
        row = (
            await session.execute(
                select(SystemConfig).where(SystemConfig.config_key == "ai.enabled")
            )
        ).scalar_one_or_none()
        before = True if row is None else bool(row.config_value_json.get("enabled", True))
        if row is None:
            session.add(
                SystemConfig(
                    config_key="ai.enabled",
                    config_value_json={"enabled": payload.enabled},
                    description="Bật/tắt toàn bộ AI Chatbot & Agents (Kill-switch)",
                    updated_by=actor.id,
                )
            )
        else:
            row.config_value_json = {"enabled": payload.enabled}
            row.updated_by = actor.id
        diff["ai.enabled"] = {"before": before, "after": payload.enabled}

    if payload.daily_request_limit is not None:
        row_limit = (
            await session.execute(
                select(SystemConfig).where(SystemConfig.config_key == "ai.daily_request_limit")
            )
        ).scalar_one_or_none()
        before_limit = (
            get_settings().ai_daily_request_limit
            if row_limit is None
            else row_limit.config_value_json.get("limit")
        )
        if row_limit is None:
            session.add(
                SystemConfig(
                    config_key="ai.daily_request_limit",
                    config_value_json={"limit": payload.daily_request_limit},
                    description="Giới hạn số yêu cầu AI mỗi ngày cho từng tài khoản",
                    updated_by=actor.id,
                )
            )
        else:
            row_limit.config_value_json = {"limit": payload.daily_request_limit}
            row_limit.updated_by = actor.id
        diff["ai.daily_request_limit"] = {
            "before": before_limit,
            "after": payload.daily_request_limit,
        }

    _write_audit(
        session,
        actor_id=actor.id,
        action="AI_CONFIG_UPDATE",
        target_type="SYSTEM_CONFIG",
        target_id="ai",
        diff_json=diff,
        reason=payload.reason,
        request=request,
    )
    await session.commit()
    return ApiResponse.ok(await _build_ai_overview(session))


@router.get("/ai/usage", response_model=ApiResponse[dict[str, object]])
async def admin_ai_usage(
    days: int = Query(default=30, ge=1, le=90),
    _: AuthenticatedUser = Depends(require_roles("ADMIN", "SUPER_ADMIN")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, object]]:
    from datetime import timedelta
    from typing import Any

    from modules.ai_studio.models import AIUsageLog

    now = datetime.now(UTC)
    since_window = now - timedelta(days=days)
    since_today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    since_7d = now - timedelta(days=7)

    rows = (
        (await session.execute(select(AIUsageLog).where(AIUsageLog.created_at >= since_window)))
        .scalars()
        .all()
    )

    daily_map: dict[str, dict[str, Any]] = {}
    by_provider: dict[str, dict[str, Any]] = {}
    by_model: dict[str, dict[str, Any]] = {}
    latencies: list[int] = []
    failed_count = 0
    today_requests = 0
    seven_d_requests = 0
    total_tokens = 0
    total_cost_usd = 0.0

    for row in rows:
        created = _ensure_utc(row.created_at)
        day_key = created.strftime("%Y-%m-%d")
        day_bucket = daily_map.setdefault(
            day_key,
            {"date": day_key, "requests": 0, "tokens": 0, "cost_usd": 0.0, "errors": 0},
        )
        day_bucket["requests"] = int(day_bucket["requests"]) + 1
        tokens = row.tokens_in + row.tokens_out
        cost = float(row.estimated_cost_usd)
        day_bucket["tokens"] = int(day_bucket["tokens"]) + tokens
        day_bucket["cost_usd"] = round(float(day_bucket["cost_usd"]) + cost, 6)
        if row.status != "SUCCESS":
            day_bucket["errors"] = int(day_bucket["errors"]) + 1
            failed_count += 1
        if created >= since_today:
            today_requests += 1
        if created >= since_7d:
            seven_d_requests += 1
        if row.latency_ms and row.latency_ms > 0:
            latencies.append(row.latency_ms)

        total_tokens += tokens
        total_cost_usd += cost

        prov_bucket = by_provider.setdefault(
            row.provider,
            {"provider": row.provider, "requests": 0, "tokens": 0, "cost_usd": 0.0, "errors": 0},
        )
        prov_bucket["requests"] = int(prov_bucket["requests"]) + 1
        prov_bucket["tokens"] = int(prov_bucket["tokens"]) + tokens
        prov_bucket["cost_usd"] = round(float(prov_bucket["cost_usd"]) + cost, 6)
        if row.status != "SUCCESS":
            prov_bucket["errors"] = int(prov_bucket["errors"]) + 1

        mod_bucket = by_model.setdefault(
            row.model,
            {
                "model": row.model,
                "provider": row.provider,
                "requests": 0,
                "tokens": 0,
                "cost_usd": 0.0,
            },
        )
        mod_bucket["requests"] = int(mod_bucket["requests"]) + 1
        mod_bucket["tokens"] = int(mod_bucket["tokens"]) + tokens
        mod_bucket["cost_usd"] = round(float(mod_bucket["cost_usd"]) + cost, 6)

    total_req = len(rows)
    avg_latency_ms = int(sum(latencies) / len(latencies)) if latencies else 0
    error_rate = round((failed_count / total_req) * 100, 2) if total_req else 0.0

    return ApiResponse.ok(
        {
            "window_days": days,
            "today_requests": today_requests,
            "requests_7d": seven_d_requests,
            "requests_total": total_req,
            "total_tokens": total_tokens,
            "estimated_cost_usd": round(total_cost_usd, 6),
            "error_count": failed_count,
            "error_rate_pct": error_rate,
            "avg_latency_ms": avg_latency_ms,
            "daily_series": sorted(daily_map.values(), key=lambda x: str(x["date"])),
            "by_provider": list(by_provider.values()),
            "by_model": list(by_model.values()),
        }
    )


@router.get("/ai/providers", response_model=ApiResponse[dict[str, object]])
async def admin_ai_providers(
    _: AuthenticatedUser = Depends(require_roles("ADMIN", "SUPER_ADMIN")),
) -> ApiResponse[dict[str, object]]:
    from modules.ai_studio.providers import (
        PROVIDER_ADAPTERS,
        list_allowed_models,
        resolve_default_provider_and_model,
    )

    default_provider, default_model = resolve_default_provider_and_model()
    providers = [
        {
            "id": pid,
            "configured": adapter.is_configured(),
            "is_default": pid == default_provider,
        }
        for pid, adapter in PROVIDER_ADAPTERS.items()
    ]
    return ApiResponse.ok(
        {
            "default_provider": default_provider,
            "default_model": default_model,
            "providers": providers,
            "models": list_allowed_models(),
        }
    )


@router.get("/ai/health", response_model=ApiResponse[dict[str, object]])
async def admin_ai_health(
    _: AuthenticatedUser = Depends(require_roles("ADMIN", "SUPER_ADMIN")),
) -> ApiResponse[dict[str, object]]:
    from modules.ai_studio.providers import PROVIDER_ADAPTERS, resolve_default_provider_and_model

    checks: list[dict[str, object]] = []
    for adapter in PROVIDER_ADAPTERS.values():
        checks.append(await adapter.health_check())
    default_provider, default_model = resolve_default_provider_and_model()
    return ApiResponse.ok(
        {
            "status": (
                "HEALTHY"
                if any(bool(c.get("healthy")) or c.get("status") == "HEALTHY" for c in checks)
                else "DEGRADED"
            ),
            "default_provider": default_provider,
            "default_model": default_model,
            "providers": checks,
        }
    )


def _ensure_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt


@router.get("/storage/summary", response_model=ApiResponse[AdminStorageSummaryOut])
async def admin_storage_summary(
    _: AuthenticatedUser = Depends(require_roles("ADMIN", "SUPER_ADMIN")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[AdminStorageSummaryOut]:
    now = datetime.now(UTC)
    rows = (await session.execute(select(MediaAsset))).scalars().all()
    by_status: dict[str, int] = {}
    total_bytes = 0
    stale_count = 0
    stale_bytes = 0
    for asset in rows:
        by_status[asset.status] = by_status.get(asset.status, 0) + 1
        sz = int(asset.processed_size_bytes or asset.size_bytes or 0)
        total_bytes += sz
        is_expired_upload = (
            asset.status in {"INITIATED", "UPLOADING"}
            and asset.expires_at is not None
            and _ensure_utc(asset.expires_at) < now
        )
        if asset.status == "FAILED" or is_expired_upload:
            stale_count += 1
            stale_bytes += sz

    return ApiResponse.ok(
        AdminStorageSummaryOut(
            total_assets=len(rows),
            total_bytes=total_bytes,
            by_status=by_status,
            stale_orphan_count=stale_count,
            stale_orphan_bytes=stale_bytes,
        )
    )


@router.post("/storage/cleanup", response_model=ApiResponse[AdminStorageCleanupOut])
async def admin_storage_cleanup(
    request: Request,
    payload: AdminStorageCleanupRequest = Body(default_factory=AdminStorageCleanupRequest),
    actor: AuthenticatedUser = Depends(require_roles("ADMIN", "SUPER_ADMIN")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[AdminStorageCleanupOut]:
    now = datetime.now(UTC)
    rows = (
        (
            await session.execute(
                select(MediaAsset).where(
                    MediaAsset.status.in_(("INITIATED", "UPLOADING", "FAILED"))
                )
            )
        )
        .scalars()
        .all()
    )
    storage = StorageAdapter()
    cleaned = 0
    freed = 0
    for asset in rows:
        is_expired_upload = (
            asset.status in {"INITIATED", "UPLOADING"}
            and asset.expires_at is not None
            and _ensure_utc(asset.expires_at) < now
        )
        should_clean = is_expired_upload or (payload.include_failed and asset.status == "FAILED")
        if not should_clean:
            continue
        if asset.quarantine_key:
            with contextlib.suppress(Exception):
                storage.delete_object(storage.quarantine_bucket, asset.quarantine_key)
        freed += int(asset.processed_size_bytes or asset.size_bytes or 0)
        asset.status = "DELETED"
        cleaned += 1

    _write_audit(
        session,
        actor_id=actor.id,
        action="STORAGE_CLEANUP",
        target_type="STORAGE",
        target_id="media_assets",
        diff_json={"cleaned_count": cleaned, "freed_bytes": freed},
        reason=payload.reason,
        request=request,
    )
    await session.commit()
    return ApiResponse.ok(
        AdminStorageCleanupOut(cleaned=cleaned, cleaned_count=cleaned, freed_bytes=freed)
    )


@router.get("/payouts", response_model=ApiResponse[list[AdminPayoutItemOut]])
async def admin_list_payouts(
    status_filter: str | None = Query(default=None, alias="status"),
    _: AuthenticatedUser = Depends(require_roles("ADMIN", "SUPER_ADMIN")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[AdminPayoutItemOut]]:
    stmt = select(PayoutRequest)
    if status_filter:
        stmt = stmt.where(PayoutRequest.status == status_filter)
    rows = (
        (await session.execute(stmt.order_by(PayoutRequest.created_at.desc()).limit(100)))
        .scalars()
        .all()
    )
    return ApiResponse.ok(
        [
            AdminPayoutItemOut(
                id=p.id,
                user_id=p.user_id,
                amount=int(p.amount),
                destination_info=p.destination_info,
                status=p.status,
                review_note=p.review_note,
                created_at=p.created_at,
                reviewed_at=p.reviewed_at,
            )
            for p in rows
        ]
    )


@router.post("/payouts/{payout_id}/resolve", response_model=ApiResponse[AdminPayoutItemOut])
async def admin_resolve_payout(
    payout_id: uuid.UUID,
    payload: AdminResolvePayoutRequest,
    request: Request,
    actor: AuthenticatedUser = Depends(require_roles("ADMIN", "SUPER_ADMIN")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[AdminPayoutItemOut]:
    payout = (
        await session.execute(select(PayoutRequest).where(PayoutRequest.id == payout_id))
    ).scalar_one_or_none()
    if payout is None:
        raise NotFoundError(code="PAYOUT_NOT_FOUND", message="Không tìm thấy yêu cầu rút tiền.")
    if payout.status != "PENDING":
        raise ConflictError(
            code="PAYOUT_ALREADY_RESOLVED", message="Yêu cầu rút tiền đã được xử lý trước đó."
        )

    now = datetime.now(UTC)
    if payload.decision == "APPROVE":
        await session.execute(
            update(CreatorWallet)
            .where(CreatorWallet.user_id == payout.user_id)
            .values(pending_balance=CreatorWallet.pending_balance - payout.amount)
        )
        payout.status = "APPROVED"
    else:
        await session.execute(
            update(CreatorWallet)
            .where(CreatorWallet.user_id == payout.user_id)
            .values(
                pending_balance=CreatorWallet.pending_balance - payout.amount,
                available_balance=CreatorWallet.available_balance + payout.amount,
            )
        )
        refreshed = (
            await session.execute(
                select(CreatorWallet).where(CreatorWallet.user_id == payout.user_id)
            )
        ).scalar_one()
        session.add(
            WalletLedgerEntry(
                id=generate_uuid7(),
                wallet_user_id=payout.user_id,
                entry_type="REFUND",
                amount=int(payout.amount),
                balance_after=int(refreshed.available_balance),
                reference_id=payout.id,
                note=f"Hoàn tiền yêu cầu rút tiền bị từ chối: {payload.review_note[:150]}",
                idempotency_key=f"payout-refund:{payout.id}",
            )
        )
        payout.status = "REJECTED"

    payout.reviewed_by = actor.id
    payout.review_note = payload.review_note
    payout.reviewed_at = now

    _write_audit(
        session,
        actor_id=actor.id,
        action=f"PAYOUT_{payload.decision}",
        target_type="PAYOUT",
        target_id=str(payout.id),
        diff_json={"amount": int(payout.amount), "user_id": str(payout.user_id)},
        reason=payload.review_note,
        request=request,
    )
    await session.commit()
    return ApiResponse.ok(
        AdminPayoutItemOut(
            id=payout.id,
            user_id=payout.user_id,
            amount=int(payout.amount),
            destination_info=payout.destination_info,
            status=payout.status,
            review_note=payout.review_note,
            created_at=payout.created_at,
            reviewed_at=payout.reviewed_at,
        )
    )
