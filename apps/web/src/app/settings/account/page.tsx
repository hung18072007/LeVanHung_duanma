"use client";

import { Clock, Database, Download, FileCheck2, LogOut, Trash2 } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { LoadingState } from "@/components/feedback/States";
import { SettingsNav } from "@/components/settings/SettingsNav";
import { AppShell } from "@/components/shell/AppShell";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { useAuth } from "@/lib/auth-store";
import {
  deactivateAccountWithReauth,
  listMyPrivacyAuditLogs,
  listRetentionPolicies,
  type PrivacyAuditLogOut,
  type RetentionPolicyOut,
} from "@/lib/privacy-security-api";

export default function SettingsAccountPage() {
  const router = useRouter();
  const { user, loading: authLoading, logout } = useAuth();
  const [policies, setPolicies] = useState<RetentionPolicyOut[]>([]);
  const [auditLogs, setAuditLogs] = useState<PrivacyAuditLogOut[]>([]);
  const [deactivatePwd, setDeactivatePwd] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    const [pRes, aRes] = await Promise.all([listRetentionPolicies(), listMyPrivacyAuditLogs()]);
    if (pRes.success && pRes.data) setPolicies(pRes.data);
    if (aRes.success && aRes.data) setAuditLogs(aRes.data);
  }, []);

  useEffect(() => {
    if (!user) return;
    void loadData();
  }, [user, loadData]);

  const handleDeactivate = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const res = await deactivateAccountWithReauth(deactivatePwd || undefined);
      if (!res.success) {
        setError(res.error?.message || "Không thể vô hiệu hóa tài khoản.");
        return;
      }
      await logout();
      router.push("/login");
    } finally {
      setBusy(false);
    }
  };

  if (authLoading) {
    return (
      <AppShell activeNav="settings">
        <div className="mx-auto max-w-3xl px-4 py-8">
          <LoadingState label="Đang tải trung tâm kiểm soát dữ liệu..." />
        </div>
      </AppShell>
    );
  }

  if (!user) {
    return (
      <AppShell activeNav="settings">
        <div className="mx-auto max-w-md p-8 text-center">
          <Link href="/login">
            <Button>Đăng nhập để quản lý tài khoản</Button>
          </Link>
        </div>
      </AppShell>
    );
  }

  return (
    <AppShell activeNav="settings">
      <div className="mx-auto max-w-3xl px-4 py-6 space-y-6">
        <h1 className="font-display text-2xl font-bold flex items-center gap-2">
          <Database className="h-6 w-6 text-brand-pulse" />
          Tài khoản &amp; Dữ liệu cá nhân
        </h1>

        <SettingsNav activeTab="account" />

        {error && (
          <div className="rounded-2xl border border-red-500/40 bg-red-500/10 p-3 text-xs text-red-300">
            {error}
          </div>
        )}

        <div className="grid gap-4 sm:grid-cols-2">
          <div className="rounded-3xl border vyro-border bg-surface p-5 space-y-3 text-xs">
            <h2 className="font-semibold text-sm flex items-center gap-2 text-ink-primary">
              <Download className="h-4 w-4 text-brand-indigo" />
              Xuất dữ liệu &amp; Dữ liệu AI
            </h2>
            <p className="text-ink-secondary">
              Tải bản sao JSON toàn bộ dữ liệu cá nhân của bạn hoặc xóa sạch lịch sử trò chuyện &amp;
              bộ nhớ AI.
            </p>
            <Link href="/settings/account/data">
              <Button size="sm">Mở Trung tâm Dữ liệu</Button>
            </Link>
          </div>

          <div className="rounded-3xl border border-red-500/30 bg-red-500/5 p-5 space-y-3 text-xs">
            <h2 className="font-semibold text-sm flex items-center gap-2 text-red-300">
              <Trash2 className="h-4 w-4" />
              Xóa tài khoản vĩnh viễn
            </h2>
            <p className="text-ink-secondary">
              Khởi tạo quy trình xóa tài khoản trên toàn hệ sinh thái với thời gian ân hạn 30 ngày
              để hủy nếu cần.
            </p>
            <Link href="/settings/account/deletion">
              <Button size="sm" variant="danger">
                Quản lý Xóa tài khoản
              </Button>
            </Link>
          </div>
        </div>

        {/* Voluntary Deactivation */}
        <form
          onSubmit={handleDeactivate}
          className="rounded-3xl border vyro-border bg-surface p-5 space-y-3"
        >
          <h2 className="font-semibold text-sm flex items-center gap-2">
            <LogOut className="h-4 w-4 text-amber-300" />
            Tạm vô hiệu hóa tài khoản
          </h2>
          <p className="text-xs text-ink-secondary">
            Hồ sơ và bài viết của bạn sẽ được ẩn tạm thời. Bạn có thể đăng nhập lại bất kỳ lúc nào
            tại trang Đăng nhập để kích hoạt lại tài khoản.
          </p>
          <div className="flex flex-wrap items-end gap-2">
            <div className="flex-1 min-w-[200px]">
              <Input
                label="Nhập mật khẩu để xác nhận"
                type="password"
                value={deactivatePwd}
                onChange={(e) => setDeactivatePwd(e.target.value)}
              />
            </div>
            <Button type="submit" variant="secondary" loading={busy}>
              Vô hiệu hóa tạm thời
            </Button>
          </div>
        </form>

        {/* Data Retention Policies */}
        <section className="rounded-3xl border vyro-border bg-surface p-5 space-y-3">
          <h2 className="font-semibold text-sm flex items-center gap-2">
            <Clock className="h-4 w-4 text-brand-pulse" />
            Chính sách lưu giữ &amp; xóa dữ liệu (Data Retention)
          </h2>
          <div className="space-y-2">
            {policies.map((p) => (
              <div
                key={p.policy_key}
                className="rounded-2xl border vyro-border bg-elevated/40 p-3 text-xs space-y-1"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-semibold text-ink-primary">{p.data_category}</span>
                  <div className="flex items-center gap-2">
                    <Badge variant={p.legal_hold_exempt ? "warning" : "cyan"}>
                      {p.retention_days} ngày
                    </Badge>
                    {p.legal_hold_exempt && <Badge variant="coral">Legal Hold Exempt</Badge>}
                  </div>
                </div>
                <p className="text-ink-secondary">
                  Mục đích: {p.purpose} · Cơ chế: {p.deletion_mechanism}
                </p>
              </div>
            ))}
          </div>
        </section>

        {/* Personal Privacy Audit Logs */}
        <section className="rounded-3xl border vyro-border bg-surface p-5 space-y-3">
          <h2 className="font-semibold text-sm flex items-center gap-2">
            <FileCheck2 className="h-4 w-4 text-brand-indigo" />
            Nhật ký kiểm toán quyền riêng tư của bạn
          </h2>
          {auditLogs.length === 0 ? (
            <p className="text-xs text-ink-secondary">Chưa có thao tác nào được ghi nhận.</p>
          ) : (
            <div className="space-y-2">
              {auditLogs.slice(0, 15).map((log) => (
                <div
                  key={log.id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-xl border vyro-border bg-elevated/40 px-3 py-2 text-xs"
                >
                  <div>
                    <span className="font-semibold text-ink-primary">{log.action}</span>
                    <span className="ml-2 text-ink-secondary">({log.outcome})</span>
                  </div>
                  <span className="text-ink-secondary">
                    {new Date(log.created_at).toLocaleString("vi-VN")}
                  </span>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </AppShell>
  );
}
