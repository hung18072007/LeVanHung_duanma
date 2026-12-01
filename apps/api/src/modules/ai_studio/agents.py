import re
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.exceptions import ForbiddenError, ValidationAppError
from modules.ai_studio.llm_gateway import LLMResult, llm_gateway
from modules.ai_studio.rag import retrieve_knowledge_chunks
from modules.social_feed.facade import SocialFeedFacade


@dataclass(frozen=True)
class AgentSpec:
    name: str
    display_name: str
    description: str
    required_roles: tuple[str, ...]
    allowed_tools: tuple[str, ...]
    allowed_actions: tuple[str, ...]


AGENT_SPECS: dict[str, AgentSpec] = {
    "content": AgentSpec(
        name="content",
        display_name="Content Idea Agent",
        description="Lên ý tưởng bài viết, hook mở đầu và dàn ý thu hút tương tác.",
        required_roles=(),
        allowed_tools=("get_trending_tags", "propose_post_action"),
        allowed_actions=("NONE", "PUBLISH_POST", "SCHEDULE_POST", "DELETE_POST"),
    ),
    "video": AgentSpec(
        name="video",
        display_name="Video Script Agent",
        description="Viết kịch bản video ngắn theo cấu trúc Hook 0-3s, Body và CTA.",
        required_roles=(),
        allowed_tools=("get_trending_tags", "propose_post_action"),
        allowed_actions=("NONE", "PUBLISH_POST", "SCHEDULE_POST"),
    ),
    "caption": AgentSpec(
        name="caption",
        display_name="Caption Writer Agent",
        description="Tạo nhiều sắc thái caption (Gen-Z, Chuyên nghiệp, Kể chuyện).",
        required_roles=(),
        allowed_tools=("get_trending_tags", "propose_post_action"),
        allowed_actions=("NONE", "PUBLISH_POST", "SCHEDULE_POST"),
    ),
    "hashtag": AgentSpec(
        name="hashtag",
        display_name="Hashtag Optimizer Agent",
        description="Phối hợp hashtag xu hướng thực tế trên VYRO và hashtag ngách.",
        required_roles=(),
        allowed_tools=("get_trending_tags",),
        allowed_actions=("NONE",),
    ),
    "creator": AgentSpec(
        name="creator",
        display_name="Creator Strategist Agent",
        description="Lập lịch đăng bài, phễu nội dung và chiến lược tăng trưởng kênh.",
        required_roles=(),
        allowed_tools=("get_user_analytics", "get_trending_tags", "propose_post_action"),
        allowed_actions=("NONE", "SCHEDULE_POST", "PUBLISH_POST"),
    ),
    "analytics": AgentSpec(
        name="analytics",
        display_name="Analytics Advisor Agent",
        description="Đọc số liệu thực tế của chính tài khoản bạn để gợi ý tối ưu.",
        required_roles=(),
        allowed_tools=("get_user_analytics",),
        allowed_actions=("NONE",),
    ),
    "support": AgentSpec(
        name="support",
        display_name="Support & Policy RAG Agent",
        description="Tra cứu tài liệu VYRO qua RAG và hỗ trợ thiết lập quyền riêng tư.",
        required_roles=(),
        allowed_tools=("search_knowledge_docs", "propose_privacy_or_message"),
        allowed_actions=("NONE", "UPDATE_PRIVACY", "SEND_MESSAGE", "DELETE_POST"),
    ),
    "moderation": AgentSpec(
        name="moderation",
        display_name="Moderation Assistant Agent",
        description="Đánh giá mức độ rủi ro nội dung/báo cáo (chỉ dành cho Moderator/Admin).",
        required_roles=("MODERATOR", "ADMIN", "SUPER_ADMIN"),
        allowed_tools=("risk_scoring",),
        allowed_actions=("NONE", "DELETE_POST"),
    ),
}


@dataclass
class ProposedActionSpec:
    action_type: str
    summary_text: str
    payload_json: dict[str, Any]


@dataclass
class AgentExecutionResult:
    reply: str
    structured_output: dict[str, Any] = field(default_factory=dict)
    proposed_action: ProposedActionSpec | None = None
    llm_result: LLMResult = field(
        default_factory=lambda: LLMResult(
            text="",
            provider="rule_local",
            model="vyro-local-v1",
            tokens_in=0,
            tokens_out=0,
            cost_usd=0.0,
        )
    )


def _extract_keywords(text: str) -> list[str]:
    words = re.findall(r"[a-zA-Z0-9À-ỹ]+", text.lower())
    filtered = [w for w in words if len(w) >= 3][:4]
    return filtered or ["vyro", "creator"]


def _build_proposed_action(
    *,
    action_type: str,
    goal: str,
    context: dict[str, Any],
    generated_caption: str,
) -> ProposedActionSpec:
    if action_type == "PUBLISH_POST":
        caption = str(context.get("caption") or generated_caption).strip()[:2200]
        post_type = str(context.get("post_type") or "TEXT").upper()
        if post_type not in {"TEXT", "IMAGE", "VIDEO"}:
            post_type = "TEXT"
        visibility = str(context.get("visibility") or "PUBLIC").upper()
        if visibility not in {"PUBLIC", "FOLLOWERS", "PRIVATE"}:
            visibility = "PUBLIC"
        media_items = context.get("media_items")
        if not isinstance(media_items, list):
            media_items = []
        return ProposedActionSpec(
            action_type="PUBLISH_POST",
            summary_text=f"Đăng bài viết ({post_type}, {visibility}): {caption[:80]}",
            payload_json={
                "post_type": post_type,
                "caption": caption,
                "visibility": visibility,
                "allow_comments": bool(context.get("allow_comments", True)),
                "media_items": media_items,
            },
        )
    if action_type == "SCHEDULE_POST":
        scheduled_for = str(
            context.get("scheduled_for") or (datetime.now(UTC) + timedelta(hours=2)).isoformat()
        )
        caption = str(context.get("caption") or generated_caption).strip()[:2200]
        return ProposedActionSpec(
            action_type="SCHEDULE_POST",
            summary_text=f"Hẹn giờ đăng bài lúc {scheduled_for}: {caption[:70]}",
            payload_json={
                "post_type": str(context.get("post_type") or "TEXT").upper(),
                "caption": caption,
                "visibility": str(context.get("visibility") or "PUBLIC").upper(),
                "scheduled_for": scheduled_for,
            },
        )
    if action_type == "DELETE_POST":
        post_id = str(context.get("post_id") or "")
        return ProposedActionSpec(
            action_type="DELETE_POST",
            summary_text=f"Xóa bài viết {post_id or '(chưa chọn ID)'}",
            payload_json={"post_id": post_id},
        )
    if action_type == "SEND_MESSAGE":
        conversation_id = str(context.get("conversation_id") or "")
        body = str(context.get("body") or goal).strip()[:4000]
        return ProposedActionSpec(
            action_type="SEND_MESSAGE",
            summary_text=(
                f"Gửi tin nhắn vào hội thoại {conversation_id or '(chưa chọn)'}: {body[:60]}"
            ),
            payload_json={"conversation_id": conversation_id, "body": body},
        )
    if action_type == "UPDATE_PRIVACY":
        privacy_patch = {
            k: context[k]
            for k in (
                "is_private_account",
                "who_can_comment",
                "who_can_message",
                "show_liked_posts",
                "show_online_status",
                "allow_ai_memory",
                "allow_personalized_feed",
            )
            if k in context
        }
        if not privacy_patch:
            privacy_patch = {"allow_ai_memory": False}
        return ProposedActionSpec(
            action_type="UPDATE_PRIVACY",
            summary_text=f"Cập nhật cài đặt quyền riêng tư: {privacy_patch}",
            payload_json=privacy_patch,
        )
    raise ValidationAppError(
        code="UNSUPPORTED_ACTION",
        message=f"Hành động '{action_type}' không được hỗ trợ.",
    )


async def execute_agent(
    *,
    session: AsyncSession,
    agent_name: str,
    user_id: uuid.UUID,
    user_role: str,
    goal: str,
    context: dict[str, Any],
    propose_action: str,
) -> AgentExecutionResult:
    key = agent_name.lower().strip()
    spec = AGENT_SPECS.get(key)
    if spec is None:
        raise ValidationAppError(
            code="UNKNOWN_AGENT",
            message=f"Không tồn tại agent '{agent_name}'.",
        )
    if spec.required_roles and user_role not in spec.required_roles:
        raise ForbiddenError(
            code="AGENT_ROLE_FORBIDDEN",
            message=f"Agent '{key}' chỉ dành cho vai trò {', '.join(spec.required_roles)}.",
        )
    if propose_action not in spec.allowed_actions:
        raise ValidationAppError(
            code="ACTION_NOT_ALLOWED_FOR_AGENT",
            message=f"Agent '{key}' không được phép đề xuất hành động '{propose_action}'.",
        )

    feed_facade = SocialFeedFacade(session)
    structured: dict[str, Any] = {
        "agent": key,
        "allowed_tools": list(spec.allowed_tools),
    }
    fallback_text = ""
    proposed_caption = goal

    if key == "content":
        trending = await feed_facade.get_trending_tag_names(limit=5)
        keywords = _extract_keywords(goal)
        ideas = [
            f"1) Hook câu chuyện thực tế về {keywords[0]} trong 15 giây đầu",
            f"2) So sánh Trước / Sau khi áp dụng mẹo {goal[:60]}",
            "3) Checklist 3 bước nhanh giúp người xem lưu bài ngay",
        ]
        proposed_caption = f"{ideas[0]} — chia sẻ trải nghiệm thật của bạn bên dưới nhé! #vyro"
        structured.update({"ideas": ideas, "trending_tags": trending})
        fallback_text = (
            f'Ý tưởng nội dung cho mục tiêu "{goal}":\n'
            + "\n".join(ideas)
            + (f"\nXu hướng VYRO gợi ý: {', '.join('#' + t for t in trending)}" if trending else "")
        )

    elif key == "video":
        script = {
            "hook_0_3s": f"Đừng bỏ qua mẹo này nếu bạn đang quan tâm đến {goal[:60]}!",
            "body_3_25s": (
                "Trình bày 2 góc quay cận cảnh + 1 overlay chữ ngắn nhấn mạnh lợi ích chính."
            ),
            "cta_25_30s": "Nhấn lưu video và bình luận 'VYRO' để nhận template chi tiết.",
        }
        proposed_caption = f"{script['hook_0_3s']} {script['cta_25_30s']} #vyrovideo"
        structured.update({"script": script, "aspect_ratio": "9:16"})
        fallback_text = (
            f"Kịch bản video ngắn (30s):\n"
            f"- Hook (0-3s): {script['hook_0_3s']}\n"
            f"- Nội dung (3-25s): {script['body_3_25s']}\n"
            f"- CTA (25-30s): {script['cta_25_30s']}"
        )

    elif key == "caption":
        trending = await feed_facade.get_trending_tag_names(limit=4)
        tag_str = " ".join(f"#{t}" for t in (trending or ["vyro", "creative"]))
        variants = {
            "gen_z": f"Một chút vibe mới cho {goal[:60]} ✨ Đừng quên thả tim nhé! {tag_str}",
            "professional": (
                f"Chia sẻ góc nhìn thực tế về {goal[:70]}. Hy vọng hữu ích cho cộng đồng. {tag_str}"
            ),
            "storytelling": (
                f"Hôm nay mình thử bắt đầu với {goal[:60]} và rút ra bài học đáng nhớ… {tag_str}"
            ),
        }
        proposed_caption = variants["gen_z"]
        structured.update({"captions": variants, "hashtags": trending or ["vyro", "creative"]})
        fallback_text = (
            "3 gợi ý caption theo từng sắc thái:\n"
            f"• Gen-Z: {variants['gen_z']}\n"
            f"• Chuyên nghiệp: {variants['professional']}\n"
            f"• Kể chuyện: {variants['storytelling']}"
        )

    elif key == "hashtag":
        trending = await feed_facade.get_trending_tag_names(limit=6)
        niche = [f"{kw}vyro" for kw in _extract_keywords(goal)]
        combined = list(dict.fromkeys([*trending, *niche, "vyro", "fyp"]))[:10]
        structured.update({"trending_from_db": trending, "recommended_hashtags": combined})
        fallback_text = "Bộ hashtag tối ưu kết hợp xu hướng thực tế trên VYRO:\n" + " ".join(
            f"#{tag}" for tag in combined
        )

    elif key == "creator":
        stats = await feed_facade.get_user_content_analytics(user_id)
        schedule_plan = [
            "Thứ 2 (19:30): Video hậu trường hoặc quá trình sáng tạo",
            "Thứ 4 (12:15): Bài ảnh carousel chia sẻ 3 mẹo nhanh",
            "Thứ 6 (20:00): Hỏi đáp cộng đồng & kêu gọi bình luận",
        ]
        proposed_caption = f"Lịch sáng tạo tuần này: {goal[:80]} #vyrocreator"
        structured.update(
            {
                "schedule_plan": schedule_plan,
                "current_posts": stats.total_posts,
                "current_likes": stats.total_likes,
            }
        )
        fallback_text = (
            f"Chiến lược Creator ({stats.total_posts} bài, {stats.total_likes} lượt thích):\n"
            + "\n".join(f"- {slot}" for slot in schedule_plan)
        )

    elif key == "analytics":
        # Luôn ép phạm vi đúng user_id hiện tại, tuyệt đối không lấy của user khác qua context.
        stats = await feed_facade.get_user_content_analytics(user_id)
        engagement_rate = (
            round(
                (stats.total_likes + stats.total_comments + stats.total_shares)
                / max(1, stats.total_views)
                * 100,
                2,
            )
            if stats.total_views > 0
            else 0.0
        )
        structured.update(
            {
                "scoped_user_id": str(user_id),
                "metrics": {
                    "total_posts": stats.total_posts,
                    "total_views": stats.total_views,
                    "total_likes": stats.total_likes,
                    "total_comments": stats.total_comments,
                    "total_shares": stats.total_shares,
                    "engagement_rate_pct": engagement_rate,
                },
                "top_caption": stats.top_caption,
            }
        )
        fallback_text = (
            f"Báo cáo hiệu suất thực tế của tài khoản bạn:\n"
            f"- Tổng bài đăng: {stats.total_posts}\n"
            f"- Lượt xem: {stats.total_views} | Thích: {stats.total_likes} | "
            f"Bình luận: {stats.total_comments} | Chia sẻ: {stats.total_shares}\n"
            f"- Tỷ lệ tương tác ước tính: {engagement_rate}%"
            + (f'\n- Bài nổi bật nhất: "{stats.top_caption[:80]}"' if stats.top_caption else "")
        )

    elif key == "support":
        chunks = await retrieve_knowledge_chunks(session, goal, limit=3)
        structured.update(
            {
                "sources": [title for title, _ in chunks],
                "matched_count": len(chunks),
            }
        )
        if chunks:
            joined = "\n\n".join(f"[{title}]\n{text}" for title, text in chunks)
            fallback_text = f"Thông tin từ tài liệu VYRO:\n\n{joined}"
        else:
            fallback_text = (
                "Mình chưa tìm thấy tài liệu khớp trực tiếp trong kho tri thức VYRO. "
                "Hãy hỏi về tải lên, Creative Studio, quyền riêng tư hoặc AI HITL."
            )

    elif key == "moderation":
        sample = f"{goal} {context.get('content', '')}".lower()
        high_risk_terms = ("lừa đảo", "scam", "bạo lực", "giết", "hack mật khẩu", "mã độc")
        medium_risk_terms = ("spam", "quảng cáo", "chửi", "link lạ")
        matched_high = [t for t in high_risk_terms if t in sample]
        matched_med = [t for t in medium_risk_terms if t in sample]
        if matched_high:
            risk_level = "HIGH"
            score = 88
            recommendation = "REMOVE_TARGET"
        elif matched_med:
            risk_level = "MEDIUM"
            score = 54
            recommendation = "REVIEW_MANUALLY"
        else:
            risk_level = "LOW"
            score = 12
            recommendation = "DISMISSED"
        structured.update(
            {
                "risk_level": risk_level,
                "risk_score": score,
                "recommended_decision": recommendation,
                "matched_signals": matched_high or matched_med,
            }
        )
        signals = ", ".join(matched_high or matched_med) or "Không phát hiện từ khóa nhạy cảm"
        fallback_text = (
            f"Đánh giá kiểm duyệt AI:\n"
            f"- Mức rủi ro: {risk_level} ({score}/100)\n"
            f"- Đề xuất: {recommendation}\n"
            f"- Tín hiệu phát hiện: {signals}"
        )

    llm_res = await llm_gateway.generate(
        system_prompt=(
            f"Bạn là {spec.display_name} trong hệ sinh thái VYRO Social. "
            "Trả lời bằng tiếng Việt rõ ràng, súc tích, không bịa đặt số liệu."
        ),
        user_prompt=f"Mục tiêu: {goal}\nDữ liệu nội bộ đã xác thực:\n{fallback_text}",
        fallback_text=fallback_text,
    )

    proposed: ProposedActionSpec | None = None
    if propose_action != "NONE":
        proposed = _build_proposed_action(
            action_type=propose_action,
            goal=goal,
            context=context,
            generated_caption=proposed_caption,
        )

    return AgentExecutionResult(
        reply=llm_res.text,
        structured_output=structured,
        proposed_action=proposed,
        llm_result=llm_res,
    )
