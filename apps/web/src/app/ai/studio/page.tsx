"use client";

import {
  Bot,
  CheckCircle2,
  Clock,
  Lock,
  ShieldAlert,
  Sparkles,
  XCircle,
} from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { AppShell } from "@/components/shell/AppShell";
import { Button } from "@/components/ui/Button";
import { apiFetch } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-store";

interface AgentInfo {
  name: string;
  display_name: string;
  description: string;
  allowed_tools: string[];
  allowed_actions: string[];
  restricted: boolean;
  accessible: boolean;
}

interface PendingAction {
  action_id: string;
  agent_name: string;
  action_type: string;
  summary_text: string;
  payload_json: Record<string, unknown>;
  status: string;
  expires_at: string;
}

interface AgentInvokeOut {
  thread_id: string;
  agent_name: string;
  reply: string;
  structured_output: Record<string, unknown>;
  pending_actions: PendingAction[];
  model_used: string;
}

interface ActionExecutionOut {
  action_id: string;
  status: string;
  result: Record<string, unknown>;
}

export default function AIStudioPage() {
  const router = useRouter();
  const { user, loading: authLoading } = useAuth();
  const [agents, setAgents] = useState<AgentInfo[]>([]);
  const [selectedAgent, setSelectedAgent] = useState<string>("caption");
  const [goal, setGoal] = useState("");
  const [proposeAction, setProposeAction] = useState<string>("NONE");
  const [visibility, setVisibility] = useState<"PUBLIC" | "FOLLOWERS" | "PRIVATE">("PUBLIC");
  const [result, setResult] = useState<AgentInvokeOut | null>(null);
  const [pendingActions, setPendingActions] = useState<PendingAction[]>([]);
  const [actionMessage, setActionMessage] = useState<{
    text: string;
    postId?: string;
  } | null>(null);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadStudioData = useCallback(async () => {
    const [agRes, pendingRes] = await Promise.all([
      apiFetch<AgentInfo[]>("/ai/agents"),
      apiFetch<PendingAction[]>("/ai/actions/pending"),
    ]);
    if (agRes.success && agRes.data) {
      setAgents(agRes.data.filter((a) => !("is_autonomous" in a) || !(a as { is_autonomous?: boolean }).is_autonomous));
    }
    if (pendingRes.success && pendingRes.data) {
      setPendingActions(pendingRes.data);
    }
  }, []);

  useEffect(() => {
    if (!authLoading && !user) {
      router.replace("/login");
    }
  }, [authLoading, user, router]);

  useEffect(() => {
    if (user) {
      void loadStudioData();
    }
  }, [user, loadStudioData]);

  const currentSpec = agents.find((a) => a.name === selectedAgent);

  const handleInvoke = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!goal.trim() || running) return;
    setError(null);
    setActionMessage(null);
    setRunning(true);

    const res = await apiFetch<AgentInvokeOut>(`/ai/agents/${selectedAgent}/invoke`, {
      method: "POST",
      body: JSON.stringify({
        goal: goal.trim(),
        context: { visibility, post_type: "TEXT" },
        propose_action: proposeAction,
      }),
    });
    setRunning(false);

    if (!res.success || !res.data) {
      setError(res.error?.message || "Không thể thực thi Agent.");
      return;
    }
    setResult(res.data);
    await loadStudioData();
  };

  const handleConfirm = async (actionId: string) => {
    setError(null);
    const res = await apiFetch<ActionExecutionOut>(`/ai/actions/${actionId}/confirm`, {
      method: "POST",
      body: JSON.stringify({}),
    });
    if (!res.success || !res.data) {
      setError(res.error?.message || "Xác nhận hành động thất bại.");
      return;
    }
    const postId =
      typeof res.data.result?.post_id === "string" ? res.data.result.post_id : undefined;
    setActionMessage({
      text: `Đã xác nhận & thực thi thành công (${res.data.status}).`,
      postId,
    });
    await loadStudioData();
  };

  const handleReject = async (actionId: string) => {
    setError(null);
    const res = await apiFetch<ActionExecutionOut>(`/ai/actions/${actionId}/reject`, {
      method: "POST",
    });
    if (res.success) {
      setActionMessage({ text: "Đã hủy bỏ hành động đề xuất." });
      await loadStudioData();
    }
  };

  return (
    <AppShell activeNav="ai">
      <div className="mx-auto max-w-6xl px-4 py-6 space-y-6">
        <header className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="font-display text-2xl font-bold flex items-center gap-2">
              <Sparkles className="h-6 w-6 text-brand-indigo" />
              VYRO AI Studio • 8 Specialized Agents
            </h1>
            <p className="text-xs text-ink-secondary mt-1">
              Mọi hành động thay đổi dữ liệu đều qua cổng xác nhận Human-in-the-Loop (HITL).
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Link
              href="/ai"
              className="rounded-xl border vyro-border bg-surface px-3.5 py-2 text-xs font-medium text-ink-primary hover:border-brand-pulse/60 flex items-center gap-1.5"
            >
              <Bot className="h-4 w-4 text-brand-pulse" />
              AI Chatbot RAG
            </Link>
            <Link
              href="/ai/creator"
              className="rounded-xl border vyro-border bg-surface px-3.5 py-2 text-xs font-medium text-ink-primary hover:border-brand-indigo/60 flex items-center gap-1.5"
            >
              <Sparkles className="h-4 w-4 text-brand-indigo" />
              Creator Studio (7 Công cụ)
            </Link>
            <Link
              href="/ai/agents"
              className="rounded-xl border vyro-border bg-surface px-3.5 py-2 text-xs font-medium text-ink-primary hover:border-brand-pulse/60 flex items-center gap-1.5"
            >
              AI Agent Center
            </Link>
          </div>
        </header>

        <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {agents.map((ag) => {
            const active = selectedAgent === ag.name;
            return (
              <button
                key={ag.name}
                type="button"
                disabled={!ag.accessible}
                onClick={() => {
                  setSelectedAgent(ag.name);
                  setProposeAction("NONE");
                }}
                className={`rounded-2xl border p-4 text-left transition-all space-y-1.5 ${
                  active
                    ? "border-brand-indigo bg-brand-indigo/15"
                    : "vyro-border bg-surface hover:border-white/20"
                } ${!ag.accessible ? "opacity-55 cursor-not-allowed" : ""}`}
              >
                <div className="flex items-center justify-between">
                  <span className="font-display text-sm font-semibold">{ag.display_name}</span>
                  {!ag.accessible && <Lock className="h-3.5 w-3.5 text-brand-coral" />}
                </div>
                <p className="text-xs text-ink-secondary line-clamp-2">{ag.description}</p>
              </button>
            );
          })}
        </section>

        <div className="grid gap-6 lg:grid-cols-12">
          <form
            onSubmit={(e) => void handleInvoke(e)}
            className="lg:col-span-7 rounded-3xl border vyro-border bg-surface p-5 space-y-4"
          >
            <div className="flex items-center justify-between">
              <h2 className="font-display text-base font-semibold">
                {currentSpec?.display_name ?? selectedAgent}
              </h2>
              <span className="font-mono text-[11px] text-brand-pulse">
                Tools: {currentSpec?.allowed_tools.join(", ") || "readonly"}
              </span>
            </div>

            <div>
              <label className="text-xs text-ink-secondary">Mục tiêu / Yêu cầu</label>
              <textarea
                rows={4}
                value={goal}
                onChange={(e) => setGoal(e.target.value)}
                placeholder="Ví dụ: Viết caption ra mắt bộ lọc ảnh mùa hè hoặc phân tích hiệu suất bài đăng của tôi..."
                className="mt-1.5 w-full rounded-2xl border vyro-border bg-elevated p-3 text-sm focus:border-brand-indigo focus:outline-none"
              />
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="text-xs text-ink-secondary">Đề xuất hành động (HITL Gate)</label>
                <select
                  value={proposeAction}
                  onChange={(e) => setProposeAction(e.target.value)}
                  className="mt-1 h-10 w-full rounded-xl border vyro-border bg-elevated px-3 text-xs"
                >
                  {(currentSpec?.allowed_actions ?? ["NONE"]).map((act) => (
                    <option key={act} value={act}>
                      {act === "NONE" ? "Chỉ tư vấn (không ghi DB)" : act}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="text-xs text-ink-secondary">Quyền xem (nếu đề xuất đăng)</label>
                <select
                  value={visibility}
                  onChange={(e) => setVisibility(e.target.value as typeof visibility)}
                  className="mt-1 h-10 w-full rounded-xl border vyro-border bg-elevated px-3 text-xs"
                >
                  <option value="PUBLIC">Công khai</option>
                  <option value="FOLLOWERS">Người theo dõi</option>
                  <option value="PRIVATE">Chỉ mình tôi</option>
                </select>
              </div>
            </div>

            {error && (
              <div className="rounded-xl border border-red-500/40 bg-red-500/10 px-3 py-2 text-xs text-red-300">
                {error}
              </div>
            )}

            <Button type="submit" loading={running} className="w-full">
              <Sparkles className="h-4 w-4" /> Chạy Agent
            </Button>

            {result && (
              <div className="rounded-2xl border vyro-border bg-elevated p-4 space-y-2 text-sm">
                <div className="flex items-center justify-between text-[11px] font-mono text-ink-secondary">
                  <span>Kết quả từ {result.agent_name}</span>
                  <span>{result.model_used}</span>
                </div>
                <p className="whitespace-pre-wrap leading-relaxed">{result.reply}</p>
                <pre className="overflow-x-auto rounded-xl bg-black/30 p-3 font-mono text-[11px] text-brand-pulse">
                  {JSON.stringify(result.structured_output, null, 2)}
                </pre>
              </div>
            )}
          </form>

          <section className="lg:col-span-5 rounded-3xl border vyro-border bg-surface p-5 space-y-4 h-fit">
            <div className="flex items-center justify-between">
              <h2 className="font-display text-base font-semibold flex items-center gap-2">
                <ShieldAlert className="h-4 w-4 text-brand-coral" />
                Cổng xác nhận HITL ({pendingActions.length})
              </h2>
            </div>
            <p className="text-xs text-ink-secondary">
              Agent không thể tự ý đăng bài, xóa bài hay đổi quyền riêng tư cho tới khi bạn bấm
              Xác nhận bên dưới.
            </p>

            {actionMessage && (
              <div className="rounded-xl border border-green-500/40 bg-green-500/10 px-3 py-2 text-xs text-green-300 flex flex-wrap items-center justify-between gap-2 break-words">
                <span>{actionMessage.text}</span>
                {actionMessage.postId && (
                  <Link
                    href={`/post/${actionMessage.postId}`}
                    className="font-semibold underline text-brand-pulse"
                  >
                    Xem bài viết
                  </Link>
                )}
              </div>
            )}

            {pendingActions.length === 0 ? (
              <div className="rounded-2xl border vyro-border bg-elevated p-6 text-center text-xs text-ink-secondary">
                Không có hành động nào đang chờ xác nhận.
              </div>
            ) : (
              <div className="space-y-3">
                {pendingActions.map((act) => (
                  <div
                    key={act.action_id}
                    className="rounded-2xl border vyro-border bg-elevated p-4 space-y-2.5 text-xs"
                  >
                    <div className="flex items-center justify-between font-mono">
                      <span className="text-brand-coral font-semibold">{act.action_type}</span>
                      <span className="inline-flex items-center gap-1 text-ink-secondary">
                        <Clock className="h-3 w-3" />
                        {new Date(act.expires_at).toLocaleTimeString("vi-VN")}
                      </span>
                    </div>
                    <p className="text-ink-primary break-words line-clamp-3">{act.summary_text}</p>
                    <div className="flex gap-2 pt-1">
                      <Button
                        size="sm"
                        className="flex-1"
                        onClick={() => void handleConfirm(act.action_id)}
                      >
                        <CheckCircle2 className="h-3.5 w-3.5" /> Xác nhận thực thi
                      </Button>
                      <Button
                        size="sm"
                        variant="danger"
                        onClick={() => void handleReject(act.action_id)}
                      >
                        <XCircle className="h-3.5 w-3.5" /> Hủy
                      </Button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>
      </div>
    </AppShell>
  );
}
