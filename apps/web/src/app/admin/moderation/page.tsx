"use client";

import {
  Activity,
  Bot,
  CheckCircle2,
  Copyright,
  FileSearch,
  Scale,
  ShieldAlert,
  ShieldCheck,
  UserCheck,
  Users,
} from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { ErrorState, LoadingState } from "@/components/feedback/States";
import { AppShell } from "@/components/shell/AppShell";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { Tabs } from "@/components/ui/Tabs";
import { useToast } from "@/components/ui/Toast";
import { apiFetch } from "@/lib/api-client";
import type {
  AdminReportDetail,
  AppealItem,
  CopyrightComplaintItem,
  ModerationAuditItem,
  ModerationOverview,
  ModerationTaskItem,
  SpamEventItem,
  UserSafetyAdminSummary,
} from "@/lib/trust-safety-api";

export default function AdminModerationPage() {
  const { pushToast } = useToast();
  const [tab, setTab] = useState<
    "reports" | "queue" | "appeals" | "copyright" | "users" | "ai_spam" | "audits"
  >("reports");

  const [overview, setOverview] = useState<ModerationOverview | null>(null);
  const [reports, setReports] = useState<AdminReportDetail[]>([]);
  const [selectedReport, setSelectedReport] = useState<AdminReportDetail | null>(null);
  const [tasks, setTasks] = useState<ModerationTaskItem[]>([]);
  const [appeals, setAppeals] = useState<AppealItem[]>([]);
  const [copyrights, setCopyrights] = useState<CopyrightComplaintItem[]>([]);
  const [spamEvents, setSpamEvents] = useState<SpamEventItem[]>([]);
  const [audits, setAudits] = useState<ModerationAuditItem[]>([]);

  const [statusFilter, setStatusFilter] = useState("ALL");
  const [priorityFilter, setPriorityFilter] = useState("ALL");
  const [searchQuery, setSearchQuery] = useState("");
  const [decisionNote, setDecisionNote] = useState("");
  const [internalNote, setInternalNote] = useState("");

  // User safety lookup
  const [lookupUserId, setLookupUserId] = useState("");
  const [userSafety, setUserSafety] = useState<UserSafetyAdminSummary | null>(null);
  const [enforceReason, setEnforceReason] = useState("");

  // AI analyzer test tool
  const [analyzeText, setAnalyzeText] = useState("");
  const [analyzeRes, setAnalyzeRes] = useState<Record<string, unknown> | null>(null);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    const params = new URLSearchParams();
    if (statusFilter !== "ALL") params.set("status", statusFilter);
    if (priorityFilter !== "ALL") params.set("priority", priorityFilter);
    if (searchQuery.trim()) params.set("q", searchQuery.trim());

    const [ov, rep, qRes, appRes, cpRes, spRes, auRes] = await Promise.all([
      apiFetch<ModerationOverview>("/admin/moderation/overview"),
      apiFetch<AdminReportDetail[]>(`/admin/moderation/reports?${params.toString()}`),
      apiFetch<ModerationTaskItem[]>("/admin/moderation/queue"),
      apiFetch<AppealItem[]>("/admin/appeals"),
      apiFetch<CopyrightComplaintItem[]>("/admin/copyright/complaints"),
      apiFetch<SpamEventItem[]>("/admin/moderation/spam-events"),
      apiFetch<ModerationAuditItem[]>("/admin/moderation/audit-logs"),
    ]);

    if (!ov.success || !ov.data) {
      setError(ov.error?.message || "Bạn cần quyền MODERATOR/ADMIN để truy cập trang này.");
      setLoading(false);
      return;
    }
    setOverview(ov.data);
    setReports(rep.data ?? []);
    setTasks(qRes.data ?? []);
    setAppeals(appRes.data ?? []);
    setCopyrights(cpRes.data ?? []);
    setSpamEvents(spRes.data ?? []);
    setAudits(auRes.data ?? []);
    setLoading(false);
  }, [statusFilter, priorityFilter, searchQuery]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const inspectReport = async (reportId: string) => {
    const res = await apiFetch<AdminReportDetail>(`/admin/reports/${reportId}`);
    if (res.success && res.data) {
      setSelectedReport(res.data);
    }
  };

  const assignToSelf = async (reportId: string) => {
    const res = await apiFetch<AdminReportDetail>(`/admin/reports/${reportId}/assign`, {
      method: "PATCH",
      body: JSON.stringify({ internal_note: internalNote.trim() || "Nhận xử lý báo cáo" }),
    });
    if (res.success && res.data) {
      setSelectedReport(res.data);
      pushToast("Đã nhận xử lý báo cáo.", "success");
      void loadAll();
    } else {
      pushToast(res.error?.message || "Không thể gán báo cáo.", "error");
    }
  };

  const executeReportDecision = async (reportId: string, decision: string) => {
    const note = decisionNote.trim() || `Quyết định kiểm duyệt: ${decision}`;
    const res = await apiFetch<AdminReportDetail>(`/admin/reports/${reportId}/decision`, {
      method: "POST",
      body: JSON.stringify({
        decision,
        note,
        internal_note: internalNote.trim() || undefined,
      }),
    });
    if (!res.success || !res.data) {
      pushToast(res.error?.message || "Không thể thực hiện quyết định.", "error");
      return;
    }
    setSelectedReport(res.data);
    setDecisionNote("");
    pushToast(`Đã xử lý báo cáo (${decision}).`, "success");
    void loadAll();
  };

  const reviewTask = async (
    taskId: string,
    status: "APPROVED" | "REJECTED",
    reviewLabel: "CONFIRMED" | "FALSE_POSITIVE" | "FALSE_NEGATIVE"
  ) => {
    const res = await apiFetch(`/admin/moderation/${taskId}/review`, {
      method: "POST",
      body: JSON.stringify({
        status,
        review_label: reviewLabel,
        internal_note: `Đánh giá: ${reviewLabel}`,
      }),
    });
    if (res.success) {
      pushToast(`Đã cập nhật tác vụ (${reviewLabel}).`, "success");
      void loadAll();
    }
  };

  const decideAppeal = async (appealId: string, decision: "APPROVED" | "REJECTED") => {
    const res = await apiFetch(`/admin/appeals/${appealId}/decision`, {
      method: "POST",
      body: JSON.stringify({
        decision,
        decision_note:
          decision === "APPROVED"
            ? "Chấp thuận khiếu nại sau khi xem xét độc lập."
            : "Giữ nguyên quyết định kiểm duyệt theo Tiêu chuẩn cộng đồng.",
        restore_target: true,
        restore_account: true,
      }),
    });
    if (!res.success) {
      pushToast(res.error?.message || "Không thể xử lý khiếu nại.", "error");
      return;
    }
    pushToast(`Đã xử lý đơn khiếu nại (${decision}).`, "success");
    void loadAll();
  };

  const decideCopyright = async (complaintId: string, decision: string) => {
    const res = await apiFetch(`/admin/copyright/complaints/${complaintId}/decision`, {
      method: "POST",
      body: JSON.stringify({
        decision,
        note: `Cập nhật hồ sơ bản quyền: ${decision}`,
      }),
    });
    if (!res.success) {
      pushToast(res.error?.message || "Không thể xử lý khiếu nại bản quyền.", "error");
      return;
    }
    pushToast(`Đã cập nhật bản quyền (${decision}).`, "success");
    void loadAll();
  };

  const lookupUserSafety = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!lookupUserId.trim()) return;
    const res = await apiFetch<UserSafetyAdminSummary>(
      `/admin/users/${encodeURIComponent(lookupUserId.trim())}/violations`
    );
    if (!res.success || !res.data) {
      pushToast(res.error?.message || "Không tìm thấy người dùng.", "error");
      return;
    }
    setUserSafety(res.data);
  };

  const runAiAnalyze = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!analyzeText.trim()) return;
    const res = await apiFetch<Record<string, unknown>>("/admin/moderation/analyze", {
      method: "POST",
      body: JSON.stringify({ target_type: "TEXT", text: analyzeText, use_ai: true }),
    });
    if (res.success && res.data) {
      setAnalyzeRes(res.data);
      void loadAll();
    }
  };

  return (
    <AppShell activeNav="profile" hideRightPanel>
      <div className="mx-auto max-w-6xl px-4 py-6 space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="font-display text-2xl font-bold flex items-center gap-2">
              <ShieldAlert className="h-6 w-6 text-brand-coral" />
              VYRO Trust &amp; Safety Moderation Studio
            </h1>
            <p className="text-xs text-ink-secondary mt-1">
              Điều phối báo cáo, hàng đợi kiểm duyệt, chống spam, bản quyền, khiếu nại và nhật ký kiểm toán.
            </p>
          </div>
          <div className="flex gap-2">
            <Link href="/admin">
              <Button variant="secondary" size="sm">
                ← Tổng quan Admin
              </Button>
            </Link>
            <Button size="sm" onClick={() => void loadAll()}>
              Làm mới dữ liệu
            </Button>
          </div>
        </div>

        {error && <ErrorState message={error} onRetry={loadAll} />}
        {loading && !error && <LoadingState label="Đang tải bảng điều khiển Trust & Safety..." />}

        {!loading && !error && overview && (
          <>
            {/* Overview Metrics */}
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-6">
              {[
                { label: "Tổng báo cáo", val: overview.total_reports },
                { label: "Chờ xử lý", val: overview.pending_reports },
                { label: "Ưu tiên cao/nghiêm trọng", val: overview.high_priority_reports },
                { label: "Nội dung đã gỡ", val: overview.removed_content_count },
                { label: "Khiếu nại chờ duyệt", val: overview.pending_appeals },
                { label: "Sự kiện Spam (24h)", val: overview.spam_events_24h },
              ].map((m) => (
                <div key={m.label} className="rounded-2xl border vyro-border bg-surface p-3.5">
                  <p className="text-[11px] text-ink-secondary">{m.label}</p>
                  <p className="mt-1 font-display text-xl font-bold text-ink-primary">{m.val}</p>
                </div>
              ))}
            </div>

            <Tabs
              active={tab}
              onChange={(k) => setTab(k as typeof tab)}
              items={[
                { id: "reports", label: `Báo cáo (${reports.length})` },
                { id: "queue", label: `Hàng đợi AI/Rule (${tasks.length})` },
                { id: "appeals", label: `Khiếu nại (${appeals.length})` },
                { id: "copyright", label: `Bản quyền (${copyrights.length})` },
                { id: "users", label: "An toàn Tài khoản" },
                { id: "ai_spam", label: "AI Safety & Anti-Spam" },
                { id: "audits", label: `Audit Logs (${audits.length})` },
              ]}
            />

            {/* Tab 1: Reports Queue & Evidence */}
            {tab === "reports" && (
              <div className="grid gap-5 lg:grid-cols-12">
                <div className="lg:col-span-7 space-y-3">
                  <div className="flex flex-wrap gap-2 rounded-2xl border vyro-border bg-surface p-3 text-xs">
                    <select
                      value={statusFilter}
                      onChange={(e) => setStatusFilter(e.target.value)}
                      className="rounded-xl border vyro-border bg-elevated px-2.5 py-1.5"
                    >
                      <option value="ALL">Mọi trạng thái</option>
                      <option value="PENDING">PENDING</option>
                      <option value="UNDER_REVIEW">UNDER_REVIEW</option>
                      <option value="NEEDS_MORE_INFORMATION">NEEDS_MORE_INFORMATION</option>
                      <option value="ACTION_TAKEN">ACTION_TAKEN</option>
                      <option value="DISMISSED">DISMISSED</option>
                    </select>
                    <select
                      value={priorityFilter}
                      onChange={(e) => setPriorityFilter(e.target.value)}
                      className="rounded-xl border vyro-border bg-elevated px-2.5 py-1.5"
                    >
                      <option value="ALL">Mọi độ ưu tiên</option>
                      <option value="CRITICAL">CRITICAL</option>
                      <option value="HIGH">HIGH</option>
                      <option value="MEDIUM">MEDIUM</option>
                      <option value="LOW">LOW</option>
                    </select>
                    <input
                      value={searchQuery}
                      onChange={(e) => setSearchQuery(e.target.value)}
                      placeholder="Tìm theo từ khóa..."
                      className="flex-1 min-w-[140px] rounded-xl border vyro-border bg-elevated px-3 py-1.5"
                    />
                  </div>

                  {reports.length === 0 ? (
                    <div className="rounded-2xl border vyro-border bg-surface p-6 text-xs text-ink-secondary text-center">
                      Không có báo cáo phù hợp bộ lọc.
                    </div>
                  ) : (
                    reports.map((r) => (
                      <div
                        key={r.id}
                        onClick={() => void inspectReport(r.id)}
                        className={`cursor-pointer rounded-2xl border p-4 text-xs transition-colors ${
                          selectedReport?.id === r.id
                            ? "border-brand-indigo bg-brand-indigo/10"
                            : "vyro-border bg-surface hover:bg-white/5"
                        }`}
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-mono font-semibold text-brand-coral">
                            {r.priority} · {r.category} ({r.target_type})
                          </span>
                          <Badge
                            variant={
                              r.status === "ACTION_TAKEN"
                                ? "success"
                                : r.status === "PENDING"
                                ? "coral"
                                : "primary"
                            }
                          >
                            {r.status}
                          </Badge>
                        </div>
                        {r.target_preview && (
                          <p className="mt-1.5 text-ink-primary line-clamp-2">{r.target_preview}</p>
                        )}
                        <div className="mt-2 flex items-center justify-between text-[11px] font-mono text-ink-secondary">
                          <span>Báo cáo trùng: {r.duplicate_count}</span>
                          <span>{new Date(r.created_at).toLocaleString("vi-VN")}</span>
                        </div>
                      </div>
                    ))
                  )}
                </div>

                {/* Report Detail & Action Drawer */}
                <div className="lg:col-span-5 rounded-3xl border vyro-border bg-surface p-5 space-y-4">
                  {!selectedReport ? (
                    <div className="py-10 text-center text-xs text-ink-secondary">
                      <FileSearch className="mx-auto h-8 w-8 opacity-50 mb-2" />
                      Chọn một báo cáo bên trái để xem bằng chứng và ra quyết định.
                    </div>
                  ) : (
                    <>
                      <div className="flex items-center justify-between">
                        <h2 className="font-display text-sm font-semibold">
                          Chi tiết Báo cáo ({selectedReport.target_type})
                        </h2>
                        <Button size="sm" variant="secondary" onClick={() => void assignToSelf(selectedReport.id)}>
                          <UserCheck className="h-3.5 w-3.5" /> Tiếp nhận
                        </Button>
                      </div>
                      <div className="rounded-2xl border vyro-border bg-elevated p-3 text-xs space-y-1">
                        <p>
                          <strong>Danh mục:</strong> {selectedReport.category} ({selectedReport.priority})
                        </p>
                        <p>
                          <strong>Chủ sở hữu đối tượng:</strong>{" "}
                          {selectedReport.target_owner_username
                            ? `@${selectedReport.target_owner_username}`
                            : selectedReport.target_owner_id || "—"}
                        </p>
                        {selectedReport.description && (
                          <p>
                            <strong>Mô tả:</strong> {selectedReport.description}
                          </p>
                        )}
                        {selectedReport.internal_notes && (
                          <p className="text-amber-300">
                            <strong>Ghi chú nội bộ:</strong> {selectedReport.internal_notes}
                          </p>
                        )}
                      </div>

                      {/* Evidence Snapshots */}
                      <div className="space-y-2">
                        <p className="text-xs font-semibold">
                          Bằng chứng Snapshot ({selectedReport.evidence.length})
                        </p>
                        {selectedReport.evidence.map((ev) => (
                          <div
                            key={ev.id}
                            className="rounded-xl border vyro-border bg-elevated p-2.5 text-[11px] font-mono space-y-1"
                          >
                            <span className="text-brand-pulse">{ev.evidence_type}</span>
                            <pre className="whitespace-pre-wrap break-all text-ink-secondary">
                              {JSON.stringify(ev.snapshot_json)}
                            </pre>
                          </div>
                        ))}
                      </div>

                      {/* Moderator Notes & Decision Controls */}
                      <div className="space-y-2 border-t vyro-border pt-3 text-xs">
                        <input
                          value={decisionNote}
                          onChange={(e) => setDecisionNote(e.target.value)}
                          placeholder="Lý do quyết định (hiển thị tổng quát cho quyết định)..."
                          className="w-full rounded-xl border vyro-border bg-elevated px-3 py-2"
                        />
                        <input
                          value={internalNote}
                          onChange={(e) => setInternalNote(e.target.value)}
                          placeholder="Ghi chú nội bộ (chỉ Moderator/Admin xem)..."
                          className="w-full rounded-xl border vyro-border bg-elevated px-3 py-2"
                        />
                        <div className="flex flex-wrap gap-1.5 pt-1">
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => void executeReportDecision(selectedReport.id, "DISMISS")}
                          >
                            Bỏ qua
                          </Button>
                          <Button
                            size="sm"
                            variant="secondary"
                            onClick={() =>
                              void executeReportDecision(selectedReport.id, "WARN_USER")
                            }
                          >
                            Cảnh báo
                          </Button>
                          <Button
                            size="sm"
                            variant="secondary"
                            onClick={() =>
                              void executeReportDecision(selectedReport.id, "LIMIT_VISIBILITY")
                            }
                          >
                            Giới hạn hiển thị
                          </Button>
                          <Button
                            size="sm"
                            variant="danger"
                            onClick={() =>
                              void executeReportDecision(selectedReport.id, "REMOVE_CONTENT")
                            }
                          >
                            Gỡ nội dung
                          </Button>
                          <Button
                            size="sm"
                            variant="danger"
                            onClick={() =>
                              void executeReportDecision(selectedReport.id, "SUSPEND_TEMPORARY")
                            }
                          >
                            Tạm khóa 7 ngày
                          </Button>
                        </div>
                      </div>
                    </>
                  )}
                </div>
              </div>
            )}

            {/* Tab 2: Moderation Queue */}
            {tab === "queue" && (
              <div className="space-y-3">
                {tasks.length === 0 ? (
                  <p className="text-xs text-ink-secondary">Hàng đợi kiểm duyệt đang trống.</p>
                ) : (
                  tasks.map((t) => (
                    <div
                      key={t.id}
                      className="rounded-2xl border vyro-border bg-surface p-4 text-xs space-y-2"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-mono font-semibold text-brand-pulse">
                          [{t.priority}] {t.source} · {t.target_type} ({t.target_id.slice(0, 8)}...)
                        </span>
                        <Badge variant={t.status === "PENDING" ? "coral" : "success"}>
                          {t.status}
                        </Badge>
                      </div>
                      {t.latest_result && (
                        <p className="text-ink-secondary">
                          {t.latest_result.detection_source} · {t.latest_result.category} · Score:{" "}
                          <strong>{t.latest_result.risk_score}</strong> (Conf:{" "}
                          {t.latest_result.confidence}) · Decision:{" "}
                          <strong>{t.latest_result.decision}</strong>
                        </p>
                      )}
                      <div className="flex flex-wrap gap-2">
                        <Button
                          size="sm"
                          variant="secondary"
                          onClick={() => void reviewTask(t.id, "APPROVED", "CONFIRMED")}
                        >
                          <CheckCircle2 className="h-3.5 w-3.5" /> Xác nhận đúng
                        </Button>
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => void reviewTask(t.id, "APPROVED", "FALSE_POSITIVE")}
                        >
                          Đánh dấu False Positive
                        </Button>
                        <Button
                          size="sm"
                          variant="danger"
                          onClick={async () => {
                            await apiFetch(`/admin/moderation/${t.id}/action`, {
                              method: "POST",
                              body: JSON.stringify({
                                action_type: "REMOVE_CONTENT",
                                reason: "Xác nhận gỡ từ hàng đợi Moderation",
                              }),
                            });
                            void loadAll();
                          }}
                        >
                          Gỡ nội dung
                        </Button>
                      </div>
                    </div>
                  ))
                )}
              </div>
            )}

            {/* Tab 3: Appeals Queue */}
            {tab === "appeals" && (
              <div className="space-y-3">
                {appeals.length === 0 ? (
                  <p className="text-xs text-ink-secondary">Không có đơn khiếu nại nào.</p>
                ) : (
                  appeals.map((a) => (
                    <div
                      key={a.id}
                      className="rounded-2xl border vyro-border bg-surface p-4 text-xs space-y-2"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-mono font-semibold text-brand-indigo">
                          <Scale className="inline h-3.5 w-3.5 mr-1" />
                          {a.reason_code} · {a.target_type}
                        </span>
                        <Badge variant={a.status === "PENDING" ? "coral" : "success"}>
                          {a.status}
                        </Badge>
                      </div>
                      <p className="text-ink-primary">{a.explanation}</p>
                      {a.status === "PENDING" && (
                        <div className="flex gap-2">
                          <Button size="sm" onClick={() => void decideAppeal(a.id, "APPROVED")}>
                            Chấp thuận &amp; Khôi phục
                          </Button>
                          <Button
                            size="sm"
                            variant="danger"
                            onClick={() => void decideAppeal(a.id, "REJECTED")}
                          >
                            Từ chối khiếu nại
                          </Button>
                        </div>
                      )}
                    </div>
                  ))
                )}
              </div>
            )}

            {/* Tab 4: Copyright Complaints */}
            {tab === "copyright" && (
              <div className="space-y-3">
                {copyrights.length === 0 ? (
                  <p className="text-xs text-ink-secondary">Chưa có khiếu nại bản quyền.</p>
                ) : (
                  copyrights.map((c) => (
                    <div
                      key={c.id}
                      className="rounded-2xl border vyro-border bg-surface p-4 text-xs space-y-2"
                    >
                      <div className="flex items-center justify-between">
                        <span className="font-semibold flex items-center gap-1.5">
                          <Copyright className="h-4 w-4 text-brand-pulse" />
                          {c.work_title}
                        </span>
                        <Badge variant="primary">{c.status}</Badge>
                      </div>
                      <p className="text-ink-secondary">{c.content_url}</p>
                      <p className="text-ink-primary">{c.ownership_statement}</p>
                      <div className="flex flex-wrap gap-2">
                        <Button
                          size="sm"
                          variant="secondary"
                          onClick={() => void decideCopyright(c.id, "UNDER_REVIEW")}
                        >
                          Đưa vào xem xét
                        </Button>
                        <Button
                          size="sm"
                          variant="danger"
                          onClick={() => void decideCopyright(c.id, "TAKEN_DOWN")}
                        >
                          Gỡ theo xác minh bản quyền
                        </Button>
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => void decideCopyright(c.id, "DISMISSED")}
                        >
                          Bác bỏ
                        </Button>
                        <Button
                          size="sm"
                          variant="secondary"
                          onClick={() => void decideCopyright(c.id, "RESTORED")}
                        >
                          Khôi phục
                        </Button>
                      </div>
                    </div>
                  ))
                )}
              </div>
            )}

            {/* Tab 5: User Safety Lookup & Enforcement */}
            {tab === "users" && (
              <div className="space-y-4">
                <form
                  onSubmit={lookupUserSafety}
                  className="flex flex-wrap items-end gap-2 rounded-2xl border vyro-border bg-surface p-4"
                >
                  <div className="flex-1 min-w-[220px]">
                    <Input
                      label="Tra cứu User ID (UUID)"
                      placeholder="Nhập UUID người dùng..."
                      value={lookupUserId}
                      onChange={(e) => setLookupUserId(e.target.value)}
                    />
                  </div>
                  <Button type="submit" size="sm">
                    <Users className="h-3.5 w-3.5" /> Tra cứu hồ sơ an toàn
                  </Button>
                </form>

                {userSafety && (
                  <div className="rounded-3xl border vyro-border bg-surface p-5 text-xs space-y-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <p className="font-display text-base font-semibold">
                          {userSafety.display_name} (@{userSafety.username})
                        </p>
                        <p className="text-ink-secondary font-mono">
                          Status: {userSafety.status} · Role: {userSafety.role} · Reports bị gửi:{" "}
                          {userSafety.reports_against_count}
                        </p>
                      </div>
                      <Badge variant={userSafety.status === "ACTIVE" ? "success" : "coral"}>
                        {userSafety.status}
                      </Badge>
                    </div>

                    <div className="flex flex-wrap gap-2">
                      <input
                        value={enforceReason}
                        onChange={(e) => setEnforceReason(e.target.value)}
                        placeholder="Lý do xử phạt hoặc gỡ khóa..."
                        className="flex-1 min-w-[200px] rounded-xl border vyro-border bg-elevated px-3 py-1.5"
                      />
                      <Button
                        size="sm"
                        variant="secondary"
                        onClick={async () => {
                          const res = await apiFetch(
                            `/admin/users/${userSafety.user_id}/restrictions`,
                            {
                              method: "POST",
                              body: JSON.stringify({
                                enforcement_level: "COMMENT_RESTRICTION",
                                reason: enforceReason || "Hạn chế bình luận do spam",
                                duration_hours: 48,
                              }),
                            }
                          );
                          if (res.success) {
                            pushToast("Đã áp dụng hạn chế bình luận 48h.", "success");
                            void lookupUserSafety({ preventDefault: () => {} } as React.FormEvent);
                          }
                        }}
                      >
                        Hạn chế bình luận
                      </Button>
                      <Button
                        size="sm"
                        variant="danger"
                        onClick={async () => {
                          const res = await apiFetch(
                            `/admin/users/${userSafety.user_id}/suspensions`,
                            {
                              method: "POST",
                              body: JSON.stringify({
                                suspension_type: "TEMPORARY",
                                duration_days: 7,
                                reason: enforceReason || "Tạm khóa 7 ngày do vi phạm chính sách",
                              }),
                            }
                          );
                          if (res.success && res.data) {
                            setUserSafety(res.data as UserSafetyAdminSummary);
                            pushToast("Đã tạm khóa tài khoản 7 ngày.", "success");
                          }
                        }}
                      >
                        Tạm khóa 7 ngày
                      </Button>
                      <Button
                        size="sm"
                        onClick={async () => {
                          const res = await apiFetch(
                            `/admin/users/${userSafety.user_id}/suspensions/lift`,
                            {
                              method: "POST",
                              body: JSON.stringify({
                                reason: enforceReason || "Khôi phục tài khoản qua Admin Studio",
                              }),
                            }
                          );
                          if (res.success && res.data) {
                            setUserSafety(res.data as UserSafetyAdminSummary);
                            pushToast("Đã khôi phục tài khoản.", "success");
                          }
                        }}
                      >
                        Khôi phục tài khoản
                      </Button>
                    </div>
                  </div>
                )}
              </div>
            )}

            {/* Tab 6: AI Content Safety & Anti-Spam */}
            {tab === "ai_spam" && (
              <div className="grid gap-6 lg:grid-cols-2">
                <section className="rounded-3xl border vyro-border bg-surface p-5 space-y-3 text-xs">
                  <h2 className="font-display text-base font-semibold flex items-center gap-2">
                    <Bot className="h-4 w-4 text-brand-pulse" /> AI Content Safety Metrics
                  </h2>
                  <div className="grid grid-cols-2 gap-2 font-mono">
                    <div className="rounded-xl border vyro-border bg-elevated p-3">
                      Đã phân tích: {overview.ai_metrics.total_analyzed}
                    </div>
                    <div className="rounded-xl border vyro-border bg-elevated p-3">
                      Fallback: {overview.ai_metrics.fallback_count}
                    </div>
                    <div className="rounded-xl border vyro-border bg-elevated p-3">
                      False Positive: {overview.ai_metrics.false_positive_count}
                    </div>
                    <div className="rounded-xl border vyro-border bg-elevated p-3">
                      Chi phí AI: ${overview.ai_metrics.total_cost_usd.toFixed(4)}
                    </div>
                  </div>
                  <form onSubmit={runAiAnalyze} className="space-y-2 pt-2 border-t vyro-border">
                    <label className="block font-medium text-ink-secondary">
                      Kiểm thử Pipeline phân tích nội dung trực tiếp
                    </label>
                    <textarea
                      rows={3}
                      value={analyzeText}
                      onChange={(e) => setAnalyzeText(e.target.value)}
                      placeholder="Nhập văn bản cần kiểm tra risk score..."
                      className="w-full rounded-xl border vyro-border bg-elevated px-3 py-2"
                    />
                    <Button type="submit" size="sm">
                      Phân tích Content Safety
                    </Button>
                  </form>
                  {analyzeRes && (
                    <pre className="rounded-xl border vyro-border bg-elevated p-3 font-mono text-[11px] whitespace-pre-wrap">
                      {JSON.stringify(analyzeRes, null, 2)}
                    </pre>
                  )}
                </section>

                <section className="rounded-3xl border vyro-border bg-surface p-5 space-y-3 text-xs">
                  <h2 className="font-display text-base font-semibold flex items-center gap-2">
                    <Activity className="h-4 w-4 text-brand-coral" /> Sự kiện Anti-Spam ({spamEvents.length})
                  </h2>
                  {spamEvents.length === 0 ? (
                    <p className="text-ink-secondary">Chưa ghi nhận sự kiện spam nào.</p>
                  ) : (
                    <div className="space-y-2 max-h-96 overflow-y-auto">
                      {spamEvents.map((ev) => (
                        <div
                          key={ev.id}
                          className="rounded-xl border vyro-border bg-elevated p-3 font-mono space-y-1"
                        >
                          <div className="flex justify-between">
                            <span className="text-brand-coral">{ev.event_type}</span>
                            <span>
                              {ev.severity} ({ev.risk_score}) → {ev.action_taken}
                            </span>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </section>
              </div>
            )}

            {/* Tab 7: Immutable Audit Logs */}
            {tab === "audits" && (
              <section className="rounded-3xl border vyro-border bg-surface p-5 space-y-3 text-xs">
                <h2 className="font-display text-base font-semibold flex items-center gap-2">
                  <ShieldCheck className="h-4 w-4 text-brand-pulse" />
                  Nhật ký kiểm duyệt bất biến (Moderation Audit Logs)
                </h2>
                {audits.map((a) => (
                  <div
                    key={a.id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-xl border vyro-border bg-elevated px-3.5 py-2 font-mono"
                  >
                    <span className="text-brand-indigo">
                      [{a.actor_role}] {a.action}
                    </span>
                    <span className="text-ink-secondary">
                      {a.target_type}:{a.target_id.slice(0, 8)} {a.reason ? `• ${a.reason}` : ""}
                    </span>
                    <span className="text-ink-secondary">
                      {new Date(a.created_at).toLocaleString("vi-VN")}
                    </span>
                  </div>
                ))}
              </section>
            )}
          </>
        )}
      </div>
    </AppShell>
  );
}
