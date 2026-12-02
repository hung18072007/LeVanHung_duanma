import asyncio
import contextlib
import logging
import uuid
from collections import defaultdict
from collections.abc import AsyncGenerator, Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.config import get_settings
from core_shared.database import generate_uuid7
from core_shared.event_bus import DomainEvent, event_bus
from core_shared.exceptions import (
    ForbiddenError,
    NotFoundError,
    RateLimitedError,
    ValidationAppError,
)
from core_shared.models import SystemConfig
from core_shared.redis_client import get_redis_client
from modules.ai_agents.evaluator import ResultEvaluator
from modules.ai_agents.models import (
    AIAgent,
    AIAgentAuditLog,
    AIApproval,
    AITask,
    AITaskStep,
    AIToolConfig,
    AIToolExecution,
    AIWorkflow,
)
from modules.ai_agents.planner import TaskPlanner
from modules.ai_agents.registry import (
    TOOL_CATALOG,
    ensure_agent_platform_seeded,
)
from modules.ai_agents.schemas import (
    AdminCreateAgentRequest,
    AdminUpdateAgentRequest,
    AdminUpdateToolRequest,
    AdminUpdateWorkflowRequest,
    AgentAuditLogOut,
    AgentRegistryOut,
    AgentTaskDetailOut,
    AgentTaskOut,
    AgentTaskStepOut,
    AgentToolOut,
    ApprovalDecisionRequest,
    ApprovalOut,
    CreateAgentTaskRequest,
    ExecuteWorkflowRequest,
    ToolExecutionOut,
    WorkflowOut,
)
from modules.ai_agents.tool_executor import ToolExecutor
from modules.ai_studio.llm_gateway import llm_gateway
from modules.notifications.service import NotificationService

logger = logging.getLogger(__name__)

# In-memory live subscribers per task_id for realtime SSE updates
_TASK_EVENT_SUBSCRIBERS: dict[uuid.UUID, list[asyncio.Queue[dict[str, Any]]]] = defaultdict(list)


def _publish_task_event(task_id: uuid.UUID, event_type: str, payload: dict[str, Any]) -> None:
    ev = {
        "event": event_type,
        "task_id": str(task_id),
        "timestamp": datetime.now(UTC).isoformat(),
        "data": payload,
    }
    for queue in list(_TASK_EVENT_SUBSCRIBERS.get(task_id, [])):
        with contextlib.suppress(asyncio.QueueFull):
            queue.put_nowait(ev)


def _ensure_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt


class AgentOrchestrator:
    """Bộ điều phối trung tâm: Plan -> Execute Steps -> Evaluate -> Approve -> Audit."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._planner = TaskPlanner()
        self._evaluator = ResultEvaluator()
        self._tool_executor = ToolExecutor(session)

    async def _ensure_ai_enabled(self) -> None:
        row = (
            await self._session.execute(
                select(SystemConfig).where(SystemConfig.config_key == "ai.enabled")
            )
        ).scalar_one_or_none()
        if row is not None and not bool(row.config_value_json.get("enabled", True)):
            raise ValidationAppError(
                code="AI_DISABLED",
                message="Hệ thống AI đang tạm tắt bởi Quản trị viên.",
            )

    async def _check_concurrency_limit(self, user_id: uuid.UUID) -> None:
        settings = get_settings()
        active_tasks = (
            (
                await self._session.execute(
                    select(AITask.id).where(
                        AITask.user_id == user_id,
                        AITask.status.in_(("PENDING", "QUEUED", "RUNNING")),
                    )
                )
            )
            .scalars()
            .all()
        )
        if len(active_tasks) >= settings.ai_agent_max_concurrent_tasks:
            raise RateLimitedError(
                message=(
                    f"Bạn đang có {len(active_tasks)} tác vụ Agent đang chạy "
                    f"(tối đa {settings.ai_agent_max_concurrent_tasks})."
                ),
                retry_after_seconds=5,
            )

    def _record_event_in_memory(self, task: AITask, event_type: str, data: dict[str, Any]) -> None:
        mem = dict(task.memory_json or {})
        events = list(mem.get("_events") or [])
        events.append(
            {
                "event": event_type,
                "timestamp": datetime.now(UTC).isoformat(),
                "data": data,
            }
        )
        mem["_events"] = events[-80:]
        task.memory_json = mem
        _publish_task_event(task.id, event_type, data)

    async def _audit(
        self,
        *,
        user_id: uuid.UUID | None,
        task_id: uuid.UUID | None,
        actor_type: str,
        action: str,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        self._session.add(
            AIAgentAuditLog(
                id=generate_uuid7(),
                user_id=user_id,
                task_id=task_id,
                actor_type=actor_type,
                action=action,
                metadata_json=metadata or {},
            )
        )

    async def list_agents(self, user_role: str) -> list[AgentRegistryOut]:
        await ensure_agent_platform_seeded(self._session)
        rows = (
            (await self._session.execute(select(AIAgent).order_by(AIAgent.name.asc())))
            .scalars()
            .all()
        )
        out: list[AgentRegistryOut] = []
        for a in rows:
            restricted = a.permission_scope not in ("USER", "")
            accessible = (not restricted) or (user_role in ("MODERATOR", "ADMIN", "SUPER_ADMIN"))
            if a.status != "ACTIVE":
                accessible = False
            out.append(
                AgentRegistryOut(
                    id=a.id,
                    name=a.name,
                    display_name=a.display_name,
                    description=a.description,
                    version=a.version,
                    capabilities=list(a.capabilities_json),
                    allowed_tools=list(a.allowed_tools_json),
                    allowed_actions=["NONE"],
                    permission_scope=a.permission_scope,
                    timeout_seconds=a.timeout_seconds,
                    status=a.status,
                    restricted=restricted,
                    accessible=accessible,
                    is_autonomous=True,
                )
            )
        return out

    async def get_agent(self, agent_id_or_name: str, user_role: str) -> AgentRegistryOut:
        agents = await self.list_agents(user_role)
        for ag in agents:
            if ag.name == agent_id_or_name or str(ag.id) == agent_id_or_name:
                return ag
        raise NotFoundError(code="AGENT_NOT_FOUND", message="Không tìm thấy Agent.")

    async def list_tools(self) -> list[AgentToolOut]:
        await ensure_agent_platform_seeded(self._session)
        rows = (
            (
                await self._session.execute(
                    select(AIToolConfig).order_by(
                        AIToolConfig.category.asc(), AIToolConfig.name.asc()
                    )
                )
            )
            .scalars()
            .all()
        )
        return [
            AgentToolOut(
                name=t.name,
                category=t.category,
                description=t.description,
                input_schema=dict(t.input_schema_json),
                output_schema=dict(t.output_schema_json),
                permission_scope=t.permission_scope,
                risk_level=t.risk_level,
                requires_approval=t.requires_approval,
                idempotent=t.idempotent,
                timeout_seconds=t.timeout_seconds,
                max_retries=t.max_retries,
                enabled=t.enabled,
            )
            for t in rows
        ]

    async def list_workflows(self) -> list[WorkflowOut]:
        await ensure_agent_platform_seeded(self._session)
        rows = (
            (await self._session.execute(select(AIWorkflow).order_by(AIWorkflow.name.asc())))
            .scalars()
            .all()
        )
        return [
            WorkflowOut(
                id=w.id,
                slug=w.slug,
                name=w.name,
                description=w.description,
                version=w.version,
                status=w.status,
                definition=dict(w.definition_json),
                created_at=w.created_at,
            )
            for w in rows
        ]

    async def get_workflow(self, workflow_id_or_slug: str) -> WorkflowOut:
        workflows = await self.list_workflows()
        for wf in workflows:
            if wf.slug == workflow_id_or_slug or str(wf.id) == workflow_id_or_slug:
                return wf
        raise NotFoundError(code="WORKFLOW_NOT_FOUND", message="Không tìm thấy Workflow.")

    async def create_task(
        self,
        *,
        user_id: uuid.UUID,
        user_role: str,
        payload: CreateAgentTaskRequest,
        background_scheduler: Any | None = None,
    ) -> AgentTaskDetailOut:
        await self._ensure_ai_enabled()
        await self._check_concurrency_limit(user_id)
        await ensure_agent_platform_seeded(self._session)

        _, resolved_model = llm_gateway.resolve_validated_model(payload.model)
        plan = self._planner.build_plan(
            goal=payload.goal,
            title=payload.title,
            workflow_slug=payload.workflow_slug,
            context=payload.context,
        )

        if plan.workflow_slug:
            wf_row = (
                await self._session.execute(
                    select(AIWorkflow).where(AIWorkflow.slug == plan.workflow_slug)
                )
            ).scalar_one_or_none()
            if wf_row is not None and wf_row.status != "ACTIVE":
                raise ForbiddenError(
                    code="WORKFLOW_DISABLED",
                    message=f"Workflow '{wf_row.name}' đang bị quản trị viên tạm tắt.",
                )

        settings = get_settings()
        task = AITask(
            id=generate_uuid7(),
            user_id=user_id,
            conversation_id=payload.conversation_id,
            workflow_slug=plan.workflow_slug,
            title=plan.title,
            goal=payload.goal.strip(),
            task_type=plan.task_type,
            status="QUEUED",
            priority=payload.priority,
            model=resolved_model,
            plan_json={
                "plan_id": plan.plan_id,
                "workflow_slug": plan.workflow_slug,
                "topic": plan.topic,
                "platform": plan.platform,
                "audience": plan.audience,
                "style": plan.style,
                "duration_sec": plan.duration_sec,
                "steps": [
                    {
                        "order": s.step_order,
                        "key": s.step_key,
                        "title": s.title,
                        "agent": s.agent_name,
                        "tool": s.tool_name,
                        "group": s.execution_group,
                        "depends_on": s.depends_on,
                        "requires_approval": s.requires_approval,
                    }
                    for s in plan.steps
                ],
            },
            memory_json={
                "topic": plan.topic,
                "platform": plan.platform,
                "audience": plan.audience,
                "style": plan.style,
                "duration_sec": plan.duration_sec,
                "context": payload.context,
                "_events": [],
            },
            result_json={},
            evaluation_json={},
            max_steps=settings.ai_agent_max_steps,
            max_budget_usd=settings.ai_agent_max_budget_usd,
            execution_mode="ARQ" if payload.run_async else "INLINE",
        )
        self._session.add(task)
        await self._session.flush()

        for s in plan.steps:
            self._session.add(
                AITaskStep(
                    id=generate_uuid7(),
                    task_id=task.id,
                    step_order=s.step_order,
                    step_key=s.step_key,
                    title=s.title,
                    agent_name=s.agent_name,
                    tool_name=s.tool_name,
                    execution_group=s.execution_group,
                    depends_on_json=s.depends_on,
                    condition_expr=s.condition_expr,
                    requires_approval=s.requires_approval,
                    input_json=s.input_json,
                    output_json={},
                    status="PENDING",
                    approval_status="PENDING" if s.requires_approval else "NONE",
                    max_retries=s.max_retries,
                )
            )

        self._record_event_in_memory(
            task, "task_created", {"title": task.title, "status": "QUEUED"}
        )
        self._record_event_in_memory(
            task, "plan_generated", {"plan_id": plan.plan_id, "total_steps": len(plan.steps)}
        )
        await self._audit(
            user_id=user_id,
            task_id=task.id,
            actor_type="USER",
            action="AGENT_TASK_CREATED",
            metadata={"workflow": plan.workflow_slug, "steps": len(plan.steps)},
        )
        await self._session.commit()

        if payload.run_async:
            queued_arq = await self._try_enqueue_arq(task.id, user_role)
            if not queued_arq and background_scheduler is not None:
                background_scheduler.add_task(
                    _run_agent_task_background, task.id, user_role, settings.database_url
                )
        else:
            await self.execute_task_until_pause_or_done(task.id, user_role=user_role)

        return await self.get_task_detail(user_id=user_id, task_id=task.id)

    async def _try_enqueue_arq(self, task_id: uuid.UUID, user_role: str) -> bool:
        redis = get_redis_client()
        if redis is None:
            return False
        try:
            from arq import create_pool
            from arq.connections import RedisSettings

            pool = await create_pool(RedisSettings.from_dsn(get_settings().redis_url))
            await pool.enqueue_job(
                "run_agent_task_job", str(task_id), user_role, _queue_name="q:ai"
            )
            await pool.close()
            return True
        except Exception:
            return False

    async def execute_workflow(
        self,
        *,
        user_id: uuid.UUID,
        user_role: str,
        workflow_id_or_slug: str,
        payload: ExecuteWorkflowRequest,
        background_scheduler: Any | None = None,
    ) -> AgentTaskDetailOut:
        wf = await self.get_workflow(workflow_id_or_slug)
        topic = str(payload.inputs.get("topic") or payload.inputs.get("content") or wf.name)
        req = CreateAgentTaskRequest(
            goal=f"Thực thi workflow {wf.name}: {topic}",
            title=payload.title or f"{wf.name}: {topic[:70]}",
            workflow_slug=wf.slug,
            model=payload.model,
            context=payload.inputs,
            run_async=payload.run_async,
        )
        return await self.create_task(
            user_id=user_id,
            user_role=user_role,
            payload=req,
            background_scheduler=background_scheduler,
        )

    async def _get_owned_task(self, user_id: uuid.UUID, task_id: uuid.UUID) -> AITask:
        task = (
            await self._session.execute(select(AITask).where(AITask.id == task_id))
        ).scalar_one_or_none()
        if task is None:
            raise NotFoundError(code="TASK_NOT_FOUND", message="Không tìm thấy AI Agent Task.")
        if task.user_id != user_id:
            raise ForbiddenError(code="FORBIDDEN", message="Không có quyền truy cập tác vụ này.")
        return task

    async def _enrich_step_input(
        self, task: AITask, step: AITaskStep, step_outputs: dict[str, dict[str, Any]]
    ) -> dict[str, Any]:
        args = dict(step.input_json or {})
        mem = dict(task.memory_json or {})

        if step.tool_name == "generate_script":
            ideas_out = (
                step_outputs.get("brainstorm_ideas")
                or step_outputs.get("generate_video_ideas")
                or {}
            )
            ideas = ideas_out.get("ideas")
            if isinstance(ideas, list) and ideas and isinstance(ideas[0], dict):
                args["topic"] = (
                    f"{mem.get('topic', args.get('topic', ''))} ({ideas[0].get('title', '')})"[:240]
                )

        elif step.tool_name == "generate_scene_plan":
            scr = step_outputs.get("draft_video_script") or step_outputs.get("write_script") or {}
            if scr.get("hook"):
                args["concept"] = f"{mem.get('topic', '')} — {scr.get('hook')}"[:400]

        elif step.tool_name == "analyze_content":
            scr = (
                step_outputs.get("draft_video_script")
                or step_outputs.get("write_script")
                or step_outputs.get("write_caption")
                or {}
            )
            if scr.get("hook"):
                args["content"] = f"{scr.get('hook', '')}\n{scr.get('main_content', '')}".strip()

        elif step.tool_name == "rewrite_content" and step.step_key == "refine_if_needed":
            scr = step_outputs.get("draft_video_script") or {}
            if scr.get("voice_over"):
                args["content"] = str(scr["voice_over"])

        elif step.tool_name == "generate_timeline_blueprint":
            scene_out = step_outputs.get("plan_scenes_shots") or {}
            if isinstance(scene_out.get("scenes"), list):
                args["scenes"] = scene_out["scenes"]

        elif step.tool_name == "create_video_project_draft":
            tl_out = step_outputs.get("build_timeline") or {}
            if isinstance(tl_out.get("timeline_json"), dict):
                args["timeline_json"] = tl_out["timeline_json"]

        elif step.tool_name in ("create_post_draft", "prepare_post_publication"):
            synth = step_outputs.get("synthesize_solution") or {}
            if synth.get("summary") and "caption" not in (mem.get("context") or {}):
                args["caption"] = str(synth["summary"])[:1800]

        elif step.tool_name == "format_content":
            args["sections"] = {
                "Phân tích": (step_outputs.get("diagnose_content") or {}).get("suggestions", []),
                "Bản viết lại": (step_outputs.get("rewrite_improved") or {}).get(
                    "primary_output", ""
                ),
                "Hook thay thế": (step_outputs.get("generate_alt_hooks") or {}).get("variants", []),
            }

        return args

    async def execute_task_until_pause_or_done(
        self, task_id: uuid.UUID, *, user_role: str = "USER"
    ) -> None:
        task = (
            await self._session.execute(select(AITask).where(AITask.id == task_id))
        ).scalar_one_or_none()
        if task is None or task.status in ("COMPLETED", "CANCELED"):
            return

        if task.started_at is None:
            task.started_at = datetime.now(UTC)
        task.status = "RUNNING"
        await self._session.commit()

        settings = get_settings()
        steps = (
            (
                await self._session.execute(
                    select(AITaskStep)
                    .where(AITaskStep.task_id == task.id)
                    .order_by(AITaskStep.step_order.asc())
                )
            )
            .scalars()
            .all()
        )

        # Load prior outputs for resume checkpoint consistency
        step_outputs: dict[str, dict[str, Any]] = {
            s.step_key: dict(s.output_json)
            for s in steps
            if s.status == "COMPLETED" and s.output_json
        }
        failed_steps: list[str] = [s.step_key for s in steps if s.status == "FAILED"]

        # Group by execution_group so parallel groups advance cleanly after dependencies
        groups_map: dict[int, list[AITaskStep]] = defaultdict(list)
        for st in steps:
            groups_map[st.execution_group].append(st)

        for grp_idx in sorted(groups_map.keys()):
            for step in groups_map[grp_idx]:
                await self._session.refresh(task)
                if task.cancel_requested:
                    await self._mark_task_canceled(task, steps)
                    return

                elapsed = (datetime.now(UTC) - _ensure_utc(task.started_at)).total_seconds()
                if elapsed > settings.ai_agent_task_timeout_seconds:
                    await self._fail_task(
                        task, "Nhiệm vụ vượt quá thời gian thực thi tối đa cho phép."
                    )
                    return

                if task.estimated_cost_usd >= task.max_budget_usd:
                    await self._fail_task(
                        task, f"Dừng do vượt ngân sách cho phép (${task.max_budget_usd:.2f})."
                    )
                    return

                if step.status in ("COMPLETED", "SKIPPED"):
                    continue

                # Dependency safety
                dep_failed = any(
                    next((x.status for x in steps if x.step_key == dep), "PENDING")
                    in ("FAILED", "CANCELED")
                    for dep in step.depends_on_json
                )
                if dep_failed:
                    step.status = "FAILED"
                    step.error_message = "Bước phụ thuộc trước đó bị lỗi hoặc bị hủy."
                    failed_steps.append(step.step_key)
                    await self._fail_task(task, step.error_message)
                    return

                # Conditional step evaluation
                if step.condition_expr == "needs_refinement" and not bool(
                    (task.memory_json or {}).get("needs_refinement", False)
                ):
                    step.status = "SKIPPED"
                    step.completed_at = datetime.now(UTC)
                    step.output_json = {
                        "skipped": True,
                        "reason": "Chất lượng đạt ngưỡng >= 85/100",
                    }
                    await self._session.commit()
                    continue

                # Agent enablement check
                agent_row = (
                    await self._session.execute(
                        select(AIAgent).where(AIAgent.name == step.agent_name)
                    )
                ).scalar_one_or_none()
                if agent_row is not None and agent_row.status != "ACTIVE":
                    step.status = "FAILED"
                    step.error_message = f"Agent '{step.agent_name}' đang tạm tắt."
                    await self._fail_task(task, step.error_message)
                    return

                # Build concrete args from task memory & upstream step outputs
                step.input_json = await self._enrich_step_input(task, step, step_outputs)

                # Approval checkpoint (Human-in-the-Loop)
                approved_record_id: uuid.UUID | None = None
                if step.requires_approval:
                    existing_apr = (
                        await self._session.execute(
                            select(AIApproval)
                            .where(
                                AIApproval.task_id == task.id,
                                AIApproval.step_id == step.id,
                            )
                            .order_by(AIApproval.created_at.desc())
                            .limit(1)
                        )
                    ).scalar_one_or_none()

                    if existing_apr is None:
                        apr = AIApproval(
                            id=generate_uuid7(),
                            task_id=task.id,
                            step_id=step.id,
                            user_id=task.user_id,
                            action_type=step.tool_name,
                            action_summary=step.title,
                            action_payload_json=step.input_json,
                            impact_scope=f"Tác động tới tài nguyên cá nhân ({step.tool_name})",
                            risk_level=TOOL_CATALOG[step.tool_name].risk_level,
                            status="PENDING",
                            expires_at=datetime.now(UTC)
                            + timedelta(minutes=settings.ai_agent_approval_ttl_minutes),
                        )
                        self._session.add(apr)
                        step.status = "WAITING_APPROVAL"
                        step.approval_status = "PENDING"
                        task.status = "WAITING_APPROVAL"
                        self._record_event_in_memory(
                            task,
                            "approval_required",
                            {
                                "approval_id": str(apr.id),
                                "step_key": step.step_key,
                                "action_type": step.tool_name,
                                "summary": step.title,
                            },
                        )
                        await self._audit(
                            user_id=task.user_id,
                            task_id=task.id,
                            actor_type="SYSTEM",
                            action="APPROVAL_REQUESTED",
                            metadata={"approval_id": str(apr.id), "tool": step.tool_name},
                        )
                        await self._session.commit()
                        with contextlib.suppress(Exception):
                            await NotificationService(self._session).create_and_push(
                                recipient_id=task.user_id,
                                actor_id=None,
                                notif_type="AI_AGENT_APPROVAL",
                                category="AI_AGENT",
                                entity_type="ai_task",
                                entity_id=task.id,
                                payload_json={"text": f"AI Agent chờ phê duyệt: {step.title}"},
                            )
                        return

                    if existing_apr.status == "REJECTED":
                        step.status = "SKIPPED"
                        step.approval_status = "REJECTED"
                        step.completed_at = datetime.now(UTC)
                        step.output_json = {"rejected_by_user": True}
                        await self._session.commit()
                        continue
                    if existing_apr.status != "APPROVED":
                        task.status = "WAITING_APPROVAL"
                        await self._session.commit()
                        return
                    approved_record_id = existing_apr.id

                # Execute step with retry support
                step.status = "RUNNING"
                step.started_at = datetime.now(UTC)
                self._record_event_in_memory(
                    task,
                    "step_started",
                    {
                        "step_key": step.step_key,
                        "step_order": step.step_order,
                        "agent": step.agent_name,
                        "tool": step.tool_name,
                    },
                )
                await self._session.commit()

                last_err: str | None = None
                success_out: dict[str, Any] | None = None
                for attempt in range(step.max_retries + 1):
                    try:
                        out = await self._tool_executor.execute_tool(
                            task_id=task.id,
                            step_id=step.id,
                            user_id=task.user_id,
                            user_role=user_role,
                            agent_name=step.agent_name,
                            tool_name=step.tool_name,
                            args=step.input_json,
                            idempotency_key=f"agent:{task.id}:{step.step_key}",
                            requested_model=task.model,
                            approval_id=approved_record_id,
                        )
                        verdict = self._evaluator.evaluate_step_output(
                            step_key=step.step_key, tool_name=step.tool_name, output=out
                        )
                        if verdict.passed:
                            success_out = out
                            mem = dict(task.memory_json or {})
                            if step.tool_name == "analyze_content":
                                mem["needs_refinement"] = verdict.needs_refinement
                                mem["last_quality_score"] = verdict.score
                            mem[f"step:{step.step_key}"] = out
                            task.memory_json = mem
                            break
                        last_err = "; ".join(verdict.issues)
                    except Exception as exc:
                        last_err = str(exc)
                    step.retry_count = attempt + 1
                    await self._session.commit()

                if success_out is None:
                    step.status = "FAILED"
                    step.error_message = last_err or "Bước thực thi thất bại."
                    step.completed_at = datetime.now(UTC)
                    failed_steps.append(step.step_key)
                    self._record_event_in_memory(
                        task,
                        "step_failed",
                        {"step_key": step.step_key, "error": step.error_message},
                    )
                    await self._fail_task(task, step.error_message)
                    return

                step.status = "COMPLETED"
                step.output_json = success_out
                step.completed_at = datetime.now(UTC)
                step_outputs[step.step_key] = success_out
                if "tokens" in success_out:
                    task.total_tokens += int(success_out["tokens"])
                if "cost_usd" in success_out:
                    task.estimated_cost_usd = round(
                        task.estimated_cost_usd + float(success_out["cost_usd"]), 6
                    )
                self._record_event_in_memory(
                    task,
                    "step_completed",
                    {
                        "step_key": step.step_key,
                        "step_order": step.step_order,
                        "tool": step.tool_name,
                    },
                )
                await self._session.commit()

        # Final Synthesis & Evaluation
        evaluation = self._evaluator.evaluate_task(
            goal=task.goal, step_outputs=step_outputs, failed_steps=failed_steps
        )
        task.evaluation_json = evaluation
        task.result_json = {
            "summary": f"Đã hoàn tất {len(step_outputs)}/{len(steps)} bước thực thi thực tế.",
            "workflow_slug": task.workflow_slug,
            "outputs": step_outputs,
        }
        task.status = "COMPLETED" if evaluation["passed"] else "FAILED"
        task.completed_at = datetime.now(UTC)
        self._record_event_in_memory(
            task,
            "task_completed" if task.status == "COMPLETED" else "task_failed",
            {"status": task.status, "completed_steps": len(step_outputs)},
        )
        await self._audit(
            user_id=task.user_id,
            task_id=task.id,
            actor_type="SYSTEM",
            action=f"AGENT_TASK_{task.status}",
            metadata={"steps_completed": len(step_outputs)},
        )
        await self._session.commit()
        with contextlib.suppress(Exception):
            await event_bus.publish(
                DomainEvent(
                    event_name="ai_agent.task_finished",
                    payload={
                        "user_id": str(task.user_id),
                        "task_id": str(task.id),
                        "status": task.status,
                        "title": task.title,
                    },
                )
            )

    async def _fail_task(self, task: AITask, message: str) -> None:
        task.status = "FAILED"
        task.error_message = message
        task.completed_at = datetime.now(UTC)
        self._record_event_in_memory(task, "task_failed", {"error": message})
        await self._audit(
            user_id=task.user_id,
            task_id=task.id,
            actor_type="SYSTEM",
            action="AGENT_TASK_FAILED",
            metadata={"error": message[:300]},
        )
        await self._session.commit()
        with contextlib.suppress(Exception):
            await event_bus.publish(
                DomainEvent(
                    event_name="ai_agent.task_finished",
                    payload={
                        "user_id": str(task.user_id),
                        "task_id": str(task.id),
                        "status": "FAILED",
                        "title": task.title,
                    },
                )
            )

    async def _mark_task_canceled(self, task: AITask, steps: Sequence[AITaskStep]) -> None:
        now = datetime.now(UTC)
        for st in steps:
            if st.status in ("PENDING", "QUEUED", "RUNNING", "WAITING_APPROVAL"):
                st.status = "CANCELED"
                st.completed_at = now
        task.status = "CANCELED"
        task.completed_at = now
        self._record_event_in_memory(task, "task_canceled", {"reason": "Người dùng hủy tác vụ."})
        await self._audit(
            user_id=task.user_id,
            task_id=task.id,
            actor_type="USER",
            action="AGENT_TASK_CANCELED",
            metadata={},
        )
        await self._session.commit()

    async def list_tasks(
        self, user_id: uuid.UUID, *, status: str | None = None, limit: int = 30
    ) -> list[AgentTaskOut]:
        stmt = select(AITask).where(AITask.user_id == user_id)
        if status:
            stmt = stmt.where(AITask.status == status.upper())
        rows = (
            (await self._session.execute(stmt.order_by(AITask.created_at.desc()).limit(limit)))
            .scalars()
            .all()
        )
        out: list[AgentTaskOut] = []
        for t in rows:
            steps = (
                (await self._session.execute(select(AITaskStep).where(AITaskStep.task_id == t.id)))
                .scalars()
                .all()
            )
            out.append(self._to_task_out(t, steps))
        return out

    async def get_task_detail(self, user_id: uuid.UUID, task_id: uuid.UUID) -> AgentTaskDetailOut:
        task = await self._get_owned_task(user_id, task_id)
        steps = (
            (
                await self._session.execute(
                    select(AITaskStep)
                    .where(AITaskStep.task_id == task.id)
                    .order_by(AITaskStep.step_order.asc())
                )
            )
            .scalars()
            .all()
        )
        approvals = (
            (
                await self._session.execute(
                    select(AIApproval)
                    .where(AIApproval.task_id == task.id)
                    .order_by(AIApproval.created_at.asc())
                )
            )
            .scalars()
            .all()
        )
        executions = (
            (
                await self._session.execute(
                    select(AIToolExecution)
                    .where(AIToolExecution.task_id == task.id)
                    .order_by(AIToolExecution.created_at.asc())
                )
            )
            .scalars()
            .all()
        )
        base = self._to_task_out(task, steps)
        return AgentTaskDetailOut(
            **base.model_dump(),
            steps=[self._to_step_out(s) for s in steps],
            approvals=[self._to_approval_out(a) for a in approvals],
            tool_executions=[
                ToolExecutionOut(
                    id=ex.id,
                    task_id=ex.task_id,
                    step_id=ex.step_id,
                    tool_name=ex.tool_name,
                    idempotency_key=ex.idempotency_key,
                    status=ex.status,
                    duration_ms=ex.duration_ms,
                    output_json=dict(ex.output_json),
                    error_message=ex.error_message,
                    created_at=ex.created_at,
                )
                for ex in executions
            ],
        )

    async def cancel_task(self, user_id: uuid.UUID, task_id: uuid.UUID) -> AgentTaskDetailOut:
        task = await self._get_owned_task(user_id, task_id)
        if task.status in ("COMPLETED", "CANCELED"):
            return await self.get_task_detail(user_id, task_id)
        task.cancel_requested = True
        steps = (
            (await self._session.execute(select(AITaskStep).where(AITaskStep.task_id == task.id)))
            .scalars()
            .all()
        )
        pending_aprs = (
            (
                await self._session.execute(
                    select(AIApproval).where(
                        AIApproval.task_id == task.id, AIApproval.status == "PENDING"
                    )
                )
            )
            .scalars()
            .all()
        )
        for apr in pending_aprs:
            apr.status = "EXPIRED"
        await self._mark_task_canceled(task, list(steps))
        return await self.get_task_detail(user_id, task_id)

    async def resume_task(
        self,
        *,
        user_id: uuid.UUID,
        user_role: str,
        task_id: uuid.UUID,
    ) -> AgentTaskDetailOut:
        await self._ensure_ai_enabled()
        task = await self._get_owned_task(user_id, task_id)
        if task.status == "COMPLETED":
            return await self.get_task_detail(user_id, task_id)
        if task.status == "CANCELED":
            raise ValidationAppError(
                code="TASK_CANCELED", message="Tác vụ đã bị hủy, không thể tiếp tục."
            )

        # Reset interrupted RUNNING steps to PENDING (idempotency protects against duplicate writes)
        steps = (
            (await self._session.execute(select(AITaskStep).where(AITaskStep.task_id == task.id)))
            .scalars()
            .all()
        )
        for st in steps:
            if st.status == "RUNNING":
                st.status = "PENDING"
        task.status = "QUEUED"
        task.error_message = None
        await self._audit(
            user_id=user_id,
            task_id=task.id,
            actor_type="USER",
            action="AGENT_TASK_RESUMED",
            metadata={},
        )
        await self._session.commit()
        await self.execute_task_until_pause_or_done(task.id, user_role=user_role)
        return await self.get_task_detail(user_id, task_id)

    async def list_approvals(
        self, user_id: uuid.UUID, *, status: str | None = None
    ) -> list[ApprovalOut]:
        stmt = select(AIApproval).where(AIApproval.user_id == user_id)
        if status:
            stmt = stmt.where(AIApproval.status == status.upper())
        rows = (
            (await self._session.execute(stmt.order_by(AIApproval.created_at.desc()).limit(50)))
            .scalars()
            .all()
        )
        now = datetime.now(UTC)
        changed = False
        for apr in rows:
            if apr.status == "PENDING" and now > _ensure_utc(apr.expires_at):
                apr.status = "EXPIRED"
                changed = True
        if changed:
            await self._session.commit()
        return [self._to_approval_out(a) for a in rows]

    async def _require_owned_approval(
        self, user_id: uuid.UUID, approval_id: uuid.UUID
    ) -> AIApproval:
        apr = (
            await self._session.execute(select(AIApproval).where(AIApproval.id == approval_id))
        ).scalar_one_or_none()
        if apr is None:
            raise NotFoundError(code="APPROVAL_NOT_FOUND", message="Không tìm thấy yêu cầu duyệt.")
        if apr.user_id != user_id:
            raise ForbiddenError(code="FORBIDDEN", message="Bạn không có quyền xử lý yêu cầu này.")
        return apr

    async def approve_action(
        self,
        *,
        user_id: uuid.UUID,
        user_role: str,
        approval_id: uuid.UUID,
        payload: ApprovalDecisionRequest,
    ) -> AgentTaskDetailOut:
        apr = await self._require_owned_approval(user_id, approval_id)
        if apr.status != "PENDING":
            raise ValidationAppError(
                code="APPROVAL_NOT_PENDING",
                message=f"Yêu cầu phê duyệt đã ở trạng thái {apr.status}.",
            )
        if datetime.now(UTC) > _ensure_utc(apr.expires_at):
            apr.status = "EXPIRED"
            await self._session.commit()
            raise ValidationAppError(
                code="APPROVAL_EXPIRED",
                message="Yêu cầu phê duyệt đã hết hạn.",
            )

        step = (
            await self._session.execute(select(AITaskStep).where(AITaskStep.id == apr.step_id))
        ).scalar_one()
        if payload.edited_payload:
            merged = dict(step.input_json or {})
            for key in ("title", "caption", "hashtags", "visibility", "aspect_ratio"):
                if key in payload.edited_payload:
                    merged[key] = payload.edited_payload[key]
            step.input_json = merged
            apr.action_payload_json = merged

        apr.status = "APPROVED"
        apr.decision_reason = payload.reason
        apr.approved_at = datetime.now(UTC)
        step.approval_status = "APPROVED"

        await self._audit(
            user_id=user_id,
            task_id=apr.task_id,
            actor_type="USER",
            action="APPROVAL_GRANTED",
            metadata={"approval_id": str(apr.id), "action_type": apr.action_type},
        )
        await self._session.commit()

        await self.execute_task_until_pause_or_done(apr.task_id, user_role=user_role)
        return await self.get_task_detail(user_id=user_id, task_id=apr.task_id)

    async def reject_action(
        self,
        *,
        user_id: uuid.UUID,
        user_role: str,
        approval_id: uuid.UUID,
        payload: ApprovalDecisionRequest,
    ) -> AgentTaskDetailOut:
        apr = await self._require_owned_approval(user_id, approval_id)
        if apr.status != "PENDING":
            raise ValidationAppError(
                code="APPROVAL_NOT_PENDING",
                message=f"Yêu cầu phê duyệt đã ở trạng thái {apr.status}.",
            )

        apr.status = "REJECTED"
        apr.decision_reason = payload.reason or "Người dùng từ chối thao tác."
        step = (
            await self._session.execute(select(AITaskStep).where(AITaskStep.id == apr.step_id))
        ).scalar_one()
        step.approval_status = "REJECTED"
        step.status = "SKIPPED"
        step.completed_at = datetime.now(UTC)

        await self._audit(
            user_id=user_id,
            task_id=apr.task_id,
            actor_type="USER",
            action="APPROVAL_REJECTED",
            metadata={"approval_id": str(apr.id), "reason": apr.decision_reason},
        )
        await self._session.commit()

        await self.execute_task_until_pause_or_done(apr.task_id, user_role=user_role)
        return await self.get_task_detail(user_id=user_id, task_id=apr.task_id)

    async def stream_task_events(
        self, *, user_id: uuid.UUID, task_id: uuid.UUID
    ) -> AsyncGenerator[dict[str, Any], None]:
        task = await self._get_owned_task(user_id, task_id)
        past = list((task.memory_json or {}).get("_events") or [])
        for ev in past:
            yield ev

        if task.status in ("COMPLETED", "FAILED", "CANCELED"):
            return

        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=64)
        _TASK_EVENT_SUBSCRIBERS[task.id].append(q)
        try:
            for _ in range(40):
                try:
                    ev = await asyncio.wait_for(q.get(), timeout=1.5)
                    yield ev
                    if ev.get("event") in ("task_completed", "task_failed", "task_canceled"):
                        break
                except TimeoutError:
                    yield {"event": "heartbeat", "data": {"status": task.status}}
                    await self._session.refresh(task)
                    if task.status in ("COMPLETED", "FAILED", "CANCELED"):
                        yield {
                            "event": f"task_{task.status.lower()}",
                            "data": {"status": task.status},
                        }
                        break
        finally:
            if q in _TASK_EVENT_SUBSCRIBERS.get(task.id, []):
                _TASK_EVENT_SUBSCRIBERS[task.id].remove(q)

    # Admin Management Helpers
    async def admin_create_agent(
        self, *, actor_id: uuid.UUID, payload: AdminCreateAgentRequest
    ) -> AgentRegistryOut:
        await ensure_agent_platform_seeded(self._session)
        exists = (
            await self._session.execute(select(AIAgent).where(AIAgent.name == payload.name))
        ).scalar_one_or_none()
        if exists is not None:
            raise ValidationAppError(
                code="AGENT_EXISTS", message=f"Agent '{payload.name}' đã tồn tại."
            )
        for t in payload.allowed_tools:
            if t not in TOOL_CATALOG:
                raise ValidationAppError(
                    code="TOOL_NOT_ALLOWED", message=f"Tool '{t}' không hợp lệ."
                )
        row = AIAgent(
            id=generate_uuid7(),
            name=payload.name,
            display_name=payload.display_name,
            description=payload.description,
            version=payload.version,
            capabilities_json=payload.capabilities,
            allowed_tools_json=payload.allowed_tools,
            configuration_json={},
            permission_scope=payload.permission_scope,
            timeout_seconds=payload.timeout_seconds,
            status="ACTIVE",
        )
        self._session.add(row)
        await self._audit(
            user_id=actor_id,
            task_id=None,
            actor_type="ADMIN",
            action="ADMIN_AGENT_CREATED",
            metadata={"agent": payload.name},
        )
        await self._session.commit()
        return await self.get_agent(payload.name, "ADMIN")

    async def admin_update_agent(
        self, *, actor_id: uuid.UUID, agent_id_or_name: str, payload: AdminUpdateAgentRequest
    ) -> AgentRegistryOut:
        await ensure_agent_platform_seeded(self._session)
        row = (
            await self._session.execute(select(AIAgent).where(AIAgent.name == agent_id_or_name))
        ).scalar_one_or_none()
        if row is None:
            try:
                uid = uuid.UUID(agent_id_or_name)
                row = (
                    await self._session.execute(select(AIAgent).where(AIAgent.id == uid))
                ).scalar_one_or_none()
            except ValueError:
                pass
        if row is None:
            raise NotFoundError(code="AGENT_NOT_FOUND", message="Không tìm thấy Agent.")

        if payload.display_name is not None:
            row.display_name = payload.display_name
        if payload.description is not None:
            row.description = payload.description
        if payload.status is not None:
            row.status = payload.status
        if payload.timeout_seconds is not None:
            row.timeout_seconds = payload.timeout_seconds
        if payload.allowed_tools is not None:
            for t in payload.allowed_tools:
                if t not in TOOL_CATALOG:
                    raise ValidationAppError(
                        code="TOOL_NOT_ALLOWED", message=f"Tool '{t}' không hợp lệ."
                    )
            row.allowed_tools_json = payload.allowed_tools

        await self._audit(
            user_id=actor_id,
            task_id=None,
            actor_type="ADMIN",
            action="ADMIN_AGENT_UPDATED",
            metadata={"agent": row.name, "status": row.status, "reason": payload.reason},
        )
        await self._session.commit()
        return await self.get_agent(row.name, "ADMIN")

    async def admin_update_tool(
        self, *, actor_id: uuid.UUID, tool_name: str, payload: AdminUpdateToolRequest
    ) -> AgentToolOut:
        await ensure_agent_platform_seeded(self._session)
        row = (
            await self._session.execute(select(AIToolConfig).where(AIToolConfig.name == tool_name))
        ).scalar_one_or_none()
        if row is None:
            raise NotFoundError(code="TOOL_NOT_FOUND", message="Không tìm thấy Tool.")
        if payload.enabled is not None:
            row.enabled = payload.enabled
        if payload.requires_approval is not None:
            row.requires_approval = payload.requires_approval
        if payload.timeout_seconds is not None:
            row.timeout_seconds = payload.timeout_seconds
        await self._audit(
            user_id=actor_id,
            task_id=None,
            actor_type="ADMIN",
            action="ADMIN_TOOL_UPDATED",
            metadata={"tool": row.name, "enabled": row.enabled, "reason": payload.reason},
        )
        await self._session.commit()
        return AgentToolOut(
            name=row.name,
            category=row.category,
            description=row.description,
            input_schema=dict(row.input_schema_json),
            output_schema=dict(row.output_schema_json),
            permission_scope=row.permission_scope,
            risk_level=row.risk_level,
            requires_approval=row.requires_approval,
            idempotent=row.idempotent,
            timeout_seconds=row.timeout_seconds,
            max_retries=row.max_retries,
            enabled=row.enabled,
        )

    async def admin_update_workflow(
        self, *, actor_id: uuid.UUID, workflow_id_or_slug: str, payload: AdminUpdateWorkflowRequest
    ) -> WorkflowOut:
        await ensure_agent_platform_seeded(self._session)
        row = (
            await self._session.execute(
                select(AIWorkflow).where(AIWorkflow.slug == workflow_id_or_slug)
            )
        ).scalar_one_or_none()
        if row is None:
            try:
                uid = uuid.UUID(workflow_id_or_slug)
                row = (
                    await self._session.execute(select(AIWorkflow).where(AIWorkflow.id == uid))
                ).scalar_one_or_none()
            except ValueError:
                pass
        if row is None:
            raise NotFoundError(code="WORKFLOW_NOT_FOUND", message="Không tìm thấy Workflow.")
        if payload.status is not None:
            row.status = payload.status
        if payload.description is not None:
            row.description = payload.description
        await self._audit(
            user_id=actor_id,
            task_id=None,
            actor_type="ADMIN",
            action="ADMIN_WORKFLOW_UPDATED",
            metadata={"workflow": row.slug, "status": row.status, "reason": payload.reason},
        )
        await self._session.commit()
        return await self.get_workflow(row.slug)

    async def admin_executions_and_analytics(
        self, *, limit: int = 50
    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        tasks = (
            (
                await self._session.execute(
                    select(AITask).order_by(AITask.created_at.desc()).limit(limit)
                )
            )
            .scalars()
            .all()
        )
        all_tasks = (await self._session.execute(select(AITask))).scalars().all()
        by_status: dict[str, int] = {}
        total_cost = 0.0
        total_tokens = 0
        for t in all_tasks:
            by_status[t.status] = by_status.get(t.status, 0) + 1
            total_cost += float(t.estimated_cost_usd)
            total_tokens += int(t.total_tokens)

        aprs = (await self._session.execute(select(AIApproval))).scalars().all()
        apr_stats: dict[str, int] = {}
        for a in aprs:
            apr_stats[a.status] = apr_stats.get(a.status, 0) + 1

        audits = (
            (
                await self._session.execute(
                    select(AIAgentAuditLog).order_by(AIAgentAuditLog.created_at.desc()).limit(40)
                )
            )
            .scalars()
            .all()
        )

        # Mask private goal/prompt snippet for Admin privacy isolation
        executions_list = [
            {
                "id": str(t.id),
                "user_id": str(t.user_id),
                "workflow_slug": t.workflow_slug,
                "task_type": t.task_type,
                "status": t.status,
                "model": t.model,
                "estimated_cost_usd": t.estimated_cost_usd,
                "total_tokens": t.total_tokens,
                "error_message": t.error_message,
                "created_at": t.created_at.isoformat(),
                "completed_at": t.completed_at.isoformat() if t.completed_at else None,
            }
            for t in tasks
        ]
        analytics = {
            "total_tasks": len(all_tasks),
            "by_status": by_status,
            "total_tokens": total_tokens,
            "total_cost_usd": round(total_cost, 6),
            "approval_stats": apr_stats,
            "audit_logs": [
                AgentAuditLogOut(
                    id=al.id,
                    user_id=al.user_id,
                    task_id=al.task_id,
                    actor_type=al.actor_type,
                    action=al.action,
                    metadata=dict(al.metadata_json),
                    created_at=al.created_at,
                ).model_dump(mode="json")
                for al in audits
            ],
        }
        return executions_list, analytics

    def _to_step_out(self, s: AITaskStep) -> AgentTaskStepOut:
        return AgentTaskStepOut(
            id=s.id,
            step_order=s.step_order,
            step_key=s.step_key,
            title=s.title,
            agent_name=s.agent_name,
            tool_name=s.tool_name,
            execution_group=s.execution_group,
            depends_on=list(s.depends_on_json),
            condition_expr=s.condition_expr,
            requires_approval=s.requires_approval,
            input_json=dict(s.input_json),
            output_json=dict(s.output_json),
            status=s.status,
            approval_status=s.approval_status,
            retry_count=s.retry_count,
            max_retries=s.max_retries,
            error_message=s.error_message,
            started_at=s.started_at,
            completed_at=s.completed_at,
        )

    def _to_approval_out(self, a: AIApproval) -> ApprovalOut:
        return ApprovalOut(
            id=a.id,
            task_id=a.task_id,
            step_id=a.step_id,
            user_id=a.user_id,
            action_type=a.action_type,
            action_summary=a.action_summary,
            action_payload=dict(a.action_payload_json),
            impact_scope=a.impact_scope,
            risk_level=a.risk_level,
            status=a.status,
            decision_reason=a.decision_reason,
            expires_at=a.expires_at,
            approved_at=a.approved_at,
            created_at=a.created_at,
        )

    def _to_task_out(self, t: AITask, steps: Sequence[AITaskStep]) -> AgentTaskOut:
        total = len(steps)
        completed = sum(1 for s in steps if s.status in ("COMPLETED", "SKIPPED"))
        progress_pct = int(round((completed / total) * 100)) if total else 0
        return AgentTaskOut(
            id=t.id,
            user_id=t.user_id,
            conversation_id=t.conversation_id,
            workflow_slug=t.workflow_slug,
            title=t.title,
            goal=t.goal,
            task_type=t.task_type,
            status=t.status,
            priority=t.priority,
            model=t.model,
            progress_pct=progress_pct,
            completed_steps=completed,
            total_steps=total,
            plan=dict(t.plan_json),
            result=dict(t.result_json),
            evaluation=dict(t.evaluation_json),
            error_message=t.error_message,
            total_tokens=t.total_tokens,
            estimated_cost_usd=t.estimated_cost_usd,
            execution_mode=t.execution_mode,
            cancel_requested=t.cancel_requested,
            created_at=t.created_at,
            updated_at=t.updated_at,
            started_at=t.started_at,
            completed_at=t.completed_at,
        )


async def _run_agent_task_background(task_id: uuid.UUID, user_role: str, database_url: str) -> None:
    from core_shared.database import create_engine_and_sessionmaker

    engine, factory = create_engine_and_sessionmaker(database_url)
    try:
        async with factory() as session:
            await AgentOrchestrator(session).execute_task_until_pause_or_done(
                task_id, user_role=user_role
            )
    finally:
        await engine.dispose()
