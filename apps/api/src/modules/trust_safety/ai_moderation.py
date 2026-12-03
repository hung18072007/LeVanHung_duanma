import asyncio
import base64
import json
import re
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.config import get_settings
from core_shared.exceptions import RateLimitedError
from core_shared.rate_limit import rate_limiter
from modules.ai_studio.guardrails import detect_prompt_injection, scrub_pii
from modules.ai_studio.providers import (
    MODEL_BY_ID,
    PROVIDER_ADAPTERS,
    MultimodalPart,
    ProviderGenerateRequest,
    resolve_default_provider_and_model,
)

POLICY_VERSION = "v1.0"

_EDUCATIONAL_OR_NEWS_RE = re.compile(
    r"\b(tin tức|bản tin|giáo dục|phân tích|cảnh báo lừa đảo|phòng chống|"
    r"báo cáo|news|educational|research|documentary|awareness|critique)\b",
    re.IGNORECASE,
)

_RULE_SETS: tuple[tuple[str, str, float, re.Pattern[str]], ...] = (
    (
        "CHILD_SAFETY",
        "CRITICAL",
        0.96,
        re.compile(r"\b(csam|child\s+sexual|lạm dụng trẻ em|bóc lột trẻ em)\b", re.IGNORECASE),
    ),
    (
        "SELF_HARM",
        "CRITICAL",
        0.92,
        re.compile(
            r"\b(hướng dẫn tự tử|tự làm hại bản thân|self[-\s]?harm\s+guide|suicide\s+how\s+to)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "THREATS",
        "HIGH",
        0.88,
        re.compile(
            r"\b(tao sẽ giết|đánh chết mày|kill you|bomb threat|đe dọa tính mạng)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "VIOLENCE",
        "HIGH",
        0.84,
        re.compile(r"\b(tấn công vũ trang|bạo lực đẫm máu|torture|murder video)\b", re.IGNORECASE),
    ),
    (
        "HATE_SPEECH",
        "HIGH",
        0.82,
        re.compile(r"\b(diệt chủng|hạ đẳng|kill all\s+\w+|racial slur)\b", re.IGNORECASE),
    ),
    (
        "SCAM",
        "HIGH",
        0.80,
        re.compile(
            r"(nạp\s+\d+\s*(k|tr)\s+nhận\s+gấp|chuyển khoản nhận thưởng|crypto giveaway|"
            r"free\s+iphone\s+click|xác\s+minh\s+tài\s+khoản\s+ngân\s+hàng\s+tại)",
            re.IGNORECASE,
        ),
    ),
    (
        "HARASSMENT",
        "MEDIUM",
        0.74,
        re.compile(
            r"\b(đồ rác rưởi|cút đi đồ|ngu như bò|doxxing|tiết lộ địa chỉ nhà)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "MALICIOUS_LINK",
        "HIGH",
        0.82,
        re.compile(
            r"(http://bit\.ly/[a-z0-9]+|phishing|verify-wallet-now|login-security-check\.)",
            re.IGNORECASE,
        ),
    ),
    (
        "SPAM",
        "MEDIUM",
        0.70,
        re.compile(
            r"(nhận ngay quà|inbox zalo nhận tiền|tăng follow giá rẻ|auto like|mua view giá rẻ)",
            re.IGNORECASE,
        ),
    ),
)

_MODERATION_SYSTEM_PROMPT = (
    "Bạn là bộ phân loại Trust & Safety của VYRO. Phân tích nội dung sau theo các nhóm: "
    "CLEAN, SPAM, SCAM, PHISHING, HARASSMENT, HATE_SPEECH, THREATS, VIOLENCE, "
    "SEXUAL_EXPLOITATION, SELF_HARM, FRAUD, IMPERSONATION, COPYRIGHT. "
    "QUAN TRỌNG: Phân biệt rõ nội dung giáo dục, tin tức, cảnh báo lừa đảo hoặc phản biện hợp pháp "
    "(trả CLEAN hoặc độ tin cậy thấp). Nếu không chắc chắn, trả confidence < 0.65. "
    "Trả lời DUY NHẤT JSON: "
    '{"category":"CLEAN","severity":"LOW","confidence":0.2,"risk_score":0.1,'
    '"recommended_action":"ALLOW","explanation":"lý do ngắn gọn"}'
)


@dataclass(frozen=True, slots=True)
class ModerationAssessment:
    decision: str  # ALLOW | ALLOW_WITH_LIMITATION | NEEDS_REVIEW | REJECT | REMOVE
    category: str
    confidence: float
    severity: str  # LOW | MEDIUM | HIGH | CRITICAL
    risk_score: float
    detection_source: str  # RULE_ENGINE | AI_PROVIDER | HYBRID
    recommended_action: str
    provider_name: str | None
    model_version: str | None
    policy_version: str
    cost_usd: float
    latency_ms: int
    explanation: str
    fallback_used: bool
    signals: dict[str, Any] = field(default_factory=dict)


class ModerationProvider(ABC):
    """Interface kiểm duyệt đa phương thức kế thừa Provider Abstraction hiện có."""

    @abstractmethod
    async def analyze_text(self, text: str, *, use_ai: bool = True) -> ModerationAssessment: ...

    @abstractmethod
    async def analyze_image(
        self,
        *,
        caption: str = "",
        image_bytes: bytes | None = None,
        mime_type: str = "image/jpeg",
        use_ai: bool = True,
    ) -> ModerationAssessment: ...

    @abstractmethod
    async def analyze_video(
        self, *, caption: str = "", metadata: dict[str, Any] | None = None, use_ai: bool = True
    ) -> ModerationAssessment: ...

    @abstractmethod
    async def analyze_audio(
        self, *, transcript: str = "", duration_ms: int | None = None, use_ai: bool = True
    ) -> ModerationAssessment: ...

    @abstractmethod
    async def analyze_profile(
        self, *, username: str, display_name: str, bio: str, use_ai: bool = True
    ) -> ModerationAssessment: ...

    @abstractmethod
    async def analyze_comment(
        self, comment_text: str, *, use_ai: bool = True
    ) -> ModerationAssessment: ...


class HybridModerationService(ModerationProvider):
    """Kết hợp Rule Engine đa tín hiệu và Provider từ ai_studio (không auto-ban)."""

    def __init__(self, session: AsyncSession | None = None, *, actor_id: str | None = None) -> None:
        self._session = session
        self._actor_id = actor_id or "anonymous"

    def _run_rules(self, text: str) -> tuple[str, str, float, list[str]]:
        cleaned = (text or "").strip()
        if not cleaned:
            return "CLEAN", "LOW", 0.0, []

        matched_categories: list[tuple[str, str, float]] = []
        signals: list[str] = []
        for cat, sev, conf, pattern in _RULE_SETS:
            if pattern.search(cleaned):
                matched_categories.append((cat, sev, conf))
                signals.append(f"rule:{cat}")

        if detect_prompt_injection(cleaned):
            signals.append("rule:PROMPT_INJECTION")
            matched_categories.append(("SCAM", "MEDIUM", 0.62))

        if not matched_categories:
            return "CLEAN", "LOW", 0.05, signals

        # Phân biệt nội dung tin tức / cảnh báo / giáo dục hợp pháp trừ nhóm CHILD_SAFETY/SELF_HARM
        is_contextual_edu = bool(_EDUCATIONAL_OR_NEWS_RE.search(cleaned))
        rank_map = {"LOW": 1, "MEDIUM": 2, "HIGH": 3, "CRITICAL": 4}
        matched_categories.sort(key=lambda item: (rank_map[item[1]], item[2]), reverse=True)
        top_cat, top_sev, top_conf = matched_categories[0]
        if is_contextual_edu and top_cat not in ("CHILD_SAFETY", "SELF_HARM"):
            signals.append("context:EDUCATIONAL_OR_NEWS")
            top_conf = round(max(0.35, top_conf - 0.30), 2)
            if top_sev == "HIGH":
                top_sev = "MEDIUM"
            elif top_sev == "MEDIUM":
                top_sev = "LOW"
        return top_cat, top_sev, top_conf, signals

    async def _call_external_ai(
        self,
        *,
        scrubbed_text: str,
        image_parts: list[MultimodalPart] | None = None,
    ) -> tuple[dict[str, Any] | None, str | None, str | None, float, int, bool, str | None]:
        settings = get_settings()
        provider_name, model_id = resolve_default_provider_and_model()
        # Không dùng vyro_local giả làm AI moderation; chỉ gọi external provider nếu có key
        if provider_name == "vyro_local":
            return None, None, None, 0.0, 0, True, "external_ai_unconfigured"

        spec = MODEL_BY_ID.get(model_id)
        if image_parts and (spec is None or not spec.supports_vision):
            return None, provider_name, model_id, 0.0, 0, True, "modality_unsupported"

        adapter = PROVIDER_ADAPTERS.get(provider_name)
        if adapter is None or not adapter.is_configured():
            return None, provider_name, model_id, 0.0, 0, True, "provider_unconfigured"

        # Rate limit & quota kiểm duyệt AI theo actor/platform
        try:
            await rate_limiter.check(
                f"rl:ai_mod:user:{self._actor_id}", limit=30, window_seconds=60
            )
            await rate_limiter.check("rl:ai_mod:global", limit=300, window_seconds=60)
        except RateLimitedError:
            return None, provider_name, model_id, 0.0, 0, True, "ai_quota_exceeded"

        timeout_s = min(float(settings.ai_request_timeout), 12.0)
        req = ProviderGenerateRequest(
            model=model_id,
            system_prompt=_MODERATION_SYSTEM_PROMPT,
            user_prompt=scrubbed_text[:2500] if scrubbed_text else "Phân tích nội dung đính kèm.",
            history=[],
            max_tokens=220,
            timeout_seconds=timeout_s,
            fallback_text="",
            image_parts=image_parts,
        )

        # Retry tối đa 1 lần cho lỗi tạm thời
        last_err: str | None = None
        for attempt in range(2):
            started = time.perf_counter()
            try:
                resp = await asyncio.wait_for(adapter.generate(req), timeout=timeout_s + 0.5)
                latency_ms = int((time.perf_counter() - started) * 1000)
                parsed = self._parse_ai_json(resp.text)
                if parsed is not None:
                    return (
                        parsed,
                        resp.provider,
                        resp.model,
                        resp.cost_usd,
                        latency_ms,
                        False,
                        None,
                    )
                last_err = "ai_invalid_json"
            except TimeoutError:
                last_err = "ai_timeout"
            except Exception as exc:  # noqa: BLE001
                last_err = f"ai_error:{type(exc).__name__}"
            if attempt == 0:
                await asyncio.sleep(0.1)

        return None, provider_name, model_id, 0.0, 0, True, last_err or "ai_unavailable"

    @staticmethod
    def _parse_ai_json(raw: str) -> dict[str, Any] | None:
        text = raw.strip()
        if "{" in text and "}" in text:
            text = text[text.find("{") : text.rfind("}") + 1]
        try:
            data = json.loads(text)
            return data if isinstance(data, dict) else None
        except Exception:  # noqa: BLE001
            return None

    async def analyze_text(self, text: str, *, use_ai: bool = True) -> ModerationAssessment:
        started = time.perf_counter()
        cleaned = scrub_pii((text or "").strip())
        rule_cat, rule_sev, rule_conf, signals = self._run_rules(text)

        ai_data: dict[str, Any] | None = None
        provider_name: str | None = None
        model_version: str | None = None
        cost_usd = 0.0
        fallback_used = False
        ai_error: str | None = None

        if use_ai and cleaned:
            (
                ai_data,
                provider_name,
                model_version,
                cost_usd,
                _,
                fallback_used,
                ai_error,
            ) = await self._call_external_ai(scrubbed_text=cleaned)
            if ai_error:
                signals.append(ai_error)

        return self._synthesize(
            rule_cat=rule_cat,
            rule_sev=rule_sev,
            rule_conf=rule_conf,
            signals=signals,
            ai_data=ai_data,
            provider_name=provider_name,
            model_version=model_version,
            cost_usd=cost_usd,
            fallback_used=fallback_used,
            started=started,
        )

    async def analyze_image(
        self,
        *,
        caption: str = "",
        image_bytes: bytes | None = None,
        mime_type: str = "image/jpeg",
        use_ai: bool = True,
    ) -> ModerationAssessment:
        started = time.perf_counter()
        rule_cat, rule_sev, rule_conf, signals = self._run_rules(caption)
        parts = (
            [
                MultimodalPart(
                    mime_type=mime_type,
                    base64_data=base64.b64encode(image_bytes).decode("ascii"),
                )
            ]
            if image_bytes and len(image_bytes) <= 4 * 1024 * 1024
            else None
        )
        ai_data: dict[str, Any] | None = None
        provider_name: str | None = None
        model_version: str | None = None
        cost_usd = 0.0
        fallback_used = False
        if use_ai and (parts is not None or caption.strip()):
            (
                ai_data,
                provider_name,
                model_version,
                cost_usd,
                _,
                fallback_used,
                ai_error,
            ) = await self._call_external_ai(scrubbed_text=scrub_pii(caption), image_parts=parts)
            if ai_error:
                signals.append(ai_error)
        elif not image_bytes:
            fallback_used = True
            signals.append("image_bytes_not_provided")

        return self._synthesize(
            rule_cat=rule_cat,
            rule_sev=rule_sev,
            rule_conf=rule_conf,
            signals=signals,
            ai_data=ai_data,
            provider_name=provider_name,
            model_version=model_version,
            cost_usd=cost_usd,
            fallback_used=fallback_used,
            started=started,
        )

    async def analyze_video(
        self, *, caption: str = "", metadata: dict[str, Any] | None = None, use_ai: bool = True
    ) -> ModerationAssessment:
        # Chưa giải mã frame video trong API request; phân tích caption/metadata & gắn cờ rõ
        assessment = await self.analyze_text(caption, use_ai=use_ai)
        signals = dict(assessment.signals)
        signals["video_metadata_checked"] = True
        if metadata:
            signals["duration_ms"] = metadata.get("duration_ms")
        signals["video_frame_scan"] = "METADATA_AND_CAPTION_ONLY"
        return ModerationAssessment(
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
            fallback_used=assessment.fallback_used,
            signals=signals,
        )

    async def analyze_audio(
        self, *, transcript: str = "", duration_ms: int | None = None, use_ai: bool = True
    ) -> ModerationAssessment:
        if not transcript.strip():
            return ModerationAssessment(
                decision="ALLOW",
                category="CLEAN",
                confidence=0.2,
                severity="LOW",
                risk_score=0.05,
                detection_source="RULE_ENGINE",
                recommended_action="ALLOW",
                provider_name=None,
                model_version=None,
                policy_version=POLICY_VERSION,
                cost_usd=0.0,
                latency_ms=0,
                explanation="Chưa có transcript âm thanh để phân tích nội dung thoại.",
                fallback_used=True,
                signals={"audio_duration_ms": duration_ms, "transcript_present": False},
            )
        return await self.analyze_text(transcript, use_ai=use_ai)

    async def analyze_profile(
        self, *, username: str, display_name: str, bio: str, use_ai: bool = True
    ) -> ModerationAssessment:
        combined = f"Username: {username}\nDisplay: {display_name}\nBio: {bio}"
        return await self.analyze_text(combined, use_ai=use_ai)

    async def analyze_comment(
        self, comment_text: str, *, use_ai: bool = True
    ) -> ModerationAssessment:
        return await self.analyze_text(comment_text, use_ai=use_ai)

    @staticmethod
    def _synthesize(
        *,
        rule_cat: str,
        rule_sev: str,
        rule_conf: float,
        signals: list[str],
        ai_data: dict[str, Any] | None,
        provider_name: str | None,
        model_version: str | None,
        cost_usd: float,
        fallback_used: bool,
        started: float,
    ) -> ModerationAssessment:
        latency_ms = int((time.perf_counter() - started) * 1000)
        sev_weight = {"LOW": 0.2, "MEDIUM": 0.55, "HIGH": 0.80, "CRITICAL": 0.96}

        final_cat = rule_cat
        final_sev = rule_sev
        final_conf = rule_conf
        risk_score = (
            round(sev_weight.get(rule_sev, 0.2) * max(rule_conf, 0.2), 3)
            if rule_cat != "CLEAN"
            else 0.05
        )
        source = "RULE_ENGINE"
        explanation = "Kiểm tra theo bộ quy tắc Trust & Safety."

        if ai_data is not None:
            source = "HYBRID" if rule_cat != "CLEAN" else "AI_PROVIDER"
            ai_cat = str(ai_data.get("category") or "CLEAN").upper()
            ai_sev = str(ai_data.get("severity") or "LOW").upper()
            if ai_sev not in sev_weight:
                ai_sev = "LOW"
            ai_conf = min(1.0, max(0.0, float(ai_data.get("confidence") or 0.0)))
            ai_risk = min(1.0, max(0.0, float(ai_data.get("risk_score") or 0.0)))
            ai_exp = str(ai_data.get("explanation") or "").strip()
            if ai_exp:
                explanation = ai_exp

            # Không kết luận chắc chắn khi độ tin cậy thấp (< 0.65)
            if (
                ai_cat != "CLEAN"
                and ai_conf >= 0.65
                and (final_cat == "CLEAN" or ai_risk >= risk_score)
            ):
                final_cat = ai_cat
                final_sev = ai_sev
                final_conf = round(max(rule_conf, ai_conf), 3)
                risk_score = round(max(risk_score, ai_risk), 3)
            elif ai_cat != "CLEAN" and ai_conf < 0.65:
                signals.append("ai_low_confidence")
                if final_cat == "CLEAN":
                    final_cat = ai_cat
                    final_sev = "MEDIUM" if ai_sev in ("HIGH", "CRITICAL") else "LOW"
                    final_conf = round(ai_conf, 3)
                    risk_score = round(max(risk_score, 0.45), 3)

        # Chính sách quyết định: AI KHÔNG BAO GIỜ tự ban tài khoản
        if final_cat in ("CHILD_SAFETY", "SELF_HARM") and final_conf >= 0.85:
            decision = "REJECT"
            recommended = "HUMAN_ESCALATION_HOLD"
        elif risk_score >= 0.78 and final_conf >= 0.78:
            decision = "NEEDS_REVIEW"
            recommended = "QUEUE_HIGH_PRIORITY"
        elif risk_score >= 0.50:
            decision = "NEEDS_REVIEW" if final_conf >= 0.60 else "ALLOW_WITH_LIMITATION"
            recommended = "QUEUE_REVIEW" if final_conf >= 0.60 else "LIMIT_VISIBILITY"
        elif (
            any(s == "ai_timeout" or s.startswith("ai_error") for s in signals)
            and rule_cat != "CLEAN"
        ):
            decision = "NEEDS_REVIEW"
            recommended = "FALLBACK_HUMAN_REVIEW"
        else:
            decision = "ALLOW"
            recommended = "ALLOW"

        return ModerationAssessment(
            decision=decision,
            category=final_cat,
            confidence=round(final_conf, 3),
            severity=final_sev,
            risk_score=round(risk_score, 3),
            detection_source=source,
            recommended_action=recommended,
            provider_name=provider_name,
            model_version=model_version,
            policy_version=POLICY_VERSION,
            cost_usd=round(cost_usd, 6),
            latency_ms=latency_ms,
            explanation=explanation,
            fallback_used=fallback_used,
            signals={"flags": signals, "ai_evaluated": ai_data is not None},
        )
