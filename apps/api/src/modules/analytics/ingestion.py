from __future__ import annotations

import hashlib
import re
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.database import generate_uuid7
from core_shared.rate_limit import rate_limiter
from modules.analytics.cache import analytics_cache
from modules.analytics.models import AnalyticsEvent, AnalyticsIngestionError
from modules.analytics.schemas import (
    AnalyticsEventItemIn,
    IngestAnalyticsEventsOut,
    IngestAnalyticsEventsRequest,
)
from modules.social_feed.models import Post
from modules.users_auth.models import User

_ALLOWED_METADATA_KEYS = frozenset(
    {
        "position",
        "bucket",
        "content_type",
        "share_type",
        "tab",
        "query_len",
        "duration_bucket",
        "from_surface",
        "retention_pct",
    }
)
_BLOCKED_METADATA_SUBSTRINGS = (
    "token",
    "password",
    "secret",
    "auth",
    "cookie",
    "email",
    "phone",
    "fingerprint",
    "ip_address",
)
_CONTENT_EVENTS = frozenset(
    {
        "CONTENT_IMPRESSION",
        "CONTENT_VIEW",
        "VIDEO_PLAY",
        "VIDEO_WATCH_DURATION",
        "VIDEO_COMPLETION",
        "VIDEO_REWATCH",
        "LIKE",
        "UNLIKE",
        "COMMENT",
        "SHARE",
        "SAVE",
        "UNSAVE",
        "CONTENT_CLICK",
        "CONTENT_PUBLISHED",
        "CONTENT_DELETED",
    }
)
_SAFE_ID_RE = re.compile(r"[^A-Za-z0-9_:-]")


def _as_utc(dt: datetime | None) -> datetime:
    if dt is None:
        return datetime.now(UTC)
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def sanitize_session_id(raw: str | None, fallback_user_id: uuid.UUID | None) -> str:
    if raw and raw.strip():
        cleaned = _SAFE_ID_RE.sub("", raw.strip())[:48]
        if len(cleaned) >= 3:
            return cleaned
    if fallback_user_id is not None:
        digest = hashlib.sha256(str(fallback_user_id).encode("ascii")).hexdigest()[:24]
        return f"u_{digest}"
    return "anon"


def sanitize_metadata(raw: dict[str, Any] | None) -> tuple[dict[str, Any], str | None]:
    if not raw:
        return {}, None
    cleaned: dict[str, Any] = {}
    for k, v in raw.items():
        key_str = str(k).strip().lower()
        if any(bad in key_str for bad in _BLOCKED_METADATA_SUBSTRINGS):
            return {}, f"Metadata chứa trường nhạy cảm bị cấm: {key_str}"
        if key_str not in _ALLOWED_METADATA_KEYS:
            continue
        if isinstance(v, str):
            cleaned[key_str] = v.strip()[:64]
        elif isinstance(v, (int, float, bool)):
            cleaned[key_str] = v
    return cleaned, None


def compute_is_valid_view(
    *,
    event_type: str,
    post_type: str | None,
    watch_duration_ms: int,
    completion_rate: float,
    metadata: dict[str, Any],
) -> bool:
    if event_type != "CONTENT_VIEW":
        return False
    if post_type in ("VIDEO", "MIXED"):
        return watch_duration_ms >= 3000 or completion_rate >= 0.1
    # IMAGE / TEXT không tính render component 0ms; yêu cầu dừng xem >= 1500ms hoặc mở chi tiết
    return watch_duration_ms >= 1500 or metadata.get("tab") == "detail"


class AnalyticsIngestionService:
    """Tiếp nhận, kiểm tra hợp lệ, khử trùng lặp và cô lập quyền riêng tư cho Analytics Events."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def _record_error(
        self,
        *,
        actor_user_id: uuid.UUID | None,
        event_type: str,
        error_code: str,
        reason: str,
        surface: str,
    ) -> None:
        self._session.add(
            AnalyticsIngestionError(
                id=generate_uuid7(),
                actor_user_id=actor_user_id,
                event_type=event_type[:64],
                error_code=error_code[:50],
                reason=reason[:255],
                surface=surface[:30],
            )
        )

    async def ingest_batch(
        self,
        *,
        viewer_id: uuid.UUID | None,
        payload: IngestAnalyticsEventsRequest,
    ) -> IngestAnalyticsEventsOut:
        actor_rate_key = f"u:{viewer_id}" if viewer_id else f"s:{payload.session_id or 'anon'}"
        await rate_limiter.check(
            f"rl:analytics:ingest:{actor_rate_key}", limit=120, window_seconds=60
        )

        accepted = 0
        deduplicated = 0
        rejected = 0
        valid_views = 0
        rejected_reasons: list[str] = []
        affected_creators: set[uuid.UUID] = set()
        now = datetime.now(UTC)

        for item in payload.events:
            res_flag, creator_uuid, err_msg, counted_view = await self._process_single_item(
                viewer_id=viewer_id,
                batch_session_id=payload.session_id,
                item=item,
                now=now,
            )
            if res_flag == "ACCEPTED":
                accepted += 1
                if counted_view:
                    valid_views += 1
                if creator_uuid is not None:
                    affected_creators.add(creator_uuid)
            elif res_flag == "DEDUP":
                deduplicated += 1
            else:
                rejected += 1
                if err_msg:
                    rejected_reasons.append(err_msg)

        await self._session.commit()
        if affected_creators:
            await analytics_cache.invalidate_prefixes(
                *(f"analytics:creator:{cid}:" for cid in affected_creators),
                "analytics:admin:",
            )
        return IngestAnalyticsEventsOut(
            accepted=accepted,
            deduplicated=deduplicated,
            rejected=rejected,
            valid_views_counted=valid_views,
            rejected_reasons=rejected_reasons[:10],
        )

    async def _process_single_item(
        self,
        *,
        viewer_id: uuid.UUID | None,
        batch_session_id: str | None,
        item: AnalyticsEventItemIn,
        now: datetime,
    ) -> tuple[str, uuid.UUID | None, str | None, bool]:
        meta, meta_err = sanitize_metadata(item.metadata)
        if meta_err:
            self._record_error(
                actor_user_id=viewer_id,
                event_type=item.event_type,
                error_code="SENSITIVE_METADATA_REJECTED",
                reason=meta_err,
                surface=item.surface,
            )
            return "REJECTED", None, meta_err, False

        occurred_at = _as_utc(item.occurred_at)
        if occurred_at > now.replace(microsecond=0) and (occurred_at - now).total_seconds() > 300:
            msg = "occurred_at không thể vượt quá thời điểm hiện tại."
            self._record_error(
                actor_user_id=viewer_id,
                event_type=item.event_type,
                error_code="INVALID_TIMESTAMP",
                reason=msg,
                surface=item.surface,
            )
            return "REJECTED", None, msg, False

        resolved_creator_id: uuid.UUID | None = item.creator_id
        post_type: str | None = None

        if item.event_type in _CONTENT_EVENTS:
            if item.content_id is None:
                msg = f"{item.event_type} yêu cầu content_id hợp lệ."
                self._record_error(
                    actor_user_id=viewer_id,
                    event_type=item.event_type,
                    error_code="MISSING_CONTENT_ID",
                    reason=msg,
                    surface=item.surface,
                )
                return "REJECTED", None, msg, False
            post = (
                await self._session.execute(select(Post).where(Post.id == item.content_id))
            ).scalar_one_or_none()
            if post is None or (
                post.deleted_at is not None and item.event_type != "CONTENT_DELETED"
            ):
                msg = "Nội dung không tồn tại hoặc đã bị xóa."
                self._record_error(
                    actor_user_id=viewer_id,
                    event_type=item.event_type,
                    error_code="CONTENT_NOT_FOUND",
                    reason=msg,
                    surface=item.surface,
                )
                return "REJECTED", None, msg, False
            if item.creator_id is not None and item.creator_id != post.author_id:
                msg = "creator_id không khớp với tác giả sở hữu nội dung."
                self._record_error(
                    actor_user_id=viewer_id,
                    event_type=item.event_type,
                    error_code="CREATOR_MISMATCH",
                    reason=msg,
                    surface=item.surface,
                )
                return "REJECTED", None, msg, False
            resolved_creator_id = post.author_id
            post_type = post.post_type
        else:
            if item.creator_id is None:
                msg = f"{item.event_type} yêu cầu creator_id hợp lệ."
                self._record_error(
                    actor_user_id=viewer_id,
                    event_type=item.event_type,
                    error_code="MISSING_CREATOR_ID",
                    reason=msg,
                    surface=item.surface,
                )
                return "REJECTED", None, msg, False
            target_user = (
                await self._session.execute(
                    select(User.id).where(User.id == item.creator_id, User.deleted_at.is_(None))
                )
            ).scalar_one_or_none()
            if target_user is None:
                msg = "Tài khoản creator không tồn tại."
                self._record_error(
                    actor_user_id=viewer_id,
                    event_type=item.event_type,
                    error_code="CREATOR_NOT_FOUND",
                    reason=msg,
                    surface=item.surface,
                )
                return "REJECTED", None, msg, False

        completion_rate = (
            item.completion_rate
            if item.completion_rate is not None
            else (
                round(min(2.0, item.watch_duration_ms / item.video_duration_ms), 4)
                if item.video_duration_ms and item.video_duration_ms > 0
                else 0.0
            )
        )
        is_valid = compute_is_valid_view(
            event_type=item.event_type,
            post_type=post_type,
            watch_duration_ms=item.watch_duration_ms,
            completion_rate=completion_rate,
            metadata=meta,
        )

        sess = sanitize_session_id(item.session_id or batch_session_id, viewer_id)
        actor_key = str(viewer_id) if viewer_id is not None else sess
        dedup_key = item.dedup_key.strip()[:128] if item.dedup_key else None
        if dedup_key is None and item.event_type in (
            "CONTENT_IMPRESSION",
            "CONTENT_VIEW",
            "PROFILE_VISIT",
        ):
            bucket_5m = int(occurred_at.timestamp()) // 300
            target_part = str(item.content_id or resolved_creator_id or "none")
            tier_suffix = (
                f":{'valid' if is_valid else 'bounce'}" if item.event_type == "CONTENT_VIEW" else ""
            )
            raw_key = f"{item.event_type}{tier_suffix}:{actor_key}:{target_part}:{bucket_5m}"
            dedup_key = f"auto_{hashlib.sha256(raw_key.encode('utf-8')).hexdigest()[:40]}"

        if dedup_key is not None:
            exists = (
                await self._session.execute(
                    select(AnalyticsEvent.id).where(AnalyticsEvent.dedup_key == dedup_key)
                )
            ).scalar_one_or_none()
            if exists is not None:
                return "DEDUP", None, None, False

        try:
            async with self._session.begin_nested():
                self._session.add(
                    AnalyticsEvent(
                        id=generate_uuid7(),
                        event_type=item.event_type,
                        user_id=viewer_id,
                        content_id=item.content_id,
                        creator_id=resolved_creator_id,
                        session_id=sess,
                        surface=item.surface,
                        dedup_key=dedup_key,
                        watch_duration_ms=item.watch_duration_ms,
                        video_duration_ms=item.video_duration_ms,
                        completion_rate=completion_rate,
                        is_valid_view=is_valid,
                        metadata_json=meta,
                        occurred_at=occurred_at,
                    )
                )
                await self._session.flush()
        except IntegrityError:
            return "DEDUP", None, None, False

        return "ACCEPTED", resolved_creator_id, None, is_valid

    async def record_internal_event(
        self,
        *,
        event_type: str,
        user_id: uuid.UUID | None,
        creator_id: uuid.UUID | None,
        content_id: uuid.UUID | None = None,
        surface: str = "FEED",
        watch_duration_ms: int = 0,
        video_duration_ms: int | None = None,
        completion_rate: float = 0.0,
        is_valid_view: bool = False,
        dedup_key: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Ghi nhận sự kiện backend nội bộ an toàn (đã verify quyền trước khi gọi)."""
        if dedup_key is not None:
            existing = (
                await self._session.execute(
                    select(AnalyticsEvent.id).where(AnalyticsEvent.dedup_key == dedup_key[:128])
                )
            ).scalar_one_or_none()
            if existing is not None:
                return
        clean_meta, _ = sanitize_metadata(metadata)
        self._session.add(
            AnalyticsEvent(
                id=generate_uuid7(),
                event_type=event_type[:40],
                user_id=user_id,
                content_id=content_id,
                creator_id=creator_id,
                session_id=sanitize_session_id(None, user_id),
                surface=surface[:30],
                dedup_key=dedup_key[:128] if dedup_key else None,
                watch_duration_ms=max(0, watch_duration_ms),
                video_duration_ms=video_duration_ms,
                completion_rate=max(0.0, min(2.0, completion_rate)),
                is_valid_view=is_valid_view,
                metadata_json=clean_meta,
                occurred_at=datetime.now(UTC),
            )
        )
