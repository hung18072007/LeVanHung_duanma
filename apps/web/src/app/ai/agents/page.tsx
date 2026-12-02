"use client";

import {
  Activity,
  AlertTriangle,
  Bot,
  CheckCircle2,
  Clapperboard,
  Clock,
  Cpu,
  ExternalLink,
  Layers,
  Loader2,
  Play,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Square,
  Workflow,
  XCircle,
} from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { AppShell } from "@/components/shell/AppShell";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Tabs } from "@/components/ui/Tabs";
import {
  type AgentApprovalItem,
  type AgentRegistryItem,
  type AgentTaskDetail,
  type AgentTaskSummary,
  type AgentToolItem,
  type WorkflowItem,
  approveAgentApproval,
  cancelAgentTask,
  createAgentTask,
  executeWorkflow,
  fetchAgentApprovals,
  fetchAgentTaskDetail,
  fetchAgentTasks,
  fetchAgentTools,
  fetchAutonomousAgents,
  fetchWorkflows,
  rejectAgentApproval,
  resumeAgentTask,
  subscribeTaskSseEvents,
} from "@/lib/ai-agent-api";
import { useAuth } from "@/lib/auth-store";
import { cn } from "@/lib/utils";

const QUICK_GOALS = [
  "Hãy giúp tôi chuẩn bị một video TikTok 60 giây về chăm sóc heo trước Tết.",
  "Lên kế hoạch nội dung TikTok và kịch bản 45 giây giới thiệu góc làm việc tối giản.",
  "Phân tích và viết lại kịch bản mở đầu thu hút hơn cho video hướng dẫn quay B-roll.",
  "Tổng hợp hoạt động bài viết của tôi và chuẩn bị một bản nháp bài đăng mới.",
];

function statusBadgeVariant(status: string): "success" | "coral" | "warning" | "cyan" | "default" {
  if (status === "COMPLETED" || status === "APPROVED" || status === "ACTIVE" || status === "CONSUMED") {
    return "success";
  }
  if (status === "FAILED" || status === "REJECTED" || status === "EXPIRED") {
    return "coral";
  }
  if (status === "WAITING_APPROVAL" || status === "PENDING") {
    return "warning";
  }
  if (status === "RUNNING" || status === "QUEUED") {
    return "cyan";
  }
  return "default";
}

export default function VYROAgentCenterPage() {
  const { user, loading: authLoading } = useAuth();

  const [tab, setTab] = useState<"workspace" | "approvals" | "registry">("workspace");
  const [agents, setAgents] = useState<AgentRegistryItem[]>([]);
  const [tools, setTools] = useState<AgentToolItem[]>([]);
  const [workflows, setWorkflows] = useState<WorkflowItem[]>([]);
  const [tasks, setTasks] = useState<AgentTaskSummary[]>([]);
  const [approvals, setApprovals] = useState<AgentApprovalItem[]>([]);
  const [selectedTask, setSelectedTask] = useState<AgentTaskDetail | null>(null);

  const [goalInput, setGoalInput] = useState(QUICK_GOALS[0]);
  const [selectedWorkflow, setSelectedWorkflow] = useState<string>("");
  const [submitting, setSubmitting] = useState(false);
  const [decisionLoadingId, setDecisionLoadingId] = useState<string | null>(null);
  const [decisionNote, setDecisionNote] = useState("");
  const [liveEvents, setLiveEvents] = useState<
    { event: string; timestamp?: string; data?: Record<string, unknown> }[]
  >([]);
  const [error, setError] = useState<string | null>(null);

  const sseAbortRef = useRef<AbortController | null>(null);
  const selectedTaskIdRef = useRef<string | null>(null);

  useEffect(() => {
    selectedTaskIdRef.current = selectedTask?.id ?? null;
  }, [selectedTask]);

  const refreshAll = useCallback(async () => {
    const [agRes, tlRes, wfRes, tkRes, apRes] = await Promise.all([
      fetchAutonomousAgents(),
      fetchAgentTools(),
      fetchWorkflows(),
      fetchAgentTasks(),
      fetchAgentApprovals(),
    ]);
    if (agRes.success && agRes.data) setAgents(agRes.data);
    if (tlRes.success && tlRes.data) setTools(tlRes.data);
    if (wfRes.success && wfRes.data) setWorkflows(wfRes.data);
    if (tkRes.success && tkRes.data) {
      setTasks(tkRes.data);
      if (!selectedTaskIdRef.current && tkRes.data.length > 0) {
        const detail = await fetchAgentTaskDetail(tkRes.data[0].id);
        if (detail.success && detail.data) setSelectedTask(detail.data);
      }
    }
    if (apRes.success && apRes.data) setApprovals(apRes.data);
  }, []);

  useEffect(() => {
    if (!user) return;
    void refreshAll();
  }, [refreshAll, user]);

  const loadTaskAndAttachStream = useCallback(async (taskId: string) => {
    sseAbortRef.current?.abort();
    const res = await fetchAgentTaskDetail(taskId);
    if (res.success && res.data) {
      setSelectedTask(res.data);
      setLiveEvents([]);
      const ctrl = new AbortController();
      sseAbortRef.current = ctrl;
      void subscribeTaskSseEvents(
        taskId,
        (ev) => {
          setLiveEvents((prev) => [...prev.slice(-30), ev]);
          if (ev.event !== "heartbeat") {
            void fetchAgentTaskDetail(taskId).then((fresh) => {
              if (fresh.success && fresh.data) setSelectedTask(fresh.data);
            });
          }
        },
        ctrl.signal
      );
    }
  }, []);

  useEffect(() => {
    return () => {
      sseAbortRef.current?.abort();
    };
  }, []);

  const stats = useMemo(() => {
    return {
      total: tasks.length,
      running: tasks.filter((t) => t.status === "RUNNING" || t.status === "QUEUED").length,
      waiting: tasks.filter((t) => t.status === "WAITING_APPROVAL").length,
      completed: tasks.filter((t) => t.status === "COMPLETED").length,
      failed: tasks.filter((t) => t.status === "FAILED").length,
    };
  }, [tasks]);

  const pendingApprovals = useMemo(
    () => approvals.filter((a) => a.status === "PENDING"),
    [approvals]
  );

  const handleCreateTask = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!goalInput.trim() || submitting) return;
    setError(null);
    setSubmitting(true);
    const res = await createAgentTask({
      goal: goalInput.trim(),
      workflow_slug: selectedWorkflow || null,
      run_async: false,
    });
    setSubmitting(false);
    if (!res.success || !res.data) {
      setError(res.error?.message || "Không thể khởi chạy AI Agent Task.");
      return;
    }
    setSelectedTask(res.data);
    await refreshAll();
    void loadTaskAndAttachStream(res.data.id);
  };

  const handleQuickWorkflow = async (wf: WorkflowItem) => {
    setError(null);
    setSubmitting(true);
    const res = await executeWorkflow(wf.slug, {
      inputs: { topic: goalInput.trim() || wf.name, duration_sec: 60 },
      run_async: false,
    });
    setSubmitting(false);
    if (!res.success || !res.data) {
      setError(res.error?.message || "Lỗi thực thi Workflow.");
      return;
    }
    setSelectedTask(res.data);
    await refreshAll();
  };

  const handleApprove = async (approvalId: string) => {
    setError(null);
    setDecisionLoadingId(approvalId);
    const res = await approveAgentApproval(approvalId, decisionNote || undefined);
    setDecisionLoadingId(null);
    if (!res.success || !res.data) {
      setError(res.error?.message || "Không thể phê duyệt.");
      return;
    }
    setSelectedTask(res.data);
    setDecisionNote("");
    await refreshAll();
  };

  const handleReject = async (approvalId: string) => {
    setError(null);
    setDecisionLoadingId(approvalId);
    const res = await rejectAgentApproval(approvalId, decisionNote || undefined);
    setDecisionLoadingId(null);
    if (!res.success || !res.data) {
      setError(res.error?.message || "Không thể từ chối.");
      return;
    }
    setSelectedTask(res.data);
    setDecisionNote("");
    await refreshAll();
  };

  const handleCancelTask = async (taskId: string) => {
    const res = await cancelAgentTask(taskId);
    if (res.success && res.data) {
      setSelectedTask(res.data);
      await refreshAll();
    }
  };

  const handleResumeTask = async (taskId: string) => {
    const res = await resumeAgentTask(taskId);
    if (res.success && res.data) {
      setSelectedTask(res.data);
      await refreshAll();
    } else if (!res.success) {
      setError(res.error?.message || "Không thể tiếp tục tác vụ.");
    }
  };

  return (
    <AppShell activeNav="ai" rightPanel={null}>
      <div className="mx-auto max-w-7xl space-y-5 p-4 md:p-6">
        {/* Top Navigation Switcher */}
        <header className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border vyro-border bg-surface px-4 py-3">
          <div className="flex items-center gap-2.5">
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-brand-indigo to-brand-pulse text-[#09090F]">
              <Cpu className="h-5 w-5" />
            </span>
            <div>
              <h1 className="font-display text-base sm:text-lg font-bold">
                VYRO AI Agent Center
              </h1>
              <p className="text-xs text-ink-secondary">
                Điều phối đa Agent, lập kế hoạch DAG, thực thi Tool có kiểm soát &amp; Human Approval
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-1.5">
            <Link
              href="/ai"
              className="rounded-xl border vyro-border bg-elevated px-3 py-1.5 text-xs font-medium hover:border-brand-indigo"
            >
              AI Chatbot
            </Link>
            <Link
              href="/ai/creator"
              className="rounded-xl border vyro-border bg-elevated px-3 py-1.5 text-xs font-medium hover:border-brand-pulse"
            >
              Creator Studio
            </Link>
            <Link
              href="/ai/agents"
              className="rounded-xl bg-brand-indigo px-3 py-1.5 text-xs font-medium text-white"
            >
              AI Agent Center
            </Link>
            <Link
              href="/ai/studio"
              className="rounded-xl border vyro-border bg-elevated px-3 py-1.5 text-xs font-medium hover:border-brand-indigo"
            >
              Agents HITL
            </Link>
          </div>
        </header>

        {authLoading ? (
          <div className="flex items-center justify-center rounded-2xl border vyro-border bg-surface p-10 text-sm text-ink-secondary">
            <Loader2 className="mr-2 h-4 w-4 animate-spin" /> Đang tải VYRO Agent Center...
          </div>
        ) : !user ? (
          <div className="rounded-2xl border vyro-border bg-surface p-8 text-center space-y-3">
            <Sparkles className="mx-auto h-7 w-7 text-brand-pulse" />
            <h2 className="font-display text-base font-bold">
              Đăng nhập để khởi chạy AI Agent Workflows
            </h2>
            <p className="text-xs text-ink-secondary">
              Mọi tác vụ, bản nháp Video Editor và yêu cầu phê duyệt được lưu riêng cho tài khoản của bạn.
            </p>
            <Link href="/login">
              <Button>Đăng nhập</Button>
            </Link>
          </div>
        ) : (
          <>
            {/* Dashboard Telemetry Strip */}
            <section className="grid grid-cols-2 gap-3 sm:grid-cols-5 text-xs">
              <div className="rounded-2xl border vyro-border bg-surface p-3.5">
                <p className="text-ink-secondary">Tổng Task</p>
                <p className="mt-1 font-mono text-xl font-bold">{stats.total}</p>
              </div>
              <div className="rounded-2xl border vyro-border bg-surface p-3.5">
                <p className="text-ink-secondary">Đang chạy</p>
                <p className="mt-1 font-mono text-xl font-bold text-brand-pulse">{stats.running}</p>
              </div>
              <div className="rounded-2xl border vyro-border bg-surface p-3.5">
                <p className="text-ink-secondary">Chờ phê duyệt</p>
                <p className="mt-1 font-mono text-xl font-bold text-amber-400">
                  {pendingApprovals.length}
                </p>
              </div>
              <div className="rounded-2xl border vyro-border bg-surface p-3.5">
                <p className="text-ink-secondary">Hoàn thành</p>
                <p className="mt-1 font-mono text-xl font-bold text-emerald-400">
                  {stats.completed}
                </p>
              </div>
              <div className="rounded-2xl border vyro-border bg-surface p-3.5">
                <p className="text-ink-secondary">Thất bại</p>
                <p className="mt-1 font-mono text-xl font-bold text-rose-400">{stats.failed}</p>
              </div>
            </section>

            <Tabs
              active={tab}
              onChange={setTab}
              layoutId="vyro-agent-center-tabs"
              items={[
                { id: "workspace", label: "Agent Workspace & Tasks", count: tasks.length },
                { id: "approvals", label: "Approval Center", count: pendingApprovals.length },
                { id: "registry", label: "Agents, Tools & Workflows", count: agents.length },
              ]}
            />

            {error && (
              <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-2.5 text-xs text-rose-200 flex items-center gap-2">
                <AlertTriangle className="h-4 w-4 shrink-0" />
                <span>{error}</span>
              </div>
            )}

            {tab === "workspace" && (
              <div className="grid gap-5 lg:grid-cols-[360px_minmax(0,1fr)]">
                {/* Left: Agent Goal Composer + Task List */}
                <div className="min-w-0 space-y-4">
                  <form
                    onSubmit={(e) => void handleCreateTask(e)}
                    className="rounded-2xl border vyro-border bg-surface p-4 space-y-3 text-xs"
                  >
                    <h2 className="font-display text-sm font-bold flex items-center gap-2">
                      <Bot className="h-4 w-4 text-brand-pulse" />
                      Giao nhiệm vụ cho AI Agent
                    </h2>

                    <textarea
                      rows={3}
                      value={goalInput}
                      onChange={(e) => setGoalInput(e.target.value)}
                      placeholder="Mô tả mục tiêu nhiều bước (vd: Chuẩn bị video TikTok 60s...)"
                      className="w-full rounded-xl border vyro-border bg-elevated p-2.5 text-xs outline-none focus:border-brand-indigo"
                    />

                    <div className="flex flex-wrap gap-1.5">
                      {QUICK_GOALS.slice(0, 2).map((q, idx) => (
                        <button
                          key={idx}
                          type="button"
                          onClick={() => setGoalInput(q)}
                          className="rounded-lg border vyro-border bg-elevated px-2 py-1 text-[11px] text-ink-secondary hover:border-brand-pulse hover:text-ink-primary text-left"
                        >
                          Mẫu #{idx + 1}: {q.slice(0, 42)}...
                        </button>
                      ))}
                    </div>

                    <label className="block space-y-1">
                      <span className="text-ink-secondary">Workflow điều phối</span>
                      <select
                        value={selectedWorkflow}
                        onChange={(e) => setSelectedWorkflow(e.target.value)}
                        className="w-full rounded-xl border vyro-border bg-elevated px-2.5 py-2 text-xs outline-none"
                      >
                        <option value="">Tự động phân tích &amp; chọn Workflow</option>
                        {workflows.map((wf) => (
                          <option key={wf.slug} value={wf.slug} disabled={wf.status !== "ACTIVE"}>
                            {wf.name} {wf.status !== "ACTIVE" ? "(Tạm tắt)" : ""}
                          </option>
                        ))}
                      </select>
                    </label>

                    <Button type="submit" className="w-full" loading={submitting}>
                      <Play className="h-3.5 w-3.5" />
                      Lập kế hoạch &amp; Thực thi Agent
                    </Button>
                  </form>

                  {/* Recent Tasks */}
                  <section className="rounded-2xl border vyro-border bg-surface p-4 space-y-2.5 text-xs">
                    <div className="flex items-center justify-between">
                      <h3 className="font-display text-sm font-semibold">Lịch sử Tác vụ</h3>
                      <button
                        type="button"
                        onClick={() => void refreshAll()}
                        className="rounded-lg p-1 text-ink-secondary hover:bg-white/10"
                        aria-label="Làm mới"
                      >
                        <RefreshCw className="h-3.5 w-3.5" />
                      </button>
                    </div>

                    {tasks.length === 0 ? (
                      <p className="text-ink-secondary">Chưa có nhiệm vụ Agent nào.</p>
                    ) : (
                      <div className="space-y-2 max-h-[380px] overflow-y-auto pr-1">
                        {tasks.map((tk) => (
                          <button
                            key={tk.id}
                            type="button"
                            onClick={() => void loadTaskAndAttachStream(tk.id)}
                            className={cn(
                              "w-full rounded-xl border p-2.5 text-left transition-colors space-y-1",
                              selectedTask?.id === tk.id
                                ? "border-brand-pulse bg-brand-pulse/10"
                                : "vyro-border bg-elevated/60 hover:border-brand-indigo/50"
                            )}
                          >
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-semibold truncate">{tk.title}</span>
                              <Badge variant={statusBadgeVariant(tk.status)}>{tk.status}</Badge>
                            </div>
                            <div className="flex items-center justify-between text-[11px] font-mono text-ink-secondary">
                              <span>
                                {tk.completed_steps}/{tk.total_steps} bước ({tk.progress_pct}%)
                              </span>
                              <span>{tk.workflow_slug || tk.task_type}</span>
                            </div>
                          </button>
                        ))}
                      </div>
                    )}
                  </section>
                </div>

                {/* Right: Task Progress & Detail */}
                <section className="min-w-0 overflow-hidden rounded-2xl border vyro-border bg-surface p-4 sm:p-5 space-y-4">
                  {!selectedTask ? (
                    <div className="flex min-h-[340px] flex-col items-center justify-center text-center text-xs text-ink-secondary space-y-2">
                      <Workflow className="h-8 w-8 text-brand-pulse/60" />
                      <p className="max-w-sm">
                        Giao một nhiệm vụ ở khung bên trái hoặc chọn tác vụ để theo dõi kế hoạch DAG,
                        tiến độ từng bước và phê duyệt hành động.
                      </p>
                    </div>
                  ) : (
                    <>
                      {/* Task Summary Header */}
                      <div className="flex flex-wrap items-start justify-between gap-3 border-b vyro-border pb-3">
                        <div className="space-y-1">
                          <div className="flex flex-wrap items-center gap-2">
                            <h2 className="font-display text-base font-bold">{selectedTask.title}</h2>
                            <Badge variant={statusBadgeVariant(selectedTask.status)}>
                              {selectedTask.status}
                            </Badge>
                          </div>
                          <p className="text-xs text-ink-secondary">{selectedTask.goal}</p>
                          <p className="text-[11px] font-mono text-ink-secondary">
                            Model: {selectedTask.model} • Tiến độ: {selectedTask.completed_steps}/
                            {selectedTask.total_steps} bước ({selectedTask.progress_pct}%)
                          </p>
                        </div>

                        <div className="flex flex-wrap gap-1.5">
                          {(selectedTask.status === "RUNNING" ||
                            selectedTask.status === "QUEUED" ||
                            selectedTask.status === "WAITING_APPROVAL") && (
                            <Button
                              size="sm"
                              variant="danger"
                              onClick={() => void handleCancelTask(selectedTask.id)}
                            >
                              <Square className="h-3.5 w-3.5" /> Hủy Task
                            </Button>
                          )}
                          {(selectedTask.status === "FAILED" || selectedTask.status === "RUNNING") && (
                            <Button
                              size="sm"
                              variant="secondary"
                              onClick={() => void handleResumeTask(selectedTask.id)}
                            >
                              <RefreshCw className="h-3.5 w-3.5" /> Tiếp tục (Resume)
                            </Button>
                          )}
                        </div>
                      </div>

                      {/* Real DB-backed Progress Bar */}
                      <div className="space-y-1">
                        <div className="h-2 w-full overflow-hidden rounded-full bg-white/10">
                          <div
                            className="h-full rounded-full bg-gradient-to-r from-brand-indigo to-brand-pulse transition-all"
                            style={{ width: `${selectedTask.progress_pct}%` }}
                          />
                        </div>
                      </div>

                      {selectedTask.error_message && (
                        <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-200">
                          <strong>Lỗi:</strong> {selectedTask.error_message}
                        </div>
                      )}

                      {/* Inline Approval Prompt if WAITING_APPROVAL */}
                      {selectedTask.approvals
                        .filter((a) => a.status === "PENDING")
                        .map((apr) => (
                          <div
                            key={apr.id}
                            className="rounded-2xl border border-amber-500/50 bg-amber-500/10 p-4 space-y-3 text-xs"
                          >
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <div className="flex items-center gap-2 font-semibold text-amber-200">
                                <ShieldCheck className="h-4 w-4 text-amber-400" />
                                Chờ phê duyệt hành động: {apr.action_summary}
                              </div>
                              <Badge variant="warning">Rủi ro: {apr.risk_level}</Badge>
                            </div>
                            <p className="text-ink-secondary">
                              <strong>Phạm vi:</strong> {apr.impact_scope} •{" "}
                              <strong>Hết hạn:</strong>{" "}
                              {new Date(apr.expires_at).toLocaleString("vi-VN")}
                            </p>
                            <pre className="max-h-36 max-w-full overflow-auto whitespace-pre-wrap break-words rounded-xl bg-black/30 p-2.5 font-mono text-[11px] text-zinc-200">
                              {JSON.stringify(apr.action_payload, null, 2)}
                            </pre>
                            <div className="flex flex-wrap items-center gap-2">
                              <input
                                value={decisionNote}
                                onChange={(e) => setDecisionNote(e.target.value)}
                                placeholder="Ghi chú quyết định (tùy chọn)..."
                                className="min-w-0 w-full sm:w-auto sm:flex-1 rounded-xl border vyro-border bg-canvas px-3 py-1.5 text-xs outline-none"
                              />
                              <Button
                                size="sm"
                                loading={decisionLoadingId === apr.id}
                                onClick={() => void handleApprove(apr.id)}
                              >
                                <CheckCircle2 className="h-3.5 w-3.5" /> Phê duyệt &amp; Thực thi
                              </Button>
                              <Button
                                size="sm"
                                variant="danger"
                                loading={decisionLoadingId === apr.id}
                                onClick={() => void handleReject(apr.id)}
                              >
                                <XCircle className="h-3.5 w-3.5" /> Từ chối
                              </Button>
                            </div>
                          </div>
                        ))}

                      {/* Steps Execution Timeline */}
                      <div className="space-y-2">
                        <h3 className="font-display text-sm font-semibold">
                          Các bước thực thi (Plan DAG)
                        </h3>
                        <div className="space-y-2">
                          {selectedTask.steps.map((step) => (
                            <div
                              key={step.id}
                              className="rounded-xl border vyro-border bg-elevated p-3 text-xs space-y-1.5"
                            >
                              <div className="flex flex-wrap items-center justify-between gap-2">
                                <div className="flex items-center gap-2">
                                  <span className="font-mono text-[11px] text-ink-secondary">
                                    #{step.step_order}
                                  </span>
                                  <span className="font-semibold">{step.title}</span>
                                </div>
                                <div className="flex flex-wrap items-center gap-1.5">
                                  <Badge>{step.agent_name}</Badge>
                                  <Badge variant="cyan">{step.tool_name}</Badge>
                                  <Badge variant={statusBadgeVariant(step.status)}>
                                    {step.status}
                                  </Badge>
                                </div>
                              </div>

                              {Object.keys(step.output_json || {}).length > 0 && (
                                <details className="pt-1">
                                  <summary className="cursor-pointer text-[11px] text-brand-pulse hover:underline">
                                    Xem dữ liệu kết quả bước ({step.step_key})
                                  </summary>
                                  <pre className="mt-1.5 max-h-48 max-w-full overflow-auto whitespace-pre-wrap break-words rounded-lg bg-black/30 p-2 font-mono text-[11px] text-zinc-200">
                                    {JSON.stringify(step.output_json, null, 2)}
                                  </pre>
                                </details>
                              )}
                            </div>
                          ))}
                        </div>
                      </div>

                      {/* Deep-link Output Integrations (Video Editor Project or Post Created) */}
                      {selectedTask.result?.outputs?.create_project_draft?.editor_url ? (
                        <div className="rounded-2xl border border-emerald-500/40 bg-emerald-500/10 p-4 flex flex-wrap items-center justify-between gap-3 text-xs">
                          <div>
                            <p className="font-semibold text-emerald-300">
                              Đã tạo dự án nháp trong VYRO Video Editor Studio!
                            </p>
                            <p className="text-ink-secondary">
                              {String(
                                selectedTask.result.outputs.create_project_draft.title || "Video Project"
                              )}
                            </p>
                          </div>
                          <Link
                            href={String(selectedTask.result.outputs.create_project_draft.editor_url)}
                          >
                            <Button size="sm">
                              <Clapperboard className="h-3.5 w-3.5" />
                              Mở Video Editor <ExternalLink className="h-3 w-3" />
                            </Button>
                          </Link>
                        </div>
                      ) : null}

                      {/* Evaluation & Epistemic Note */}
                      {selectedTask.evaluation?.epistemic_note && (
                        <div className="rounded-xl border vyro-border bg-elevated/50 p-3 text-[11px] text-ink-secondary space-y-1">
                          <p>
                            <strong>Đánh giá tự động:</strong>{" "}
                            {selectedTask.evaluation.passed ? "Đạt chuẩn" : "Cần kiểm tra"}
                          </p>
                          <p>{selectedTask.evaluation.epistemic_note}</p>
                        </div>
                      )}

                      {liveEvents.length > 0 && (
                        <div className="rounded-xl border vyro-border bg-canvas p-2.5 text-[11px] font-mono text-ink-secondary space-y-0.5 max-h-28 overflow-auto break-all">
                          {liveEvents.map((ev, i) => (
                            <div key={i}>
                              [{ev.event}] {JSON.stringify(ev.data || {})}
                            </div>
                          ))}
                        </div>
                      )}
                    </>
                  )}
                </section>
              </div>
            )}

            {tab === "approvals" && (
              <section className="rounded-2xl border vyro-border bg-surface p-5 space-y-3 text-xs">
                <h2 className="font-display text-base font-bold flex items-center gap-2">
                  <ShieldCheck className="h-4 w-4 text-amber-400" />
                  Approval Center ({approvals.length})
                </h2>
                {approvals.length === 0 ? (
                  <p className="text-ink-secondary">
                    Chưa có yêu cầu phê duyệt nào từ AI Agent.
                  </p>
                ) : (
                  <div className="grid gap-3 md:grid-cols-2">
                    {approvals.map((apr) => (
                      <div
                        key={apr.id}
                        className="min-w-0 rounded-2xl border vyro-border bg-elevated p-4 space-y-2.5"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold">{apr.action_summary}</span>
                          <Badge variant={statusBadgeVariant(apr.status)}>{apr.status}</Badge>
                        </div>
                        <p className="text-ink-secondary">
                          <strong>Tool:</strong> <span className="font-mono">{apr.action_type}</span>{" "}
                          • <strong>Risk:</strong> {apr.risk_level}
                        </p>
                        <p className="text-ink-secondary flex items-center gap-1">
                          <Clock className="h-3.5 w-3.5" /> Hết hạn:{" "}
                          {new Date(apr.expires_at).toLocaleString("vi-VN")}
                        </p>
                        <pre className="max-h-32 max-w-full overflow-auto whitespace-pre-wrap break-words rounded-lg bg-black/30 p-2 font-mono text-[11px]">
                          {JSON.stringify(apr.action_payload, null, 2)}
                        </pre>
                        {apr.status === "PENDING" && (
                          <div className="flex gap-2">
                            <Button
                              size="sm"
                              loading={decisionLoadingId === apr.id}
                              onClick={() => void handleApprove(apr.id)}
                            >
                              Phê duyệt
                            </Button>
                            <Button
                              size="sm"
                              variant="danger"
                              loading={decisionLoadingId === apr.id}
                              onClick={() => void handleReject(apr.id)}
                            >
                              Từ chối
                            </Button>
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </section>
            )}

            {tab === "registry" && (
              <div className="space-y-5 text-xs">
                <section className="rounded-2xl border vyro-border bg-surface p-5 space-y-3">
                  <h2 className="font-display text-base font-bold flex items-center gap-2">
                    <Workflow className="h-4 w-4 text-brand-pulse" />
                    Workflows sẵn sàng ({workflows.length})
                  </h2>
                  <div className="grid gap-3 md:grid-cols-3">
                    {workflows.map((wf) => (
                      <div
                        key={wf.slug}
                        className="rounded-2xl border vyro-border bg-elevated p-4 space-y-2 flex flex-col justify-between"
                      >
                        <div className="space-y-1.5">
                          <div className="flex items-center justify-between gap-2">
                            <h3 className="font-display text-sm font-bold">{wf.name}</h3>
                            <Badge variant={statusBadgeVariant(wf.status)}>{wf.status}</Badge>
                          </div>
                          <p className="text-ink-secondary">{wf.description}</p>
                        </div>
                        <Button
                          size="sm"
                          disabled={wf.status !== "ACTIVE" || submitting}
                          onClick={() => {
                            setTab("workspace");
                            void handleQuickWorkflow(wf);
                          }}
                        >
                          <Play className="h-3.5 w-3.5" /> Chạy Workflow
                        </Button>
                      </div>
                    ))}
                  </div>
                </section>

                <section className="rounded-2xl border vyro-border bg-surface p-5 space-y-3">
                  <h2 className="font-display text-base font-bold flex items-center gap-2">
                    <Activity className="h-4 w-4 text-brand-indigo" />
                    Multi-Agent Registry ({agents.length})
                  </h2>
                  <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                    {agents.map((ag) => (
                      <div
                        key={ag.name}
                        className="rounded-2xl border vyro-border bg-elevated p-3.5 space-y-2"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold">{ag.display_name}</span>
                          <Badge variant={statusBadgeVariant(ag.status)}>{ag.status}</Badge>
                        </div>
                        <p className="text-ink-secondary">{ag.description}</p>
                        <div className="flex flex-wrap gap-1">
                          {ag.allowed_tools.map((t) => (
                            <Badge key={t} variant="cyan">
                              {t}
                            </Badge>
                          ))}
                        </div>
                      </div>
                    ))}
                  </div>
                </section>

                <section className="rounded-2xl border vyro-border bg-surface p-5 space-y-3">
                  <h2 className="font-display text-base font-bold flex items-center gap-2">
                    <Layers className="h-4 w-4 text-emerald-400" />
                    Controlled Tool Registry ({tools.length})
                  </h2>
                  <div className="overflow-x-auto rounded-xl border vyro-border">
                    <table className="w-full text-left border-collapse">
                      <thead className="bg-elevated text-ink-secondary">
                        <tr>
                          <th className="p-2.5">Tool</th>
                          <th className="p-2.5">Nhóm</th>
                          <th className="p-2.5">Rủi ro</th>
                          <th className="p-2.5">Cần duyệt</th>
                          <th className="p-2.5">Mô tả</th>
                        </tr>
                      </thead>
                      <tbody>
                        {tools.map((tl) => (
                          <tr key={tl.name} className="border-t vyro-border">
                            <td className="p-2.5 font-mono font-semibold">{tl.name}</td>
                            <td className="p-2.5">{tl.category}</td>
                            <td className="p-2.5">
                              <Badge variant={statusBadgeVariant(tl.risk_level)}>
                                {tl.risk_level}
                              </Badge>
                            </td>
                            <td className="p-2.5">{tl.requires_approval ? "Bắt buộc" : "Không"}</td>
                            <td className="p-2.5 text-ink-secondary">{tl.description}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </section>
              </div>
            )}
          </>
        )}
      </div>
    </AppShell>
  );
}
