"use client";

import { Bot, Check, Power, ShieldAlert, Sliders, Users } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { AppShell } from "@/components/shell/AppShell";
import { Button } from "@/components/ui/Button";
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

export default function AdminDashboardPage() {
  const [overview, setOverview] = useState<AdminOverview | null>(null);
  const [aiOverview, setAiOverview] = useState<AdminAIOverview | null>(null);
  const [reports, setReports] = useState<ReportItem[]>([]);
  const [configs, setConfigs] = useState<ConfigItem[]>([]);
  const [audits, setAudits] = useState<AuditItem[]>([]);
  const [error, setError] = useState<string | null>(null);

  const loadAdminData = useCallback(async () => {
    setError(null);
    const [ov, rep, cfg, aud, aiOv] = await Promise.all([
      apiFetch<AdminOverview>("/admin/stats/overview"),
      apiFetch<ReportItem[]>("/admin/reports?status=OPEN"),
      apiFetch<ConfigItem[]>("/admin/configs"),
      apiFetch<AuditItem[]>("/admin/audit-logs?limit=20"),
      apiFetch<AdminAIOverview>("/admin/ai/overview"),
    ]);
    if (!ov.success) {
      setError(ov.error?.message || "Bạn cần quyền Moderator/Admin để truy cập.");
      return;
    }
    setOverview(ov.data);
    setAiOverview(aiOv.data ?? null);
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

  return (
    <AppShell activeNav="profile">
      <div className="mx-auto max-w-6xl px-4 py-6 space-y-6">
        <div className="flex items-center justify-between">
          <h1 className="font-display text-2xl font-bold flex items-center gap-2">
            <ShieldAlert className="h-6 w-6 text-brand-coral" />
            Admin &amp; Moderation Dashboard
          </h1>
          <Button variant="secondary" size="sm" onClick={() => void loadAdminData()}>
            Làm mới
          </Button>
        </div>

        {error ? (
          <div className="rounded-2xl border border-red-500/40 bg-red-500/10 p-6 text-sm text-red-300">
            {error}
          </div>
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

            {aiOverview && (
              <section className="rounded-3xl border vyro-border bg-surface p-5 flex flex-wrap items-center justify-between gap-4">
                <div className="space-y-1">
                  <h2 className="font-display text-base font-semibold flex items-center gap-2">
                    <Bot className="h-4 w-4 text-brand-pulse" />
                    AI Studio Usage &amp; Kill-Switch
                  </h2>
                  <p className="text-xs text-ink-secondary font-mono">
                    24h: {aiOverview.total_requests_24h} req • {aiOverview.total_tokens_24h} tokens •
                    Limit {aiOverview.daily_request_limit}/ngày • HITL chờ:{" "}
                    {aiOverview.pending_actions_count}
                  </p>
                </div>
                <Button
                  size="sm"
                  variant={aiOverview.ai_enabled ? "danger" : "primary"}
                  onClick={() => void toggleAIKillSwitch()}
                >
                  <Power className="h-3.5 w-3.5" />
                  {aiOverview.ai_enabled ? "Tạm tắt AI (Kill-Switch)" : "Bật lại AI"}
                </Button>
              </section>
            )}

            <div className="grid gap-6 lg:grid-cols-2">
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
          </>
        )}
      </div>
    </AppShell>
  );
}
