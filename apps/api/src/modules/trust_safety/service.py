import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import Request
from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.database import generate_uuid7
from core_shared.event_bus import DomainEvent, event_bus
from core_shared.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationAppError
from modules.admin_panel.models import ContentReport
from modules.media_pipeline.models import MediaAsset
from modules.messaging.models import Conversation, Message
from modules.social_feed.models import Comment, Post
from modules.trust_safety.ai_moderation import HybridModerationService, ModerationAssessment
from modules.trust_safety.anti_spam import AntiSpamService
from modules.trust_safety.enforcement import (
    apply_enforcement_action,
    publish_events,
    resolve_policy_id,
    restore_moderated_target,
)
from modules.trust_safety.models import (
    Appeal,
    AppealReview,
    CopyrightComplaint,
    ModerationAction,
    ModerationAuditLog,
    ModerationResult,
    ModerationTask,
    ReportEvidence,
    SafetyReport,
    SpamEvent,
    UserMute,
    UserRestriction,
    UserSuspension,
    UserViolation,
)
from modules.trust_safety.policies import (
    ensure_default_policies,
    expire_due_enforcements,
    sign_evidence_url,
    verify_evidence_signature,
    write_moderation_audit,
)
from modules.trust_safety.schemas import (
    AccountSafetyStatusOut,
    AdminReportDetailOut,
    AIMetricsOut,
    AppealDecisionRequest,
    AppealOut,
    AppealReviewOut,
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
from modules.users_auth.facade import UsersFacade
from modules.users_auth.models import User, UserBlock, UserProfile

_CRITICAL_CATEGORIES = {"CHILD_SAFETY", "SELF_HARM", "SEXUAL_EXPLOITATION"}
_HIGH_CATEGORIES = {"THREATS", "VIOLENCE", "SCAM", "FRAUD", "ILLEGAL_CONTENT"}
_OPEN_REPORT_STATUSES = ("PENDING", "UNDER_REVIEW", "NEEDS_MORE_INFORMATION")


def _compute_priority(category: str) -> str:
    if category in _CRITICAL_CATEGORIES:
        return "CRITICAL"
    if category in _HIGH_CATEGORIES:
        return "HIGH"
    return "MEDIUM"


class TrustSafetyService:
    """Service trung tâm cho toàn bộ Prompt 12 Trust & Safety Ecosystem."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._users = UsersFacade(session)

    # ------------------------------------------------------------
    # Phase 1: Mute, Restrict & Safety Status
    # ------------------------------------------------------------

    async def _require_target_user(self, target_id: uuid.UUID) -> User:
        target = (
            await self._session.execute(
                select(User).where(User.id == target_id, User.deleted_at.is_(None))
            )
        ).scalar_one_or_none()
        if target is None:
            raise NotFoundError(code="USER_NOT_FOUND", message="Không tìm thấy người dùng.")
        return target

    async def mute_user(
        self, muter_id: uuid.UUID, target_id: uuid.UUID, payload: MuteUserRequest
    ) -> MuteUserOut:
        if muter_id == target_id:
            raise ValidationAppError(
                code="CANNOT_MUTE_SELF", message="Bạn không thể tự mute chính mình."
            )
        await self._require_target_user(target_id)
        existing = (
            await self._session.execute(
                select(UserMute).where(
                    UserMute.muter_id == muter_id, UserMute.muted_id == target_id
                )
            )
        ).scalar_one_or_none()
        if existing is None:
            existing = UserMute(
                muter_id=muter_id,
                muted_id=target_id,
                mute_posts=payload.mute_posts,
                mute_stories=payload.mute_stories,
                mute_notifications=payload.mute_notifications,
            )
            self._session.add(existing)
        else:
            existing.mute_posts = payload.mute_posts
            existing.mute_stories = payload.mute_stories
            existing.mute_notifications = payload.mute_notifications
        await self._session.commit()
        return MuteUserOut(
            muted=True,
            user_id=target_id,
            mute_posts=existing.mute_posts,
            mute_stories=existing.mute_stories,
            mute_notifications=existing.mute_notifications,
        )

    async def unmute_user(self, muter_id: uuid.UUID, target_id: uuid.UUID) -> MuteUserOut:
        await self._session.execute(
            delete(UserMute).where(
                and_(UserMute.muter_id == muter_id, UserMute.muted_id == target_id)
            )
        )
        await self._session.commit()
        return MuteUserOut(
            muted=False,
            user_id=target_id,
            mute_posts=False,
            mute_stories=False,
            mute_notifications=False,
        )

    async def list_muted_users(self, muter_id: uuid.UUID) -> list[MutedUserItemOut]:
        rows = (
            await self._session.execute(
                select(User, UserProfile, UserMute)
                .join(UserMute, User.id == UserMute.muted_id)
                .join(UserProfile, User.id == UserProfile.user_id)
                .where(UserMute.muter_id == muter_id, User.deleted_at.is_(None))
                .order_by(UserMute.created_at.desc())
            )
        ).all()
        return [
            MutedUserItemOut(
                id=u.id,
                username=u.username,
                display_name=p.display_name,
                avatar_url=p.avatar_url,
                is_verified=p.is_verified,
                mute_posts=m.mute_posts,
                mute_stories=m.mute_stories,
                mute_notifications=m.mute_notifications,
                created_at=m.created_at,
            )
            for u, p, m in rows
        ]

    async def restrict_user(
        self, restricter_id: uuid.UUID, target_id: uuid.UUID, payload: RestrictUserRequest
    ) -> RestrictUserOut:
        if restricter_id == target_id:
            raise ValidationAppError(
                code="CANNOT_RESTRICT_SELF", message="Bạn không thể tự hạn chế chính mình."
            )
        await self._require_target_user(target_id)
        existing = (
            await self._session.execute(
                select(UserRestriction).where(
                    UserRestriction.restricter_id == restricter_id,
                    UserRestriction.restricted_id == target_id,
                )
            )
        ).scalar_one_or_none()
        if existing is None:
            existing = UserRestriction(
                restricter_id=restricter_id,
                restricted_id=target_id,
                restrict_comments=payload.restrict_comments,
                restrict_messages=payload.restrict_messages,
                restrict_interactions=payload.restrict_interactions,
                reason=payload.reason,
            )
            self._session.add(existing)
        else:
            existing.restrict_comments = payload.restrict_comments
            existing.restrict_messages = payload.restrict_messages
            existing.restrict_interactions = payload.restrict_interactions
            existing.reason = payload.reason
        await self._session.commit()
        return RestrictUserOut(
            restricted=True,
            user_id=target_id,
            restrict_comments=existing.restrict_comments,
            restrict_messages=existing.restrict_messages,
            restrict_interactions=existing.restrict_interactions,
        )

    async def unrestrict_user(
        self, restricter_id: uuid.UUID, target_id: uuid.UUID
    ) -> RestrictUserOut:
        await self._session.execute(
            delete(UserRestriction).where(
                and_(
                    UserRestriction.restricter_id == restricter_id,
                    UserRestriction.restricted_id == target_id,
                )
            )
        )
        await self._session.commit()
        return RestrictUserOut(
            restricted=False,
            user_id=target_id,
            restrict_comments=False,
            restrict_messages=False,
            restrict_interactions=False,
        )

    async def list_restricted_users(self, restricter_id: uuid.UUID) -> list[RestrictedUserItemOut]:
        rows = (
            await self._session.execute(
                select(User, UserProfile, UserRestriction)
                .join(UserRestriction, User.id == UserRestriction.restricted_id)
                .join(UserProfile, User.id == UserProfile.user_id)
                .where(UserRestriction.restricter_id == restricter_id, User.deleted_at.is_(None))
                .order_by(UserRestriction.created_at.desc())
            )
        ).all()
        return [
            RestrictedUserItemOut(
                id=u.id,
                username=u.username,
                display_name=p.display_name,
                avatar_url=p.avatar_url,
                is_verified=p.is_verified,
                restrict_comments=r.restrict_comments,
                restrict_messages=r.restrict_messages,
                restrict_interactions=r.restrict_interactions,
                reason=r.reason,
                created_at=r.created_at,
            )
            for u, p, r in rows
        ]

    async def get_relationship_status(
        self, viewer_id: uuid.UUID, target_id: uuid.UUID
    ) -> SafetyRelationshipOut:
        blocked = (
            await self._session.execute(
                select(UserBlock).where(
                    UserBlock.blocker_id == viewer_id, UserBlock.blocked_id == target_id
                )
            )
        ).scalar_one_or_none()
        blocked_by = (
            await self._session.execute(
                select(UserBlock).where(
                    UserBlock.blocker_id == target_id, UserBlock.blocked_id == viewer_id
                )
            )
        ).scalar_one_or_none()
        muted = (
            await self._session.execute(
                select(UserMute).where(
                    UserMute.muter_id == viewer_id, UserMute.muted_id == target_id
                )
            )
        ).scalar_one_or_none()
        restricted = (
            await self._session.execute(
                select(UserRestriction).where(
                    UserRestriction.restricter_id == viewer_id,
                    UserRestriction.restricted_id == target_id,
                )
            )
        ).scalar_one_or_none()
        return SafetyRelationshipOut(
            target_user_id=target_id,
            is_blocked=blocked is not None,
            is_blocked_by_target=blocked_by is not None,
            is_muted=muted is not None,
            is_restricted=restricted is not None,
        )

    # ------------------------------------------------------------
    # Phase 2: Reporting System & Private Evidence Snapshots
    # ------------------------------------------------------------

    async def _resolve_target_snapshot(
        self, target_type: str, target_id: uuid.UUID
    ) -> tuple[uuid.UUID | None, dict[str, Any]]:
        if target_type in ("USER", "PROFILE"):
            row = (
                await self._session.execute(
                    select(User, UserProfile)
                    .join(UserProfile, User.id == UserProfile.user_id)
                    .where(User.id == target_id, User.deleted_at.is_(None))
                )
            ).one_or_none()
            if row is None:
                raise NotFoundError(
                    code="TARGET_NOT_FOUND", message="Không tìm thấy người dùng bị báo cáo."
                )
            u, p = row
            return u.id, {"username": u.username, "display_name": p.display_name, "bio": p.bio}

        if target_type == "POST":
            post = (
                await self._session.execute(select(Post).where(Post.id == target_id))
            ).scalar_one_or_none()
            if post is None:
                raise NotFoundError(
                    code="TARGET_NOT_FOUND", message="Không tìm thấy bài viết bị báo cáo."
                )
            return post.author_id, {
                "post_type": post.post_type,
                "caption_excerpt": post.caption[:500],
                "visibility": post.visibility,
            }

        if target_type == "COMMENT":
            comment = (
                await self._session.execute(select(Comment).where(Comment.id == target_id))
            ).scalar_one_or_none()
            if comment is None:
                raise NotFoundError(
                    code="TARGET_NOT_FOUND", message="Không tìm thấy bình luận bị báo cáo."
                )
            return comment.author_id, {
                "post_id": str(comment.post_id),
                "content_excerpt": comment.content[:500],
            }

        if target_type in ("IMAGE", "VIDEO"):
            media = (
                await self._session.execute(select(MediaAsset).where(MediaAsset.id == target_id))
            ).scalar_one_or_none()
            if media is None:
                raise NotFoundError(
                    code="TARGET_NOT_FOUND", message="Không tìm thấy media bị báo cáo."
                )
            return media.owner_id, {
                "media_kind": media.media_kind,
                "mime_type": media.detected_mime or media.declared_mime,
                "original_filename": media.original_filename,
            }

        if target_type == "MESSAGE":
            msg = (
                await self._session.execute(select(Message).where(Message.id == target_id))
            ).scalar_one_or_none()
            if msg is None:
                raise NotFoundError(
                    code="TARGET_NOT_FOUND", message="Không tìm thấy tin nhắn bị báo cáo."
                )
            return msg.sender_id, {
                "conversation_id": str(msg.conversation_id),
                "message_type": msg.message_type,
                "body_excerpt": (msg.body or "")[:500],
            }

        if target_type == "CONVERSATION":
            conv = (
                await self._session.execute(
                    select(Conversation).where(Conversation.id == target_id)
                )
            ).scalar_one_or_none()
            if conv is None:
                raise NotFoundError(
                    code="TARGET_NOT_FOUND", message="Không tìm thấy cuộc trò chuyện."
                )
            return conv.created_by, {"title": conv.title, "conv_type": conv.conv_type}

        return None, {"target_type": target_type, "target_id": str(target_id)}

    async def create_report(
        self,
        reporter_id: uuid.UUID,
        payload: CreateReportRequest,
        *,
        request: Request | None = None,
        mirror_legacy: bool = True,
    ) -> ReportItemOut:
        if payload.target_type in ("USER", "PROFILE") and payload.target_id == reporter_id:
            raise ValidationAppError(
                code="CANNOT_REPORT_SELF", message="Bạn không thể tự báo cáo tài khoản của mình."
            )

        owner_id, snapshot = await self._resolve_target_snapshot(
            payload.target_type, payload.target_id
        )
        now = datetime.now(UTC)

        # Kiểm tra báo cáo trùng lặp đang mở cho cùng đối tượng
        existing_same_user = (
            await self._session.execute(
                select(SafetyReport).where(
                    SafetyReport.reporter_id == reporter_id,
                    SafetyReport.target_type == payload.target_type,
                    SafetyReport.target_id == payload.target_id,
                    SafetyReport.status.in_(_OPEN_REPORT_STATUSES),
                )
            )
        ).scalar_one_or_none()
        if existing_same_user is not None:
            raise ConflictError(
                code="DUPLICATE_REPORT",
                message="Bạn đã gửi báo cáo cho nội dung này và hệ thống đang xem xét.",
            )

        primary_open = (
            await self._session.execute(
                select(SafetyReport)
                .where(
                    SafetyReport.target_type == payload.target_type,
                    SafetyReport.target_id == payload.target_id,
                    SafetyReport.duplicate_of_report_id.is_(None),
                    SafetyReport.status.in_(_OPEN_REPORT_STATUSES),
                )
                .order_by(SafetyReport.created_at.asc())
                .limit(1)
            )
        ).scalar_one_or_none()

        priority = _compute_priority(payload.category)
        if primary_open is not None:
            primary_open.duplicate_count += 1
            if primary_open.duplicate_count >= 3 and primary_open.priority in ("LOW", "MEDIUM"):
                primary_open.priority = "HIGH"
                priority = "HIGH"

        report_id = generate_uuid7()
        report = SafetyReport(
            id=report_id,
            reporter_id=reporter_id,
            target_type=payload.target_type,
            target_id=payload.target_id,
            target_owner_id=owner_id,
            category=payload.category,
            description=payload.description.strip() if payload.description else None,
            status="PENDING",
            priority=priority,
            duplicate_of_report_id=primary_open.id if primary_open else None,
            duplicate_count=1,
        )
        self._session.add(report)

        ev_type = "MESSAGE_EXCERPT" if payload.target_type == "MESSAGE" else "TEXT_SNAPSHOT"
        self._session.add(
            ReportEvidence(
                id=generate_uuid7(),
                report_id=report.id,
                evidence_type=ev_type,
                snapshot_json=snapshot,
                media_asset_id=payload.target_id
                if payload.target_type in ("IMAGE", "VIDEO")
                else None,
                retention_until=now + timedelta(days=90),
            )
        )
        for url in payload.evidence_urls:
            self._session.add(
                ReportEvidence(
                    id=generate_uuid7(),
                    report_id=report.id,
                    evidence_type="URL",
                    snapshot_json={"url": url},
                    retention_until=now + timedelta(days=90),
                )
            )

        if primary_open is None:
            policy_id = await resolve_policy_id(self._session, category=payload.category)
            self._session.add(
                ModerationTask(
                    id=generate_uuid7(),
                    target_type=payload.target_type,
                    target_id=payload.target_id,
                    target_owner_id=owner_id,
                    report_id=report.id,
                    policy_id=policy_id,
                    source="USER_REPORT",
                    status="PENDING",
                    priority=priority,
                    risk_level=priority,
                    risk_score=0.9
                    if priority == "CRITICAL"
                    else (0.7 if priority == "HIGH" else 0.45),
                )
            )

        if mirror_legacy:
            self._session.add(
                ContentReport(
                    id=report.id,
                    reporter_id=reporter_id,
                    source="USER_REPORT",
                    target_type=payload.target_type,
                    target_id=payload.target_id,
                    reason_code=payload.category,
                    description=report.description,
                    status="OPEN",
                )
            )

        write_moderation_audit(
            self._session,
            actor_id=reporter_id,
            actor_role="USER",
            action="REPORT_CREATED",
            target_type=payload.target_type,
            target_id=str(payload.target_id),
            diff_json={
                "report_id": str(report.id),
                "category": payload.category,
                "priority": priority,
            },
            request=request,
        )
        await self._session.commit()

        await event_bus.publish(
            DomainEvent(
                event_name="trust_safety.report_received",
                payload={
                    "user_id": str(reporter_id),
                    "report_id": str(report.id),
                    "category": payload.category,
                },
            )
        )

        return self._to_report_item(report)

    @staticmethod
    def _to_report_item(r: SafetyReport) -> ReportItemOut:
        return ReportItemOut(
            id=r.id,
            target_type=r.target_type,
            target_id=r.target_id,
            category=r.category,
            description=r.description,
            status=r.status,
            priority=r.priority,
            duplicate_count=r.duplicate_count,
            resolution_decision=r.resolution_decision,
            resolution_note=r.resolution_note,
            resolved_at=r.resolved_at,
            created_at=r.created_at,
        )

    async def list_my_reports(self, reporter_id: uuid.UUID) -> list[ReportItemOut]:
        rows = (
            (
                await self._session.execute(
                    select(SafetyReport)
                    .where(
                        SafetyReport.reporter_id == reporter_id,
                        SafetyReport.deleted_at.is_(None),
                    )
                    .order_by(SafetyReport.created_at.desc())
                    .limit(100)
                )
            )
            .scalars()
            .all()
        )
        return [self._to_report_item(r) for r in rows]

    async def admin_list_reports(
        self,
        *,
        status: str | None = None,
        priority: str | None = None,
        category: str | None = None,
        q: str | None = None,
        limit: int = 50,
    ) -> list[AdminReportDetailOut]:
        stmt = select(SafetyReport).where(SafetyReport.deleted_at.is_(None))
        if status and status != "ALL":
            stmt = stmt.where(SafetyReport.status == status)
        if priority and priority != "ALL":
            stmt = stmt.where(SafetyReport.priority == priority)
        if category and category != "ALL":
            stmt = stmt.where(SafetyReport.category == category)
        if q and q.strip():
            pat = f"%{q.strip()}%"
            stmt = stmt.where(
                or_(
                    SafetyReport.description.ilike(pat),
                    SafetyReport.category.ilike(pat),
                    SafetyReport.target_type.ilike(pat),
                )
            )
        rows = (
            (
                await self._session.execute(
                    stmt.order_by(SafetyReport.created_at.desc()).limit(limit)
                )
            )
            .scalars()
            .all()
        )
        return [await self._to_admin_report_detail(r, include_evidence=False) for r in rows]

    async def admin_get_report(self, report_id: uuid.UUID) -> AdminReportDetailOut:
        report = (
            await self._session.execute(
                select(SafetyReport).where(
                    SafetyReport.id == report_id, SafetyReport.deleted_at.is_(None)
                )
            )
        ).scalar_one_or_none()
        if report is None:
            raise NotFoundError(code="REPORT_NOT_FOUND", message="Không tìm thấy báo cáo.")
        return await self._to_admin_report_detail(report, include_evidence=True)

    async def _to_admin_report_detail(
        self, r: SafetyReport, *, include_evidence: bool
    ) -> AdminReportDetailOut:
        user_ids = [uid for uid in (r.reporter_id, r.target_owner_id) if uid is not None]
        summaries = await self._users.get_author_summaries(user_ids) if user_ids else {}
        ev_list: list[ReportEvidenceOut] = []
        preview: str | None = None

        ev_rows = (
            (
                await self._session.execute(
                    select(ReportEvidence)
                    .where(ReportEvidence.report_id == r.id)
                    .order_by(ReportEvidence.created_at.asc())
                )
            )
            .scalars()
            .all()
        )
        for ev in ev_rows:
            if preview is None and isinstance(ev.snapshot_json, dict):
                preview = (
                    str(
                        ev.snapshot_json.get("caption_excerpt")
                        or ev.snapshot_json.get("content_excerpt")
                        or ev.snapshot_json.get("body_excerpt")
                        or ev.snapshot_json.get("username")
                        or ev.snapshot_json.get("url")
                        or ""
                    )[:140]
                    or None
                )
            if include_evidence:
                ev_list.append(
                    ReportEvidenceOut(
                        id=ev.id,
                        report_id=ev.report_id,
                        evidence_type=ev.evidence_type,
                        snapshot_json=ev.snapshot_json,
                        signed_url=sign_evidence_url(ev.id),
                        retention_until=ev.retention_until,
                        created_at=ev.created_at,
                    )
                )

        return AdminReportDetailOut(
            id=r.id,
            reporter_id=r.reporter_id,
            reporter_username=summaries[r.reporter_id].username
            if r.reporter_id in summaries
            else None,
            target_type=r.target_type,
            target_id=r.target_id,
            target_owner_id=r.target_owner_id,
            target_owner_username=(
                summaries[r.target_owner_id].username if r.target_owner_id in summaries else None
            ),
            target_preview=preview,
            category=r.category,
            description=r.description,
            status=r.status,
            priority=r.priority,
            assigned_moderator_id=r.assigned_moderator_id,
            duplicate_of_report_id=r.duplicate_of_report_id,
            duplicate_count=r.duplicate_count,
            internal_notes=r.internal_notes,
            resolution_decision=r.resolution_decision,
            resolution_note=r.resolution_note,
            evidence=ev_list,
            resolved_at=r.resolved_at,
            created_at=r.created_at,
            updated_at=r.updated_at,
        )

    async def get_signed_evidence(
        self, evidence_id: uuid.UUID, *, expires: int, token: str
    ) -> ReportEvidenceOut:
        verify_evidence_signature(evidence_id, expires, token)
        ev = (
            await self._session.execute(
                select(ReportEvidence).where(ReportEvidence.id == evidence_id)
            )
        ).scalar_one_or_none()
        if ev is None:
            raise NotFoundError(code="EVIDENCE_NOT_FOUND", message="Không tìm thấy bằng chứng.")
        return ReportEvidenceOut(
            id=ev.id,
            report_id=ev.report_id,
            evidence_type=ev.evidence_type,
            snapshot_json=ev.snapshot_json,
            signed_url=sign_evidence_url(ev.id),
            retention_until=ev.retention_until,
            created_at=ev.created_at,
        )

    async def admin_assign_report(
        self,
        report_id: uuid.UUID,
        payload: AssignReportRequest,
        *,
        actor_id: uuid.UUID,
        actor_role: str,
        request: Request | None = None,
    ) -> AdminReportDetailOut:
        report = (
            await self._session.execute(select(SafetyReport).where(SafetyReport.id == report_id))
        ).scalar_one_or_none()
        if report is None:
            raise NotFoundError(code="REPORT_NOT_FOUND", message="Không tìm thấy báo cáo.")
        assignee = payload.moderator_id or actor_id
        report.assigned_moderator_id = assignee
        if report.status == "PENDING":
            report.status = "UNDER_REVIEW"
        if payload.internal_note:
            prev = f"{report.internal_notes}\n" if report.internal_notes else ""
            report.internal_notes = f"{prev}[{actor_role}] {payload.internal_note}".strip()

        tasks = (
            (
                await self._session.execute(
                    select(ModerationTask).where(ModerationTask.report_id == report.id)
                )
            )
            .scalars()
            .all()
        )
        for t in tasks:
            t.assigned_moderator_id = assignee
            if t.status == "PENDING":
                t.status = "IN_REVIEW"

        write_moderation_audit(
            self._session,
            actor_id=actor_id,
            actor_role=actor_role,
            action="REPORT_ASSIGNED",
            target_type="REPORT",
            target_id=str(report.id),
            diff_json={"assigned_moderator_id": str(assignee)},
            reason=payload.internal_note,
            request=request,
        )
        await self._session.commit()
        return await self._to_admin_report_detail(report, include_evidence=True)

    async def admin_add_report_note(
        self,
        report_id: uuid.UUID,
        payload: ReportNoteRequest,
        *,
        actor_id: uuid.UUID,
        actor_role: str,
        request: Request | None = None,
    ) -> AdminReportDetailOut:
        report = (
            await self._session.execute(select(SafetyReport).where(SafetyReport.id == report_id))
        ).scalar_one_or_none()
        if report is None:
            raise NotFoundError(code="REPORT_NOT_FOUND", message="Không tìm thấy báo cáo.")
        prev = f"{report.internal_notes}\n" if report.internal_notes else ""
        report.internal_notes = f"{prev}[{actor_role}] {payload.internal_note}".strip()
        write_moderation_audit(
            self._session,
            actor_id=actor_id,
            actor_role=actor_role,
            action="REPORT_NOTE_ADDED",
            target_type="REPORT",
            target_id=str(report.id),
            reason=payload.internal_note[:200],
            request=request,
        )
        await self._session.commit()
        return await self._to_admin_report_detail(report, include_evidence=True)

    async def admin_decide_report(
        self,
        report_id: uuid.UUID,
        payload: ReportDecisionRequest,
        *,
        actor_id: uuid.UUID,
        actor_role: str,
        request: Request | None = None,
    ) -> AdminReportDetailOut:
        report = (
            await self._session.execute(select(SafetyReport).where(SafetyReport.id == report_id))
        ).scalar_one_or_none()
        if report is None:
            raise NotFoundError(code="REPORT_NOT_FOUND", message="Không tìm thấy báo cáo.")

        now = datetime.now(UTC)
        events: list[DomainEvent] = []
        policy_id = await resolve_policy_id(self._session, category=report.category)

        if payload.decision == "DISMISS":
            report.status = "DISMISSED"
            report.resolved_at = now
        elif payload.decision == "NEEDS_MORE_INFORMATION":
            report.status = "NEEDS_MORE_INFORMATION"
        else:
            report.status = "ACTION_TAKEN"
            report.resolved_at = now
            _, _, act_events = await apply_enforcement_action(
                self._session,
                actor_id=actor_id,
                actor_role=actor_role,
                action_type=payload.decision,
                target_type=report.target_type,
                target_id=report.target_id,
                target_user_id=report.target_owner_id,
                reason=payload.note,
                report_id=report.id,
                policy_id=policy_id,
                duration_days=payload.duration_days,
                request=request,
            )
            events.extend(act_events)

        report.assigned_moderator_id = report.assigned_moderator_id or actor_id
        report.resolution_decision = payload.decision
        report.resolution_note = payload.note
        if payload.internal_note:
            prev = f"{report.internal_notes}\n" if report.internal_notes else ""
            report.internal_notes = f"{prev}[{actor_role}] {payload.internal_note}".strip()

        # Cập nhật đồng bộ task & legacy ContentReport
        tasks = (
            (
                await self._session.execute(
                    select(ModerationTask).where(ModerationTask.report_id == report.id)
                )
            )
            .scalars()
            .all()
        )
        for t in tasks:
            t.assigned_moderator_id = report.assigned_moderator_id
            t.status = "APPROVED" if payload.decision == "DISMISS" else "ACTION_TAKEN"
            t.completed_at = now

        legacy = (
            await self._session.execute(select(ContentReport).where(ContentReport.id == report.id))
        ).scalar_one_or_none()
        if legacy is not None:
            legacy.status = "DISMISSED" if payload.decision == "DISMISS" else "RESOLVED_ACTIONED"
            legacy.assigned_moderator_id = report.assigned_moderator_id
            legacy.resolution_note = payload.note
            legacy.resolved_at = now

        if report.reporter_id is not None and report.status in (
            "ACTION_TAKEN",
            "DISMISSED",
            "NEEDS_MORE_INFORMATION",
        ):
            events.append(
                DomainEvent(
                    event_name="trust_safety.report_status_changed",
                    payload={
                        "user_id": str(report.reporter_id),
                        "report_id": str(report.id),
                        "status": report.status,
                    },
                )
            )

        write_moderation_audit(
            self._session,
            actor_id=actor_id,
            actor_role=actor_role,
            action=f"REPORT_DECISION_{payload.decision}",
            target_type="REPORT",
            target_id=str(report.id),
            diff_json={"status": report.status, "target_type": report.target_type},
            reason=payload.note,
            request=request,
            mirror_core_audit=True,
        )
        await self._session.commit()
        await publish_events(events)
        return await self._to_admin_report_detail(report, include_evidence=True)

    # ------------------------------------------------------------
    # Phase 3–5: Content Moderation Pipeline & Queue
    # ------------------------------------------------------------

    async def evaluate_content(
        self,
        *,
        actor_id: uuid.UUID,
        payload: ModerationAnalyzeRequest,
    ) -> ModerationEvaluationOut:
        await ensure_default_policies(self._session)
        ai_svc = HybridModerationService(self._session, actor_id=str(actor_id))
        t_type = payload.target_type.upper()

        if t_type == "COMMENT":
            assessment = await ai_svc.analyze_comment(payload.text or "", use_ai=payload.use_ai)
        elif t_type == "IMAGE":
            assessment = await ai_svc.analyze_image(
                caption=payload.text or "", use_ai=payload.use_ai
            )
        elif t_type == "VIDEO":
            assessment = await ai_svc.analyze_video(
                caption=payload.text or "", use_ai=payload.use_ai
            )
        elif t_type == "AUDIO":
            assessment = await ai_svc.analyze_audio(
                transcript=payload.text or "", use_ai=payload.use_ai
            )
        elif t_type == "PROFILE":
            assessment = await ai_svc.analyze_profile(
                username="", display_name="", bio=payload.text or "", use_ai=payload.use_ai
            )
        else:
            assessment = await ai_svc.analyze_text(payload.text or "", use_ai=payload.use_ai)

        target_id = payload.target_id or generate_uuid7()
        task: ModerationTask | None = None
        if assessment.decision != "ALLOW":
            policy_id = await resolve_policy_id(self._session, category=assessment.category)
            task = ModerationTask(
                id=generate_uuid7(),
                target_type=t_type,
                target_id=target_id,
                target_owner_id=actor_id,
                policy_id=policy_id,
                source="AUTO_PIPELINE",
                status="PENDING",
                priority=assessment.severity,
                risk_level=assessment.severity,
                risk_score=assessment.risk_score,
            )
            self._session.add(task)
            await self._session.flush()

        res = self._build_result_row(
            task_id=task.id if task else None,
            target_type=t_type,
            target_id=target_id,
            assessment=assessment,
        )
        self._session.add(res)
        await self._session.commit()
        return self._to_evaluation_out(res)

    async def screen_user_content(
        self,
        *,
        user_id: uuid.UUID,
        target_type: str,
        target_id: uuid.UUID,
        text: str,
        ip_address: str | None = None,
    ) -> ModerationAssessment:
        """Pipeline nhẹ chạy khi tạo Post/Comment/Profile để gắn cờ nhưng không khóa oan."""
        await ensure_default_policies(self._session)
        spam_eval = await AntiSpamService(self._session).check_content_signals(
            user_id=user_id, text=text, content_kind=target_type, ip_address=ip_address
        )
        assessment = await HybridModerationService(
            self._session, actor_id=str(user_id)
        ).analyze_text(text, use_ai=False)

        decision = assessment.decision
        category = assessment.category
        severity = assessment.severity
        risk_score = assessment.risk_score

        if spam_eval.is_spammy and risk_score < spam_eval.risk_score:
            decision = (
                "ALLOW_WITH_LIMITATION" if not spam_eval.challenge_required else "NEEDS_REVIEW"
            )
            category = spam_eval.event_types[0]
            severity = spam_eval.severity
            risk_score = spam_eval.risk_score

        task: ModerationTask | None = None
        if decision != "ALLOW":
            policy_id = await resolve_policy_id(self._session, category=category)
            task = ModerationTask(
                id=generate_uuid7(),
                target_type=target_type,
                target_id=target_id,
                target_owner_id=user_id,
                policy_id=policy_id,
                source="ANTI_SPAM" if spam_eval.is_spammy else "AUTO_PIPELINE",
                status="PENDING",
                priority=severity,
                risk_level=severity,
                risk_score=risk_score,
            )
            self._session.add(task)
            await self._session.flush()

        res = ModerationResult(
            id=generate_uuid7(),
            task_id=task.id if task else None,
            target_type=target_type,
            target_id=target_id,
            pipeline_stage="MODERATION_DECISION",
            decision=decision,
            category=category,
            confidence=assessment.confidence,
            severity=severity,
            risk_score=risk_score,
            detection_source=assessment.detection_source,
            recommended_action=assessment.recommended_action,
            provider_name=assessment.provider_name,
            model_version=assessment.model_version,
            policy_version=assessment.policy_version,
            cost_usd=assessment.cost_usd,
            latency_ms=assessment.latency_ms,
            explanation=assessment.explanation,
            signals_json={**assessment.signals, "spam_events": spam_eval.event_types},
            fallback_used=assessment.fallback_used,
        )
        self._session.add(res)
        await self._session.flush()
        return ModerationAssessment(
            decision=decision,
            category=category,
            confidence=assessment.confidence,
            severity=severity,
            risk_score=risk_score,
            detection_source=assessment.detection_source,
            recommended_action=assessment.recommended_action,
            provider_name=assessment.provider_name,
            model_version=assessment.model_version,
            policy_version=assessment.policy_version,
            cost_usd=assessment.cost_usd,
            latency_ms=assessment.latency_ms,
            explanation=assessment.explanation,
            fallback_used=assessment.fallback_used,
            signals=res.signals_json,
        )

    @staticmethod
    def _build_result_row(
        *,
        task_id: uuid.UUID | None,
        target_type: str,
        target_id: uuid.UUID,
        assessment: ModerationAssessment,
    ) -> ModerationResult:
        return ModerationResult(
            id=generate_uuid7(),
            task_id=task_id,
            target_type=target_type,
            target_id=target_id,
            pipeline_stage="MODERATION_DECISION",
            decision=assessment.decision,
            category=assessment.category,
            confidence=assessment.confidence,
            severity=assessment.severity,
            risk_score=assessment.risk_score,
            detection_source=assessment.detection_source,
            recommended_action=assessment.recommended_action,
            provider_name=assessment.provider_name,
            model_version=assessment.model_version,
            policy_version=assessment.policy_version,
            cost_usd=assessment.cost_usd,
            latency_ms=assessment.latency_ms,
            explanation=assessment.explanation,
            signals_json=assessment.signals,
            fallback_used=assessment.fallback_used,
        )

    @staticmethod
    def _to_evaluation_out(r: ModerationResult) -> ModerationEvaluationOut:
        return ModerationEvaluationOut(
            result_id=r.id,
            task_id=r.task_id,
            decision=r.decision,  # type: ignore[arg-type]
            category=r.category,
            confidence=r.confidence,
            severity=r.severity,  # type: ignore[arg-type]
            risk_score=r.risk_score,
            detection_source=r.detection_source,
            recommended_action=r.recommended_action,
            provider_name=r.provider_name,
            model_version=r.model_version,
            policy_version=r.policy_version,
            cost_usd=r.cost_usd,
            latency_ms=r.latency_ms,
            fallback_used=r.fallback_used,
            explanation=r.explanation,
            signals=r.signals_json,
            created_at=r.created_at,
        )

    async def admin_list_queue(
        self, *, status: str | None = None, priority: str | None = None, limit: int = 50
    ) -> list[ModerationTaskOut]:
        stmt = select(ModerationTask)
        if status and status != "ALL":
            stmt = stmt.where(ModerationTask.status == status)
        if priority and priority != "ALL":
            stmt = stmt.where(ModerationTask.priority == priority)
        tasks = (
            (
                await self._session.execute(
                    stmt.order_by(ModerationTask.created_at.desc()).limit(limit)
                )
            )
            .scalars()
            .all()
        )
        task_ids = [t.id for t in tasks]
        latest_by_task: dict[uuid.UUID, ModerationResult] = {}
        if task_ids:
            res_rows = (
                (
                    await self._session.execute(
                        select(ModerationResult)
                        .where(ModerationResult.task_id.in_(task_ids))
                        .order_by(ModerationResult.created_at.desc())
                    )
                )
                .scalars()
                .all()
            )
            for rr in res_rows:
                if rr.task_id and rr.task_id not in latest_by_task:
                    latest_by_task[rr.task_id] = rr

        return [
            ModerationTaskOut(
                id=t.id,
                target_type=t.target_type,
                target_id=t.target_id,
                target_owner_id=t.target_owner_id,
                report_id=t.report_id,
                source=t.source,
                status=t.status,
                priority=t.priority,
                assigned_moderator_id=t.assigned_moderator_id,
                risk_level=t.risk_level,
                risk_score=t.risk_score,
                internal_notes=t.internal_notes,
                latest_result=(
                    self._to_evaluation_out(latest_by_task[t.id])
                    if t.id in latest_by_task
                    else None
                ),
                created_at=t.created_at,
                completed_at=t.completed_at,
            )
            for t in tasks
        ]

    async def admin_review_task(
        self,
        task_id: uuid.UUID,
        payload: ModerationReviewRequest,
        *,
        actor_id: uuid.UUID,
        actor_role: str,
        request: Request | None = None,
    ) -> ModerationTaskOut:
        task = (
            await self._session.execute(select(ModerationTask).where(ModerationTask.id == task_id))
        ).scalar_one_or_none()
        if task is None:
            raise NotFoundError(code="TASK_NOT_FOUND", message="Không tìm thấy tác vụ kiểm duyệt.")
        task.status = payload.status
        task.assigned_moderator_id = actor_id
        if payload.status in ("APPROVED", "REJECTED"):
            task.completed_at = datetime.now(UTC)
        if payload.internal_note:
            prev = f"{task.internal_notes}\n" if task.internal_notes else ""
            task.internal_notes = f"{prev}[{actor_role}] {payload.internal_note}".strip()

        if payload.review_label:
            latest_res = (
                await self._session.execute(
                    select(ModerationResult)
                    .where(ModerationResult.task_id == task.id)
                    .order_by(ModerationResult.created_at.desc())
                    .limit(1)
                )
            ).scalar_one_or_none()
            if latest_res is not None:
                latest_res.review_label = payload.review_label

        write_moderation_audit(
            self._session,
            actor_id=actor_id,
            actor_role=actor_role,
            action=f"MOD_TASK_{payload.status}",
            target_type="MODERATION_TASK",
            target_id=str(task.id),
            diff_json={"review_label": payload.review_label},
            reason=payload.internal_note,
            request=request,
        )
        await self._session.commit()
        items = await self.admin_list_queue(limit=50)
        for item in items:
            if item.id == task.id:
                return item
        return ModerationTaskOut(
            id=task.id,
            target_type=task.target_type,
            target_id=task.target_id,
            target_owner_id=task.target_owner_id,
            report_id=task.report_id,
            source=task.source,
            status=task.status,
            priority=task.priority,
            assigned_moderator_id=task.assigned_moderator_id,
            risk_level=task.risk_level,
            risk_score=task.risk_score,
            internal_notes=task.internal_notes,
            latest_result=None,
            created_at=task.created_at,
            completed_at=task.completed_at,
        )

    async def admin_execute_task_action(
        self,
        task_id: uuid.UUID,
        payload: ModerationActionRequest,
        *,
        actor_id: uuid.UUID,
        actor_role: str,
        request: Request | None = None,
    ) -> ModerationTaskOut:
        task = (
            await self._session.execute(select(ModerationTask).where(ModerationTask.id == task_id))
        ).scalar_one_or_none()
        if task is None:
            raise NotFoundError(code="TASK_NOT_FOUND", message="Không tìm thấy tác vụ kiểm duyệt.")

        _, _, events = await apply_enforcement_action(
            self._session,
            actor_id=actor_id,
            actor_role=actor_role,
            action_type=payload.action_type,
            target_type=task.target_type,
            target_id=task.target_id,
            target_user_id=task.target_owner_id,
            reason=payload.reason,
            report_id=task.report_id,
            task_id=task.id,
            policy_id=task.policy_id,
            duration_days=payload.duration_days,
            request=request,
        )
        task.status = (
            "APPROVED"
            if payload.action_type in ("APPROVE", "DISMISS", "RESTORE")
            else "ACTION_TAKEN"
        )
        task.assigned_moderator_id = actor_id
        task.completed_at = datetime.now(UTC)
        await self._session.commit()
        await publish_events(events)
        items = await self.admin_list_queue(limit=50)
        for item in items:
            if item.id == task.id:
                return item
        return ModerationTaskOut(
            id=task.id,
            target_type=task.target_type,
            target_id=task.target_id,
            target_owner_id=task.target_owner_id,
            report_id=task.report_id,
            source=task.source,
            status=task.status,
            priority=task.priority,
            assigned_moderator_id=task.assigned_moderator_id,
            risk_level=task.risk_level,
            risk_score=task.risk_score,
            internal_notes=task.internal_notes,
            latest_result=None,
            created_at=task.created_at,
            completed_at=task.completed_at,
        )

    # ------------------------------------------------------------
    # Phase 6–7: Violations, Suspensions & Appeals
    # ------------------------------------------------------------

    @staticmethod
    def _to_violation_out(v: UserViolation) -> UserViolationOut:
        return UserViolationOut(
            id=v.id,
            user_id=v.user_id,
            enforcement_level=v.enforcement_level,
            target_type=v.target_type,
            target_id=v.target_id,
            reason=v.reason,
            evidence_ref=v.evidence_ref,
            starts_at=v.starts_at,
            ends_at=v.ends_at,
            status=v.status,
            appeal_eligible=v.appeal_eligible,
            created_at=v.created_at,
        )

    async def list_my_violations(self, user_id: uuid.UUID) -> list[UserViolationOut]:
        restored, expired_v = await expire_due_enforcements(self._session, user_id=user_id)
        if restored or expired_v:
            await self._session.commit()
        rows = (
            (
                await self._session.execute(
                    select(UserViolation)
                    .where(UserViolation.user_id == user_id)
                    .order_by(UserViolation.created_at.desc())
                    .limit(100)
                )
            )
            .scalars()
            .all()
        )
        return [self._to_violation_out(r) for r in rows]

    async def get_account_safety_status(self, user_id: uuid.UUID) -> AccountSafetyStatusOut:
        restored, expired_v = await expire_due_enforcements(self._session, user_id=user_id)
        if restored or expired_v:
            await self._session.commit()
        user = (await self._session.execute(select(User).where(User.id == user_id))).scalar_one()
        violations = await self.list_my_violations(user_id)
        active = [v for v in violations if v.status == "ACTIVE"]
        reports_cnt = int(
            (
                await self._session.execute(
                    select(func.count(SafetyReport.id)).where(SafetyReport.reporter_id == user_id)
                )
            ).scalar_one()
        )
        appeals_cnt = int(
            (
                await self._session.execute(
                    select(func.count(Appeal.id)).where(Appeal.user_id == user_id)
                )
            ).scalar_one()
        )
        return AccountSafetyStatusOut(
            account_status=user.status,
            suspended_until=user.suspended_until,
            active_enforcements=active,
            violation_history=violations,
            reports_submitted_count=reports_cnt,
            appeals_count=appeals_cnt,
        )

    async def admin_user_safety_summary(
        self, target_user_id: uuid.UUID
    ) -> UserSafetySummaryAdminOut:
        restored, expired_v = await expire_due_enforcements(self._session, user_id=target_user_id)
        if restored or expired_v:
            await self._session.commit()
        row = (
            await self._session.execute(
                select(User, UserProfile)
                .join(UserProfile, User.id == UserProfile.user_id)
                .where(User.id == target_user_id, User.deleted_at.is_(None))
            )
        ).one_or_none()
        if row is None:
            raise NotFoundError(code="USER_NOT_FOUND", message="Không tìm thấy tài khoản.")
        u, p = row
        viols = await self.list_my_violations(target_user_id)
        active_levels = sorted({v.enforcement_level for v in viols if v.status == "ACTIVE"})
        reports_against = int(
            (
                await self._session.execute(
                    select(func.count(SafetyReport.id)).where(
                        SafetyReport.target_owner_id == target_user_id
                    )
                )
            ).scalar_one()
        )
        appeals_cnt = int(
            (
                await self._session.execute(
                    select(func.count(Appeal.id)).where(Appeal.user_id == target_user_id)
                )
            ).scalar_one()
        )
        return UserSafetySummaryAdminOut(
            user_id=u.id,
            username=u.username,
            display_name=p.display_name,
            status=u.status,
            role=u.role,
            suspended_until=u.suspended_until,
            active_restrictions=active_levels,
            violations=viols,
            reports_against_count=reports_against,
            appeals_count=appeals_cnt,
        )

    async def admin_apply_user_restriction(
        self,
        target_user_id: uuid.UUID,
        payload: CreateRestrictionViolationRequest,
        *,
        actor_id: uuid.UUID,
        actor_role: str,
        request: Request | None = None,
    ) -> UserViolationOut:
        await self._require_target_user(target_user_id)
        action_map = {
            "WARNING": "WARN_USER",
            "VISIBILITY_RESTRICTION": "LIMIT_VISIBILITY",
            "COMMENT_RESTRICTION": "RESTRICT_COMMENTS",
            "MESSAGING_RESTRICTION": "RESTRICT_MESSAGING",
        }
        policy_id = await resolve_policy_id(self._session, policy_code=payload.policy_code)
        _, viol, events = await apply_enforcement_action(
            self._session,
            actor_id=actor_id,
            actor_role=actor_role,
            action_type=action_map[payload.enforcement_level],
            target_type=payload.target_type or "USER",
            target_id=payload.target_id or target_user_id,
            target_user_id=target_user_id,
            reason=payload.reason,
            policy_id=policy_id,
            duration_hours=payload.duration_hours,
            request=request,
        )
        await self._session.commit()
        await publish_events(events)
        assert viol is not None
        return self._to_violation_out(viol)

    async def admin_suspend_user(
        self,
        target_user_id: uuid.UUID,
        payload: CreateSuspensionRequest,
        *,
        actor_id: uuid.UUID,
        actor_role: str,
        request: Request | None = None,
    ) -> UserSafetySummaryAdminOut:
        await self._require_target_user(target_user_id)
        action_type = "SUSPEND_PERM" if payload.suspension_type == "PERMANENT" else "SUSPEND_TEMP"
        _, _, events = await apply_enforcement_action(
            self._session,
            actor_id=actor_id,
            actor_role=actor_role,
            action_type=action_type,
            target_type="USER",
            target_id=target_user_id,
            target_user_id=target_user_id,
            reason=payload.reason,
            duration_days=payload.duration_days,
            request=request,
        )
        await self._session.commit()
        await publish_events(events)
        return await self.admin_user_safety_summary(target_user_id)

    async def admin_lift_suspension(
        self,
        target_user_id: uuid.UUID,
        payload: LiftSuspensionRequest,
        *,
        actor_id: uuid.UUID,
        actor_role: str,
        request: Request | None = None,
    ) -> UserSafetySummaryAdminOut:
        user = await self._require_target_user(target_user_id)
        if user.status == "BANNED" and actor_role == "MODERATOR":
            raise ForbiddenError(
                code="ADMIN_REQUIRED", message="Chỉ ADMIN/SUPER_ADMIN mới được gỡ khóa vĩnh viễn."
            )
        now = datetime.now(UTC)
        susps = (
            (
                await self._session.execute(
                    select(UserSuspension).where(
                        UserSuspension.user_id == target_user_id,
                        UserSuspension.status == "ACTIVE",
                    )
                )
            )
            .scalars()
            .all()
        )
        for s in susps:
            s.status = "LIFTED"
            s.lifted_by = actor_id
            s.lifted_at = now
            s.lift_reason = payload.reason

        viols = (
            (
                await self._session.execute(
                    select(UserViolation).where(
                        UserViolation.user_id == target_user_id,
                        UserViolation.status == "ACTIVE",
                        UserViolation.enforcement_level.in_(
                            (
                                "TEMPORARY_SUSPENSION",
                                "PERMANENT_SUSPENSION",
                                "COMMENT_RESTRICTION",
                                "MESSAGING_RESTRICTION",
                            )
                        ),
                    )
                )
            )
            .scalars()
            .all()
        )
        for v in viols:
            v.status = "REVOKED"

        user.status = "ACTIVE"
        user.suspended_until = None
        write_moderation_audit(
            self._session,
            actor_id=actor_id,
            actor_role=actor_role,
            action="USER_SUSPENSION_LIFTED",
            target_type="USER",
            target_id=str(target_user_id),
            reason=payload.reason,
            request=request,
            mirror_core_audit=True,
        )
        await self._session.commit()
        await event_bus.publish(
            DomainEvent(
                event_name="trust_safety.restriction_expired",
                payload={"user_id": str(target_user_id), "reason": payload.reason},
            )
        )
        return await self.admin_user_safety_summary(target_user_id)

    async def create_appeal(
        self,
        user_id: uuid.UUID,
        payload: CreateAppealRequest,
        *,
        request: Request | None = None,
    ) -> AppealOut:
        orig_mod_id: uuid.UUID | None = None
        target_type = payload.target_type.upper()
        target_id = payload.target_id

        if payload.violation_id is not None:
            viol = (
                await self._session.execute(
                    select(UserViolation).where(UserViolation.id == payload.violation_id)
                )
            ).scalar_one_or_none()
            if viol is None or viol.user_id != user_id:
                raise NotFoundError(
                    code="VIOLATION_NOT_FOUND", message="Không tìm thấy quyết định vi phạm phù hợp."
                )
            if not viol.appeal_eligible:
                raise ValidationAppError(
                    code="NOT_APPEAL_ELIGIBLE", message="Mục này không thuộc diện được khiếu nại."
                )
            if viol.status == "APPEALED":
                raise ConflictError(
                    code="APPEAL_ALREADY_EXISTS", message="Bạn đã gửi khiếu nại cho vi phạm này."
                )
            viol.status = "APPEALED"
            orig_mod_id = viol.moderator_id
            target_type = viol.target_type or target_type
            target_id = viol.target_id or target_id

        appeal = Appeal(
            id=generate_uuid7(),
            user_id=user_id,
            violation_id=payload.violation_id,
            report_id=payload.report_id,
            target_type=target_type,
            target_id=target_id,
            reason_code=payload.reason_code,
            explanation=payload.explanation.strip(),
            evidence_urls_json=payload.evidence_urls,
            status="PENDING",
            original_moderator_id=orig_mod_id,
        )
        self._session.add(appeal)
        write_moderation_audit(
            self._session,
            actor_id=user_id,
            actor_role="USER",
            action="APPEAL_SUBMITTED",
            target_type="APPEAL",
            target_id=str(appeal.id),
            diff_json={"violation_id": str(payload.violation_id) if payload.violation_id else None},
            request=request,
        )
        await self._session.commit()
        await event_bus.publish(
            DomainEvent(
                event_name="trust_safety.appeal_received",
                payload={"user_id": str(user_id), "appeal_id": str(appeal.id)},
            )
        )
        return await self._to_appeal_out(appeal)

    async def _to_appeal_out(self, a: Appeal) -> AppealOut:
        reviews = (
            (
                await self._session.execute(
                    select(AppealReview)
                    .where(AppealReview.appeal_id == a.id)
                    .order_by(AppealReview.created_at.asc())
                )
            )
            .scalars()
            .all()
        )
        return AppealOut(
            id=a.id,
            user_id=a.user_id,
            violation_id=a.violation_id,
            report_id=a.report_id,
            target_type=a.target_type,
            target_id=a.target_id,
            reason_code=a.reason_code,
            explanation=a.explanation,
            evidence_urls_json=list(a.evidence_urls_json or []),
            status=a.status,
            original_moderator_id=a.original_moderator_id,
            reviews=[
                AppealReviewOut(
                    id=rv.id,
                    reviewer_id=rv.reviewer_id,
                    decision=rv.decision,
                    decision_note=rv.decision_note,
                    restored_target=rv.restored_target,
                    restored_account=rv.restored_account,
                    created_at=rv.created_at,
                )
                for rv in reviews
            ],
            resolved_at=a.resolved_at,
            created_at=a.created_at,
        )

    async def list_my_appeals(self, user_id: uuid.UUID) -> list[AppealOut]:
        rows = (
            (
                await self._session.execute(
                    select(Appeal)
                    .where(Appeal.user_id == user_id)
                    .order_by(Appeal.created_at.desc())
                )
            )
            .scalars()
            .all()
        )
        return [await self._to_appeal_out(a) for a in rows]

    async def admin_list_appeals(
        self, *, status: str | None = None, limit: int = 50
    ) -> list[AppealOut]:
        stmt = select(Appeal)
        if status and status != "ALL":
            stmt = stmt.where(Appeal.status == status)
        rows = (
            (await self._session.execute(stmt.order_by(Appeal.created_at.desc()).limit(limit)))
            .scalars()
            .all()
        )
        return [await self._to_appeal_out(a) for a in rows]

    async def admin_decide_appeal(
        self,
        appeal_id: uuid.UUID,
        payload: AppealDecisionRequest,
        *,
        reviewer_id: uuid.UUID,
        reviewer_role: str,
        request: Request | None = None,
    ) -> AppealOut:
        appeal = (
            await self._session.execute(select(Appeal).where(Appeal.id == appeal_id))
        ).scalar_one_or_none()
        if appeal is None:
            raise NotFoundError(code="APPEAL_NOT_FOUND", message="Không tìm thấy đơn khiếu nại.")
        if appeal.status in ("APPROVED", "REJECTED"):
            raise ConflictError(
                code="APPEAL_ALREADY_RESOLVED", message="Đơn khiếu nại đã được giải quyết."
            )
        if appeal.user_id == reviewer_id:
            raise ForbiddenError(
                code="CANNOT_REVIEW_OWN_APPEAL",
                message="Bạn không thể tự duyệt đơn khiếu nại của mình.",
            )
        # Người ra quyết định ban đầu không tự xét duyệt khiếu nại (chỉ SUPER_ADMIN ngoại lệ)
        if (
            appeal.original_moderator_id is not None
            and appeal.original_moderator_id == reviewer_id
            and reviewer_role != "SUPER_ADMIN"
        ):
            raise ForbiddenError(
                code="INDEPENDENT_REVIEWER_REQUIRED",
                message=(
                    "Cần kiểm duyệt viên hoặc quản trị viên độc lập xét duyệt lại khiếu nại này."
                ),
            )

        restored_target = False
        restored_account = False
        if payload.decision == "APPROVED":
            restored_target, restored_account = await restore_moderated_target(
                self._session,
                target_type=appeal.target_type,
                target_id=appeal.target_id,
                user_id=appeal.user_id,
                violation_id=appeal.violation_id,
                restore_target=payload.restore_target,
                restore_account=payload.restore_account,
            )
        elif appeal.violation_id is not None:
            viol = (
                await self._session.execute(
                    select(UserViolation).where(UserViolation.id == appeal.violation_id)
                )
            ).scalar_one_or_none()
            if viol is not None:
                viol.status = "ACTIVE"

        now = datetime.now(UTC)
        appeal.status = payload.decision
        appeal.resolved_at = now
        self._session.add(
            AppealReview(
                id=generate_uuid7(),
                appeal_id=appeal.id,
                reviewer_id=reviewer_id,
                decision=payload.decision,
                decision_note=payload.decision_note,
                restored_target=restored_target,
                restored_account=restored_account,
            )
        )
        write_moderation_audit(
            self._session,
            actor_id=reviewer_id,
            actor_role=reviewer_role,
            action=f"APPEAL_{payload.decision}",
            target_type="APPEAL",
            target_id=str(appeal.id),
            diff_json={
                "restored_target": restored_target,
                "restored_account": restored_account,
            },
            reason=payload.decision_note,
            request=request,
            mirror_core_audit=True,
        )
        await self._session.commit()
        await event_bus.publish(
            DomainEvent(
                event_name="trust_safety.appeal_decision",
                payload={
                    "user_id": str(appeal.user_id),
                    "appeal_id": str(appeal.id),
                    "decision": payload.decision,
                },
            )
        )
        return await self._to_appeal_out(appeal)

    # ------------------------------------------------------------
    # Phase 8: Copyright Complaints, Dashboard Overview, Audits & Policies
    # ------------------------------------------------------------

    @staticmethod
    def _to_copyright_out(c: CopyrightComplaint) -> CopyrightComplaintOut:
        return CopyrightComplaintOut(
            id=c.id,
            claimant_id=c.claimant_id,
            target_type=c.target_type,
            target_id=c.target_id,
            content_url=c.content_url,
            work_title=c.work_title,
            ownership_statement=c.ownership_statement,
            evidence_details=c.evidence_details,
            status=c.status,
            assigned_moderator_id=c.assigned_moderator_id,
            resolution_note=c.resolution_note,
            decision_history_json=list(c.decision_history_json or []),
            resolved_at=c.resolved_at,
            created_at=c.created_at,
        )

    async def create_copyright_complaint(
        self,
        claimant_id: uuid.UUID,
        payload: CreateCopyrightComplaintRequest,
        *,
        request: Request | None = None,
    ) -> CopyrightComplaintOut:
        now = datetime.now(UTC)
        # Không tự động xóa nội dung chỉ từ một khiếu nại chưa xác minh
        comp = CopyrightComplaint(
            id=generate_uuid7(),
            claimant_id=claimant_id,
            target_type=payload.target_type,
            target_id=payload.target_id,
            content_url=payload.content_url.strip(),
            work_title=payload.work_title.strip(),
            ownership_statement=payload.ownership_statement.strip(),
            evidence_details=payload.evidence_details.strip() if payload.evidence_details else None,
            status="PENDING",
            decision_history_json=[
                {
                    "status": "PENDING",
                    "actor_id": str(claimant_id),
                    "note": "Tiếp nhận khiếu nại bản quyền chờ xác minh sở hữu.",
                    "at": now.isoformat(),
                }
            ],
        )
        self._session.add(comp)
        write_moderation_audit(
            self._session,
            actor_id=claimant_id,
            actor_role="USER",
            action="COPYRIGHT_COMPLAINT_CREATED",
            target_type="COPYRIGHT_COMPLAINT",
            target_id=str(comp.id),
            request=request,
        )
        await self._session.commit()
        return self._to_copyright_out(comp)

    async def list_my_copyright_complaints(
        self, claimant_id: uuid.UUID
    ) -> list[CopyrightComplaintOut]:
        rows = (
            (
                await self._session.execute(
                    select(CopyrightComplaint)
                    .where(CopyrightComplaint.claimant_id == claimant_id)
                    .order_by(CopyrightComplaint.created_at.desc())
                )
            )
            .scalars()
            .all()
        )
        return [self._to_copyright_out(c) for c in rows]

    async def admin_list_copyright_complaints(
        self, *, status: str | None = None, limit: int = 50
    ) -> list[CopyrightComplaintOut]:
        stmt = select(CopyrightComplaint)
        if status and status != "ALL":
            stmt = stmt.where(CopyrightComplaint.status == status)
        rows = (
            (
                await self._session.execute(
                    stmt.order_by(CopyrightComplaint.created_at.desc()).limit(limit)
                )
            )
            .scalars()
            .all()
        )
        return [self._to_copyright_out(c) for c in rows]

    async def admin_decide_copyright(
        self,
        complaint_id: uuid.UUID,
        payload: CopyrightDecisionRequest,
        *,
        actor_id: uuid.UUID,
        actor_role: str,
        request: Request | None = None,
    ) -> CopyrightComplaintOut:
        comp = (
            await self._session.execute(
                select(CopyrightComplaint).where(CopyrightComplaint.id == complaint_id)
            )
        ).scalar_one_or_none()
        if comp is None:
            raise NotFoundError(
                code="COPYRIGHT_COMPLAINT_NOT_FOUND", message="Không tìm thấy khiếu nại bản quyền."
            )
        now = datetime.now(UTC)
        events: list[DomainEvent] = []
        policy_id = await resolve_policy_id(self._session, policy_code="VYRO_COPYRIGHT")

        if payload.decision == "TAKEN_DOWN" and comp.target_id is not None:
            _, _, act_events = await apply_enforcement_action(
                self._session,
                actor_id=actor_id,
                actor_role=actor_role,
                action_type="REMOVE_CONTENT",
                target_type=comp.target_type,
                target_id=comp.target_id,
                target_user_id=None,
                reason=f"Bản quyền: {payload.note}",
                policy_id=policy_id,
                request=request,
            )
            events.extend(act_events)
        elif payload.decision == "RESTORED" and comp.target_id is not None:
            await restore_moderated_target(
                self._session,
                target_type=comp.target_type,
                target_id=comp.target_id,
                user_id=actor_id,
                violation_id=None,
                restore_target=True,
                restore_account=False,
            )

        comp.status = payload.decision
        comp.assigned_moderator_id = actor_id
        comp.resolution_note = payload.note
        if payload.decision in ("TAKEN_DOWN", "DISMISSED", "RESTORED"):
            comp.resolved_at = now
        history = list(comp.decision_history_json or [])
        history.append(
            {
                "status": payload.decision,
                "actor_id": str(actor_id),
                "note": payload.note,
                "at": now.isoformat(),
            }
        )
        comp.decision_history_json = history

        write_moderation_audit(
            self._session,
            actor_id=actor_id,
            actor_role=actor_role,
            action=f"COPYRIGHT_{payload.decision}",
            target_type="COPYRIGHT_COMPLAINT",
            target_id=str(comp.id),
            reason=payload.note,
            request=request,
            mirror_core_audit=True,
        )
        await self._session.commit()
        await publish_events(events)
        return self._to_copyright_out(comp)

    async def admin_list_spam_events(self, limit: int = 50) -> list[SpamEventOut]:
        rows = (
            (
                await self._session.execute(
                    select(SpamEvent).order_by(SpamEvent.created_at.desc()).limit(limit)
                )
            )
            .scalars()
            .all()
        )
        return [
            SpamEventOut(
                id=e.id,
                user_id=e.user_id,
                event_type=e.event_type,
                severity=e.severity,
                risk_score=e.risk_score,
                action_taken=e.action_taken,
                signals_json=e.signals_json,
                created_at=e.created_at,
            )
            for e in rows
        ]

    async def admin_list_audit_logs(self, limit: int = 80) -> list[ModerationAuditLogOut]:
        rows = (
            (
                await self._session.execute(
                    select(ModerationAuditLog)
                    .order_by(ModerationAuditLog.created_at.desc())
                    .limit(limit)
                )
            )
            .scalars()
            .all()
        )
        return [
            ModerationAuditLogOut(
                id=a.id,
                actor_id=a.actor_id,
                actor_role=a.actor_role,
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

    async def list_policies(self) -> list[CommunityPolicyOut]:
        rows = await ensure_default_policies(self._session)
        await self._session.commit()
        return [
            CommunityPolicyOut(
                id=p.id,
                policy_code=p.policy_code,
                version=p.version,
                title=p.title,
                category=p.category,
                description=p.description,
                severity_default=p.severity_default,
                is_active=p.is_active,
            )
            for p in rows
            if p.is_active
        ]

    async def admin_dashboard_overview(self) -> ModerationDashboardOverviewOut:
        since_24h = datetime.now(UTC) - timedelta(hours=24)
        total_reports = int(
            (await self._session.execute(select(func.count(SafetyReport.id)))).scalar_one()
        )
        pending_reports = int(
            (
                await self._session.execute(
                    select(func.count(SafetyReport.id)).where(SafetyReport.status == "PENDING")
                )
            ).scalar_one()
        )
        under_review_reports = int(
            (
                await self._session.execute(
                    select(func.count(SafetyReport.id)).where(SafetyReport.status == "UNDER_REVIEW")
                )
            ).scalar_one()
        )
        high_priority_reports = int(
            (
                await self._session.execute(
                    select(func.count(SafetyReport.id)).where(
                        SafetyReport.priority.in_(("HIGH", "CRITICAL")),
                        SafetyReport.status.in_(_OPEN_REPORT_STATUSES),
                    )
                )
            ).scalar_one()
        )
        closed_reports = int(
            (
                await self._session.execute(
                    select(func.count(SafetyReport.id)).where(
                        SafetyReport.status.in_(("ACTION_TAKEN", "DISMISSED", "CLOSED"))
                    )
                )
            ).scalar_one()
        )
        removed_content = int(
            (
                await self._session.execute(
                    select(func.count(ModerationAction.id)).where(
                        ModerationAction.action_type.in_(("REMOVE_CONTENT", "REMOVE_TARGET"))
                    )
                )
            ).scalar_one()
        )
        restricted_accounts = int(
            (
                await self._session.execute(
                    select(func.count(func.distinct(UserViolation.user_id))).where(
                        UserViolation.status == "ACTIVE"
                    )
                )
            ).scalar_one()
        )
        pending_appeals = int(
            (
                await self._session.execute(
                    select(func.count(Appeal.id)).where(
                        Appeal.status.in_(("PENDING", "UNDER_REVIEW"))
                    )
                )
            ).scalar_one()
        )
        pending_copyright = int(
            (
                await self._session.execute(
                    select(func.count(CopyrightComplaint.id)).where(
                        CopyrightComplaint.status.in_(("PENDING", "UNDER_REVIEW"))
                    )
                )
            ).scalar_one()
        )
        spam_24h = int(
            (
                await self._session.execute(
                    select(func.count(SpamEvent.id)).where(SpamEvent.created_at >= since_24h)
                )
            ).scalar_one()
        )
        pending_tasks = int(
            (
                await self._session.execute(
                    select(func.count(ModerationTask.id)).where(
                        ModerationTask.status.in_(("PENDING", "IN_REVIEW"))
                    )
                )
            ).scalar_one()
        )

        # AI Moderation Metrics
        all_results = (await self._session.execute(select(ModerationResult))).scalars().all()
        by_decision: dict[str, int] = {}
        by_severity: dict[str, int] = {}
        fp_cnt = 0
        fn_cnt = 0
        fb_cnt = 0
        total_cost = 0.0
        total_lat = 0
        models_seen: set[str] = set()
        policies_seen: set[str] = set()
        for res in all_results:
            by_decision[res.decision] = by_decision.get(res.decision, 0) + 1
            by_severity[res.severity] = by_severity.get(res.severity, 0) + 1
            if res.review_label == "FALSE_POSITIVE":
                fp_cnt += 1
            elif res.review_label == "FALSE_NEGATIVE":
                fn_cnt += 1
            if res.fallback_used:
                fb_cnt += 1
            total_cost += float(res.cost_usd or 0.0)
            total_lat += int(res.latency_ms or 0)
            if res.model_version:
                models_seen.add(res.model_version)
            if res.policy_version:
                policies_seen.add(res.policy_version)

        return ModerationDashboardOverviewOut(
            total_reports=total_reports,
            pending_reports=pending_reports,
            under_review_reports=under_review_reports,
            high_priority_reports=high_priority_reports,
            closed_reports=closed_reports,
            removed_content_count=removed_content,
            restricted_accounts_count=restricted_accounts,
            pending_appeals=pending_appeals,
            pending_copyright_complaints=pending_copyright,
            spam_events_24h=spam_24h,
            pending_tasks=pending_tasks,
            ai_metrics=AIMetricsOut(
                total_analyzed=len(all_results),
                by_decision=by_decision,
                by_severity=by_severity,
                false_positive_count=fp_cnt,
                false_negative_count=fn_cnt,
                fallback_count=fb_cnt,
                total_cost_usd=round(total_cost, 6),
                avg_latency_ms=round(total_lat / len(all_results), 2) if all_results else 0.0,
                model_versions=sorted(models_seen),
                policy_versions=sorted(policies_seen),
            ),
        )
