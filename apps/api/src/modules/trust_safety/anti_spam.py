import hashlib
import re
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.database import generate_uuid7
from core_shared.rate_limit import rate_limiter
from modules.trust_safety.models import SpamEvent

_URL_RE = re.compile(r"https?://\S+", re.IGNORECASE)
_HASHTAG_RE = re.compile(r"#[\w\u00C0-\u1EF9]+", re.UNICODE)


@dataclass(frozen=True, slots=True)
class AntiSpamEvaluation:
    is_spammy: bool
    risk_score: float
    severity: str
    action_taken: str
    event_types: list[str]
    challenge_required: bool = False


class AntiSpamService:
    """Phát hiện hành vi spam & lạm dụng đa tín hiệu (không khóa vĩnh viễn từ 1 tín hiệu đơn lẻ)."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def check_content_signals(
        self,
        *,
        user_id: uuid.UUID,
        text: str,
        content_kind: str = "POST",
        ip_address: str | None = None,
    ) -> AntiSpamEvaluation:
        cleaned = " ".join((text or "").lower().split())
        event_types: list[str] = []
        signals: dict[str, object] = {"content_kind": content_kind}
        risk = 0.0

        # 1. Hashtag spam
        hashtags = _HASHTAG_RE.findall(text or "")
        if len(hashtags) > 10:
            event_types.append("HASHTAG_SPAM")
            risk += 0.35
            signals["hashtag_count"] = len(hashtags)

        # 2. Link spam / lặp quảng cáo
        urls = _URL_RE.findall(text or "")
        if len(urls) >= 3:
            event_types.append("LINK_SPAM")
            risk += 0.35
            signals["url_count"] = len(urls)

        # 3. Duplicate content fingerprint qua sliding window Redis/memory
        if len(cleaned) >= 16:
            digest = hashlib.sha256(cleaned.encode("utf-8")).hexdigest()[:24]
            try:
                await rate_limiter.check(
                    f"spam:dup:{user_id}:{digest}",
                    limit=2,
                    window_seconds=300,
                )
            except Exception:
                event_types.append("DUPLICATE_CONTENT")
                risk += 0.40
                signals["duplicate_hash"] = digest

        if not event_types:
            return AntiSpamEvaluation(
                is_spammy=False,
                risk_score=0.05,
                severity="LOW",
                action_taken="LOGGED",
                event_types=[],
            )

        # Kiểm tra lịch sử gần đây (đa tín hiệu trong 1 giờ qua)
        since = datetime.now(UTC) - timedelta(hours=1)
        prior_count = int(
            (
                await self._session.execute(
                    select(func.count(SpamEvent.id)).where(
                        SpamEvent.user_id == user_id, SpamEvent.created_at >= since
                    )
                )
            ).scalar_one()
        )
        risk = min(1.0, round(risk + min(0.30, prior_count * 0.10), 3))
        severity = "HIGH" if risk >= 0.70 else ("MEDIUM" if risk >= 0.40 else "LOW")
        action = (
            "HUMAN_REVIEW"
            if prior_count >= 3 and risk >= 0.65
            else ("COOLDOWN" if risk >= 0.50 else "LOGGED")
        )

        for et in event_types:
            self._session.add(
                SpamEvent(
                    id=generate_uuid7(),
                    user_id=user_id,
                    ip_address=ip_address,
                    event_type=et,
                    severity=severity,
                    risk_score=risk,
                    action_taken=action,
                    signals_json={**signals, "prior_events_1h": prior_count},
                )
            )
        await self._session.flush()

        return AntiSpamEvaluation(
            is_spammy=risk >= 0.65,
            risk_score=risk,
            severity=severity,
            action_taken=action,
            event_types=event_types,
            challenge_required=prior_count >= 3 and risk >= 0.70,
        )

    async def record_velocity_event(
        self,
        *,
        user_id: uuid.UUID | None,
        event_type: str,
        ip_address: str | None = None,
        signals: dict[str, object] | None = None,
    ) -> SpamEvent:
        since = datetime.now(UTC) - timedelta(minutes=30)
        prior = 0
        if user_id is not None:
            prior = int(
                (
                    await self._session.execute(
                        select(func.count(SpamEvent.id)).where(
                            SpamEvent.user_id == user_id,
                            SpamEvent.event_type == event_type,
                            SpamEvent.created_at >= since,
                        )
                    )
                ).scalar_one()
            )
        risk = min(1.0, round(0.35 + prior * 0.15, 3))
        severity = "HIGH" if risk >= 0.70 else ("MEDIUM" if risk >= 0.45 else "LOW")
        action = "TEMP_RESTRICTED" if prior >= 4 else ("RATE_LIMITED" if prior >= 1 else "LOGGED")
        ev = SpamEvent(
            id=generate_uuid7(),
            user_id=user_id,
            ip_address=ip_address,
            event_type=event_type,
            severity=severity,
            risk_score=risk,
            action_taken=action,
            signals_json={**(signals or {}), "prior_30m": prior},
        )
        self._session.add(ev)
        await self._session.commit()
        return ev
