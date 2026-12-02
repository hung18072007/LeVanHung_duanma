import uuid
from dataclasses import dataclass
from typing import Any

from core_shared.config import get_settings
from core_shared.exceptions import ValidationAppError
from modules.ai_agents.registry import AGENT_CATALOG, TOOL_CATALOG, WORKFLOW_CATALOG


@dataclass(frozen=True, slots=True)
class PlannedStep:
    step_order: int
    step_key: str
    title: str
    agent_name: str
    tool_name: str
    execution_group: int
    depends_on: list[str]
    condition_expr: str | None
    requires_approval: bool
    input_json: dict[str, Any]
    max_retries: int = 1


@dataclass(frozen=True, slots=True)
class TaskPlan:
    plan_id: str
    workflow_slug: str | None
    task_type: str
    title: str
    topic: str
    platform: str
    audience: str
    style: str
    duration_sec: int
    steps: list[PlannedStep]


class TaskPlanner:
    """Lập kế hoạch DAG đa bước có giới hạn bước, độ sâu, dependencies và approval checkpoints."""

    def _detect_topic_and_params(
        self, *, goal: str, context: dict[str, Any]
    ) -> tuple[str, str, str, str, int]:
        topic = str(context.get("topic") or goal).strip()[:240]
        lower = goal.lower()

        platform = str(context.get("platform") or "").strip().lower()
        if platform not in ("tiktok", "instagram_reels", "youtube_shorts", "facebook_reels"):
            if "youtube" in lower or "short" in lower:
                platform = "youtube_shorts"
            elif "instagram" in lower or "reels" in lower:
                platform = "instagram_reels"
            elif "facebook" in lower:
                platform = "facebook_reels"
            else:
                platform = "tiktok"

        duration_raw = context.get("duration_sec")
        if isinstance(duration_raw, (int, float)) and 10 <= int(duration_raw) <= 180:
            duration_sec = int(duration_raw)
        elif "30" in lower and ("giây" in lower or "sec" in lower or "s " in lower):
            duration_sec = 30
        elif "45" in lower and ("giây" in lower or "sec" in lower):
            duration_sec = 45
        elif "90" in lower and ("giây" in lower or "sec" in lower):
            duration_sec = 90
        else:
            duration_sec = 60

        audience = str(context.get("audience") or "Cộng đồng người xem VYRO").strip()[:120]
        style = str(
            context.get("style") or context.get("tone") or "Gần gũi, rõ ý, thực tế"
        ).strip()[:80]
        return topic, platform, audience, style, duration_sec

    def _choose_workflow_slug(self, goal: str, explicit_slug: str | None) -> str | None:
        if explicit_slug:
            if explicit_slug not in WORKFLOW_CATALOG:
                raise ValidationAppError(
                    code="WORKFLOW_NOT_FOUND",
                    message=f"Workflow '{explicit_slug}' không tồn tại.",
                )
            return explicit_slug

        lower = goal.lower()
        if any(
            k in lower
            for k in (
                "video",
                "tiktok",
                "reels",
                "shorts",
                "phân cảnh",
                "scene",
                "video editor",
                "dựng clip",
            )
        ):
            return "ai_video_production_planning"
        if any(
            k in lower
            for k in (
                "cải thiện",
                "chỉnh sửa",
                "viết lại",
                "tối ưu lại",
                "phân tích kịch bản",
                "improve",
                "rewrite",
            )
        ):
            return "ai_content_improvement"
        if any(
            k in lower
            for k in (
                "ý tưởng",
                "kịch bản",
                "caption",
                "hashtag",
                "bài đăng",
                "content",
                "kế hoạch",
            )
        ):
            return "ai_content_creation"
        return None

    def build_plan(
        self,
        *,
        goal: str,
        title: str | None = None,
        workflow_slug: str | None = None,
        context: dict[str, Any] | None = None,
    ) -> TaskPlan:
        ctx = dict(context or {})
        topic, platform, audience, style, duration_sec = self._detect_topic_and_params(
            goal=goal, context=ctx
        )
        chosen_slug = self._choose_workflow_slug(goal, workflow_slug)
        resolved_title = (title or goal.strip()[:110] or "Nhiệm vụ VYRO AI Agent")[:160]
        settings = get_settings()

        steps: list[PlannedStep] = []
        if chosen_slug is not None:
            wf = WORKFLOW_CATALOG[chosen_slug]
            for idx, s in enumerate(wf.steps, start=1):
                tool_name = str(s["tool"])
                tool_spec = TOOL_CATALOG[tool_name]
                step_input = self._default_input_for_step(
                    step_key=str(s["key"]),
                    tool_name=tool_name,
                    topic=topic,
                    platform=platform,
                    audience=audience,
                    style=style,
                    duration_sec=duration_sec,
                    ctx=ctx,
                    title=resolved_title,
                )
                steps.append(
                    PlannedStep(
                        step_order=idx,
                        step_key=str(s["key"]),
                        title=str(s["title"]),
                        agent_name=str(s["agent"]),
                        tool_name=tool_name,
                        execution_group=int(s.get("group", idx - 1)),
                        depends_on=list(s.get("depends_on", [])),
                        condition_expr=s.get("condition_expr"),
                        requires_approval=bool(
                            s.get("requires_approval", tool_spec.requires_approval)
                        ),
                        input_json=step_input,
                        max_retries=tool_spec.max_retries,
                    )
                )
            task_type = "VIDEO" if chosen_slug == "ai_video_production_planning" else "CONTENT"
        else:
            # Dynamic multi-step general goal plan (bounded, verified agents & tools)
            lower = goal.lower()
            steps.append(
                PlannedStep(
                    step_order=1,
                    step_key="knowledge_lookup",
                    title="Tra cứu ngữ cảnh & tài liệu VYRO được phép truy cập",
                    agent_name="knowledge_agent",
                    tool_name="search_knowledge",
                    execution_group=0,
                    depends_on=[],
                    condition_expr=None,
                    requires_approval=False,
                    input_json={"query": topic, "top_k": 4},
                )
            )
            steps.append(
                PlannedStep(
                    step_order=2,
                    step_key="account_context",
                    title="Kiểm tra ngữ cảnh tài khoản & bài viết của bạn",
                    agent_name="social_assistant_agent",
                    tool_name="get_own_posts",
                    execution_group=0,
                    depends_on=[],
                    condition_expr=None,
                    requires_approval=False,
                    input_json={"limit": 5},
                )
            )
            steps.append(
                PlannedStep(
                    step_order=3,
                    step_key="synthesize_solution",
                    title="Tổng hợp phân tích & kế hoạch hành động cho mục tiêu",
                    agent_name="general_assistant",
                    tool_name="summarize_content",
                    execution_group=1,
                    depends_on=["knowledge_lookup", "account_context"],
                    condition_expr=None,
                    requires_approval=False,
                    input_json={"content": goal, "max_points": 6},
                )
            )
            if any(k in lower for k in ("đăng bài", "nháp", "draft", "publish", "post")):
                wants_publish = any(k in lower for k in ("xuất bản", "công khai", "publish"))
                steps.append(
                    PlannedStep(
                        step_order=4,
                        step_key="social_post_action",
                        title=(
                            "Chuẩn bị xuất bản bài viết lên Feed (cần duyệt)"
                            if wants_publish
                            else "Tạo bản nháp bài viết từ kết quả tổng hợp"
                        ),
                        agent_name="social_assistant_agent",
                        tool_name=(
                            "prepare_post_publication" if wants_publish else "create_post_draft"
                        ),
                        execution_group=2,
                        depends_on=["synthesize_solution"],
                        condition_expr=None,
                        requires_approval=wants_publish,
                        input_json={
                            "caption": topic,
                            "hashtags": ["#vyrosocial"],
                            "post_type": "TEXT",
                            "visibility": "PUBLIC",
                        },
                    )
                )
            task_type = "GENERAL"

        self.validate_plan(steps=steps, max_steps=settings.ai_agent_max_steps)

        return TaskPlan(
            plan_id=str(uuid.uuid4()),
            workflow_slug=chosen_slug,
            task_type=task_type,
            title=resolved_title,
            topic=topic,
            platform=platform,
            audience=audience,
            style=style,
            duration_sec=duration_sec,
            steps=steps,
        )

    def _default_input_for_step(
        self,
        *,
        step_key: str,
        tool_name: str,
        topic: str,
        platform: str,
        audience: str,
        style: str,
        duration_sec: int,
        ctx: dict[str, Any],
        title: str,
    ) -> dict[str, Any]:
        if tool_name == "search_knowledge":
            return {"query": topic, "top_k": 4}
        if tool_name == "generate_ideas":
            return {"topic": topic, "platform": platform, "count": int(ctx.get("count", 4))}
        if tool_name == "generate_script":
            return {
                "topic": topic,
                "industry": str(ctx.get("industry") or "Sáng tạo nội dung"),
                "audience": audience,
                "duration_sec": duration_sec,
                "style": style,
                "goal": str(ctx.get("goal") or "Truyền tải rõ giá trị và tăng tương tác"),
                "language": str(ctx.get("language") or "vi"),
            }
        if tool_name == "generate_scene_plan":
            return {"concept": topic, "duration_sec": duration_sec}
        if tool_name == "analyze_content":
            raw_content = str(ctx.get("content") or topic)
            return {"content": raw_content, "target_duration_sec": duration_sec}
        if tool_name == "rewrite_content":
            raw_content = str(ctx.get("content") or topic)
            if step_key == "generate_alt_hooks":
                return {"content": raw_content, "mode": "optimize_title", "target_tone": style}
            return {"content": raw_content, "mode": "rewrite", "target_tone": style}
        if tool_name == "generate_caption":
            return {"topic": topic, "caption_type": "storytelling", "tone": "friendly"}
        if tool_name == "generate_hashtags":
            return {
                "topic": topic,
                "industry": str(ctx.get("industry") or "General"),
                "audience": audience,
                "platform": platform,
            }
        if tool_name == "generate_timeline_blueprint":
            return {"title": title, "duration_sec": duration_sec}
        if tool_name == "create_video_project_draft":
            return {"title": f"AI Project: {title[:80]}", "aspect_ratio": "9:16"}
        if tool_name == "format_content":
            return {"title": title, "sections": {}}
        return {"topic": topic}

    def validate_plan(self, *, steps: list[PlannedStep], max_steps: int) -> None:
        if not steps:
            raise ValidationAppError(
                code="EMPTY_AGENT_PLAN",
                message="Kế hoạch thực thi phải có ít nhất 1 bước.",
            )
        if len(steps) > max_steps:
            raise ValidationAppError(
                code="PLAN_EXCEEDS_MAX_STEPS",
                message=f"Kế hoạch vượt quá giới hạn tối đa {max_steps} bước.",
            )

        seen_keys: set[str] = set()
        for step in steps:
            if step.step_key in seen_keys:
                raise ValidationAppError(
                    code="DUPLICATE_STEP_KEY",
                    message=f"Trùng step_key '{step.step_key}' trong kế hoạch.",
                )
            agent = AGENT_CATALOG.get(step.agent_name)
            if agent is None:
                raise ValidationAppError(
                    code="AGENT_NOT_FOUND",
                    message=f"Agent '{step.agent_name}' không tồn tại.",
                )
            if step.tool_name not in TOOL_CATALOG:
                raise ValidationAppError(
                    code="TOOL_NOT_ALLOWED",
                    message=f"Tool '{step.tool_name}' không nằm trong Tool Registry.",
                )
            if step.tool_name not in agent.allowed_tools:
                raise ValidationAppError(
                    code="AGENT_TOOL_MISMATCH",
                    message=(
                        f"Agent '{step.agent_name}' không được cấp quyền dùng '{step.tool_name}'."
                    ),
                )
            for dep in step.depends_on:
                if dep not in seen_keys:
                    raise ValidationAppError(
                        code="INVALID_DAG_DEPENDENCY",
                        message=(
                            f"Bước '{step.step_key}' phụ thuộc bước chưa tồn tại "
                            f"hoặc tạo chu trình '{dep}'."
                        ),
                    )
            seen_keys.add(step.step_key)
