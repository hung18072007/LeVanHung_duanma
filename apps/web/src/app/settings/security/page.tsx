"use client";

import { CheckCircle2, KeyRound, ShieldAlert } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { LoadingState } from "@/components/feedback/States";
import { SettingsNav } from "@/components/settings/SettingsNav";
import { AppShell } from "@/components/shell/AppShell";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { apiFetch, type SecurityOverviewOut } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-store";
import { evaluatePasswordStrength, passwordsMatch } from "@/lib/auth-validation";

export default function SettingsSecurityPage() {
  const router = useRouter();
  const { user, loading: authLoading, logout, logoutAll } = useAuth();
  const [overview, setOverview] = useState<SecurityOverviewOut | null>(null);
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const strength = evaluatePasswordStrength(newPassword);

  useEffect(() => {
    if (!user) return;
    void apiFetch<SecurityOverviewOut>("/users/me/security").then((res) => {
      if (res.success && res.data) setOverview(res.data);
    });
  }, [user]);

  const handleChangePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setMessage(null);
    if (!passwordsMatch(newPassword, confirmPassword)) {
      setError("Mật khẩu mới xác nhận không khớp.");
      return;
    }
    setSaving(true);
    try {
      const res = await apiFetch<{ changed: boolean }>("/auth/change-password", {
        method: "POST",
        body: JSON.stringify({
          current_password: currentPassword,
          new_password: newPassword,
        }),
      });
      if (!res.success) {
        setError(res.error?.message || "Không thể đổi mật khẩu.");
        return;
      }
      setMessage("Đổi mật khẩu thành công. Hệ thống đã đăng xuất các phiên cũ để bảo vệ tài khoản.");
      await logout();
      setTimeout(() => router.push("/login"), 1200);
    } catch {
      setError("Lỗi kết nối máy chủ.");
    } finally {
      setSaving(false);
    }
  };

  if (authLoading) {
    return (
      <AppShell activeNav="settings">
        <div className="mx-auto max-w-2xl px-4 py-8">
          <LoadingState label="Đang tải thông tin bảo mật..." />
        </div>
      </AppShell>
    );
  }

  if (!user) {
    return (
      <AppShell activeNav="settings">
        <div className="mx-auto max-w-md p-8 text-center">
          <Link href="/login">
            <Button>Đăng nhập để quản lý bảo mật</Button>
          </Link>
        </div>
      </AppShell>
    );
  }

  return (
    <AppShell activeNav="settings">
      <div className="mx-auto max-w-2xl px-4 py-6 space-y-6">
        <h1 className="font-display text-2xl font-bold flex items-center gap-2">
          <KeyRound className="h-6 w-6 text-brand-pulse" />
          Bảo mật &amp; Mật khẩu
        </h1>

        <SettingsNav activeTab="security" />

        {overview && (
          <div className="rounded-3xl border vyro-border bg-surface p-6 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <p className="text-xs text-ink-secondary">Email tài khoản</p>
                <p className="text-sm font-medium">{overview.email}</p>
              </div>
              {overview.email_verified ? (
                <Badge variant="cyan">
                  <CheckCircle2 className="h-3 w-3" /> Đã xác thực Email
                </Badge>
              ) : (
                <Link href={`/verify-email?email=${encodeURIComponent(overview.email)}`}>
                  <Badge variant="warning">
                    <ShieldAlert className="h-3 w-3" /> Chưa xác thực
                  </Badge>
                </Link>
              )}
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 border-t vyro-border pt-4 text-xs">
              <div className="rounded-2xl bg-elevated/70 p-3">
                <p className="text-ink-secondary">Vai trò RBAC</p>
                <p className="mt-1 font-semibold">{overview.role}</p>
              </div>
              <div className="rounded-2xl bg-elevated/70 p-3">
                <p className="text-ink-secondary">Quyền hạn</p>
                <p className="mt-1 font-semibold">{overview.permissions.length} quyền</p>
              </div>
              <div className="rounded-2xl bg-elevated/70 p-3">
                <p className="text-ink-secondary">Phiên đang hoạt động</p>
                <p className="mt-1 font-semibold">{overview.active_sessions_count} thiết bị</p>
              </div>
            </div>
          </div>
        )}

        <form onSubmit={handleChangePassword} className="rounded-3xl border vyro-border bg-surface p-6 space-y-4">
          <h2 className="font-display text-base font-semibold">Đổi mật khẩu</h2>
          <Input
            label="Mật khẩu hiện tại"
            type="password"
            value={currentPassword}
            onChange={(e) => setCurrentPassword(e.target.value)}
            required
          />
          <div>
            <Input
              label="Mật khẩu mới"
              type="password"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              placeholder="Tối thiểu 8 ký tự (Hoa, thường, số)"
              required
            />
            {newPassword.length > 0 && (
              <p className="mt-1 text-[11px] text-ink-secondary">
                Độ mạnh: <strong className="text-ink-primary">{strength.label}</strong>
              </p>
            )}
          </div>
          <Input
            label="Xác nhận mật khẩu mới"
            type="password"
            value={confirmPassword}
            onChange={(e) => setConfirmPassword(e.target.value)}
            error={
              confirmPassword.length > 0 && !passwordsMatch(newPassword, confirmPassword)
                ? "Mật khẩu xác nhận chưa khớp."
                : undefined
            }
            required
          />

          {message && (
            <div className="rounded-xl border border-emerald-500/40 bg-emerald-500/10 px-3.5 py-2.5 text-xs text-emerald-300">
              {message}
            </div>
          )}
          {error && (
            <div
              role="alert"
              className="rounded-xl border border-red-500/40 bg-red-500/10 px-3.5 py-2.5 text-xs text-red-300"
            >
              {error}
            </div>
          )}

          <div className="flex flex-wrap items-center justify-between gap-2 pt-2">
            <Button
              type="button"
              variant="secondary"
              size="sm"
              onClick={async () => {
                await logoutAll();
                router.push("/login");
              }}
            >
              Đăng xuất tất cả thiết bị
            </Button>
            <Button type="submit" loading={saving}>
              Cập nhật mật khẩu
            </Button>
          </div>
        </form>
      </div>
    </AppShell>
  );
}
