"use client";

import {
  Activity,
  Bot,
  Cpu,
  Layers,
  Power,
  ShieldCheck,
  Workflow,
} from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { ErrorState } from "@/components/feedback/States";
import { AppShell } from "@/components/shell/AppShell";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Tabs } from "@/components/ui/Tabs";
import type {
  AdminAgentAnalytics,
  AdminAgentExecutionRow,
  AgentRegistryItem,
  AgentToolItem,
  WorkflowItem,
} from "@/lib/ai-agent-api";
import { apiFetch } from "@/lib/api-client";

export default function AdminAIAgentsDashboardPage() {
  const [tab, setTab] = useState<"analytics" | "agents" | "tools" | "workflows" | "audits">(
    "analytics"
  );
  const [agents, setAgents] = useState<AgentRegistryItem[]>([]);
  const [tools, setTools] = useState<AgentToolItem[]>([]);
  const [workflows, setWorkflows] = useState<WorkflowItem[]>([]);
  const [executions, setExecutions] = useState<AdminAgentExecutionRow[]>([]);
  const [analytics, setAnalytics] = useState<AdminAgentAnalytics | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    setError(null);
    const [agRes, tlRes, wfRes, exRes, anRes] = await Promise.all([
      apiFetch<AgentRegistryItem[]>("/admin/ai-agents"),
      apiFetch<AgentToolItem[]>("/admin/ai-tools"),
      apiFetch<WorkflowItem[]>("/admin/ai-workflows"),
      apiFetch<AdminAgentExecutionRow[]>("/admin/ai-agent-executions?limit=50"),
      apiFetch<AdminAgentAnalytics>("/admin/ai-agent-analytics"),
    ]);
    if (!agRes.success) {
      setError(agRes.error?.message || "Bạn cần quyền Admin/Super Admin để truy cập.");
      return;
    }
    setAgents(agRes.data ?? []);
    setTools(tlRes.data ?? []);
    setWorkflows(wfRes.data ?? []);
    setExecutions(exRes.data ?? []);
    setAnalytics(anRes.data ?? null);
  }, []);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const toggleAgentStatus = async (ag: AgentRegistryItem) => {
    const nextStatus = ag.status === "ACTIVE" ? "DISABLED" : "ACTIVE";
    await apiFetch(`/admin/ai-agents/${encodeURIComponent(ag.name)}`, {
      method: "PATCH",
      body: JSON.stringify({
        status: nextStatus,
        reason: `Admin chuyển trạng thái ${ag.name} -> ${nextStatus}`,
      }),
    });
    void loadAll();
  };

  const toggleToolEnabled = async (tl: AgentToolItem) => {
    await apiFetch(`/admin/ai-tools/${encodeURIComponent(tl.name)}`, {
      method: "PATCH",
      body: JSON.stringify({
        enabled: !tl.enabled,
        reason: `Admin ${!tl.enabled ? "bật" : "tắt"} tool ${tl.name}`,
      }),
    });
    void loadAll();
  };

  const toggleWorkflowStatus = async (wf: WorkflowItem) => {
    const nextStatus = wf.status === "ACTIVE" ? "DISABLED" : "ACTIVE";
    await apiFetch(`/admin/ai-workflows/${encodeURIComponent(wf.slug)}`, {
      method: "PATCH",
      body: JSON.stringify({
        status: nextStatus,
        reason: `Admin chuyển workflow ${wf.slug} -> ${nextStatus}`,
      }),
    });
    void loadAll();
  };

  return (
    <AppShell activeNav="ai" rightPanel={null}>
      <div className="mx-auto max-w-7xl space-y-5 p-4 md:p-6">
        <header className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border vyro-border bg-surface px-4 py-3">
          <div>
            <h1 className="font-display text-lg font-bold flex items-center gap-2">
              <Cpu className="h-5 w-5 text-brand-pulse" />
              Admin — AI Agent Platform &amp; Governance
            </h1>
            <p className="text-xs text-ink-secondary">
              Quản trị Multi-Agent Registry, Tool Permissions, Workflow &amp; Security Audit Logs
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Link href="/admin">
              <Button size="sm" variant="secondary">
                Admin Dashboard
              </Button>
            </Link>
            <Link href="/ai/agents">
              <Button size="sm">Mở Agent Center</Button>
            </Link>
          </div>
        </header>

        {error ? (
          <ErrorState message={error} onRetry={() => void loadAll()} />
        ) : (
          <>
            {analytics && (
              <section className="grid gap-3 grid-cols-2 md:grid-cols-4 text-xs">
                <div className="rounded-2xl border vyro-border bg-surface p-4">
                  <p className="text-ink-secondary">Tổng Agent Tasks</p>
                  <p className="mt-1 font-mono text-2xl font-bold">{analytics.total_tasks}</p>
                </div>
                <div className="rounded-2xl border vyro-border bg-surface p-4">
                  <p className="text-ink-secondary">Hoàn tất / Thất bại</p>
                  <p className="mt-1 font-mono text-xl font-bold">
                    <span className="text-emerald-400">{analytics.by_status.COMPLETED ?? 0}</span> /{" "}
                    <span className="text-rose-400">{analytics.by_status.FAILED ?? 0}</span>
                  </p>
                </div>
                <div className="rounded-2xl border vyro-border bg-surface p-4">
                  <p className="text-ink-secondary">Chờ duyệt / Đã dùng</p>
                  <p className="mt-1 font-mono text-xl font-bold">
                    <span className="text-amber-300">
                      {analytics.approval_stats.PENDING ?? 0}
                    </span>{" "}
                    /{" "}
                    <span className="text-emerald-300">
                      {analytics.approval_stats.CONSUMED ?? 0}
                    </span>
                  </p>
                </div>
                <div className="rounded-2xl border vyro-border bg-surface p-4">
                  <p className="text-ink-secondary">Tokens / Chi phí</p>
                  <p className="mt-1 font-mono text-xl font-bold">
                    {analytics.total_tokens.toLocaleString("vi-VN")} • $
                    {analytics.total_cost_usd.toFixed(4)}
                  </p>
                </div>
              </section>
            )}

            <Tabs
              active={tab}
              onChange={setTab}
              layoutId="admin-ai-agents-tabs"
              items={[
                { id: "analytics", label: "Executions & Analytics", count: executions.length },
                { id: "agents", label: "Agents", count: agents.length },
                { id: "tools", label: "Tool Registry", count: tools.length },
                { id: "workflows", label: "Workflows", count: workflows.length },
                {
                  id: "audits",
                  label: "Security Audit",
                  count: analytics?.audit_logs.length ?? 0,
                },
              ]}
            />

            {tab === "analytics" && (
              <section className="rounded-2xl border vyro-border bg-surface p-4 overflow-x-auto text-xs">
                <h2 className="mb-3 font-display text-sm font-bold flex items-center gap-2">
                  <Activity className="h-4 w-4 text-brand-pulse" />
                  Lịch sử chạy Task gần đây (Ẩn danh prompt riêng tư)
                </h2>
                <table className="w-full text-left border-collapse">
                  <thead className="bg-elevated text-ink-secondary">
                    <tr>
                      <th className="p-2.5">Task ID</th>
                      <th className="p-2.5">Workflow / Loại</th>
                      <th className="p-2.5">Model</th>
                      <th className="p-2.5">Trạng thái</th>
                      <th className="p-2.5">Tokens</th>
                      <th className="p-2.5">Lỗi (nếu có)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {executions.map((ex) => (
                      <tr key={ex.id} className="border-t vyro-border">
                        <td className="p-2.5 font-mono text-[11px]">{ex.id.slice(0, 12)}...</td>
                        <td className="p-2.5">{ex.workflow_slug || ex.task_type}</td>
                        <td className="p-2.5 font-mono">{ex.model}</td>
                        <td className="p-2.5">
                          <Badge
                            variant={
                              ex.status === "COMPLETED"
                                ? "success"
                                : ex.status === "FAILED"
                                  ? "coral"
                                  : "warning"
                            }
                          >
                            {ex.status}
                          </Badge>
                        </td>
                        <td className="p-2.5 font-mono">{ex.total_tokens}</td>
                        <td className="p-2.5 text-rose-300">{ex.error_message || "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </section>
            )}

            {tab === "agents" && (
              <section className="grid gap-3 md:grid-cols-2 text-xs">
                {agents.map((ag) => (
                  <div
                    key={ag.name}
                    className="rounded-2xl border vyro-border bg-surface p-4 flex items-start justify-between gap-3"
                  >
                    <div className="space-y-1">
                      <div className="flex items-center gap-2">
                        <Bot className="h-4 w-4 text-brand-indigo" />
                        <span className="font-semibold">{ag.display_name}</span>
                        <Badge variant={ag.status === "ACTIVE" ? "success" : "coral"}>
                          {ag.status}
                        </Badge>
                      </div>
                      <p className="text-ink-secondary">{ag.description}</p>
                      <p className="font-mono text-[11px] text-ink-secondary">
                        Tools: {ag.allowed_tools.length} • Timeout: {ag.timeout_seconds}s
                      </p>
                    </div>
                    <Button
                      size="sm"
                      variant={ag.status === "ACTIVE" ? "danger" : "primary"}
                      onClick={() => void toggleAgentStatus(ag)}
                    >
                      <Power className="h-3.5 w-3.5" />
                      {ag.status === "ACTIVE" ? "Tắt" : "Bật"}
                    </Button>
                  </div>
                ))}
              </section>
            )}

            {tab === "tools" && (
              <section className="rounded-2xl border vyro-border bg-surface p-4 overflow-x-auto text-xs">
                <table className="w-full text-left border-collapse">
                  <thead className="bg-elevated text-ink-secondary">
                    <tr>
                      <th className="p-2.5">Tool</th>
                      <th className="p-2.5">Nhóm</th>
                      <th className="p-2.5">Risk</th>
                      <th className="p-2.5">Trạng thái</th>
                      <th className="p-2.5">Hành động</th>
                    </tr>
                  </thead>
                  <tbody>
                    {tools.map((tl) => (
                      <tr key={tl.name} className="border-t vyro-border">
                        <td className="p-2.5 font-mono font-semibold flex items-center gap-1.5">
                          <Layers className="h-3.5 w-3.5 text-brand-pulse" />
                          {tl.name}
                        </td>
                        <td className="p-2.5">{tl.category}</td>
                        <td className="p-2.5">
                          <Badge variant={tl.risk_level === "HIGH" ? "coral" : "default"}>
                            {tl.risk_level}
                          </Badge>
                        </td>
                        <td className="p-2.5">
                          <Badge variant={tl.enabled ? "success" : "coral"}>
                            {tl.enabled ? "ENABLED" : "DISABLED"}
                          </Badge>
                        </td>
                        <td className="p-2.5">
                          <Button
                            size="sm"
                            variant={tl.enabled ? "danger" : "primary"}
                            onClick={() => void toggleToolEnabled(tl)}
                          >
                            {tl.enabled ? "Tắt Tool" : "Bật Tool"}
                          </Button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </section>
            )}

            {tab === "workflows" && (
              <section className="grid gap-3 md:grid-cols-3 text-xs">
                {workflows.map((wf) => (
                  <div
                    key={wf.slug}
                    className="rounded-2xl border vyro-border bg-surface p-4 space-y-3"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold flex items-center gap-1.5">
                        <Workflow className="h-4 w-4 text-brand-pulse" />
                        {wf.name}
                      </span>
                      <Badge variant={wf.status === "ACTIVE" ? "success" : "coral"}>
                        {wf.status}
                      </Badge>
                    </div>
                    <p className="text-ink-secondary">{wf.description}</p>
                    <Button
                      size="sm"
                      variant={wf.status === "ACTIVE" ? "danger" : "primary"}
                      onClick={() => void toggleWorkflowStatus(wf)}
                    >
                      {wf.status === "ACTIVE" ? "Tạm tắt Workflow" : "Kích hoạt Workflow"}
                    </Button>
                  </div>
                ))}
              </section>
            )}

            {tab === "audits" && analytics && (
              <section className="rounded-2xl border vyro-border bg-surface p-4 space-y-2 text-xs">
                <h2 className="font-display text-sm font-bold flex items-center gap-2">
                  <ShieldCheck className="h-4 w-4 text-emerald-400" />
                  Security &amp; Operations Audit Logs
                </h2>
                <div className="space-y-1.5 max-h-[420px] overflow-y-auto">
                  {analytics.audit_logs.map((al) => (
                    <div
                      key={al.id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-xl border vyro-border bg-elevated p-2.5 font-mono text-[11px]"
                    >
                      <span>
                        <strong>[{al.actor_type}]</strong> {al.action}
                      </span>
                      <span className="text-ink-secondary">
                        {new Date(al.created_at).toLocaleString("vi-VN")}
                      </span>
                    </div>
                  ))}
                </div>
              </section>
            )}
          </>
        )}
      </div>
    </AppShell>
  );
}
