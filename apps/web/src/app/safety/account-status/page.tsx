"use client";

import {
  AlertTriangle,
  CheckCircle2,
  Copyright,
  FileWarning,
  Flag,
  Scale,
  ShieldCheck,
} from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { ErrorState, LoadingState } from "@/components/feedback/States";
import { AppShell } from "@/components/shell/AppShell";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { Modal } from "@/components/ui/Modal";
import { Tabs } from "@/components/ui/Tabs";
import { useToast } from "@/components/ui/Toast";
import { useAuth } from "@/lib/auth-store";
import {
  ENFORCEMENT_LABELS,
  getAccountSafetyStatus,
  listMyAppeals,
  listMyCopyrightComplaints,
  listMyReports,
  submitAppeal,
  submitCopyrightComplaint,
  type AccountSafetyStatus,
  type AppealItem,
  type CopyrightComplaintItem,
  type ReportItem,
  type UserViolationItem,
} from "@/lib/trust-safety-api";

export default function AccountSafetyStatusPage() {
  const { user, loading: authLoading } = useAuth();
  const { pushToast } = useToast();
  const [tab, setTab] = useState<"status" | "reports" | "appeals" | "copyright">("status");
  const [safety, setSafety] = useState<AccountSafetyStatus | null>(null);
  const [reports, setReports] = useState<ReportItem[]>([]);
  const [appeals, setAppeals] = useState<AppealItem[]>([]);
  const [copyrights, setCopyrights] = useState<CopyrightComplaintItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Appeal Modal state
  const [appealTarget, setAppealTarget] = useState<UserViolationItem | null>(null);
  const [appealReason, setAppealReason] = useState("FALSE_POSITIVE");
  const [appealExplanation, setAppealExplanation] = useState("");
  const [appealBusy, setAppealBusy] = useState(false);

  // Copyright Form state
  const [cpUrl, setCpUrl] = useState("");
  const [cpTitle, setCpTitle] = useState("");
  const [cpOwnership, setCpOwnership] = useState("");
  const [cpEvidence, setCpEvidence] = useState("");
  const [cpBusy, setCpBusy] = useState(false);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    const [stRes, repRes, appRes, cpRes] = await Promise.all([
      getAccountSafetyStatus(),
      listMyReports(),
      listMyAppeals(),
      listMyCopyrightComplaints(),
    ]);
    if (!stRes.success || !stRes.data) {
      setError(stRes.error?.message || "Không thể tải trạng thái an toàn tài khoản.");
      setLoading(false);
      return;
    }
    setSafety(stRes.data);
    if (repRes.success && repRes.data) setReports(repRes.data);
    if (appRes.success && appRes.data) setAppeals(appRes.data);
    if (cpRes.success && cpRes.data) setCopyrights(cpRes.data);
    setLoading(false);
  }, []);

  useEffect(() => {
    if (user) void loadData();
  }, [user, loadData]);

  const handleSubmitAppeal = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!appealTarget) return;
    setAppealBusy(true);
    const res = await submitAppeal({
      violation_id: appealTarget.id,
      target_type: appealTarget.target_type || "VIOLATION",
      target_id: appealTarget.target_id || undefined,
      reason_code: appealReason,
      explanation: appealExplanation,
    });
    setAppealBusy(false);
    if (!res.success) {
      pushToast(res.error?.message || "Không thể gửi khiếu nại.", "error");
      return;
    }
    pushToast("Đã gửi đơn khiếu nại. Kiểm duyệt viên độc lập sẽ xem xét.", "success");
    setAppealTarget(null);
    setAppealExplanation("");
    void loadData();
  };

  const handleSubmitCopyright = async (e: React.FormEvent) => {
    e.preventDefault();
    setCpBusy(true);
    const res = await submitCopyrightComplaint({
      target_type: "POST",
      content_url: cpUrl,
      work_title: cpTitle,
      ownership_statement: cpOwnership,
      evidence_details: cpEvidence || undefined,
    });
    setCpBusy(false);
    if (!res.success) {
      pushToast(res.error?.message || "Không thể gửi khiếu nại bản quyền.", "error");
      return;
    }
    pushToast("Đã tiếp nhận khiếu nại bản quyền chờ xác minh.", "success");
    setCpUrl("");
    setCpTitle("");
    setCpOwnership("");
    setCpEvidence("");
    void loadData();
  };

  if (authLoading) {
    return (
      <AppShell activeNav="settings">
        <div className="mx-auto max-w-4xl px-4 py-8">
          <LoadingState label="Đang tải trạng thái tài khoản..." />
        </div>
      </AppShell>
    );
  }

  if (!user) {
    return (
      <AppShell activeNav="settings">
        <div className="mx-auto max-w-md p-8 text-center">
          <Link href="/login">
            <Button>Đăng nhập để xem Trạng thái An toàn</Button>
          </Link>
        </div>
      </AppShell>
    );
  }

  return (
    <AppShell activeNav="settings">
      <div className="mx-auto max-w-4xl px-4 py-6 space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="font-display text-2xl font-bold flex items-center gap-2">
              <Scale className="h-6 w-6 text-brand-pulse" />
              Trạng thái An toàn &amp; Khiếu nại
            </h1>
            <p className="text-xs text-ink-secondary mt-1">
              Theo dõi vi phạm, gửi khiếu nại độc lập, báo cáo đã gửi và khiếu nại bản quyền.
            </p>
          </div>
          <div className="flex gap-2">
            <Link href="/settings/safety">
              <Button size="sm" variant="secondary">
                Chặn / Mute / Hạn chế
              </Button>
            </Link>
            <Link href="/guidelines">
              <Button size="sm" variant="ghost">
                Tiêu chuẩn cộng đồng
              </Button>
            </Link>
          </div>
        </div>

        <Tabs
          active={tab}
          onChange={(k) => setTab(k as typeof tab)}
          items={[
            { id: "status", label: "Vi phạm & Trạng thái" },
            { id: "appeals", label: `Khiếu nại (${appeals.length})` },
            { id: "reports", label: `Báo cáo đã gửi (${reports.length})` },
            { id: "copyright", label: `Bản quyền (${copyrights.length})` },
          ]}
        />

        {loading && <LoadingState label="Đang tải dữ liệu an toàn..." />}
        {error && <ErrorState message={error} onRetry={loadData} />}

        {!loading && !error && safety && tab === "status" && (
          <div className="space-y-4">
            <section className="rounded-3xl border vyro-border bg-surface p-5 flex flex-wrap items-center justify-between gap-4">
              <div className="flex items-center gap-3">
                {safety.account_status === "ACTIVE" && safety.active_enforcements.length === 0 ? (
                  <CheckCircle2 className="h-8 w-8 text-emerald-400" />
                ) : (
                  <AlertTriangle className="h-8 w-8 text-amber-400" />
                )}
                <div>
                  <p className="font-display text-base font-semibold">
                    Trạng thái tài khoản:{" "}
                    <span className="font-mono text-brand-pulse">{safety.account_status}</span>
                  </p>
                  <p className="text-xs text-ink-secondary">
                    {safety.active_enforcements.length === 0
                      ? "Tài khoản đang hoạt động bình thường, không có hạn chế hiệu lực."
                      : `Hiện có ${safety.active_enforcements.length} biện pháp xử lý đang có hiệu lực.`}
                  </p>
                </div>
              </div>
              <Badge variant={safety.account_status === "ACTIVE" ? "success" : "coral"}>
                {safety.violation_history.length} bản ghi lịch sử
              </Badge>
            </section>

            <section className="rounded-3xl border vyro-border bg-surface p-5 space-y-3">
              <h2 className="font-display text-base font-semibold flex items-center gap-2">
                <FileWarning className="h-4 w-4 text-brand-coral" />
                Chi tiết vi phạm &amp; Quyền khiếu nại
              </h2>
              {safety.violation_history.length === 0 ? (
                <div className="flex items-center gap-2 text-xs text-ink-secondary py-3">
                  <ShieldCheck className="h-4 w-4 text-emerald-400" />
                  Không có lịch sử vi phạm nào. Cảm ơn bạn đã xây dựng cộng đồng VYRO lành mạnh.
                </div>
              ) : (
                <div className="space-y-3">
                  {safety.violation_history.map((v) => (
                    <div
                      key={v.id}
                      className="rounded-2xl border vyro-border bg-elevated p-4 text-xs space-y-2"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-semibold text-ink-primary">
                          {ENFORCEMENT_LABELS[v.enforcement_level] || v.enforcement_level}
                        </span>
                        <Badge
                          variant={
                            v.status === "OVERTURNED" || v.status === "EXPIRED"
                              ? "success"
                              : v.status === "ACTIVE"
                              ? "coral"
                              : "primary"
                          }
                        >
                          {v.status}
                        </Badge>
                      </div>
                      <p className="text-ink-secondary">{v.reason}</p>
                      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] font-mono text-ink-secondary">
                        <span>
                          Áp dụng: {new Date(v.starts_at).toLocaleString("vi-VN")}
                          {v.ends_at
                            ? ` · Hết hạn: ${new Date(v.ends_at).toLocaleString("vi-VN")}`
                            : ""}
                        </span>
                        {v.appeal_eligible && v.status === "ACTIVE" && (
                          <Button size="sm" variant="secondary" onClick={() => setAppealTarget(v)}>
                            Gửi khiếu nại
                          </Button>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </section>
          </div>
        )}

        {!loading && !error && tab === "appeals" && (
          <section className="rounded-3xl border vyro-border bg-surface p-5 space-y-3">
            <h2 className="font-display text-base font-semibold">Lịch sử khiếu nại của bạn</h2>
            {appeals.length === 0 ? (
              <p className="text-xs text-ink-secondary py-2">Bạn chưa gửi đơn khiếu nại nào.</p>
            ) : (
              appeals.map((a) => (
                <div
                  key={a.id}
                  className="rounded-2xl border vyro-border bg-elevated p-4 text-xs space-y-2"
                >
                  <div className="flex items-center justify-between">
                    <span className="font-mono font-semibold text-brand-indigo">{a.reason_code}</span>
                    <Badge
                      variant={
                        a.status === "APPROVED"
                          ? "success"
                          : a.status === "REJECTED"
                          ? "coral"
                          : "primary"
                      }
                    >
                      {a.status}
                    </Badge>
                  </div>
                  <p className="text-ink-primary">{a.explanation}</p>
                  {a.reviews.map((rv) => (
                    <div
                      key={rv.id}
                      className="rounded-xl border vyro-border bg-surface px-3 py-2 text-[11px]"
                    >
                      <p className="font-semibold">
                        Kết quả xem xét ({rv.decision}): {rv.decision_note}
                      </p>
                      {(rv.restored_target || rv.restored_account) && (
                        <p className="text-emerald-400 mt-0.5">
                          Đã khôi phục nội dung / trạng thái tài khoản.
                        </p>
                      )}
                    </div>
                  ))}
                </div>
              ))
            )}
          </section>
        )}

        {!loading && !error && tab === "reports" && (
          <section className="rounded-3xl border vyro-border bg-surface p-5 space-y-3">
            <h2 className="font-display text-base font-semibold flex items-center gap-2">
              <Flag className="h-4 w-4 text-brand-coral" /> Báo cáo vi phạm đã gửi
            </h2>
            {reports.length === 0 ? (
              <p className="text-xs text-ink-secondary py-2">Bạn chưa gửi báo cáo vi phạm nào.</p>
            ) : (
              reports.map((r) => (
                <div
                  key={r.id}
                  className="rounded-2xl border vyro-border bg-elevated p-4 text-xs space-y-1.5"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-mono font-semibold text-brand-coral">
                      {r.category} · {r.target_type}
                    </span>
                    <Badge
                      variant={
                        r.status === "ACTION_TAKEN"
                          ? "success"
                          : r.status === "DISMISSED"
                          ? "default"
                          : "primary"
                      }
                    >
                      {r.status}
                    </Badge>
                  </div>
                  {r.description && <p className="text-ink-secondary">{r.description}</p>}
                  {r.resolution_note && (
                    <p className="text-emerald-300">Phản hồi xử lý: {r.resolution_note}</p>
                  )}
                </div>
              ))
            )}
          </section>
        )}

        {!loading && !error && tab === "copyright" && (
          <div className="grid gap-6 lg:grid-cols-2">
            <section className="rounded-3xl border vyro-border bg-surface p-5 space-y-3">
              <h2 className="font-display text-base font-semibold flex items-center gap-2">
                <Copyright className="h-4 w-4 text-brand-pulse" />
                Gửi khiếu nại bản quyền
              </h2>
              <p className="text-xs text-ink-secondary">
                Nội dung sẽ không bị gỡ tự động nếu chưa có xác minh hợp lệ từ bộ phận kiểm duyệt.
              </p>
              <form onSubmit={handleSubmitCopyright} className="space-y-3">
                <Input
                  label="URL hoặc mã nội dung vi phạm"
                  placeholder="https://vyro.social/post/..."
                  value={cpUrl}
                  onChange={(e) => setCpUrl(e.target.value)}
                  required
                />
                <Input
                  label="Tên tác phẩm gốc"
                  placeholder="Tên bài hát, video hoặc tác phẩm"
                  value={cpTitle}
                  onChange={(e) => setCpTitle(e.target.value)}
                  required
                />
                <div className="space-y-1">
                  <label className="text-xs font-medium text-ink-secondary">
                    Tuyên bố quyền sở hữu
                  </label>
                  <textarea
                    rows={3}
                    required
                    minLength={10}
                    value={cpOwnership}
                    onChange={(e) => setCpOwnership(e.target.value)}
                    placeholder="Cam kết quyền sở hữu hoặc đại diện hợp pháp..."
                    className="w-full rounded-xl border vyro-border bg-elevated px-3 py-2 text-xs text-ink-primary"
                  />
                </div>
                <Input
                  label="Tài liệu chứng minh (link gốc / số đăng ký)"
                  value={cpEvidence}
                  onChange={(e) => setCpEvidence(e.target.value)}
                />
                <Button type="submit" size="sm" loading={cpBusy}>
                  Gửi khiếu nại bản quyền
                </Button>
              </form>
            </section>

            <section className="rounded-3xl border vyro-border bg-surface p-5 space-y-3">
              <h2 className="font-display text-base font-semibold">
                Khiếu nại bản quyền đã gửi ({copyrights.length})
              </h2>
              {copyrights.length === 0 ? (
                <p className="text-xs text-ink-secondary">Chưa có hồ sơ bản quyền nào.</p>
              ) : (
                copyrights.map((c) => (
                  <div
                    key={c.id}
                    className="rounded-2xl border vyro-border bg-elevated p-3.5 text-xs space-y-1.5"
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-ink-primary">{c.work_title}</span>
                      <Badge variant="primary">{c.status}</Badge>
                    </div>
                    <p className="text-ink-secondary truncate">{c.content_url}</p>
                    {c.resolution_note && (
                      <p className="text-brand-pulse">Ghi chú xử lý: {c.resolution_note}</p>
                    )}
                  </div>
                ))
              )}
            </section>
          </div>
        )}
      </div>

      <Modal
        open={Boolean(appealTarget)}
        onClose={() => setAppealTarget(null)}
        title="Gửi đơn khiếu nại quyết định kiểm duyệt"
        description="Khiếu nại của bạn sẽ do kiểm duyệt viên độc lập khác với người ra quyết định ban đầu xem xét."
      >
        <form onSubmit={handleSubmitAppeal} className="space-y-3 text-xs">
          <div className="space-y-1">
            <label className="block font-medium text-ink-secondary">Lý do khiếu nại</label>
            <select
              value={appealReason}
              onChange={(e) => setAppealReason(e.target.value)}
              className="w-full rounded-xl border vyro-border bg-surface px-3 py-2 text-ink-primary"
            >
              <option value="FALSE_POSITIVE">Nhận diện nhầm (False positive)</option>
              <option value="CONTEXT_MISUNDERSTOOD">Hiểu nhầm ngữ cảnh nội dung</option>
              <option value="EDUCATIONAL_OR_NEWS">Nội dung giáo dục / tin tức / cảnh báo</option>
              <option value="AUTHORIZED_COPYRIGHT">Đã được cấp quyền bản quyền hợp lệ</option>
              <option value="ACCOUNT_COMPROMISED">Tài khoản từng bị xâm nhập trái phép</option>
              <option value="OTHER">Lý do khác</option>
            </select>
          </div>
          <div className="space-y-1">
            <label className="block font-medium text-ink-secondary">Giải trình chi tiết</label>
            <textarea
              rows={4}
              required
              minLength={10}
              value={appealExplanation}
              onChange={(e) => setAppealExplanation(e.target.value)}
              placeholder="Trình bày rõ lý do và ngữ cảnh để bộ phận Trust & Safety xem xét lại..."
              className="w-full rounded-xl border vyro-border bg-surface px-3 py-2 text-ink-primary"
            />
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="ghost" size="sm" onClick={() => setAppealTarget(null)}>
              Hủy
            </Button>
            <Button type="submit" size="sm" loading={appealBusy}>
              Gửi khiếu nại
            </Button>
          </div>
        </form>
      </Modal>
    </AppShell>
  );
}
