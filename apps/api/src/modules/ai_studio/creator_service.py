import json
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.database import generate_uuid7
from modules.ai_studio.guardrails import scrub_pii
from modules.ai_studio.llm_gateway import LLMResult, llm_gateway
from modules.ai_studio.models import AIContentCalendar, AIUsageLog
from modules.ai_studio.prompts import resolve_system_prompt


class CreatorAssistantService:
    """7 công cụ Creator Studio (Ideas, Script, Caption, Hashtags, Calendar, Rewrite, Video)."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def _run_creator_llm(
        self,
        *,
        user_id: uuid.UUID,
        tool_name: str,
        user_prompt: str,
        fallback_payload: dict[str, Any],
        requested_model: str | None,
    ) -> tuple[dict[str, Any], LLMResult]:
        sys_prompt, _ = await resolve_system_prompt(self._session, "creator_assistant")
        fallback_json = json.dumps(fallback_payload, ensure_ascii=False)
        res = await llm_gateway.generate(
            system_prompt=f"{sys_prompt}\nLuôn trả về JSON hợp lệ theo schema được yêu cầu.",
            user_prompt=scrub_pii(user_prompt),
            fallback_text=fallback_json,
            requested_model=requested_model,
        )
        parsed = fallback_payload
        if res.provider != "vyro_local":
            cleaned = (
                res.text.strip()
                .removeprefix("```json")
                .removeprefix("```")
                .removesuffix("```")
                .strip()
            )
            try:
                candidate = json.loads(cleaned)
                if isinstance(candidate, dict):
                    parsed = candidate
            except Exception:
                parsed = {**fallback_payload, "ai_notes": res.text}

        self._session.add(
            AIUsageLog(
                id=generate_uuid7(),
                user_id=user_id,
                request_id=str(uuid.uuid4()),
                agent_name=tool_name,
                provider=res.provider,
                model=res.model,
                tokens_in=res.tokens_in,
                tokens_out=res.tokens_out,
                estimated_cost_usd=res.cost_usd,
                latency_ms=res.latency_ms,
                status="SUCCESS",
            )
        )
        await self._session.commit()
        return parsed, res

    async def generate_ideas(
        self,
        *,
        user_id: uuid.UUID,
        topic: str,
        platform: str,
        count: int,
        model: str | None = None,
    ) -> dict[str, Any]:
        ideas = [
            {
                "index": i + 1,
                "title": f"{topic} — Góc nhìn #{i + 1}",
                "hook": f"3 giây đầu: Đừng bỏ qua sự thật về {topic} nếu bạn đang bắt đầu!",
                "angle": [
                    "Hậu trường thực tế",
                    "So sánh trước/sau",
                    "Sai lầm phổ biến",
                    "Checklist 3 bước",
                    "Mini story",
                ][i % 5],
                "audience": "Người mới quan tâm và creator muốn tối ưu quy trình",
                "duration_sec": 35 + (i % 3) * 10,
                "execution": (
                    "Quay khung 9:16 cận cảnh, lồng chữ nhấn mạnh điểm chính ở nhịp thứ 2."
                ),
                "cta": "Lưu lại và bình luận điều bạn muốn xem ở phần tiếp theo.",
            }
            for i in range(count)
        ]
        fallback = {
            "platform": platform,
            "topic": topic,
            "disclaimer": "Gợi ý sáng tạo tham khảo, không cam kết chắc chắn viral.",
            "ideas": ideas,
        }
        data, res = await self._run_creator_llm(
            user_id=user_id,
            tool_name="creator_ideas",
            user_prompt=(
                f"Đề xuất {count} ý tưởng video cho nền tảng {platform} về chủ đề '{topic}'. "
                "Trả JSON keys: platform, topic, disclaimer, ideas "
                "(mỗi item có title, hook, angle, audience, duration_sec, execution, cta)."
            ),
            fallback_payload=fallback,
            requested_model=model,
        )
        return {"result": data, "provider": res.provider, "model": res.model}

    async def generate_script(
        self,
        *,
        user_id: uuid.UUID,
        topic: str,
        industry: str,
        audience: str,
        duration_sec: int,
        style: str,
        goal: str,
        language: str,
        model: str | None = None,
    ) -> dict[str, Any]:
        scene_dur = max(5, duration_sec // 3)
        fallback = {
            "topic": topic,
            "industry": industry,
            "audience": audience,
            "duration_sec": duration_sec,
            "style": style,
            "language": language,
            "hook": f"[0-3s] Nếu bạn làm {industry}, đừng bỏ qua mẹo {topic} này!",
            "opening": f"Mở đầu trực diện vấn đề mà {audience} hay gặp khi tiếp cận {topic}.",
            "main_content": (
                f"Triển khai 3 điểm cốt lõi phục vụ mục tiêu: {goal} theo phong cách {style}."
            ),
            "scenes": [
                {
                    "scene": 1,
                    "duration_sec": 4,
                    "visual": "Cận mặt + B-roll nhanh 2 khung hình",
                    "voice_over": f"Vì sao {topic} khiến nhiều người mất thời gian?",
                    "on_screen_text": f"3 lỗi về {topic}",
                },
                {
                    "scene": 2,
                    "duration_sec": scene_dur,
                    "visual": "Quay thao tác thực tế hoặc màn hình minh họa",
                    "voice_over": "Bước 1 xác định trọng tâm, bước 2 giữ nhịp cắt 2-3 giây.",
                    "on_screen_text": "Cách làm gọn hơn",
                },
                {
                    "scene": 3,
                    "duration_sec": max(5, duration_sec - scene_dur - 4),
                    "visual": "Kết quả sau chỉnh sửa + biểu cảm tự nhiên",
                    "voice_over": "Thử áp dụng ngay trong video tiếp theo của bạn.",
                    "on_screen_text": "Lưu lại ngay",
                },
            ],
            "voice_over": f"Kịch bản giọng đọc {duration_sec}s về {topic} cho {audience}.",
            "on_screen_text": [topic, "Điểm nhấn chính", "Lưu & Thử ngay"],
            "suggested_visual": (
                "Khung dọc 9:16, ánh sáng tự nhiên, chuyển cảnh fade giữa phân đoạn."
            ),
            "cta": "Theo dõi kênh để nhận thêm mẫu kịch bản mỗi tuần.",
            "caption": f"{topic} gói gọn trong {duration_sec}s ✨ Bạn áp dụng bước nào trước?",
        }
        data, res = await self._run_creator_llm(
            user_id=user_id,
            tool_name="creator_script",
            user_prompt=(
                f"Viết kịch bản video {duration_sec}s chủ đề '{topic}', ngành '{industry}', "
                f"đối tượng '{audience}', phong cách '{style}', mục tiêu '{goal}', "
                f"ngôn ngữ '{language}'. Trả JSON keys: hook, opening, main_content, "
                "scenes (list), voice_over, on_screen_text, suggested_visual, cta, caption."
            ),
            fallback_payload=fallback,
            requested_model=model,
        )
        return {"result": data, "provider": res.provider, "model": res.model}

    async def generate_captions(
        self,
        *,
        user_id: uuid.UUID,
        topic: str,
        caption_type: str,
        tone: str,
        model: str | None = None,
    ) -> dict[str, Any]:
        fallback = {
            "topic": topic,
            "caption_type": caption_type,
            "tone": tone,
            "variants": {
                "short": f"{topic} — gọn, đúng trọng tâm ✨",
                "long": (
                    f"Hành trình khám phá {topic}: những chi tiết nhỏ tạo khác biệt lớn "
                    "cho nội dung của bạn."
                ),
                "storytelling": (
                    f"Hôm nay mình thử làm lại {topic} theo cách mới và rút ra bài học..."
                ),
                "promotional": (
                    f"Khám phá giải pháp xoay quanh {topic} ngay hôm nay — đừng quên lưu bài!"
                ),
                "educational": (
                    f"3 điều bạn cần biết về {topic}: (1) Chuẩn bị, (2) Thực hành, (3) Tối ưu."
                ),
                "funny": f"Khi bạn định làm {topic} trong 5 phút nhưng mất cả buổi tối 😅",
                "emotional": f"Mỗi khung hình về {topic} đều giữ một kỷ niệm rất riêng.",
            },
        }
        data, res = await self._run_creator_llm(
            user_id=user_id,
            tool_name="creator_caption",
            user_prompt=(
                f"Viết caption loại '{caption_type}' giọng điệu '{tone}' cho nội dung: '{topic}'. "
                "Trả JSON với variants gồm short, long, storytelling, promotional, "
                "educational, funny, emotional."
            ),
            fallback_payload=fallback,
            requested_model=model,
        )
        return {"result": data, "provider": res.provider, "model": res.model}

    async def generate_hashtags(
        self,
        *,
        user_id: uuid.UUID,
        topic: str,
        industry: str,
        audience: str,
        platform: str,
        model: str | None = None,
    ) -> dict[str, Any]:
        slug = "".join(ch for ch in topic.lower() if ch.isalnum())[:18] or "sangtao"
        ind_slug = "".join(ch for ch in industry.lower() if ch.isalnum())[:16] or "creator"
        fallback = {
            "platform": platform,
            "disclaimer": (
                "Hashtag giúp phân loại chủ đề nội dung, không đảm bảo tăng reach cố định."
            ),
            "groups": {
                "broad": ["#xuhuong", "#sangtaonoidung", "#vyrosocial"],
                "niche": [f"#{ind_slug}vn", f"#{slug}tips", "#hoclamvideo"],
                "topic": [f"#{slug}", f"#{slug}2026", "#kinhnghiemthucte"],
                "brand": ["#vyrostudio", "#vyrocreator"],
            },
        }
        data, res = await self._run_creator_llm(
            user_id=user_id,
            tool_name="creator_hashtags",
            user_prompt=(
                f"Tạo hashtag cho nền tảng {platform}, chủ đề '{topic}', ngành '{industry}', "
                f"đối tượng '{audience}'. Trả JSON với disclaimer và groups: broad, niche, "
                "topic, brand."
            ),
            fallback_payload=fallback,
            requested_model=model,
        )
        return {"result": data, "provider": res.provider, "model": res.model}

    async def generate_calendar(
        self,
        *,
        user_id: uuid.UUID,
        topic: str,
        platform: str,
        days: int,
        save_to_db: bool,
        title: str | None = None,
        model: str | None = None,
    ) -> dict[str, Any]:
        safe_days = 30 if days >= 30 else (14 if days >= 14 else 7)
        content_types = [
            "Video ngắn Tutorial",
            "Storytelling / Hậu trường",
            "Tips nhanh",
            "Q&A Cộng đồng",
        ]
        items = [
            {
                "day": d,
                "topic": f"{topic} — Ngày {d}",
                "platform": platform,
                "content_type": content_types[(d - 1) % len(content_types)],
                "hook": f"Ngày {d}: Một mẹo nhỏ giúp cải thiện {topic} ngay lập tức",
                "publishing_suggestion": "19:30 - 21:00" if d % 2 else "11:30 - 12:30",
                "status": "PLANNED",
                "notes": "Chuẩn bị sẵn B-roll và chữ phụ đề trước khi đăng.",
            }
            for d in range(1, safe_days + 1)
        ]
        fallback = {
            "title": title or f"Lịch {safe_days} ngày: {topic}",
            "platform": platform,
            "days": safe_days,
            "items": items,
        }
        data, res = await self._run_creator_llm(
            user_id=user_id,
            tool_name="creator_calendar",
            user_prompt=(
                f"Lập lịch nội dung {safe_days} ngày trên {platform} cho chủ đề '{topic}'. "
                "Trả JSON keys: title, platform, days, items "
                "(day, topic, platform, content_type, hook, publishing_suggestion, status, notes)."
            ),
            fallback_payload=fallback,
            requested_model=model,
        )

        calendar_id: str | None = None
        if save_to_db:
            saved_items = data.get("items") if isinstance(data.get("items"), list) else items
            cal = AIContentCalendar(
                id=generate_uuid7(),
                user_id=user_id,
                title=str(data.get("title") or fallback["title"])[:150],
                platform=platform[:40],
                duration_days=safe_days,
                items_json=saved_items,
            )
            self._session.add(cal)
            await self._session.commit()
            calendar_id = str(cal.id)

        return {
            "result": data,
            "calendar_id": calendar_id,
            "provider": res.provider,
            "model": res.model,
        }

    async def list_calendars(self, user_id: uuid.UUID) -> list[dict[str, Any]]:
        rows = (
            (
                await self._session.execute(
                    select(AIContentCalendar)
                    .where(AIContentCalendar.user_id == user_id)
                    .order_by(AIContentCalendar.created_at.desc())
                    .limit(20)
                )
            )
            .scalars()
            .all()
        )
        return [
            {
                "id": str(r.id),
                "title": r.title,
                "platform": r.platform,
                "duration_days": r.duration_days,
                "items": r.items_json,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]

    async def rewrite_content(
        self,
        *,
        user_id: uuid.UUID,
        content: str,
        mode: str,
        target_tone: str,
        target_language: str,
        model: str | None = None,
    ) -> dict[str, Any]:
        clean = content.strip()
        fallback = {
            "mode": mode,
            "original": clean,
            "primary_output": (
                clean[:120] + ("..." if len(clean) > 120 else "")
                if mode == "shorten"
                else f"[{target_tone}] {clean}"
            ),
            "variants": [
                f"Phiên bản 1 ({target_tone}): {clean}",
                f"Phiên bản 2 (Ngắn gọn): {clean[:100]}",
                f"Phiên bản 3 (Tiêu đề gợi mở): Bí quyết đằng sau {clean[:60]}",
            ],
        }
        data, res = await self._run_creator_llm(
            user_id=user_id,
            tool_name="creator_rewrite",
            user_prompt=(
                f"Thực hiện '{mode}' (tone='{target_tone}', language='{target_language}') "
                f"cho đoạn văn sau:\n{clean}\n"
                "Trả JSON keys: mode, primary_output, variants (list)."
            ),
            fallback_payload=fallback,
            requested_model=model,
        )
        return {"result": data, "provider": res.provider, "model": res.model}

    async def generate_video_plan(
        self,
        *,
        user_id: uuid.UUID,
        concept: str,
        duration_sec: int,
        model: str | None = None,
    ) -> dict[str, Any]:
        part = max(5, duration_sec // 3)
        fallback = {
            "concept": concept,
            "duration_sec": duration_sec,
            "scenes": [
                {
                    "scene_index": 1,
                    "start_ms": 0,
                    "end_ms": 4000,
                    "duration_sec": 4,
                    "camera_angle": "Cận cảnh (Close-up)",
                    "visual_direction": f"Mở đầu trực tiếp với hình ảnh trung tâm về {concept}",
                    "voice_over": "Điểm thu hút đầu tiên trong 3 giây đầu.",
                    "subtitle": f"{concept[:60]}",
                    "music_suggestion": "Nhịp upbeat nhẹ 100 BPM",
                    "transition": "fade",
                },
                {
                    "scene_index": 2,
                    "start_ms": 4000,
                    "end_ms": (4 + part) * 1000,
                    "duration_sec": part,
                    "camera_angle": "Trung cảnh (Medium shot)",
                    "visual_direction": "Quay quá trình thực hiện chi tiết, rõ thao tác.",
                    "voice_over": "Giải thích ngắn gọn giá trị cốt lõi.",
                    "subtitle": "Cách thực hiện từng bước",
                    "music_suggestion": "Giữ beat nền đều đặn",
                    "transition": "dissolve",
                },
                {
                    "scene_index": 3,
                    "start_ms": (4 + part) * 1000,
                    "end_ms": duration_sec * 1000,
                    "duration_sec": max(5, duration_sec - 4 - part),
                    "camera_angle": "Toàn cảnh / Kết quả",
                    "visual_direction": "Hiển thị thành quả cuối cùng + lời kêu gọi hành động.",
                    "voice_over": "Lưu lại để áp dụng cho video tiếp theo!",
                    "subtitle": "Bấm lưu & thử ngay",
                    "music_suggestion": "Outro fade out 1.5s",
                    "transition": "fade",
                },
            ],
            "editor_ready_overlays": [
                {"kind": "SUBTITLE", "content": f"{concept[:60]}", "start_ms": 0, "end_ms": 4000},
                {
                    "kind": "SUBTITLE",
                    "content": "Cách thực hiện từng bước",
                    "start_ms": 4000,
                    "end_ms": (4 + part) * 1000,
                },
            ],
        }
        data, res = await self._run_creator_llm(
            user_id=user_id,
            tool_name="creator_video_plan",
            user_prompt=(
                f"Lập kế hoạch dựng video {duration_sec}s cho concept: '{concept}'. "
                "Trả JSON keys: concept, duration_sec, scenes (camera_angle, visual_direction, "
                "voice_over, subtitle, music_suggestion, transition, duration_sec), "
                "editor_ready_overlays."
            ),
            fallback_payload=fallback,
            requested_model=model,
        )
        return {"result": data, "provider": res.provider, "model": res.model}
