import hashlib
import hmac
import time
import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.config import get_settings
from core_shared.database import generate_uuid7
from core_shared.exceptions import ForbiddenError
from core_shared.models import AuditLog
from modules.trust_safety.models import (
    ModerationAuditLog,
    ModerationPolicy,
    UserSuspension,
    UserViolation,
)
from modules.users_auth.models import User

DEFAULT_POLICIES: tuple[dict[str, Any], ...] = (
    {
        "policy_code": "VYRO_SPAM_SCAM",
        "version": "v1.0",
        "title": "Chống Spam, Lừa đảo & Thao túng tương tác",
        "category": "SPAM",
        "severity_default": "MEDIUM",
        "description": (
            "Cấm phát tán nội dung lặp hàng loạt, liên kết lừa đảo, "
            "chiếm đoạt tài sản hoặc thao túng follow/like/bình luận."
        ),
        "rules_json": {"auto_hold_threshold": 0.85, "requires_multi_signal_for_limit": True},
    },
    {
        "policy_code": "VYRO_HARASSMENT_HATE",
        "version": "v1.0",
        "title": "Bảo vệ khỏi Quấy rối, Bắt nạt & Ngôn từ thù ghét",
        "category": "HARASSMENT",
        "severity_default": "HIGH",
        "description": (
            "Nghiêm cấm công kích cá nhân, tiết lộ thông tin riêng tư (doxxing), "
            "bắt nạt có chủ đích và kỳ thị thù ghét."
        ),
        "rules_json": {"preserve_educational_and_news_context": True},
    },
    {
        "policy_code": "VYRO_VIOLENCE_THREATS",
        "version": "v1.0",
        "title": "Phòng chống Bạo lực & Đe dọa an toàn",
        "category": "VIOLENCE",
        "severity_default": "HIGH",
        "description": (
            "Cấm nội dung bạo lực cực đoan, kích động gây thương tích hoặc đe dọa tính mạng."
        ),
        "rules_json": {"priority": "HIGH"},
    },
    {
        "policy_code": "VYRO_CHILD_SAFETY",
        "version": "v1.0",
        "title": "Bảo vệ Trẻ em & Chống bóc lột tình dục",
        "category": "CHILD_SAFETY",
        "severity_default": "CRITICAL",
        "description": (
            "Không khoan nhượng với mọi hành vi xâm hại, bóc lột "
            "hoặc gây nguy hại cho trẻ vị thành niên."
        ),
        "rules_json": {"priority": "CRITICAL", "immediate_human_escalation": True},
    },
    {
        "policy_code": "VYRO_SELF_HARM",
        "version": "v1.0",
        "title": "Phòng ngừa Tự gây hại & Tự tử",
        "category": "SELF_HARM",
        "severity_default": "CRITICAL",
        "description": (
            "Cấm khuyến khích hoặc hướng dẫn tự gây hại; hỗ trợ ẩn nội dung "
            "nguy hiểm và chuyển chuyên viên xem xét."
        ),
        "rules_json": {"priority": "CRITICAL"},
    },
    {
        "policy_code": "VYRO_COPYRIGHT",
        "version": "v1.0",
        "title": "Tôn trọng Bản quyền & Sở hữu trí tuệ",
        "category": "COPYRIGHT",
        "severity_default": "MEDIUM",
        "description": (
            "Tiếp nhận khiếu nại bản quyền có xác minh quyền sở hữu và hỗ trợ "
            "quy trình phản hồi/khiếu nại lại."
        ),
        "rules_json": {"never_auto_delete_unverified_claim": True},
    },
    {
        "policy_code": "VYRO_IMPERSONATION",
        "version": "v1.0",
        "title": "Chống Giả mạo danh tính & Lạm dụng uy tín",
        "category": "IMPERSONATION",
        "severity_default": "MEDIUM",
        "description": (
            "Cấm mạo danh cá nhân, nhà sáng tạo hoặc tổ chức nhằm lừa dối người dùng khác."
        ),
        "rules_json": {"requires_verification_check": True},
    },
)


def as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def sign_evidence_url(evidence_id: uuid.UUID, ttl_seconds: int = 900) -> str:
    """Tạo URL có chữ ký HMAC-SHA256 ngắn hạn để xem bằng chứng riêng tư."""
    settings = get_settings()
    expires = int(time.time()) + ttl_seconds
    msg = f"{evidence_id}:{expires}".encode()
    sig = hmac.new(settings.jwt_secret_key.encode("utf-8"), msg, hashlib.sha256).hexdigest()
    return f"{settings.api_prefix}/moderation/evidence/{evidence_id}?expires={expires}&token={sig}"


def verify_evidence_signature(evidence_id: uuid.UUID, expires: int, token: str) -> None:
    if expires < int(time.time()):
        raise ForbiddenError(
            code="EVIDENCE_LINK_EXPIRED", message="Liên kết bằng chứng đã hết hạn."
        )
    settings = get_settings()
    msg = f"{evidence_id}:{expires}".encode()
    expected = hmac.new(settings.jwt_secret_key.encode("utf-8"), msg, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, token):
        raise ForbiddenError(
            code="INVALID_EVIDENCE_TOKEN", message="Chữ ký truy cập bằng chứng không hợp lệ."
        )


async def ensure_default_policies(session: AsyncSession) -> list[ModerationPolicy]:
    existing = list(
        (
            await session.execute(
                select(ModerationPolicy).order_by(ModerationPolicy.policy_code.asc())
            )
        )
        .scalars()
        .all()
    )
    existing_codes = {p.policy_code for p in existing}
    added = False
    for item in DEFAULT_POLICIES:
        if item["policy_code"] in existing_codes:
            continue
        p = ModerationPolicy(id=generate_uuid7(), **item)
        session.add(p)
        existing.append(p)
        added = True
    if added:
        await session.flush()
    return existing


def write_moderation_audit(
    session: AsyncSession,
    *,
    actor_id: uuid.UUID | None,
    actor_role: str,
    action: str,
    target_type: str,
    target_id: str,
    diff_json: dict[str, Any] | None = None,
    reason: str | None = None,
    request: Request | None = None,
    mirror_core_audit: bool = False,
) -> None:
    ip = request.client.host if request and request.client else None
    payload_diff = diff_json or {}
    session.add(
        ModerationAuditLog(
            id=generate_uuid7(),
            actor_id=actor_id,
            actor_role=actor_role,
            action=action,
            target_type=target_type,
            target_id=target_id,
            diff_json=payload_diff,
            reason=reason,
            ip_address=ip,
        )
    )
    if mirror_core_audit:
        session.add(
            AuditLog(
                id=generate_uuid7(),
                actor_id=actor_id,
                action=action,
                target_type=target_type,
                target_id=target_id,
                diff_json=payload_diff,
                reason=reason,
                ip_address=ip,
            )
        )


async def expire_due_enforcements(
    session: AsyncSession, *, user_id: uuid.UUID | None = None
) -> tuple[list[uuid.UUID], list[uuid.UUID]]:
    """Tự động hết hạn các bản ghi tạm khóa/hạn chế khi đã quá ends_at."""
    now = datetime.now(UTC)
    restored_users: list[uuid.UUID] = []
    expired_violation_users: list[uuid.UUID] = []

    susp_stmt = select(UserSuspension).where(
        UserSuspension.status == "ACTIVE",
        UserSuspension.suspension_type == "TEMPORARY",
        UserSuspension.ends_at.is_not(None),
    )
    if user_id is not None:
        susp_stmt = susp_stmt.where(UserSuspension.user_id == user_id)

    due_susps = (await session.execute(susp_stmt)).scalars().all()
    for susp in due_susps:
        ends_at = as_utc(susp.ends_at)
        if ends_at is not None and ends_at <= now:
            susp.status = "EXPIRED"
            user = (
                await session.execute(select(User).where(User.id == susp.user_id))
            ).scalar_one_or_none()
            if user is not None and user.status == "SUSPENDED":
                user.status = "ACTIVE"
                user.suspended_until = None
                restored_users.append(user.id)

    viol_stmt = select(UserViolation).where(
        UserViolation.status == "ACTIVE",
        UserViolation.ends_at.is_not(None),
    )
    if user_id is not None:
        viol_stmt = viol_stmt.where(UserViolation.user_id == user_id)

    due_viols = (await session.execute(viol_stmt)).scalars().all()
    for viol in due_viols:
        ends_at = as_utc(viol.ends_at)
        if ends_at is not None and ends_at <= now:
            viol.status = "EXPIRED"
            expired_violation_users.append(viol.user_id)

    if restored_users or expired_violation_users:
        await session.flush()
    return restored_users, expired_violation_users


async def has_active_enforcement(
    session: AsyncSession, user_id: uuid.UUID, enforcement_level: str
) -> UserViolation | None:
    await expire_due_enforcements(session, user_id=user_id)
    now = datetime.now(UTC)
    rows = (
        (
            await session.execute(
                select(UserViolation)
                .where(
                    UserViolation.user_id == user_id,
                    UserViolation.enforcement_level == enforcement_level,
                    UserViolation.status == "ACTIVE",
                )
                .order_by(UserViolation.created_at.desc())
            )
        )
        .scalars()
        .all()
    )
    for row in rows:
        ends_at = as_utc(row.ends_at)
        if ends_at is None or ends_at > now:
            return row
    return None
