import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class AgentRegistryOut(BaseModel):
    id: uuid.UUID | None = None
    name: str
    display_name: str
    description: str
    version: str = "1.0.0"
    capabilities: list[str] = Field(default_factory=list)
    allowed_tools: list[str] = Field(default_factory=list)
    allowed_actions: list[str] = Field(default_factory=list)
    permission_scope: str = "USER"
    timeout_seconds: int = 60
    status: str = "ACTIVE"
    restricted: bool = False
    accessible: bool = True
    is_autonomous: bool = True


class AdminCreateAgentRequest(BaseModel):
    name: str = Field(min_length=2, max_length=64, pattern="^[a-z0-9_]+$")
    display_name: str = Field(min_length=2, max_length=120)
    description: str = Field(min_length=4, max_length=500)
    version: str = Field(default="1.0.0", max_length=20)
    capabilities: list[str] = Field(default_factory=list, max_length=20)
    allowed_tools: list[str] = Field(default_factory=list, max_length=25)
    permission_scope: Literal["USER", "CREATOR", "MODERATOR", "ADMIN"] = "USER"
    timeout_seconds: int = Field(default=60, ge=5, le=300)


class AdminUpdateAgentRequest(BaseModel):
    display_name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, min_length=4, max_length=500)
    status: Literal["ACTIVE", "DISABLED"] | None = None
    timeout_seconds: int | None = Field(default=None, ge=5, le=300)
    allowed_tools: list[str] | None = None
    reason: str = Field(default="Cập nhật cấu hình AI Agent", max_length=300)


class AgentToolOut(BaseModel):
    name: str
    category: str
    description: str
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]
    permission_scope: str
    risk_level: str
    requires_approval: bool
    idempotent: bool
    timeout_seconds: int
    max_retries: int
    enabled: bool


class AdminUpdateToolRequest(BaseModel):
    enabled: bool | None = None
    requires_approval: bool | None = None
    timeout_seconds: int | None = Field(default=None, ge=5, le=120)
    reason: str = Field(default="Cập nhật Tool Registry", max_length=300)


class WorkflowOut(BaseModel):
    id: uuid.UUID
    slug: str
    name: str
    description: str
    version: str
    status: str
    definition: dict[str, Any]
    created_at: datetime


class AdminUpdateWorkflowRequest(BaseModel):
    status: Literal["ACTIVE", "DISABLED"] | None = None
    description: str | None = Field(default=None, max_length=600)
    reason: str = Field(default="Cập nhật Workflow", max_length=300)


class CreateAgentTaskRequest(BaseModel):
    goal: str = Field(min_length=3, max_length=4000)
    title: str | None = Field(default=None, min_length=2, max_length=160)
    conversation_id: uuid.UUID | None = None
    workflow_slug: str | None = Field(default=None, max_length=80)
    model: str | None = Field(default=None, max_length=80)
    context: dict[str, Any] = Field(default_factory=dict)
    run_async: bool = False
    priority: int = Field(default=5, ge=1, le=10)


class ExecuteWorkflowRequest(BaseModel):
    title: str | None = Field(default=None, max_length=160)
    model: str | None = Field(default=None, max_length=80)
    inputs: dict[str, Any] = Field(default_factory=dict)
    run_async: bool = False


class AgentTaskStepOut(BaseModel):
    id: uuid.UUID
    step_order: int
    step_key: str
    title: str
    agent_name: str
    tool_name: str
    execution_group: int
    depends_on: list[str] = Field(default_factory=list)
    condition_expr: str | None = None
    requires_approval: bool
    input_json: dict[str, Any] = Field(default_factory=dict)
    output_json: dict[str, Any] = Field(default_factory=dict)
    status: str
    approval_status: str
    retry_count: int
    max_retries: int
    error_message: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None


class ApprovalOut(BaseModel):
    id: uuid.UUID
    task_id: uuid.UUID
    step_id: uuid.UUID
    user_id: uuid.UUID
    action_type: str
    action_summary: str
    action_payload: dict[str, Any] = Field(default_factory=dict)
    impact_scope: str
    risk_level: str
    status: str
    decision_reason: str | None = None
    expires_at: datetime
    approved_at: datetime | None = None
    created_at: datetime


class ApprovalDecisionRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=300)
    edited_payload: dict[str, Any] | None = None
    run_async: bool = False


class ToolExecutionOut(BaseModel):
    id: uuid.UUID
    task_id: uuid.UUID
    step_id: uuid.UUID
    tool_name: str
    idempotency_key: str
    status: str
    duration_ms: int
    output_json: dict[str, Any] = Field(default_factory=dict)
    error_message: str | None = None
    created_at: datetime


class AgentTaskOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    conversation_id: uuid.UUID | None = None
    workflow_slug: str | None = None
    title: str
    goal: str
    task_type: str
    status: str
    priority: int
    model: str
    progress_pct: int
    completed_steps: int
    total_steps: int
    plan: dict[str, Any] = Field(default_factory=dict)
    result: dict[str, Any] = Field(default_factory=dict)
    evaluation: dict[str, Any] = Field(default_factory=dict)
    error_message: str | None = None
    total_tokens: int
    estimated_cost_usd: float
    execution_mode: str
    cancel_requested: bool
    created_at: datetime
    updated_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None


class AgentTaskDetailOut(AgentTaskOut):
    steps: list[AgentTaskStepOut] = Field(default_factory=list)
    approvals: list[ApprovalOut] = Field(default_factory=list)
    tool_executions: list[ToolExecutionOut] = Field(default_factory=list)


class AgentAuditLogOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID | None = None
    task_id: uuid.UUID | None = None
    actor_type: str
    action: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
