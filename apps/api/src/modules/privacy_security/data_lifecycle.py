from __future__ import annotations

import json
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import Response
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.auth_crypto import sha256_hex, verify_password
from core_shared.config import get_settings
from core_shared.database import generate_uuid7
from core_shared.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    UnauthorizedError,
    ValidationAppError,
)
from core_shared.rate_limit import rate_limiter
from core_shared.storage import StorageAdapter
from modules.ai_agents.models import (
    AIAgentAuditLog,
    AIApproval,
    AITask,
    AITaskStep,
    AIToolExecution,
)
from modules.ai_studio.models import (
    AIContentCalendar,
    AIKnowledgeDoc,
    AIMessage,
    AIPendingAction,
    AIThread,
    AIUsageLog,
    AIUserMemory,
)
from modules.discovery_search.cache import search_cache
from modules.discovery_search.models import (
    RecommendationFeedback,
    RecommendationImpression,
    SearchClickEvent,
    SearchDocument,
    SearchHistory,
    UserFollowedHashtag,
    UserInterestSetting,
)
from modules.media_pipeline.models import MediaAsset, MediaVariant
from modules.messaging.models import (
    Conversation,
    ConversationMember,
    Message,
    MessageReadReceipt,
)
from modules.notifications.models import (
    DeviceSubscription,
    Notification,
    NotificationPreference,
)
from modules.privacy_security.crypto import (
    sign_local_media_token,
    verify_local_media_token,
)
from modules.privacy_security.models import (
    AccountDeletionRequest,
    AccountSecurityEvent,
    DataDeletionJob,
    DataExportRequest,
    DataRetentionPolicy,
    EmailChangeRequest,
    MfaRecoveryCode,
    MfaSetting,
    PrivacyAuditLog,
)
from modules.privacy_security.schemas import (
    AccountDeactivateRequest,
    AccountDeletionCreateRequest,
    AccountDeletionStatusOut,
    AccountReactivateRequest,
    AIPrivacySummaryOut,
    DataDeletionJobOut,
    DataExportCreateRequest,
    DataExportOut,
    RetentionCleanupSummaryOut,
    RetentionPolicyOut,
)
from modules.recommendations.models import UserInterestProfile
from modules.social_feed.models import (
    Comment,
    CommentLike,
    Post,
    PostBookmark,
    PostLike,
    PostShare,
    WatchEvent,
)
from modules.trust_safety.models import UserSuspension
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
from modules.users_auth.schemas import AuthTokenOut

_DEFAULT_RETENTION_POLICIES: tuple[dict[str, Any], ...] = (
    {
        "policy_key": "auth_sessions_revoked",
        "data_category": "Phiên đăng nhập đã thu hồi",
        "purpose": "Phát hiện token reuse & bảo vệ tài khoản khỏi chiếm đoạt phiên",
        "retention_days": 30,
        "data_owner": "Security Engineering",
        "access_policy": "Chỉ người dùng sở hữu phiên & Audit Admin",
        "deletion_mechanism": "Tự động xóa bản ghi hết hạn quá 30 ngày",
        "legal_hold_exempt": False,
    },
    {
        "policy_key": "verification_tokens",
        "data_category": "Mã OTP xác thực email / đổi email / khôi phục mật khẩu",
        "purpose": "Xác minh quyền sở hữu hộp thư khi thay đổi thông tin nhạy cảm",
        "retention_days": 7,
        "data_owner": "Identity Platform",
        "access_policy": "Hệ thống xác thực nội bộ (chỉ lưu SHA-256 hash)",
        "deletion_mechanism": "Cleanup job xóa các token đã hết hạn",
        "legal_hold_exempt": False,
    },
    {
        "policy_key": "data_export_archives",
        "data_category": "Gói dữ liệu cá nhân đã xuất (JSON Archive)",
        "purpose": "Cho phép người dùng tải về bản sao dữ liệu cá nhân",
        "retention_days": 1,
        "data_owner": "Privacy Engineering",
        "access_policy": "Private Bucket + Signed Expiring URL + Owner Auth",
        "deletion_mechanism": "Xóa file S3/Local và đánh dấu EXPIRED sau 24 giờ",
        "legal_hold_exempt": False,
    },
    {
        "policy_key": "search_history",
        "data_category": "Lịch sử tìm kiếm & tương tác gợi ý",
        "purpose": "Gợi ý truy vấn gần đây và cải thiện chất lượng khám phá",
        "retention_days": 180,
        "data_owner": "Search & Discovery",
        "access_policy": "Chỉ người dùng sở hữu; hỗ trợ xóa ngay lập tức",
        "deletion_mechanism": "Xóa theo yêu cầu người dùng hoặc xóa tài khoản",
        "legal_hold_exempt": False,
    },
    {
        "policy_key": "ai_chat_memory",
        "data_category": "Hội thoại AI Studio, AI Memory & lịch sử AI Agent",
        "purpose": "Cung cấp ngữ cảnh cá nhân hóa và thực thi trợ lý AI",
        "retention_days": 365,
        "data_owner": "AI Platform",
        "access_policy": "Chỉ chủ sở hữu tài khoản; tùy chọn bật/tắt AI Memory",
        "deletion_mechanism": "DELETE /users/me/ai-data hoặc xóa tài khoản",
        "legal_hold_exempt": False,
    },
    {
        "policy_key": "account_deletion_grace",
        "data_category": "Yêu cầu xóa tài khoản trong thời gian ân hạn",
        "purpose": "Ngăn xóa nhầm / chiếm đoạt tài khoản trước khi xóa vĩnh viễn",
        "retention_days": 30,
        "data_owner": "Privacy Engineering",
        "access_policy": "Chủ sở hữu tài khoản & Privacy Worker",
        "deletion_mechanism": "Thực thi xóa đa phân hệ sau 30 ngày nếu không hủy",
        "legal_hold_exempt": False,
    },
    {
        "policy_key": "trust_safety_audit_logs",
        "data_category": "Nhật ký kiểm toán an toàn cộng đồng & vi phạm pháp lý",
        "purpose": "Tuân thủ pháp luật, phòng chống gian lận và giải quyết khiếu nại",
        "retention_days": 1825,
        "data_owner": "Trust & Safety Legal",
        "access_policy": "SUPER_ADMIN / COMPLIANCE RBAC (Append-only)",
        "deletion_mechanism": "Lưu giữ tối thiểu 5 năm (miễn xóa trực tiếp khi xóa tài khoản)",
        "legal_hold_exempt": True,
    },
    {
        "policy_key": "analytics_raw_events",
        "data_category": "Sự kiện hành vi thô (Analytics Raw Events)",
        "purpose": "Tổng hợp báo cáo Creator Analytics trước khi gom vào bảng Daily/Hourly",
        "retention_days": 90,
        "data_owner": "Data & Analytics",
        "access_policy": "Chỉ hệ thống tổng hợp; tự ẩn danh khi xóa tài khoản",
        "deletion_mechanism": "Xóa sự kiện thô quá 90 ngày sau khi đã tổng hợp",
        "legal_hold_exempt": False,
    },
)


def _as_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


class DataLifecycleService:
    """Quản lý vòng đời dữ liệu cá nhân: Export, Deactivation, Deletion, Retention & AI Purge."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._storage = StorageAdapter()

    def _log_privacy_audit(
        self,
        *,
        actor_id: uuid.UUID | None,
        target_id: str,
        action: str,
        outcome: str = "SUCCESS",
        ip_address: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        self._session.add(
            PrivacyAuditLog(
                id=generate_uuid7(),
                actor_id=actor_id,
                target_id=target_id,
                action=action,
                outcome=outcome,
                ip_address=ip_address,
                metadata_json=metadata or {},
            )
        )

    def _log_security_event(
        self,
        *,
        user_id: uuid.UUID,
        event_type: str,
        severity: str = "INFO",
        outcome: str = "SUCCESS",
        ip_address: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        self._session.add(
            AccountSecurityEvent(
                id=generate_uuid7(),
                user_id=user_id,
                event_type=event_type,
                severity=severity,
                outcome=outcome,
                ip_address=ip_address,
                metadata_json=metadata or {},
            )
        )

    async def _require_active_user_record(self, user_id: uuid.UUID) -> User:
        user = (
            await self._session.execute(select(User).where(User.id == user_id))
        ).scalar_one_or_none()
        if user is None or user.deleted_at is not None:
            raise NotFoundError(code="USER_NOT_FOUND", message="Tài khoản không tồn tại.")
        return user

    # ============================================================
    # 1. AI Personal Data Control
    # ============================================================

    async def get_ai_privacy_summary(self, user_id: uuid.UUID) -> AIPrivacySummaryOut:
        privacy = (
            await self._session.execute(
                select(UserPrivacySetting).where(UserPrivacySetting.user_id == user_id)
            )
        ).scalar_one_or_none()
        threads_count = int(
            (
                await self._session.execute(
                    select(func.count(AIThread.id)).where(
                        AIThread.user_id == user_id, AIThread.deleted_at.is_(None)
                    )
                )
            ).scalar_one()
        )
        messages_count = int(
            (
                await self._session.execute(
                    select(func.count(AIMessage.id))
                    .join(AIThread, AIMessage.thread_id == AIThread.id)
                    .where(AIThread.user_id == user_id)
                )
            ).scalar_one()
        )
        memories_count = int(
            (
                await self._session.execute(
                    select(func.count(AIUserMemory.id)).where(AIUserMemory.user_id == user_id)
                )
            ).scalar_one()
        )
        tasks_count = int(
            (
                await self._session.execute(
                    select(func.count(AITask.id)).where(AITask.user_id == user_id)
                )
            ).scalar_one()
        )
        return AIPrivacySummaryOut(
            allow_ai_memory=bool(privacy.allow_ai_memory) if privacy else True,
            allow_personalized_feed=bool(privacy.allow_personalized_feed) if privacy else True,
            threads_count=threads_count,
            messages_count=messages_count,
            memories_count=memories_count,
            agent_tasks_count=tasks_count,
        )

    async def delete_ai_personal_data(
        self, user_id: uuid.UUID, *, ip_address: str | None = None
    ) -> int:
        deleted = await self._purge_ai_and_search_records(user_id)
        self._log_privacy_audit(
            actor_id=user_id,
            target_id=str(user_id),
            action="AI_DATA_DELETED",
            ip_address=ip_address,
            metadata={"deleted_records": deleted},
        )
        self._log_security_event(
            user_id=user_id,
            event_type="AI_DATA_DELETED",
            severity="WARNING",
            ip_address=ip_address,
            metadata={"deleted_records": deleted},
        )
        await self._session.commit()
        await search_cache.invalidate_prefixes(
            f"recs:u:{user_id}:", f"explore:u:{user_id}:", f"suggest:u:{user_id}:"
        )
        return deleted

    async def _purge_ai_and_search_records(self, user_id: uuid.UUID) -> int:
        total = 0
        thread_ids = list(
            (await self._session.execute(select(AIThread.id).where(AIThread.user_id == user_id)))
            .scalars()
            .all()
        )
        task_ids = list(
            (await self._session.execute(select(AITask.id).where(AITask.user_id == user_id)))
            .scalars()
            .all()
        )

        if thread_ids:
            for stmt in (
                delete(AIPendingAction).where(AIPendingAction.thread_id.in_(thread_ids)),
                delete(AIMessage).where(AIMessage.thread_id.in_(thread_ids)),
            ):
                res = await self._session.execute(stmt)
                total += int(res.rowcount or 0)  # type: ignore[attr-defined]
        if task_ids:
            for stmt in (
                delete(AIApproval).where(AIApproval.task_id.in_(task_ids)),
                delete(AIToolExecution).where(AIToolExecution.task_id.in_(task_ids)),
                delete(AITaskStep).where(AITaskStep.task_id.in_(task_ids)),
            ):
                res = await self._session.execute(stmt)
                total += int(res.rowcount or 0)  # type: ignore[attr-defined]

        for stmt in (
            delete(AIThread).where(AIThread.user_id == user_id),
            delete(AITask).where(AITask.user_id == user_id),
            delete(AIUserMemory).where(AIUserMemory.user_id == user_id),
            delete(AIContentCalendar).where(AIContentCalendar.user_id == user_id),
            delete(AIKnowledgeDoc).where(AIKnowledgeDoc.owner_id == user_id),
            delete(AIUsageLog).where(AIUsageLog.user_id == user_id),
            delete(UserInterestProfile).where(UserInterestProfile.user_id == user_id),
            delete(SearchHistory).where(SearchHistory.user_id == user_id),
            delete(RecommendationImpression).where(RecommendationImpression.user_id == user_id),
            delete(RecommendationFeedback).where(RecommendationFeedback.user_id == user_id),
        ):
            res = await self._session.execute(stmt)
            total += int(res.rowcount or 0)  # type: ignore[attr-defined]
        audit_res = await self._session.execute(
            update(AIAgentAuditLog).where(AIAgentAuditLog.user_id == user_id).values(user_id=None)
        )
        total += int(audit_res.rowcount or 0)  # type: ignore[attr-defined]
        return total

    # ============================================================
    # 2. Deactivation & Reactivation
    # ============================================================

    async def deactivate_account(
        self,
        user_id: uuid.UUID,
        payload: AccountDeactivateRequest,
        *,
        ip_address: str | None = None,
    ) -> None:
        user = await self._require_active_user_record(user_id)
        if user.status in ("SUSPENDED", "BANNED"):
            raise ForbiddenError(
                code="ACCOUNT_ENFORCED",
                message="Không thể vô hiệu hóa khi tài khoản đang bị tạm khóa hoặc cấm.",
            )
        if user.password_hash and (
            not payload.password or not verify_password(payload.password, user.password_hash)
        ):
            raise UnauthorizedError(
                code="REAUTH_REQUIRED",
                message="Vui lòng nhập đúng mật khẩu hiện tại để vô hiệu hóa tài khoản.",
            )

        now = datetime.now(UTC)
        user.status = "DEACTIVATED"
        user.deactivated_at = now
        await self._session.execute(
            update(AuthSession)
            .where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        self._log_privacy_audit(
            actor_id=user_id,
            target_id=str(user_id),
            action="ACCOUNT_DEACTIVATED",
            ip_address=ip_address,
        )
        self._log_security_event(
            user_id=user_id,
            event_type="ACCOUNT_DEACTIVATED",
            severity="WARNING",
            ip_address=ip_address,
        )
        await self._session.commit()

    async def reactivate_account(
        self,
        payload: AccountReactivateRequest,
        *,
        device_info: str | None = None,
        ip_address: str | None = None,
    ) -> AuthTokenOut:
        from modules.privacy_security.security_service import AccountSecurityService
        from modules.users_auth.service import UsersAuthService

        ident = payload.email_or_username.strip().lower()
        user = (
            await self._session.execute(
                select(User).where(
                    or_(User.email == ident, User.username == ident),
                    User.deleted_at.is_(None),
                )
            )
        ).scalar_one_or_none()
        if (
            user is None
            or not user.password_hash
            or not verify_password(payload.password, user.password_hash)
        ):
            raise UnauthorizedError(
                code="INVALID_CREDENTIALS",
                message="Thông tin đăng nhập không chính xác.",
            )
        if user.status == "DELETED":
            raise ForbiddenError(
                code="ACCOUNT_DELETED",
                message="Tài khoản đã bị xóa vĩnh viễn.",
            )
        if user.status != "DEACTIVATED":
            raise ValidationAppError(
                code="ACCOUNT_NOT_DEACTIVATED",
                message="Tài khoản đang hoạt động hoặc không ở trạng thái tạm khóa tự nguyện.",
            )

        processing_del = (
            await self._session.execute(
                select(AccountDeletionRequest.id).where(
                    AccountDeletionRequest.user_id == user.id,
                    AccountDeletionRequest.status.in_(("DELETION_PROCESSING", "COMPLETED")),
                )
            )
        ).scalar_one_or_none()
        if processing_del is not None:
            raise ForbiddenError(
                code="DELETION_IN_PROGRESS",
                message="Yêu cầu xóa vĩnh viễn đã được xử lý, không thể kích hoạt lại.",
            )

        mfa_row = (
            await self._session.execute(
                select(MfaSetting).where(
                    MfaSetting.user_id == user.id, MfaSetting.is_enabled.is_(True)
                )
            )
        ).scalar_one_or_none()
        if mfa_row is not None:
            if not payload.mfa_code:
                raise ForbiddenError(
                    code="MFA_REQUIRED",
                    message="Tài khoản có bật MFA. Vui lòng nhập mã OTP 6 số hoặc mã khôi phục.",
                )
            sec_svc = AccountSecurityService(self._session)
            if not await sec_svc.verify_user_mfa_or_recovery(user.id, payload.mfa_code):
                raise UnauthorizedError(
                    code="INVALID_MFA_CODE",
                    message="Mã OTP hoặc mã khôi phục không hợp lệ.",
                )

        now = datetime.now(UTC)
        user.status = "ACTIVE"
        user.deactivated_at = None
        user.last_login_at = now
        self._log_privacy_audit(
            actor_id=user.id,
            target_id=str(user.id),
            action="ACCOUNT_REACTIVATED",
            ip_address=ip_address,
        )
        self._log_security_event(
            user_id=user.id,
            event_type="ACCOUNT_REACTIVATED",
            severity="INFO",
            ip_address=ip_address,
        )
        profile = (
            await self._session.execute(select(UserProfile).where(UserProfile.user_id == user.id))
        ).scalar_one()
        return await UsersAuthService(self._session)._issue_session_tokens(
            user=user,
            profile=profile,
            device_info=device_info,
            ip_address=ip_address,
            mfa_verified=bool(mfa_row),
        )

    # ============================================================
    # 3. Personal Data Export
    # ============================================================

    def _build_export_download_url(self, row: DataExportRequest) -> str | None:
        if row.status != "READY" or row.expires_at is None:
            return None
        if _as_utc(row.expires_at) <= datetime.now(UTC):
            return None
        exp = int(_as_utc(row.expires_at).timestamp())
        sig = sign_local_media_token(
            media_id=f"export:{row.id}",
            variant_type=str(row.user_id),
            expires_ts=exp,
        )
        settings = get_settings()
        base = f"{settings.api_base_url.rstrip('/')}{settings.api_prefix}"
        return f"{base}/users/me/data-export/{row.id}/download?expires={exp}&sig={sig}"

    def _to_export_out(self, row: DataExportRequest) -> DataExportOut:
        return DataExportOut(
            id=row.id,
            status=row.status,
            includes=list(row.includes_json or []),
            file_size_bytes=row.file_size_bytes,
            download_url=self._build_export_download_url(row),
            expires_at=row.expires_at,
            error_message=row.error_message,
            created_at=row.created_at,
            completed_at=row.completed_at,
        )

    async def create_export_request(
        self,
        user_id: uuid.UUID,
        payload: DataExportCreateRequest,
        *,
        ip_address: str | None = None,
    ) -> DataExportOut:
        await rate_limiter.check(f"rl:data_export:{user_id}", limit=10, window_seconds=3600)
        await self._require_active_user_record(user_id)

        export_id = generate_uuid7()
        row = DataExportRequest(
            id=export_id,
            user_id=user_id,
            status="PROCESSING",
            includes_json=list(dict.fromkeys(payload.include_sections)),
        )
        self._session.add(row)
        await self._session.flush()

        bundle = await self._collect_user_export_bundle(user_id, set(row.includes_json))
        raw_bytes = json.dumps(bundle, ensure_ascii=False, indent=2, default=str).encode("utf-8")

        file_key = f"exports/{user_id}/{export_id}.json"
        if self._storage.backend == "s3":
            local_tmp = self._storage.write_local_bytes(
                self._storage.private_bucket, file_key, raw_bytes
            )
            self._storage.upload_file(
                local_file=local_tmp,
                bucket=self._storage.private_bucket,
                object_key=file_key,
                content_type="application/json; charset=utf-8",
            )
        else:
            self._storage.write_local_bytes(self._storage.private_bucket, file_key, raw_bytes)

        now = datetime.now(UTC)
        row.status = "READY"
        row.file_key = file_key
        row.file_size_bytes = len(raw_bytes)
        row.download_token_hash = sha256_hex(secrets.token_urlsafe(24))
        row.expires_at = now + timedelta(hours=24)
        row.completed_at = now

        self._log_privacy_audit(
            actor_id=user_id,
            target_id=str(export_id),
            action="DATA_EXPORT_CREATED",
            ip_address=ip_address,
            metadata={"sections": row.includes_json, "size_bytes": len(raw_bytes)},
        )
        self._log_security_event(
            user_id=user_id,
            event_type="DATA_EXPORT_READY",
            severity="INFO",
            ip_address=ip_address,
            metadata={"export_id": str(export_id)},
        )
        await self._session.commit()
        return self._to_export_out(row)

    async def _collect_user_export_bundle(
        self, user_id: uuid.UUID, sections: set[str]
    ) -> dict[str, Any]:
        """Thu thập dữ liệu cá nhân thuộc quyền sở hữu của user_id (cô lập người dùng khác)."""
        export_doc: dict[str, Any] = {
            "schema_version": "vyro-export-v1",
            "exported_at": datetime.now(UTC).isoformat(),
            "user_id": str(user_id),
            "sections_included": sorted(sections),
        }

        if "profile" in sections:
            user = (
                await self._session.execute(select(User).where(User.id == user_id))
            ).scalar_one()
            profile = (
                await self._session.execute(
                    select(UserProfile).where(UserProfile.user_id == user_id)
                )
            ).scalar_one_or_none()
            privacy = (
                await self._session.execute(
                    select(UserPrivacySetting).where(UserPrivacySetting.user_id == user_id)
                )
            ).scalar_one_or_none()
            export_doc["profile"] = {
                "email": user.email,
                "username": user.username,
                "full_name": user.full_name,
                "role": user.role,
                "status": user.status,
                "created_at": user.created_at,
                "display_name": profile.display_name if profile else None,
                "bio": profile.bio if profile else None,
                "website_url": profile.website_url if profile else None,
                "privacy_settings": {
                    "is_private_account": privacy.is_private_account if privacy else False,
                    "who_can_comment": privacy.who_can_comment if privacy else "EVERYONE",
                    "who_can_message": privacy.who_can_message if privacy else "EVERYONE",
                    "who_can_mention": privacy.who_can_mention if privacy else "EVERYONE",
                    "who_can_add_to_group": privacy.who_can_add_to_group if privacy else "EVERYONE",
                    "allow_ai_memory": privacy.allow_ai_memory if privacy else True,
                    "allow_personalized_feed": privacy.allow_personalized_feed if privacy else True,
                },
            }

        if "posts" in sections:
            posts = (
                (
                    await self._session.execute(
                        select(Post)
                        .where(Post.author_id == user_id, Post.deleted_at.is_(None))
                        .order_by(Post.created_at.desc())
                        .limit(1000)
                    )
                )
                .scalars()
                .all()
            )
            export_doc["posts"] = [
                {
                    "id": str(p.id),
                    "post_type": p.post_type,
                    "caption": p.caption,
                    "visibility": p.visibility,
                    "status": p.status,
                    "likes_count": p.likes_count,
                    "comments_count": p.comments_count,
                    "published_at": p.published_at,
                }
                for p in posts
            ]

        if "comments" in sections:
            comments = (
                (
                    await self._session.execute(
                        select(Comment)
                        .where(Comment.author_id == user_id, Comment.deleted_at.is_(None))
                        .order_by(Comment.created_at.desc())
                        .limit(1000)
                    )
                )
                .scalars()
                .all()
            )
            export_doc["comments"] = [
                {
                    "id": str(c.id),
                    "post_id": str(c.post_id),
                    "content": c.content,
                    "created_at": c.created_at,
                }
                for c in comments
            ]

        if "likes" in sections:
            likes = (
                (
                    await self._session.execute(
                        select(PostLike).where(PostLike.user_id == user_id).limit(1000)
                    )
                )
                .scalars()
                .all()
            )
            export_doc["likes"] = [
                {"post_id": str(lk.post_id), "created_at": lk.created_at} for lk in likes
            ]

        if "bookmarks" in sections:
            bms = (
                (
                    await self._session.execute(
                        select(PostBookmark).where(PostBookmark.user_id == user_id).limit(1000)
                    )
                )
                .scalars()
                .all()
            )
            export_doc["bookmarks"] = [
                {
                    "post_id": str(b.post_id),
                    "collection_name": b.collection_name,
                    "created_at": b.created_at,
                }
                for b in bms
            ]

        if "follows" in sections:
            following = (
                (
                    await self._session.execute(
                        select(UserFollow).where(UserFollow.follower_id == user_id).limit(1000)
                    )
                )
                .scalars()
                .all()
            )
            followers = (
                (
                    await self._session.execute(
                        select(UserFollow).where(UserFollow.following_id == user_id).limit(1000)
                    )
                )
                .scalars()
                .all()
            )
            export_doc["follows"] = {
                "following": [
                    {
                        "target_id": str(f.following_id),
                        "status": f.status,
                        "created_at": f.created_at,
                    }
                    for f in following
                ],
                "followers": [
                    {
                        "follower_id": str(f.follower_id),
                        "status": f.status,
                        "created_at": f.created_at,
                    }
                    for f in followers
                ],
            }

        if "search_history" in sections:
            hist = (
                (
                    await self._session.execute(
                        select(SearchHistory)
                        .where(SearchHistory.user_id == user_id)
                        .order_by(SearchHistory.created_at.desc())
                        .limit(500)
                    )
                )
                .scalars()
                .all()
            )
            export_doc["search_history"] = [
                {
                    "query_text": h.query_text,
                    "search_type": h.search_type,
                    "created_at": h.created_at,
                }
                for h in hist
            ]

        if "conversations_metadata" in sections:
            conv_rows = (
                await self._session.execute(
                    select(Conversation, ConversationMember)
                    .join(
                        ConversationMember,
                        Conversation.id == ConversationMember.conversation_id,
                    )
                    .where(ConversationMember.user_id == user_id)
                    .limit(500)
                )
            ).all()
            # Chỉ xuất metadata cuộc trò chuyện & tin nhắn do chính user gửi
            own_msgs = (
                (
                    await self._session.execute(
                        select(Message)
                        .where(Message.sender_id == user_id, Message.deleted_at.is_(None))
                        .order_by(Message.created_at.desc())
                        .limit(500)
                    )
                )
                .scalars()
                .all()
            )
            export_doc["conversations_metadata"] = {
                "participating_conversations": [
                    {
                        "conversation_id": str(c.id),
                        "conv_type": c.conv_type,
                        "title": c.title,
                        "role": m.member_role,
                        "joined_at": m.joined_at,
                    }
                    for c, m in conv_rows
                ],
                "own_sent_messages_count": len(own_msgs),
            }

        if "ai_data" in sections:
            threads = (
                (
                    await self._session.execute(
                        select(AIThread)
                        .where(AIThread.user_id == user_id, AIThread.deleted_at.is_(None))
                        .limit(200)
                    )
                )
                .scalars()
                .all()
            )
            memories = (
                (
                    await self._session.execute(
                        select(AIUserMemory).where(AIUserMemory.user_id == user_id).limit(200)
                    )
                )
                .scalars()
                .all()
            )
            export_doc["ai_data"] = {
                "threads": [
                    {
                        "id": str(t.id),
                        "title": t.title,
                        "agent_type": t.agent_type,
                        "created_at": t.created_at,
                    }
                    for t in threads
                ],
                "memories": [
                    {
                        "memory_key": m.memory_key,
                        "memory_value": m.memory_value,
                        "category": m.category,
                    }
                    for m in memories
                ],
            }

        if "media_references" in sections:
            assets = (
                (
                    await self._session.execute(
                        select(MediaAsset)
                        .where(MediaAsset.owner_id == user_id, MediaAsset.deleted_at.is_(None))
                        .limit(500)
                    )
                )
                .scalars()
                .all()
            )
            export_doc["media_references"] = [
                {
                    "id": str(a.id),
                    "media_kind": a.media_kind,
                    "original_filename": a.original_filename,
                    "visibility": a.visibility,
                    "size_bytes": a.size_bytes,
                    "created_at": a.created_at,
                }
                for a in assets
            ]

        if "security_events" in sections:
            events = (
                (
                    await self._session.execute(
                        select(AccountSecurityEvent)
                        .where(AccountSecurityEvent.user_id == user_id)
                        .order_by(AccountSecurityEvent.created_at.desc())
                        .limit(200)
                    )
                )
                .scalars()
                .all()
            )
            export_doc["security_events"] = [
                {
                    "event_type": e.event_type,
                    "severity": e.severity,
                    "outcome": e.outcome,
                    "device_summary": e.device_summary,
                    "created_at": e.created_at,
                }
                for e in events
            ]

        return export_doc

    async def list_exports(self, user_id: uuid.UUID) -> list[DataExportOut]:
        rows = (
            (
                await self._session.execute(
                    select(DataExportRequest)
                    .where(
                        DataExportRequest.user_id == user_id,
                        DataExportRequest.status != "DELETED",
                    )
                    .order_by(DataExportRequest.created_at.desc())
                    .limit(20)
                )
            )
            .scalars()
            .all()
        )
        return [self._to_export_out(r) for r in rows]

    async def get_export_detail(self, user_id: uuid.UUID, export_id: uuid.UUID) -> DataExportOut:
        row = (
            await self._session.execute(
                select(DataExportRequest).where(DataExportRequest.id == export_id)
            )
        ).scalar_one_or_none()
        if row is None or row.status == "DELETED":
            raise NotFoundError(code="EXPORT_NOT_FOUND", message="Không tìm thấy gói dữ liệu.")
        if row.user_id != user_id:
            raise ForbiddenError(
                code="EXPORT_ACCESS_DENIED",
                message="Bạn không có quyền truy cập gói dữ liệu của người khác.",
            )
        return self._to_export_out(row)

    async def download_export_bytes(
        self,
        *,
        user_id: uuid.UUID,
        export_id: uuid.UUID,
        expires: int,
        sig: str,
        ip_address: str | None = None,
    ) -> Response:
        row = (
            await self._session.execute(
                select(DataExportRequest).where(DataExportRequest.id == export_id)
            )
        ).scalar_one_or_none()
        if row is None or row.status == "DELETED":
            raise NotFoundError(code="EXPORT_NOT_FOUND", message="Gói dữ liệu không tồn tại.")
        if row.user_id != user_id:
            raise ForbiddenError(
                code="EXPORT_ACCESS_DENIED",
                message="Bạn không được phép tải dữ liệu xuất của người dùng khác.",
            )
        if not verify_local_media_token(
            media_id=f"export:{row.id}",
            variant_type=str(row.user_id),
            expires_ts=expires,
            signature=sig,
        ):
            raise ForbiddenError(
                code="INVALID_EXPORT_SIGNATURE",
                message="Liên kết tải dữ liệu đã hết hạn hoặc không hợp lệ.",
            )
        if (
            row.status != "READY"
            or not row.file_key
            or (row.expires_at and _as_utc(row.expires_at) <= datetime.now(UTC))
        ):
            raise ForbiddenError(
                code="EXPORT_EXPIRED",
                message="Gói dữ liệu đã hết hạn, vui lòng tạo yêu cầu mới.",
            )

        if self._storage.backend == "s3":
            tmp_path = self._storage.download_to_path(
                bucket=self._storage.private_bucket,
                object_key=row.file_key,
                dest=self._storage.local_path(self._storage.private_bucket, row.file_key),
            )
            data = tmp_path.read_bytes()
        else:
            if not self._storage.object_exists(self._storage.private_bucket, row.file_key):
                raise NotFoundError(
                    code="EXPORT_FILE_MISSING", message="Tệp xuất dữ liệu không còn tồn tại."
                )
            data = self._storage.read_local_bytes(self._storage.private_bucket, row.file_key)

        self._log_privacy_audit(
            actor_id=user_id,
            target_id=str(export_id),
            action="DATA_EXPORT_DOWNLOADED",
            ip_address=ip_address,
        )
        await self._session.commit()
        return Response(
            content=data,
            media_type="application/json; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="vyro-data-export-{export_id}.json"',
                "Cache-Control": "no-store, private",
            },
        )

    async def delete_export(
        self, user_id: uuid.UUID, export_id: uuid.UUID, *, ip_address: str | None = None
    ) -> None:
        row = (
            await self._session.execute(
                select(DataExportRequest).where(DataExportRequest.id == export_id)
            )
        ).scalar_one_or_none()
        if row is None or row.status == "DELETED":
            raise NotFoundError(code="EXPORT_NOT_FOUND", message="Gói dữ liệu không tồn tại.")
        if row.user_id != user_id:
            raise ForbiddenError(
                code="EXPORT_ACCESS_DENIED",
                message="Bạn không thể xóa gói dữ liệu của người khác.",
            )
        if row.file_key:
            self._storage.delete_object(self._storage.private_bucket, row.file_key)
        row.status = "DELETED"
        self._log_privacy_audit(
            actor_id=user_id,
            target_id=str(export_id),
            action="DATA_EXPORT_DELETED",
            ip_address=ip_address,
        )
        await self._session.commit()

    # ============================================================
    # 4. Permanent Account Deletion Workflow & Grace Period
    # ============================================================

    async def _to_deletion_status_out(
        self, req: AccountDeletionRequest
    ) -> AccountDeletionStatusOut:
        jobs = (
            (
                await self._session.execute(
                    select(DataDeletionJob)
                    .where(DataDeletionJob.deletion_request_id == req.id)
                    .order_by(DataDeletionJob.created_at.asc())
                )
            )
            .scalars()
            .all()
        )
        return AccountDeletionStatusOut(
            id=req.id,
            status=req.status,
            reason=req.reason,
            grace_period_ends_at=req.grace_period_ends_at,
            cancelled_at=req.cancelled_at,
            completed_at=req.completed_at,
            created_at=req.created_at,
            jobs=[
                DataDeletionJobOut(
                    id=j.id,
                    subsystem=j.subsystem,
                    status=j.status,
                    records_affected=j.records_affected,
                    detail=j.detail,
                    completed_at=j.completed_at,
                )
                for j in jobs
            ],
        )

    async def request_account_deletion(
        self,
        user_id: uuid.UUID,
        payload: AccountDeletionCreateRequest,
        *,
        ip_address: str | None = None,
    ) -> AccountDeletionStatusOut:
        user = await self._require_active_user_record(user_id)
        if payload.confirmation.strip().upper() not in (
            "XOA TAI KHOAN",
            "DELETE MY ACCOUNT",
            "DELETE ACCOUNT",
        ):
            raise ValidationAppError(
                code="DELETION_CONFIRMATION_INVALID",
                message="Vui lòng nhập đúng cụm từ xác nhận: XOA TAI KHOAN",
            )
        if user.password_hash and (
            not payload.password or not verify_password(payload.password, user.password_hash)
        ):
            raise UnauthorizedError(
                code="REAUTH_REQUIRED",
                message="Mật khẩu xác thực không đúng.",
            )

        existing = (
            await self._session.execute(
                select(AccountDeletionRequest).where(
                    AccountDeletionRequest.user_id == user_id,
                    AccountDeletionRequest.status.in_(
                        ("DELETE_REQUESTED", "GRACE_PERIOD", "DELETION_PROCESSING")
                    ),
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            if payload.execute_immediately and existing.status != "COMPLETED":
                return await self.execute_account_deletion(
                    existing.id, actor_id=user_id, ip_address=ip_address
                )
            raise ConflictError(
                code="DELETION_ALREADY_PENDING",
                message="Tài khoản đã có yêu cầu xóa đang trong thời gian chờ xử lý.",
            )

        now = datetime.now(UTC)
        req = AccountDeletionRequest(
            id=generate_uuid7(),
            user_id=user_id,
            status="GRACE_PERIOD",
            reason=(payload.reason or "").strip()[:500] or None,
            reauthenticated_at=now,
            grace_period_ends_at=now if payload.execute_immediately else now + timedelta(days=30),
        )
        self._session.add(req)
        user.deletion_requested_at = now
        self._log_privacy_audit(
            actor_id=user_id,
            target_id=str(req.id),
            action="ACCOUNT_DELETION_REQUESTED",
            ip_address=ip_address,
            metadata={"execute_immediately": payload.execute_immediately},
        )
        self._log_security_event(
            user_id=user_id,
            event_type="ACCOUNT_DELETION_REQUESTED",
            severity="CRITICAL",
            ip_address=ip_address,
        )
        await self._session.commit()

        if payload.execute_immediately:
            return await self.execute_account_deletion(
                req.id, actor_id=user_id, ip_address=ip_address
            )
        return await self._to_deletion_status_out(req)

    async def get_deletion_status(self, user_id: uuid.UUID) -> AccountDeletionStatusOut | None:
        req = (
            await self._session.execute(
                select(AccountDeletionRequest)
                .where(AccountDeletionRequest.user_id == user_id)
                .order_by(AccountDeletionRequest.created_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if req is None:
            return None
        return await self._to_deletion_status_out(req)

    async def cancel_account_deletion(
        self, user_id: uuid.UUID, *, ip_address: str | None = None
    ) -> AccountDeletionStatusOut:
        req = (
            await self._session.execute(
                select(AccountDeletionRequest)
                .where(
                    AccountDeletionRequest.user_id == user_id,
                    AccountDeletionRequest.status.in_(("DELETE_REQUESTED", "GRACE_PERIOD")),
                )
                .order_by(AccountDeletionRequest.created_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if req is None:
            raise NotFoundError(
                code="DELETION_REQUEST_NOT_FOUND",
                message="Không có yêu cầu xóa tài khoản nào đang chờ hủy.",
            )
        now = datetime.now(UTC)
        req.status = "CANCELLED"
        req.cancelled_at = now
        user = (
            await self._session.execute(select(User).where(User.id == user_id))
        ).scalar_one_or_none()
        if user is not None:
            user.deletion_requested_at = None
        self._log_privacy_audit(
            actor_id=user_id,
            target_id=str(req.id),
            action="ACCOUNT_DELETION_CANCELLED",
            ip_address=ip_address,
        )
        await self._session.commit()
        return await self._to_deletion_status_out(req)

    async def execute_account_deletion(
        self,
        deletion_request_id: uuid.UUID,
        *,
        actor_id: uuid.UUID | None = None,
        ip_address: str | None = None,
    ) -> AccountDeletionStatusOut:
        req = (
            await self._session.execute(
                select(AccountDeletionRequest).where(
                    AccountDeletionRequest.id == deletion_request_id
                )
            )
        ).scalar_one_or_none()
        if req is None:
            raise NotFoundError(
                code="DELETION_REQUEST_NOT_FOUND",
                message="Không tìm thấy yêu cầu xóa tài khoản.",
            )
        if req.status == "COMPLETED":
            return await self._to_deletion_status_out(req)
        if req.status == "CANCELLED":
            raise ConflictError(
                code="DELETION_ALREADY_CANCELLED",
                message="Yêu cầu xóa tài khoản này đã bị hủy trước đó.",
            )

        now = datetime.now(UTC)
        user_id = req.user_id
        req.status = "DELETION_PROCESSING"
        await self._session.flush()

        async def _record_job(subsystem: str, affected: int, detail: str) -> None:
            self._session.add(
                DataDeletionJob(
                    id=generate_uuid7(),
                    deletion_request_id=req.id,
                    user_id=user_id,
                    subsystem=subsystem,
                    status="COMPLETED",
                    records_affected=affected,
                    detail=detail[:255],
                    completed_at=now,
                )
            )

        # 1. Media Storage Cleanup
        assets = (
            (await self._session.execute(select(MediaAsset).where(MediaAsset.owner_id == user_id)))
            .scalars()
            .all()
        )
        media_affected = 0
        for asset in assets:
            bucket = self._storage.bucket_for_visibility(asset.visibility)
            variants = (
                (
                    await self._session.execute(
                        select(MediaVariant).where(MediaVariant.media_id == asset.id)
                    )
                )
                .scalars()
                .all()
            )
            for v in variants:
                self._storage.delete_object(bucket, v.storage_key)
                media_affected += 1
            asset.status = "DELETED"
            asset.deleted_at = now
            asset.public_url = None
            asset.thumbnail_url = None
            asset.hls_manifest_url = None
            asset.mp4_fallback_url = None
            media_affected += 1
        await _record_job("MEDIA_STORAGE", media_affected, "Xóa media variants & thu hồi asset")

        # 2. Social Feed Erasure / Anonymization
        feed_affected = 0
        for stmt in (
            update(Post)
            .where(Post.author_id == user_id)
            .values(
                status="DELETED",
                visibility="PRIVATE",
                deleted_at=now,
                caption="[Nội dung đã bị xóa]",
            ),
            update(Comment)
            .where(Comment.author_id == user_id)
            .values(deleted_at=now, content="[Bình luận đã bị xóa]"),
            delete(PostLike).where(PostLike.user_id == user_id),
            delete(PostBookmark).where(PostBookmark.user_id == user_id),
            delete(CommentLike).where(CommentLike.user_id == user_id),
            delete(WatchEvent).where(WatchEvent.user_id == user_id),
            delete(PostShare).where(PostShare.user_id == user_id),
        ):
            res = await self._session.execute(stmt)
            feed_affected += int(res.rowcount or 0)  # type: ignore[attr-defined]

        from modules.analytics.models import AnalyticsEvent, AnalyticsExportJob

        an_anon = await self._session.execute(
            update(AnalyticsEvent)
            .where(AnalyticsEvent.user_id == user_id)
            .values(user_id=None, session_id="anonymized")
        )
        feed_affected += int(an_anon.rowcount or 0)  # type: ignore[attr-defined]
        an_exps = (
            (
                await self._session.execute(
                    select(AnalyticsExportJob).where(AnalyticsExportJob.creator_id == user_id)
                )
            )
            .scalars()
            .all()
        )
        for ae in an_exps:
            if ae.file_key:
                self._storage.delete_object(self._storage.private_bucket, ae.file_key)
            ae.status = "DELETED"
            feed_affected += 1
        await _record_job(
            "SOCIAL_FEED", feed_affected, "Xóa tương tác & ẩn danh bài viết/bình luận"
        )

        # 3. Messaging Cleanup
        msg_affected = 0
        for stmt in (
            update(ConversationMember)
            .where(ConversationMember.user_id == user_id, ConversationMember.left_at.is_(None))
            .values(left_at=now),
            update(Message)
            .where(Message.sender_id == user_id)
            .values(deleted_at=now, body="[Tin nhắn đã bị xóa]"),
            delete(MessageReadReceipt).where(MessageReadReceipt.user_id == user_id),
        ):
            res = await self._session.execute(stmt)
            msg_affected += int(res.rowcount or 0)  # type: ignore[attr-defined]
        await _record_job(
            "MESSAGING", msg_affected, "Rời nhóm chat & thu hồi nội dung tin nhắn gửi"
        )

        # 4. Notifications & Subscriptions
        notif_affected = 0
        for stmt in (
            delete(Notification).where(Notification.recipient_id == user_id),
            delete(NotificationPreference).where(NotificationPreference.user_id == user_id),
            delete(DeviceSubscription).where(DeviceSubscription.user_id == user_id),
        ):
            res = await self._session.execute(stmt)
            notif_affected += int(res.rowcount or 0)  # type: ignore[attr-defined]
        await _record_job("NOTIFICATIONS", notif_affected, "Xóa thông báo & push subscription")

        # 5. Search, Discovery & AI Studio/Agents
        ai_affected = await self._purge_ai_and_search_records(user_id)
        for stmt in (
            delete(SearchClickEvent).where(SearchClickEvent.user_id == user_id),
            delete(UserFollowedHashtag).where(UserFollowedHashtag.user_id == user_id),
            delete(UserInterestSetting).where(UserInterestSetting.user_id == user_id),
            delete(SearchDocument).where(SearchDocument.entity_id == user_id),
        ):
            res = await self._session.execute(stmt)
            ai_affected += int(res.rowcount or 0)  # type: ignore[attr-defined]
        await _record_job(
            "AI_SEARCH_DISCOVERY",
            ai_affected,
            "Xóa toàn bộ AI threads, memory, embeddings, agent tasks & search history",
        )

        # 6. Trust & Safety Legal Hold Check (Giữ audit logs bất biến nhưng ẩn danh PII nếu cần)
        active_suspension = (
            await self._session.execute(
                select(func.count(UserSuspension.id)).where(
                    UserSuspension.user_id == user_id, UserSuspension.status == "ACTIVE"
                )
            )
        ).scalar_one()
        await _record_job(
            "TRUST_SAFETY_LEGAL_HOLD",
            int(active_suspension),
            "Giữ nguyên Moderation & Privacy Audit Logs bất biến phục vụ tuân thủ pháp lý",
        )

        # 7. User Auth, Profile, Exports, MFA & Sessions
        auth_affected = 0
        user_exports = (
            (
                await self._session.execute(
                    select(DataExportRequest).where(DataExportRequest.user_id == user_id)
                )
            )
            .scalars()
            .all()
        )
        for exp in user_exports:
            if exp.file_key:
                self._storage.delete_object(self._storage.private_bucket, exp.file_key)
            exp.status = "DELETED"
            auth_affected += 1

        for stmt in (
            delete(OAuthAccount).where(OAuthAccount.user_id == user_id),
            delete(AuthSession).where(AuthSession.user_id == user_id),
            delete(MfaRecoveryCode).where(MfaRecoveryCode.user_id == user_id),
            delete(MfaSetting).where(MfaSetting.user_id == user_id),
            delete(EmailChangeRequest).where(EmailChangeRequest.user_id == user_id),
            delete(VerificationToken).where(VerificationToken.user_id == user_id),
            delete(UserFollow).where(
                or_(UserFollow.follower_id == user_id, UserFollow.following_id == user_id)
            ),
            delete(UserBlock).where(
                or_(UserBlock.blocker_id == user_id, UserBlock.blocked_id == user_id)
            ),
            update(UserProfile)
            .where(UserProfile.user_id == user_id)
            .values(
                display_name="Tài khoản đã xóa",
                bio="",
                avatar_url=None,
                cover_url=None,
                website_url=None,
            ),
            update(User)
            .where(User.id == user_id)
            .values(
                email=f"deleted_{user_id.hex}@deleted.vyro.local",
                username=f"deleted_{user_id.hex[:16]}",
                full_name="Tài khoản đã xóa",
                password_hash=None,
                status="DELETED",
                deleted_at=now,
            ),
        ):
            res = await self._session.execute(stmt)
            auth_affected += int(res.rowcount or 0)  # type: ignore[attr-defined]
        await _record_job(
            "USER_AUTH", auth_affected, "Ẩn danh định danh gốc, xóa mật khẩu, MFA & phiên"
        )

        req.status = "COMPLETED"
        req.completed_at = now
        self._log_privacy_audit(
            actor_id=actor_id or user_id,
            target_id=str(req.id),
            action="ACCOUNT_DELETION_COMPLETED",
            ip_address=ip_address,
            metadata={"deleted_user_id": str(user_id)},
        )
        await self._session.commit()
        await search_cache.invalidate_prefixes(
            "search:", "suggest:", "explore:", "trending:", "recs:"
        )
        return await self._to_deletion_status_out(req)

    # ============================================================
    # 5. Data Retention Policies & Automated Cleanup
    # ============================================================

    async def ensure_default_policies(self) -> list[RetentionPolicyOut]:
        existing_keys = set(
            (await self._session.execute(select(DataRetentionPolicy.policy_key))).scalars().all()
        )
        created_any = False
        for item in _DEFAULT_RETENTION_POLICIES:
            if item["policy_key"] not in existing_keys:
                self._session.add(DataRetentionPolicy(**item))
                created_any = True
        if created_any:
            await self._session.commit()

        rows = (
            (
                await self._session.execute(
                    select(DataRetentionPolicy).order_by(DataRetentionPolicy.policy_key.asc())
                )
            )
            .scalars()
            .all()
        )
        return [
            RetentionPolicyOut(
                policy_key=r.policy_key,
                data_category=r.data_category,
                purpose=r.purpose,
                retention_days=r.retention_days,
                data_owner=r.data_owner,
                access_policy=r.access_policy,
                deletion_mechanism=r.deletion_mechanism,
                legal_hold_exempt=r.legal_hold_exempt,
                updated_at=r.updated_at,
            )
            for r in rows
        ]

    async def run_retention_cleanup(
        self, *, actor_id: uuid.UUID | None = None, ip_address: str | None = None
    ) -> RetentionCleanupSummaryOut:
        await self.ensure_default_policies()
        now = datetime.now(UTC)

        # 1. Expired Data Export Archives
        exp_rows = (
            (
                await self._session.execute(
                    select(DataExportRequest).where(
                        DataExportRequest.status == "READY",
                        DataExportRequest.expires_at.is_not(None),
                        DataExportRequest.expires_at < now,
                    )
                )
            )
            .scalars()
            .all()
        )
        expired_exports_cleaned = 0
        for er in exp_rows:
            if er.file_key:
                self._storage.delete_object(self._storage.private_bucket, er.file_key)
            er.status = "EXPIRED"
            expired_exports_cleaned += 1

        from modules.analytics.models import AnalyticsEvent, AnalyticsExportJob

        an_exp_rows = (
            (
                await self._session.execute(
                    select(AnalyticsExportJob).where(
                        AnalyticsExportJob.status == "READY",
                        AnalyticsExportJob.expires_at.is_not(None),
                        AnalyticsExportJob.expires_at < now,
                    )
                )
            )
            .scalars()
            .all()
        )
        for aer in an_exp_rows:
            if aer.file_key:
                self._storage.delete_object(self._storage.private_bucket, aer.file_key)
            aer.status = "EXPIRED"
            expired_exports_cleaned += 1

        raw_cutoff = now - timedelta(days=90)
        await self._session.execute(
            delete(AnalyticsEvent).where(AnalyticsEvent.occurred_at < raw_cutoff)
        )

        # 2. Expired Verification & Email Change Tokens
        tok_res = await self._session.execute(
            delete(VerificationToken).where(VerificationToken.expires_at < now)
        )
        expired_tokens_cleaned = int(tok_res.rowcount or 0)  # type: ignore[attr-defined]

        email_res = await self._session.execute(
            delete(EmailChangeRequest).where(EmailChangeRequest.expires_at < now)
        )
        expired_email_cleaned = int(email_res.rowcount or 0)  # type: ignore[attr-defined]

        # 3. Due Account Deletions past Grace Period
        due_deletions = list(
            (
                await self._session.execute(
                    select(AccountDeletionRequest.id).where(
                        AccountDeletionRequest.status == "GRACE_PERIOD",
                        AccountDeletionRequest.grace_period_ends_at <= now,
                    )
                )
            )
            .scalars()
            .all()
        )

        self._log_privacy_audit(
            actor_id=actor_id,
            target_id="retention-cleanup",
            action="RETENTION_CLEANUP_EXECUTED",
            ip_address=ip_address,
            metadata={
                "expired_exports_cleaned": expired_exports_cleaned,
                "expired_tokens_cleaned": expired_tokens_cleaned,
                "expired_email_changes_cleaned": expired_email_cleaned,
                "due_deletions_count": len(due_deletions),
            },
        )
        await self._session.commit()

        due_processed = 0
        for del_id in due_deletions:
            await self.execute_account_deletion(del_id, actor_id=actor_id, ip_address=ip_address)
            due_processed += 1

        return RetentionCleanupSummaryOut(
            expired_exports_cleaned=expired_exports_cleaned,
            expired_tokens_cleaned=expired_tokens_cleaned,
            expired_email_changes_cleaned=expired_email_cleaned,
            due_deletions_processed=due_processed,
            executed_at=now,
        )
