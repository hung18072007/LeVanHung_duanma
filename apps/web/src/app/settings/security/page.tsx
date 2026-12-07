"use client";

import {
  Activity,
  CheckCircle2,
  KeyRound,
  Laptop,
  Lock,
  Mail,
  ShieldAlert,
  UserCog,
} from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { LoadingState } from "@/components/feedback/States";
import { SettingsNav } from "@/components/settings/SettingsNav";
import { AppShell } from "@/components/shell/AppShell";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { apiFetch, type SecurityOverviewOut } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-store";
import { evaluatePasswordStrength, passwordsMatch } from "@/lib/auth-validation";
import {
  changeUsername,
  getMfaStatus,
  listSecurityEvents,
  requestEmailChange,
  verifyEmailChange,
  type MfaStatusOut,
  type SecurityEventOut,
} from "@/lib/privacy-security-api";

export default function SettingsSecurityPage() {
  const router = useRouter();
  const { user, loading: authLoading, logout, logoutAll, refreshUser } = useAuth();
  const [overview, setOverview] = useState<SecurityOverviewOut | null>(null);
  const [mfaStatus, setMfaStatus] = useState<MfaStatusOut | null>(null);
  const [events, setEvents] = useState<SecurityEventOut[]>([]);

  // Password Change
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [savingPwd, setSavingPwd] = useState(false);

  // Email Change
  const [emailReauthPwd, setEmailReauthPwd] = useState("");
  const [newEmail, setNewEmail] = useState("");
  const [pendingEmail, setPendingEmail] = useState<string | null>(null);
  const [emailOtp, setEmailOtp] = useState("");
  const [devEmailOtp, setDevEmailOtp] = useState<string | null>(null);
  const [savingEmail, setSavingEmail] = useState(false);

  // Username Change
  const [usernameReauthPwd, setUsernameReauthPwd] = useState("");
  const [newUsername, setNewUsername] = useState("");
  const [savingUsername, setSavingUsername] = useState(false);

  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const strength = evaluatePasswordStrength(newPassword);

  const loadAll = useCallback(async () => {
    const [ovRes, mfaRes, evRes] = await Promise.all([
      apiFetch<SecurityOverviewOut>("/users/me/security", { cache: "no-store" }),
      getMfaStatus(),
      listSecurityEvents(),
    ]);
    if (ovRes.success && ovRes.data) setOverview(ovRes.data);
    if (mfaRes.success && mfaRes.data) setMfaStatus(mfaRes.data);
    if (evRes.success && evRes.data) setEvents(evRes.data);
  }, []);

  useEffect(() => {
    if (!user) return;
    void loadAll();
  }, [user, loadAll]);

  const handleChangePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setMessage(null);
    if (!passwordsMatch(newPassword, confirmPassword)) {
      setError("Mật khẩu mới xác nhận không khớp.");
      return;
    }
    setSavingPwd(true);
    try {
      const res = await apiFetch<{ changed: boolean }>("/users/me/change-password", {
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
      setSavingPwd(false);
    }
  };

  const handleRequestEmailChange = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setMessage(null);
    setSavingEmail(true);
    try {
      const res = await requestEmailChange(emailReauthPwd, newEmail);
      if (!res.success || !res.data) {
        setError(res.error?.message || "Không thể yêu cầu đổi email.");
        return;
      }
      setPendingEmail(res.data.new_email);
      setDevEmailOtp(res.data.dev_otp_preview ?? null);
      setMessage(`Đã gửi mã OTP xác nhận tới ${res.data.new_email}.`);
    } finally {
      setSavingEmail(false);
    }
  };

  const handleVerifyEmailChange = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setMessage(null);
    setSavingEmail(true);
    try {
      const res = await verifyEmailChange(emailOtp.trim());
      if (!res.success || !res.data) {
        setError(res.error?.message || "Mã OTP không hợp lệ.");
        return;
      }
      setPendingEmail(null);
      setEmailOtp("");
      setNewEmail("");
      setEmailReauthPwd("");
      setDevEmailOtp(null);
      setMessage(`Đã cập nhật email mới thành ${res.data.email}.`);
      await loadAll();
    } finally {
      setSavingEmail(false);
    }
  };

  const handleChangeUsername = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setMessage(null);
    setSavingUsername(true);
    try {
      const res = await changeUsername(usernameReauthPwd, newUsername.trim().toLowerCase());
      if (!res.success || !res.data) {
        setError(res.error?.message || "Không thể đổi username.");
        return;
      }
      setNewUsername("");
      setUsernameReauthPwd("");
      setMessage(`Đã cập nhật username thành @${res.data.username}.`);
      await refreshUser();
      await loadAll();
    } finally {
      setSavingUsername(false);
    }
  };

  if (authLoading) {
    return (
      <AppShell activeNav="settings">
        <div className="mx-auto max-w-3xl px-4 py-8">
          <LoadingState label="Đang tải trung tâm bảo mật..." />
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
      <div className="mx-auto max-w-3xl px-4 py-6 space-y-6">
        <h1 className="font-display text-2xl font-bold flex items-center gap-2">
          <KeyRound className="h-6 w-6 text-brand-pulse" />
          Bảo mật tài khoản &amp; Xác thực
        </h1>

        <SettingsNav activeTab="security" />

        {message && (
          <div className="rounded-2xl border border-emerald-500/40 bg-emerald-500/10 p-3 text-xs text-emerald-300 flex items-center gap-2">
            <CheckCircle2 className="h-4 w-4 shrink-0" />
            <span>{message}</span>
          </div>
        )}
        {error && (
          <div className="rounded-2xl border border-red-500/40 bg-red-500/10 p-3 text-xs text-red-300">
            {error}
          </div>
        )}

        {/* Quick Status Cards */}
        <div className="grid gap-4 sm:grid-cols-2">
          <div className="rounded-3xl border vyro-border bg-surface p-5 space-y-3 text-xs">
            <div className="flex items-center justify-between">
              <span className="font-semibold text-sm flex items-center gap-1.5 text-ink-primary">
                <Lock className="h-4 w-4 text-brand-indigo" />
                Xác thực 2 bước (MFA)
              </span>
              <Badge variant={mfaStatus?.is_enabled ? "success" : "warning"}>
                {mfaStatus?.is_enabled ? "Đang bật" : "Chưa bật"}
              </Badge>
            </div>
            <p className="text-ink-secondary">
              {mfaStatus?.is_enabled
                ? `Còn lại ${mfaStatus.recovery_codes_remaining} mã khôi phục sử dụng một lần.`
                : "Bảo vệ tài khoản bằng ứng dụng Authenticator TOTP 6 chữ số."}
            </p>
            <Link href="/settings/security/mfa">
              <Button size="sm" variant="secondary">
                Quản lý MFA &amp; Mã khôi phục
              </Button>
            </Link>
          </div>

          <div className="rounded-3xl border vyro-border bg-surface p-5 space-y-3 text-xs">
            <div className="flex items-center justify-between">
              <span className="font-semibold text-sm flex items-center gap-1.5 text-ink-primary">
                <Laptop className="h-4 w-4 text-brand-pulse" />
                Phiên đăng nhập
              </span>
              <Badge variant="cyan">{overview?.active_sessions_count ?? 0} hoạt động</Badge>
            </div>
            <p className="text-ink-secondary">
              Email hiện tại: <strong className="text-ink-primary">{overview?.email}</strong> ·{" "}
              {overview?.email_verified ? "Đã xác thực" : "Chưa xác thực"}
            </p>
            <div className="flex flex-wrap gap-2">
              <Link href="/settings/security/sessions">
                <Button size="sm" variant="secondary">
                  Xem thiết bị
                </Button>
              </Link>
              <Button
                size="sm"
                variant="danger"
                onClick={async () => {
                  await logoutAll();
                  router.push("/login");
                }}
              >
                Đăng xuất tất cả
              </Button>
            </div>
          </div>
        </div>

        {/* Change Email */}
        <form
          onSubmit={handleRequestEmailChange}
          className="rounded-3xl border vyro-border bg-surface p-5 space-y-4"
        >
          <h2 className="font-semibold text-sm flex items-center gap-2">
            <Mail className="h-4 w-4 text-brand-pulse" />
            Thay đổi địa chỉ Email (Xác thực lại + OTP)
          </h2>
          <div className="grid gap-3 sm:grid-cols-2">
            <Input
              label="Mật khẩu hiện tại"
              type="password"
              value={emailReauthPwd}
              onChange={(e) => setEmailReauthPwd(e.target.value)}
              required={overview?.has_password ?? true}
            />
            <Input
              label="Email mới"
              type="email"
              placeholder="new-email@vyro.social"
              value={newEmail}
              onChange={(e) => setNewEmail(e.target.value)}
              required
            />
          </div>
          <Button type="submit" size="sm" loading={savingEmail}>
            Gửi mã OTP tới email mới
          </Button>
        </form>

        {pendingEmail && (
          <form
            onSubmit={handleVerifyEmailChange}
            className="rounded-3xl border border-brand-pulse/40 bg-brand-pulse/10 p-5 space-y-3"
          >
            <p className="text-xs font-semibold text-ink-primary">
              Nhập mã OTP gửi tới {pendingEmail} để hoàn tất đổi email
            </p>
            {devEmailOtp && (
              <p className="text-xs font-mono text-brand-pulse">
                Dev OTP Preview: <strong>{devEmailOtp}</strong>
              </p>
            )}
            <div className="flex flex-wrap gap-2">
              <div className="flex-1 min-w-[200px]">
                <Input
                  placeholder="Mã OTP 6 chữ số"
                  value={emailOtp}
                  onChange={(e) => setEmailOtp(e.target.value)}
                  required
                />
              </div>
              <Button type="submit" loading={savingEmail}>
                Xác nhận đổi Email
              </Button>
            </div>
          </form>
        )}

        {/* Change Username */}
        <form
          onSubmit={handleChangeUsername}
          className="rounded-3xl border vyro-border bg-surface p-5 space-y-4"
        >
          <h2 className="font-semibold text-sm flex items-center gap-2">
            <UserCog className="h-4 w-4 text-brand-indigo" />
            Đổi Username (@{user.username})
          </h2>
          <div className="grid gap-3 sm:grid-cols-2">
            <Input
              label="Username mới"
              placeholder="ten_moi_2026"
              value={newUsername}
              onChange={(e) => setNewUsername(e.target.value)}
              required
            />
            <Input
              label="Mật khẩu xác thực"
              type="password"
              value={usernameReauthPwd}
              onChange={(e) => setUsernameReauthPwd(e.target.value)}
              required={overview?.has_password ?? true}
            />
          </div>
          <Button type="submit" size="sm" loading={savingUsername}>
            Cập nhật Username
          </Button>
        </form>

        {/* Change Password */}
        <form
          onSubmit={handleChangePassword}
          className="rounded-3xl border vyro-border bg-surface p-5 space-y-4"
        >
          <h2 className="font-semibold text-sm flex items-center gap-2">
            <ShieldAlert className="h-4 w-4 text-brand-indigo" />
            Đổi mật khẩu
          </h2>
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
              required
            />
            {newPassword && (
              <p className="mt-1 text-xs text-ink-secondary">
                Độ mạnh: <strong className="text-ink-primary">{strength.label}</strong>
              </p>
            )}
          </div>
          <Input
            label="Nhập lại mật khẩu mới"
            type="password"
            value={confirmPassword}
            onChange={(e) => setConfirmPassword(e.target.value)}
            required
          />
          <Button type="submit" loading={savingPwd}>
            Lưu mật khẩu mới
          </Button>
        </form>

        {/* Security Events Activity Timeline */}
        <section className="rounded-3xl border vyro-border bg-surface p-5 space-y-3">
          <h2 className="font-semibold text-sm flex items-center gap-2">
            <Activity className="h-4 w-4 text-brand-pulse" />
            Nhật ký hoạt động bảo mật gần đây
          </h2>
          {events.length === 0 ? (
            <p className="text-xs text-ink-secondary">Chưa có sự kiện bảo mật nào được ghi nhận.</p>
          ) : (
            <div className="space-y-2">
              {events.slice(0, 15).map((ev) => (
                <div
                  key={ev.id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-xl border vyro-border bg-elevated/40 px-3 py-2 text-xs"
                >
                  <div>
                    <span className="font-semibold text-ink-primary">{ev.event_type}</span>
                    {ev.device_summary && (
                      <span className="ml-2 text-ink-secondary">· {ev.device_summary}</span>
                    )}
                    {ev.ip_address && (
                      <span className="ml-2 text-ink-secondary">· IP {ev.ip_address}</span>
                    )}
                  </div>
                  <div className="flex items-center gap-2">
                    <Badge
                      variant={
                        ev.severity === "CRITICAL" || ev.severity === "HIGH"
                          ? "coral"
                          : ev.severity === "WARNING"
                            ? "warning"
                            : "default"
                      }
                    >
                      {ev.outcome}
                    </Badge>
                    <span className="text-ink-secondary">
                      {new Date(ev.created_at).toLocaleString("vi-VN")}
                    </span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </AppShell>
  );
}
