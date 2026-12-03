"use client";

import {
  Bot,
  Check,
  Coins,
  HardDrive,
  Power,
  ShieldAlert,
  Sliders,
  Trash2,
  Users,
} from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { AppShell } from "@/components/shell/AppShell";
import { ErrorState } from "@/components/feedback/States";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Tabs } from "@/components/ui/Tabs";
import { apiFetch } from "@/lib/api-client";

interface AdminOverview {
  total_users: number;
  total_posts: number;
  open_reports: number;
  total_media_assets: number;
  total_media_bytes: number;
}

interface ReportItem {
  id: string;
  target_type: string;
  target_id: string;
  reason_code: string;
  description?: string | null;
  status: string;
  created_at: string;
}

interface ConfigItem {
  config_key: string;
  config_value_json: { value?: unknown };
  description: string;
}

interface AuditItem {
  id: string;
  action: string;
  target_type: string;
  target_id: string;
  reason?: string | null;
  created_at: string;
}

interface AdminAIOverview {
  ai_enabled: boolean;
  daily_request_limit: number;
  total_requests_24h: number;
  total_tokens_24h: number;
  estimated_cost_usd_24h: number;
  pending_actions_count: number;
  by_agent: Record<string, number>;
}

interface AdminAIUsageStats {
  today_requests: number;
  requests_7d: number;
  requests_total: number;
  total_tokens: number;
  estimated_cost_usd: number;
  error_count: number;
  error_rate_pct: number;
  avg_latency_ms: number;
  by_provider: {
    provider: string;
    requests: number;
    tokens: number;
    cost_usd: number;
    errors: number;
  }[];
  by_model: {
    model: string;
    provider: string;
    requests: number;
    tokens: number;
    cost_usd: number;
  }[];
}

interface AdminAIHealth {
  status: string;
  default_provider: string;
  default_model: string;
  providers: {
    provider: string;
    configured: boolean;
    status: string;
    mode?: string;
    reason?: string;
  }[];
}

interface AdminStorageSummary {
  total_assets: number;
  total_bytes: number;
  by_status: Record<string, number>;
  stale_orphan_count: number;
  stale_orphan_bytes: number;
}

interface AdminPayoutItem {
  id: string;
  user_id: string;
  amount: number;
  destination_info: string;
  status: string;
  created_at: string;
}

export default function AdminDashboardPage() {
  const [activeTab, setActiveTab] = useState<"moderation" | "ai_storage" | "payouts" | "audits">(
    "moderation"
  );
  const [overview, setOverview] = useState<AdminOverview | null>(null);
  const [aiOverview, setAiOverview] = useState<AdminAIOverview | null>(null);
  const [aiUsageStats, setAiUsageStats] = useState<AdminAIUsageStats | null>(null);
  const [aiHealth, setAiHealth] = useState<AdminAIHealth | null>(null);
  const [storageSummary, setStorageSummary] = useState<AdminStorageSummary | null>(null);
  const [payouts, setPayouts] = useState<AdminPayoutItem[]>([]);
  const [reports, setReports] = useState<ReportItem[]>([]);
  const [configs, setConfigs] = useState<ConfigItem[]>([]);
  const [audits, setAudits] = useState<AuditItem[]>([]);
  const [error, setError] = useState<string | null>(null);

  const loadAdminData = useCallback(async () => {
    setError(null);
    const [ov, rep, cfg, aud, aiOv, aiUsage, aiHp, stSum, payRes] = await Promise.all([
      apiFetch<AdminOverview>("/admin/stats/overview"),
      apiFetch<ReportItem[]>("/admin/reports?status=OPEN"),
      apiFetch<ConfigItem[]>("/admin/configs"),
      apiFetch<AuditItem[]>("/admin/audit-logs?limit=20"),
      apiFetch<AdminAIOverview>("/admin/ai/overview"),
      apiFetch<AdminAIUsageStats>("/admin/ai/usage?days=30"),
      apiFetch<AdminAIHealth>("/admin/ai/health"),
      apiFetch<AdminStorageSummary>("/admin/storage/summary"),
      apiFetch<AdminPayoutItem[]>("/admin/payouts?status=PENDING"),
    ]);
    if (!ov.success) {
      setError(ov.error?.message || "Bạn cần quyền Moderator/Admin để truy cập.");
      return;
    }
    setOverview(ov.data);
    setAiOverview(aiOv.data ?? null);
    setAiUsageStats(aiUsage.data ?? null);
    setAiHealth(aiHp.data ?? null);
    setStorageSummary(stSum.data ?? null);
    setPayouts(payRes.data ?? []);
    setReports(rep.data ?? []);
    setConfigs(cfg.data ?? []);
    setAudits(aud.data ?? []);
  }, []);

  useEffect(() => {
    void loadAdminData();
  }, [loadAdminData]);

  const resolveReport = async (reportId: string, decision: "DISMISSED" | "REMOVE_TARGET") => {
    await apiFetch(`/admin/reports/${reportId}/resolve`, {
      method: "POST",
      body: JSON.stringify({
        decision,
        resolution_note: decision === "DISMISSED" ? "Không vi phạm" : "Đã gỡ nội dung vi phạm",
      }),
    });
    void loadAdminData();
  };

  const toggleAIKillSwitch = async () => {
    if (!aiOverview) return;
    await apiFetch<AdminAIOverview>("/admin/ai/config", {
      method: "PATCH",
      body: JSON.stringify({
        enabled: !aiOverview.ai_enabled,
        reason: !aiOverview.ai_enabled ? "Bật lại hệ thống AI" : "Tạm tắt khẩn cấp AI",
      }),
    });
    void loadAdminData();
  };

  const cleanupStorage = async () => {
    await apiFetch("/admin/storage/cleanup", {
      method: "POST",
      body: JSON.stringify({ include_failed: true, reason: "Dọn dẹp từ Admin Dashboard" }),
    });
    void loadAdminData();
  };

  const resolvePayout = async (payoutId: string, decision: "APPROVE" | "REJECT") => {
    await apiFetch(`/admin/payouts/${payoutId}/resolve`, {
      method: "POST",
      body: JSON.stringify({
        decision,
        review_note:
          decision === "APPROVE" ? "Đã giải ngân qua Admin Panel" : "Từ chối & hoàn tiền vào ví",
      }),
    });
    void loadAdminData();
  };

  return (
    <AppShell activeNav="profile">
      <div className="mx-auto max-w-6xl px-4 py-6 space-y-6">
        <div className="flex items-center justify-between">
          <h1 className="font-display text-2xl font-bold flex items-center gap-2">
            <ShieldAlert className="h-6 w-6 text-brand-coral" />
            Admin &amp; Moderation Dashboard
          </h1>
          <div className="flex flex-wrap items-center gap-2">
            <Link href="/admin/moderation">
              <Button size="sm">Trust &amp; Safety Studio</Button>
            </Link>
            <Button variant="secondary" size="sm" onClick={() => void loadAdminData()}>
              Làm mới
            </Button>
          </div>
        </div>

        {error ? (
          <ErrorState message={error} onRetry={() => void loadAdminData()} />
        ) : (
          <>
            {overview && (
              <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
                <div className="rounded-2xl border vyro-border bg-surface p-4">
                  <p className="text-xs text-ink-secondary flex items-center gap-1.5">
                    <Users className="h-4 w-4 text-brand-pulse" /> Người dùng
                  </p>
                  <p className="mt-2 font-mono text-2xl font-bold">{overview.total_users}</p>
                </div>
                <div className="rounded-2xl border vyro-border bg-surface p-4">
                  <p className="text-xs text-ink-secondary">Tổng bài đăng</p>
                  <p className="mt-2 font-mono text-2xl font-bold">{overview.total_posts}</p>
                </div>
                <div className="rounded-2xl border vyro-border bg-surface p-4">
                  <p className="text-xs text-ink-secondary">Báo cáo chờ duyệt</p>
                  <p className="mt-2 font-mono text-2xl font-bold text-brand-coral">
                    {overview.open_reports}
                  </p>
                </div>
                <div className="rounded-2xl border vyro-border bg-surface p-4">
                  <p className="text-xs text-ink-secondary">Media Assets</p>
                  <p className="mt-2 font-mono text-2xl font-bold">{overview.total_media_assets}</p>
                </div>
              </div>
            )}

            <Tabs
              active={activeTab}
              onChange={setActiveTab}
              layoutId="admin-sections-tabs"
              items={[
                { id: "moderation", label: "Kiểm duyệt", count: reports.length },
                { id: "ai_storage", label: "AI & Storage" },
                { id: "payouts", label: "Rút tiền & Cấu hình", count: payouts.length },
                { id: "audits", label: "Audit Logs", count: audits.length },
              ]}
            />

            {activeTab === "ai_storage" && aiOverview && (
              <div className="space-y-4">
                <section className="rounded-3xl border vyro-border bg-surface p-5 flex flex-wrap items-center justify-between gap-4">
                  <div className="space-y-1">
                    <h2 className="font-display text-base font-semibold flex items-center gap-2">
                      <Bot className="h-4 w-4 text-brand-pulse" />
                      AI Studio Usage &amp; Kill-Switch
                      <Badge variant={aiOverview.ai_enabled ? "success" : "coral"}>
                        {aiOverview.ai_enabled ? "ACTIVE" : "DISABLED"}
                      </Badge>
                    </h2>
                    <p className="text-xs text-ink-secondary font-mono">
                      24h: {aiOverview.total_requests_24h} req • {aiOverview.total_tokens_24h}{" "}
                      tokens • Limit {aiOverview.daily_request_limit}/ngày • HITL chờ:{" "}
                      {aiOverview.pending_actions_count}
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <Link href="/admin/ai-agents">
                      <Button size="sm" variant="secondary">
                        Quản trị AI Agents &amp; Tools
                      </Button>
                    </Link>
                    <Button
                      size="sm"
                      variant={aiOverview.ai_enabled ? "danger" : "primary"}
                      onClick={() => void toggleAIKillSwitch()}
                    >
                      <Power className="h-3.5 w-3.5" />
                      {aiOverview.ai_enabled ? "Tạm tắt AI (Kill-Switch)" : "Bật lại AI"}
                    </Button>
                  </div>
                </section>

                {aiUsageStats && (
                  <section className="rounded-3xl border vyro-border bg-surface p-5 space-y-4">
                    <div className="grid gap-3 sm:grid-cols-4 text-xs">
                      <div className="rounded-2xl border vyro-border bg-elevated p-3">
                        <p className="text-ink-secondary">7 ngày / 30 ngày</p>
                        <p className="mt-1 font-mono text-base font-bold">
                          {aiUsageStats.requests_7d} / {aiUsageStats.requests_total} req
                        </p>
                      </div>
                      <div className="rounded-2xl border vyro-border bg-elevated p-3">
                        <p className="text-ink-secondary">Tổng Tokens (30d)</p>
                        <p className="mt-1 font-mono text-base font-bold">
                          {aiUsageStats.total_tokens.toLocaleString("vi-VN")}
                        </p>
                      </div>
                      <div className="rounded-2xl border vyro-border bg-elevated p-3">
                        <p className="text-ink-secondary">Độ trễ TB / Tỷ lệ lỗi</p>
                        <p className="mt-1 font-mono text-base font-bold">
                          {aiUsageStats.avg_latency_ms}ms • {aiUsageStats.error_rate_pct}%
                        </p>
                      </div>
                      <div className="rounded-2xl border vyro-border bg-elevated p-3">
                        <p className="text-ink-secondary">Chi phí ước tính (30d)</p>
                        <p className="mt-1 font-mono text-base font-bold">
                          ${aiUsageStats.estimated_cost_usd.toFixed(4)}
                        </p>
                      </div>
                    </div>

                    {aiHealth && (
                      <div className="space-y-2">
                        <p className="text-xs font-semibold text-ink-secondary">
                          Sức khỏe AI Providers (Mặc định: {aiHealth.default_provider}/
                          {aiHealth.default_model})
                        </p>
                        <div className="grid gap-2 sm:grid-cols-3 lg:grid-cols-5 text-xs">
                          {aiHealth.providers.map((p) => (
                            <div
                              key={p.provider}
                              className="rounded-xl border vyro-border bg-elevated p-2.5 space-y-1"
                            >
                              <div className="flex items-center justify-between">
                                <span className="font-mono font-semibold">{p.provider}</span>
                                <Badge variant={p.status === "HEALTHY" ? "success" : "default"}>
                                  {p.status}
                                </Badge>
                              </div>
                              <p className="text-[11px] text-ink-secondary">
                                {p.configured ? "Đã cấu hình" : p.reason || "Chưa có key"}
                              </p>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                  </section>
                )}
              </div>
            )}

            {activeTab === "ai_storage" && storageSummary && (
              <section className="rounded-3xl border vyro-border bg-surface p-5 flex flex-wrap items-center justify-between gap-4">
                <div className="space-y-1">
                  <h2 className="font-display text-base font-semibold flex items-center gap-2">
                    <HardDrive className="h-4 w-4 text-brand-pulse" />
                    Quản lý Storage &amp; File mồ côi
                  </h2>
                  <p className="text-xs text-ink-secondary font-mono">
                    Tổng: {storageSummary.total_assets} tệp (
                    {(storageSummary.total_bytes / 1024 / 1024).toFixed(2)} MB) • Rác chờ dọn:{" "}
                    {storageSummary.stale_orphan_count}
                  </p>
                </div>
                <Button size="sm" variant="secondary" onClick={() => void cleanupStorage()}>
                  <Trash2 className="h-3.5 w-3.5" /> Dọn file rác
                </Button>
              </section>
            )}

            {activeTab === "payouts" && (
              <div className="grid gap-6 lg:grid-cols-2">
                <section className="rounded-3xl border vyro-border bg-surface p-5 space-y-3">
                  <h2 className="font-display text-base font-semibold flex items-center gap-2">
                    <Coins className="h-4 w-4 text-amber-400" />
                    Duyệt Rút tiền Creator ({payouts.length})
                  </h2>
                  {payouts.length === 0 ? (
                    <p className="text-xs text-ink-secondary">Không có yêu cầu rút tiền chờ duyệt.</p>
                  ) : (
                    payouts.map((p) => (
                      <div
                        key={p.id}
                        className="flex items-center justify-between gap-3 rounded-2xl border vyro-border bg-elevated p-3 text-xs"
                      >
                        <div>
                          <p className="font-mono font-semibold text-amber-300">
                            {p.amount.toLocaleString("vi-VN")} ₫
                          </p>
                          <p className="text-ink-secondary">{p.destination_info}</p>
                        </div>
                        <div className="flex gap-2">
                          <Button size="sm" onClick={() => void resolvePayout(p.id, "APPROVE")}>
                            Duyệt
                          </Button>
                          <Button
                            size="sm"
                            variant="danger"
                            onClick={() => void resolvePayout(p.id, "REJECT")}
                          >
                            Từ chối
                          </Button>
                        </div>
                      </div>
                    ))
                  )}
                </section>

                <section className="rounded-3xl border vyro-border bg-surface p-5 space-y-3">
                  <h2 className="font-display text-base font-semibold flex items-center gap-2">
                    <Sliders className="h-4 w-4 text-brand-pulse" />
                    Cấu hình Hệ thống Động
                  </h2>
                  {configs.map((c) => (
                    <div
                      key={c.config_key}
                      className="flex items-center justify-between rounded-xl border vyro-border bg-elevated px-3.5 py-2.5 text-xs"
                    >
                      <div>
                        <p className="font-mono text-ink-primary">{c.config_key}</p>
                        <p className="text-ink-secondary">{c.description}</p>
                      </div>
                      <span className="font-mono text-brand-pulse font-semibold">
                        {String(c.config_value_json?.value ?? "")}
                      </span>
                    </div>
                  ))}
                </section>
              </div>
            )}

            {activeTab === "moderation" && (
              <section className="rounded-3xl border vyro-border bg-surface p-5 space-y-3">
                <h2 className="font-display text-base font-semibold">Hàng đợi Báo cáo (OPEN)</h2>
                {reports.length === 0 ? (
                  <p className="text-xs text-ink-secondary">Không còn báo cáo nào chờ xử lý.</p>
                ) : (
                  reports.map((r) => (
                    <div
                      key={r.id}
                      className="rounded-2xl border vyro-border bg-elevated p-3.5 text-xs space-y-2"
                    >
                      <div className="flex justify-between font-mono">
                        <span className="text-brand-coral">{r.reason_code}</span>
                        <span>{r.target_type}</span>
                      </div>
                      <p className="text-ink-secondary">{r.description || "Không có mô tả"}</p>
                      <div className="flex gap-2">
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => void resolveReport(r.id, "DISMISSED")}
                        >
                          <Check className="h-3.5 w-3.5" /> Bỏ qua
                        </Button>
                        <Button
                          size="sm"
                          variant="danger"
                          onClick={() => void resolveReport(r.id, "REMOVE_TARGET")}
                        >
                          Gỡ nội dung
                        </Button>
                      </div>
                    </div>
                  ))
                )}
              </section>
            )}

            {activeTab === "audits" && (
              <section className="rounded-3xl border vyro-border bg-surface p-5 space-y-3">
                <h2 className="font-display text-base font-semibold">Nhật ký Hoạt động (Audit Logs)</h2>
                {audits.length === 0 ? (
                  <p className="text-xs text-ink-secondary">Chưa có bản ghi nhật ký nào.</p>
                ) : (
                  <div className="space-y-2">
                    {audits.map((a) => (
                      <div
                        key={a.id}
                        className="flex flex-wrap items-center justify-between gap-2 rounded-xl border vyro-border bg-elevated px-3.5 py-2 text-xs"
                      >
                        <span className="font-mono text-brand-indigo">{a.action}</span>
                        <span className="text-ink-secondary">{a.reason}</span>
                        <span className="font-mono text-ink-secondary">
                          {new Date(a.created_at).toLocaleString("vi-VN")}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </section>
            )}
          </>
        )}
      </div>
    </AppShell>
  );
}
