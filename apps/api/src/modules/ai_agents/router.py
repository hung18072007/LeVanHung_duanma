import json
import uuid
from collections.abc import AsyncGenerator
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Body, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.database import get_db_session
from core_shared.schemas import ApiResponse
from modules.ai_agents.engine import AgentOrchestrator
from modules.ai_agents.schemas import (
    AdminCreateAgentRequest,
    AdminUpdateAgentRequest,
    AdminUpdateToolRequest,
    AdminUpdateWorkflowRequest,
    AgentRegistryOut,
    AgentTaskDetailOut,
    AgentTaskOut,
    AgentTaskStepOut,
    AgentToolOut,
    ApprovalDecisionRequest,
    ApprovalOut,
    CreateAgentTaskRequest,
    ExecuteWorkflowRequest,
    WorkflowOut,
)
from modules.ai_studio.agents import AGENT_SPECS
from modules.users_auth.dependencies import AuthenticatedUser, get_current_user, require_roles

router = APIRouter(prefix="/ai", tags=["AI Agent Platform"])
admin_agents_router = APIRouter(prefix="/admin", tags=["Admin AI Agents"])


@router.get("/agents", response_model=ApiResponse[list[AgentRegistryOut]])
async def list_agents(
    autonomous: bool | None = Query(default=None),
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[AgentRegistryOut]]:
    auto_list = await AgentOrchestrator(session).list_agents(current_user.role)
    if autonomous is True:
        return ApiResponse.ok(auto_list)

    legacy_items: list[AgentRegistryOut] = []
    for spec in AGENT_SPECS.values():
        accessible = not spec.required_roles or current_user.role in spec.required_roles
        legacy_items.append(
            AgentRegistryOut(
                id=None,
                name=spec.name,
                display_name=spec.display_name,
                description=spec.description,
                version="1.0.0",
                capabilities=list(spec.allowed_tools),
                allowed_tools=list(spec.allowed_tools),
                allowed_actions=list(spec.allowed_actions),
                permission_scope=spec.required_roles[0] if spec.required_roles else "USER",
                timeout_seconds=45,
                status="ACTIVE",
                restricted=bool(spec.required_roles),
                accessible=accessible,
                is_autonomous=False,
            )
        )
    if autonomous is False:
        return ApiResponse.ok(legacy_items)
    return ApiResponse.ok([*auto_list, *legacy_items])


@router.get("/agents/{agent_id}", response_model=ApiResponse[AgentRegistryOut])
async def get_agent_detail(
    agent_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[AgentRegistryOut]:
    spec = AGENT_SPECS.get(agent_id)
    if spec is not None:
        accessible = not spec.required_roles or current_user.role in spec.required_roles
        return ApiResponse.ok(
            AgentRegistryOut(
                id=None,
                name=spec.name,
                display_name=spec.display_name,
                description=spec.description,
                version="1.0.0",
                capabilities=list(spec.allowed_tools),
                allowed_tools=list(spec.allowed_tools),
                allowed_actions=list(spec.allowed_actions),
                permission_scope=spec.required_roles[0] if spec.required_roles else "USER",
                timeout_seconds=45,
                status="ACTIVE",
                restricted=bool(spec.required_roles),
                accessible=accessible,
                is_autonomous=False,
            )
        )
    agent = await AgentOrchestrator(session).get_agent(agent_id, current_user.role)
    return ApiResponse.ok(agent)


@router.get("/agent-tools", response_model=ApiResponse[list[AgentToolOut]])
async def list_agent_tools(
    _: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[AgentToolOut]]:
    tools = await AgentOrchestrator(session).list_tools()
    return ApiResponse.ok(tools)


@router.post("/agent-tasks", status_code=201, response_model=ApiResponse[AgentTaskDetailOut])
async def create_agent_task(
    payload: CreateAgentTaskRequest,
    background_tasks: BackgroundTasks,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[AgentTaskDetailOut]:
    detail = await AgentOrchestrator(session).create_task(
        user_id=current_user.id,
        user_role=current_user.role,
        payload=payload,
        background_scheduler=background_tasks,
    )
    return ApiResponse.ok(detail)


@router.get("/agent-tasks", response_model=ApiResponse[list[AgentTaskOut]])
async def list_agent_tasks(
    status: str | None = Query(default=None),
    limit: int = Query(default=30, ge=1, le=100),
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[AgentTaskOut]]:
    rows = await AgentOrchestrator(session).list_tasks(current_user.id, status=status, limit=limit)
    return ApiResponse.ok(rows)


@router.get("/agent-tasks/{task_id}", response_model=ApiResponse[AgentTaskDetailOut])
async def get_agent_task(
    task_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[AgentTaskDetailOut]:
    detail = await AgentOrchestrator(session).get_task_detail(current_user.id, task_id)
    return ApiResponse.ok(detail)


@router.get("/agent-tasks/{task_id}/plan", response_model=ApiResponse[dict[str, Any]])
async def get_agent_task_plan(
    task_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, Any]]:
    detail = await AgentOrchestrator(session).get_task_detail(current_user.id, task_id)
    return ApiResponse.ok(detail.plan)


@router.get("/agent-tasks/{task_id}/steps", response_model=ApiResponse[list[AgentTaskStepOut]])
async def get_agent_task_steps(
    task_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[AgentTaskStepOut]]:
    detail = await AgentOrchestrator(session).get_task_detail(current_user.id, task_id)
    return ApiResponse.ok(detail.steps)


@router.get("/agent-tasks/{task_id}/events", response_model=None)
async def stream_agent_task_events(
    task_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> StreamingResponse:
    orchestrator = AgentOrchestrator(session)
    # Verify ownership upfront before returning stream
    await orchestrator.get_task_detail(current_user.id, task_id)

    async def _sse() -> AsyncGenerator[str, None]:
        async for ev in orchestrator.stream_task_events(user_id=current_user.id, task_id=task_id):
            ev_name = str(ev.get("event") or "message")
            yield f"event: {ev_name}\ndata: {json.dumps(ev, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        _sse(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )


@router.post("/agent-tasks/{task_id}/cancel", response_model=ApiResponse[AgentTaskDetailOut])
async def cancel_agent_task(
    task_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[AgentTaskDetailOut]:
    detail = await AgentOrchestrator(session).cancel_task(current_user.id, task_id)
    return ApiResponse.ok(detail)


@router.post("/agent-tasks/{task_id}/resume", response_model=ApiResponse[AgentTaskDetailOut])
async def resume_agent_task(
    task_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[AgentTaskDetailOut]:
    detail = await AgentOrchestrator(session).resume_task(
        user_id=current_user.id, user_role=current_user.role, task_id=task_id
    )
    return ApiResponse.ok(detail)


@router.get("/approvals", response_model=ApiResponse[list[ApprovalOut]])
async def list_approvals(
    status: str | None = Query(default=None),
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[ApprovalOut]]:
    rows = await AgentOrchestrator(session).list_approvals(current_user.id, status=status)
    return ApiResponse.ok(rows)


@router.post("/approvals/{approval_id}/approve", response_model=ApiResponse[AgentTaskDetailOut])
async def approve_agent_action(
    approval_id: uuid.UUID,
    payload: ApprovalDecisionRequest = Body(default_factory=ApprovalDecisionRequest),
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[AgentTaskDetailOut]:
    detail = await AgentOrchestrator(session).approve_action(
        user_id=current_user.id,
        user_role=current_user.role,
        approval_id=approval_id,
        payload=payload,
    )
    return ApiResponse.ok(detail)


@router.post("/approvals/{approval_id}/reject", response_model=ApiResponse[AgentTaskDetailOut])
async def reject_agent_action(
    approval_id: uuid.UUID,
    payload: ApprovalDecisionRequest = Body(default_factory=ApprovalDecisionRequest),
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[AgentTaskDetailOut]:
    detail = await AgentOrchestrator(session).reject_action(
        user_id=current_user.id,
        user_role=current_user.role,
        approval_id=approval_id,
        payload=payload,
    )
    return ApiResponse.ok(detail)


@router.get("/workflows", response_model=ApiResponse[list[WorkflowOut]])
async def list_workflows(
    _: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[WorkflowOut]]:
    rows = await AgentOrchestrator(session).list_workflows()
    return ApiResponse.ok(rows)


@router.get("/workflows/{workflow_id}", response_model=ApiResponse[WorkflowOut])
async def get_workflow(
    workflow_id: str,
    _: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[WorkflowOut]:
    wf = await AgentOrchestrator(session).get_workflow(workflow_id)
    return ApiResponse.ok(wf)


@router.post(
    "/workflows/{workflow_id}/execute",
    status_code=201,
    response_model=ApiResponse[AgentTaskDetailOut],
)
async def execute_workflow(
    workflow_id: str,
    payload: ExecuteWorkflowRequest = Body(default_factory=ExecuteWorkflowRequest),
    background_tasks: BackgroundTasks = BackgroundTasks(),
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[AgentTaskDetailOut]:
    detail = await AgentOrchestrator(session).execute_workflow(
        user_id=current_user.id,
        user_role=current_user.role,
        workflow_id_or_slug=workflow_id,
        payload=payload,
        background_scheduler=background_tasks,
    )
    return ApiResponse.ok(detail)


# Admin AI Agent Platform Operations (/api/v1/admin/ai-agents*)
@admin_agents_router.get("/ai-agents", response_model=ApiResponse[list[AgentRegistryOut]])
async def admin_list_ai_agents(
    actor: AuthenticatedUser = Depends(require_roles("ADMIN", "SUPER_ADMIN")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[AgentRegistryOut]]:
    return ApiResponse.ok(await AgentOrchestrator(session).list_agents(actor.role))


@admin_agents_router.post(
    "/ai-agents", status_code=201, response_model=ApiResponse[AgentRegistryOut]
)
async def admin_create_ai_agent(
    payload: AdminCreateAgentRequest,
    actor: AuthenticatedUser = Depends(require_roles("ADMIN", "SUPER_ADMIN")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[AgentRegistryOut]:
    return ApiResponse.ok(
        await AgentOrchestrator(session).admin_create_agent(actor_id=actor.id, payload=payload)
    )


@admin_agents_router.patch("/ai-agents/{agent_id}", response_model=ApiResponse[AgentRegistryOut])
async def admin_update_ai_agent(
    agent_id: str,
    payload: AdminUpdateAgentRequest,
    actor: AuthenticatedUser = Depends(require_roles("ADMIN", "SUPER_ADMIN")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[AgentRegistryOut]:
    return ApiResponse.ok(
        await AgentOrchestrator(session).admin_update_agent(
            actor_id=actor.id, agent_id_or_name=agent_id, payload=payload
        )
    )


@admin_agents_router.get("/ai-tools", response_model=ApiResponse[list[AgentToolOut]])
async def admin_list_ai_tools(
    _: AuthenticatedUser = Depends(require_roles("ADMIN", "SUPER_ADMIN")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[AgentToolOut]]:
    return ApiResponse.ok(await AgentOrchestrator(session).list_tools())


@admin_agents_router.patch("/ai-tools/{tool_name}", response_model=ApiResponse[AgentToolOut])
async def admin_update_ai_tool(
    tool_name: str,
    payload: AdminUpdateToolRequest,
    actor: AuthenticatedUser = Depends(require_roles("ADMIN", "SUPER_ADMIN")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[AgentToolOut]:
    return ApiResponse.ok(
        await AgentOrchestrator(session).admin_update_tool(
            actor_id=actor.id, tool_name=tool_name, payload=payload
        )
    )


@admin_agents_router.get("/ai-workflows", response_model=ApiResponse[list[WorkflowOut]])
async def admin_list_ai_workflows(
    _: AuthenticatedUser = Depends(require_roles("ADMIN", "SUPER_ADMIN")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[WorkflowOut]]:
    return ApiResponse.ok(await AgentOrchestrator(session).list_workflows())


@admin_agents_router.patch("/ai-workflows/{workflow_id}", response_model=ApiResponse[WorkflowOut])
async def admin_update_ai_workflow(
    workflow_id: str,
    payload: AdminUpdateWorkflowRequest,
    actor: AuthenticatedUser = Depends(require_roles("ADMIN", "SUPER_ADMIN")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[WorkflowOut]:
    return ApiResponse.ok(
        await AgentOrchestrator(session).admin_update_workflow(
            actor_id=actor.id, workflow_id_or_slug=workflow_id, payload=payload
        )
    )


@admin_agents_router.get("/ai-agent-executions", response_model=ApiResponse[list[dict[str, Any]]])
async def admin_list_agent_executions(
    limit: int = Query(default=50, ge=1, le=200),
    _: AuthenticatedUser = Depends(require_roles("ADMIN", "SUPER_ADMIN")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[dict[str, Any]]]:
    executions, _analytics = await AgentOrchestrator(session).admin_executions_and_analytics(
        limit=limit
    )
    return ApiResponse.ok(executions)


@admin_agents_router.get("/ai-agent-analytics", response_model=ApiResponse[dict[str, Any]])
async def admin_agent_analytics(
    _: AuthenticatedUser = Depends(require_roles("ADMIN", "SUPER_ADMIN")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, Any]]:
    _executions, analytics = await AgentOrchestrator(session).admin_executions_and_analytics(
        limit=50
    )
    return ApiResponse.ok(analytics)
