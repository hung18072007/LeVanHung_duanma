import { API_BASE, apiFetch, getStoredTokens } from "@/lib/api-client";

export interface AgentRegistryItem {
  id?: string | null;
  name: string;
  display_name: string;
  description: string;
  version: string;
  capabilities: string[];
  allowed_tools: string[];
  allowed_actions: string[];
  permission_scope: string;
  timeout_seconds: number;
  status: "ACTIVE" | "DISABLED" | string;
  restricted: boolean;
  accessible: boolean;
  is_autonomous: boolean;
}

export interface AgentToolItem {
  name: string;
  category: string;
  description: string;
  input_schema: Record<string, unknown>;
  output_schema: Record<string, unknown>;
  permission_scope: string;
  risk_level: "LOW" | "MEDIUM" | "HIGH" | "CRITICAL" | string;
  requires_approval: boolean;
  idempotent: boolean;
  timeout_seconds: number;
  max_retries: number;
  enabled: boolean;
}

export interface WorkflowItem {
  id: string;
  slug: string;
  name: string;
  description: string;
  version: string;
  status: "ACTIVE" | "DISABLED" | string;
  definition: {
    input_schema?: Record<string, unknown>;
    output_schema?: Record<string, unknown>;
    approval_checkpoints?: string[];
    steps?: {
      key: string;
      title: string;
      agent: string;
      tool: string;
      group: number;
      depends_on: string[];
      requires_approval?: boolean;
      condition_expr?: string;
    }[];
  };
  created_at: string;
}

export interface AgentTaskStepItem {
  id: string;
  step_order: number;
  step_key: string;
  title: string;
  agent_name: string;
  tool_name: string;
  execution_group: number;
  depends_on: string[];
  condition_expr?: string | null;
  requires_approval: boolean;
  input_json: Record<string, unknown>;
  output_json: Record<string, unknown>;
  status: string;
  approval_status: string;
  retry_count: number;
  max_retries: number;
  error_message?: string | null;
  started_at?: string | null;
  completed_at?: string | null;
}

export interface AgentApprovalItem {
  id: string;
  task_id: string;
  step_id: string;
  user_id: string;
  action_type: string;
  action_summary: string;
  action_payload: Record<string, unknown>;
  impact_scope: string;
  risk_level: string;
  status: "PENDING" | "APPROVED" | "REJECTED" | "EXPIRED" | "CONSUMED" | string;
  decision_reason?: string | null;
  expires_at: string;
  approved_at?: string | null;
  created_at: string;
}

export interface ToolExecutionLogItem {
  id: string;
  task_id: string;
  step_id: string;
  tool_name: string;
  idempotency_key: string;
  status: string;
  duration_ms: number;
  output_json: Record<string, unknown>;
  error_message?: string | null;
  created_at: string;
}

export interface AgentTaskSummary {
  id: string;
  user_id: string;
  conversation_id?: string | null;
  workflow_slug?: string | null;
  title: string;
  goal: string;
  task_type: string;
  status:
    | "PENDING"
    | "QUEUED"
    | "RUNNING"
    | "WAITING_APPROVAL"
    | "COMPLETED"
    | "FAILED"
    | "CANCELED"
    | string;
  priority: number;
  model: string;
  progress_pct: number;
  completed_steps: number;
  total_steps: number;
  plan: Record<string, unknown>;
  result: {
    summary?: string;
    workflow_slug?: string | null;
    outputs?: Record<string, Record<string, unknown>>;
  };
  evaluation: {
    passed?: boolean;
    verified_sources?: string[];
    issues?: string[];
    epistemic_note?: string;
  };
  error_message?: string | null;
  total_tokens: number;
  estimated_cost_usd: number;
  execution_mode: string;
  cancel_requested: boolean;
  created_at: string;
  updated_at: string;
  started_at?: string | null;
  completed_at?: string | null;
}

export interface AgentTaskDetail extends AgentTaskSummary {
  steps: AgentTaskStepItem[];
  approvals: AgentApprovalItem[];
  tool_executions: ToolExecutionLogItem[];
}

export interface AdminAgentAnalytics {
  total_tasks: number;
  by_status: Record<string, number>;
  total_tokens: number;
  total_cost_usd: number;
  approval_stats: Record<string, number>;
  audit_logs: {
    id: string;
    user_id?: string | null;
    task_id?: string | null;
    actor_type: string;
    action: string;
    metadata: Record<string, unknown>;
    created_at: string;
  }[];
}

export interface AdminAgentExecutionRow {
  id: string;
  user_id: string;
  workflow_slug?: string | null;
  task_type: string;
  status: string;
  model: string;
  estimated_cost_usd: number;
  total_tokens: number;
  error_message?: string | null;
  created_at: string;
  completed_at?: string | null;
}

export function fetchAutonomousAgents() {
  return apiFetch<AgentRegistryItem[]>("/ai/agents?autonomous=true");
}

export function fetchAgentTools() {
  return apiFetch<AgentToolItem[]>("/ai/agent-tools");
}

export function fetchWorkflows() {
  return apiFetch<WorkflowItem[]>("/ai/workflows");
}

export function fetchAgentTasks(status?: string) {
  const qs = status ? `?status=${encodeURIComponent(status)}` : "";
  return apiFetch<AgentTaskSummary[]>(`/ai/agent-tasks${qs}`);
}

export function fetchAgentTaskDetail(taskId: string) {
  return apiFetch<AgentTaskDetail>(`/ai/agent-tasks/${taskId}`);
}

export function createAgentTask(payload: {
  goal: string;
  title?: string;
  workflow_slug?: string | null;
  model?: string | null;
  context?: Record<string, unknown>;
  run_async?: boolean;
}) {
  return apiFetch<AgentTaskDetail>("/ai/agent-tasks", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function executeWorkflow(
  slug: string,
  payload: { title?: string; model?: string | null; inputs: Record<string, unknown>; run_async?: boolean }
) {
  return apiFetch<AgentTaskDetail>(`/ai/workflows/${encodeURIComponent(slug)}/execute`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function cancelAgentTask(taskId: string) {
  return apiFetch<AgentTaskDetail>(`/ai/agent-tasks/${taskId}/cancel`, { method: "POST" });
}

export function resumeAgentTask(taskId: string) {
  return apiFetch<AgentTaskDetail>(`/ai/agent-tasks/${taskId}/resume`, { method: "POST" });
}

export function fetchAgentApprovals(status?: string) {
  const qs = status ? `?status=${encodeURIComponent(status)}` : "";
  return apiFetch<AgentApprovalItem[]>(`/ai/approvals${qs}`);
}

export function approveAgentApproval(approvalId: string, reason?: string) {
  return apiFetch<AgentTaskDetail>(`/ai/approvals/${approvalId}/approve`, {
    method: "POST",
    body: JSON.stringify({ reason: reason || "Người dùng xác nhận phê duyệt" }),
  });
}

export function rejectAgentApproval(approvalId: string, reason?: string) {
  return apiFetch<AgentTaskDetail>(`/ai/approvals/${approvalId}/reject`, {
    method: "POST",
    body: JSON.stringify({ reason: reason || "Người dùng từ chối thao tác" }),
  });
}

export async function subscribeTaskSseEvents(
  taskId: string,
  onEvent: (ev: { event: string; data?: Record<string, unknown>; timestamp?: string }) => void,
  signal?: AbortSignal
): Promise<void> {
  const { access } = getStoredTokens();
  const headers: Record<string, string> = { Accept: "text/event-stream" };
  if (access) headers.Authorization = `Bearer ${access}`;

  const res = await fetch(`${API_BASE}/ai/agent-tasks/${taskId}/events`, {
    headers,
    signal,
  });
  if (!res.ok || !res.body) return;

  const reader = res.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buf = "";
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += decoder.decode(value, { stream: true });
    const frames = buf.split("\n\n");
    buf = frames.pop() ?? "";
    for (const f of frames) {
      const lines = f.split(/\r?\n/);
      let evName = "message";
      const dataLines: string[] = [];
      for (const l of lines) {
        if (l.startsWith("event:")) evName = l.slice(6).trim();
        else if (l.startsWith("data:")) dataLines.push(l.slice(5).trim());
      }
      if (dataLines.length > 0) {
        try {
          const parsed = JSON.parse(dataLines.join("\n")) as Record<string, unknown>;
          onEvent({
            event: evName,
            data: (parsed.data as Record<string, unknown>) ?? parsed,
            timestamp: typeof parsed.timestamp === "string" ? parsed.timestamp : undefined,
          });
        } catch {
          // ignore malformed frame
        }
      }
    }
  }
}
