"use client";

import { Check, Copy, Key, Lock, RefreshCw, ShieldCheck, ShieldOff } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { LoadingState } from "@/components/feedback/States";
import { SettingsNav } from "@/components/settings/SettingsNav";
import { AppShell } from "@/components/shell/AppShell";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { useAuth } from "@/lib/auth-store";
import {
  disableMfa,
  getMfaStatus,
  regenerateRecoveryCodes,
  setupMfa,
  verifyMfaSetup,
  type MfaSetupOut,
  type MfaStatusOut,
} from "@/lib/privacy-security-api";

export default function SettingsMfaPage() {
  const { user, loading: authLoading } = useAuth();
  const [status, setStatus] = useState<MfaStatusOut | null>(null);
  const [setupData, setSetupData] = useState<MfaSetupOut | null>(null);
  const [recoveryCodes, setRecoveryCodes] = useState<string[] | null>(null);

  const [setupPassword, setSetupPassword] = useState("");
  const [verifyCode, setVerifyCode] = useState("");
  const [regenPassword, setRegenPassword] = useState("");
  const [regenCode, setRegenCode] = useState("");
  const [disablePassword, setDisablePassword] = useState("");
  const [disableCode, setDisableCode] = useState("");

  const [busy, setBusy] = useState(false);
  const [copied, setCopied] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadStatus = useCallback(async () => {
    const res = await getMfaStatus();
    if (res.success && res.data) setStatus(res.data);
  }, []);

  useEffect(() => {
    if (!user) return;
    void loadStatus();
  }, [user, loadStatus]);

  const handleStartSetup = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setMessage(null);
    setBusy(true);
    try {
      const res = await setupMfa(setupPassword || undefined);
      if (!res.success || !res.data) {
        setError(res.error?.message || "Không thể khởi tạo TOTP.");
        return;
      }
      setSetupData(res.data);
      setSetupPassword("");
    } finally {
      setBusy(false);
    }
  };

  const handleConfirmSetup = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setMessage(null);
    setBusy(true);
    try {
      const res = await verifyMfaSetup(verifyCode.trim());
      if (!res.success || !res.data) {
        setError(res.error?.message || "Mã TOTP không hợp lệ.");
        return;
      }
      setRecoveryCodes(res.data.recovery_codes);
      setSetupData(null);
      setVerifyCode("");
      setMessage("Đã bật Xác thực 2 bước (MFA)! Hãy lưu bộ mã khôi phục bên dưới ngay bây giờ.");
      await loadStatus();
    } finally {
      setBusy(false);
    }
  };

  const handleRegenerate = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setMessage(null);
    setBusy(true);
    try {
      const res = await regenerateRecoveryCodes(regenPassword || undefined, regenCode.trim());
      if (!res.success || !res.data) {
        setError(res.error?.message || "Không thể tạo lại mã khôi phục.");
        return;
      }
      setRecoveryCodes(res.data.recovery_codes);
      setRegenCode("");
      setRegenPassword("");
      setMessage("Đã tạo bộ mã khôi phục mới. Toàn bộ mã cũ đã bị vô hiệu hóa.");
      await loadStatus();
    } finally {
      setBusy(false);
    }
  };

  const handleDisable = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setMessage(null);
    setBusy(true);
    try {
      const res = await disableMfa(disablePassword || undefined, disableCode.trim());
      if (!res.success) {
        setError(res.error?.message || "Không thể tắt MFA.");
        return;
      }
      setRecoveryCodes(null);
      setDisableCode("");
      setDisablePassword("");
      setMessage("Đã tắt xác thực 2 bước MFA.");
      await loadStatus();
    } finally {
      setBusy(false);
    }
  };

  const handleCopyText = async (text: string) => {
    await navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  if (authLoading) {
    return (
      <AppShell activeNav="settings">
        <div className="mx-auto max-w-3xl px-4 py-8">
          <LoadingState label="Đang tải cấu hình MFA..." />
        </div>
      </AppShell>
    );
  }

  if (!user) {
    return (
      <AppShell activeNav="settings">
        <div className="mx-auto max-w-md p-8 text-center">
          <Link href="/login">
            <Button>Đăng nhập để thiết lập MFA</Button>
          </Link>
        </div>
      </AppShell>
    );
  }

  return (
    <AppShell activeNav="settings">
      <div className="mx-auto max-w-3xl px-4 py-6 space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h1 className="font-display text-2xl font-bold flex items-center gap-2">
            <Lock className="h-6 w-6 text-brand-pulse" />
            Xác thực 2 bước (MFA / TOTP)
          </h1>
          <Badge variant={status?.is_enabled ? "success" : "warning"}>
            {status?.is_enabled ? "MFA Đang Bật" : "MFA Chưa Bật"}
          </Badge>
        </div>

        <SettingsNav activeTab="mfa" />

        {message && (
          <div className="rounded-2xl border border-emerald-500/40 bg-emerald-500/10 p-3 text-xs text-emerald-300">
            {message}
          </div>
        )}
        {error && (
          <div className="rounded-2xl border border-red-500/40 bg-red-500/10 p-3 text-xs text-red-300">
            {error}
          </div>
        )}

        {recoveryCodes && (
          <section className="rounded-3xl border border-amber-500/40 bg-amber-500/10 p-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="font-semibold text-sm text-amber-200 flex items-center gap-2">
                <Key className="h-4 w-4" />
                Mã khôi phục sử dụng một lần (Chỉ hiển thị 1 lần)
              </h2>
              <Button
                size="sm"
                variant="secondary"
                onClick={() => void handleCopyText(recoveryCodes.join("\n"))}
              >
                {copied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
                {copied ? "Đã chép" : "Chép tất cả"}
              </Button>
            </div>
            <p className="text-xs text-amber-100/80">
              Lưu các mã này ở nơi an toàn. Mỗi mã chỉ dùng được đúng một lần khi bạn mất quyền truy
              cập vào ứng dụng Authenticator.
            </p>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
              {recoveryCodes.map((rc) => (
                <code
                  key={rc}
                  className="rounded-xl border border-amber-400/30 bg-canvas/80 px-3 py-2 text-center font-mono text-xs text-ink-primary"
                >
                  {rc}
                </code>
              ))}
            </div>
          </section>
        )}

        {!status?.is_enabled ? (
          <div className="space-y-4">
            <form
              onSubmit={handleStartSetup}
              className="rounded-3xl border vyro-border bg-surface p-5 space-y-4"
            >
              <h2 className="font-semibold text-sm flex items-center gap-2">
                <ShieldCheck className="h-4 w-4 text-brand-indigo" />
                Bước 1: Tạo khóa bí mật TOTP
              </h2>
              <p className="text-xs text-ink-secondary">
                Hỗ trợ Google Authenticator, Authy, 1Password hoặc bất kỳ ứng dụng TOTP RFC 6238
                chuẩn nào.
              </p>
              <Input
                label="Mật khẩu hiện tại (để xác thực)"
                type="password"
                value={setupPassword}
                onChange={(e) => setSetupPassword(e.target.value)}
              />
              <Button type="submit" loading={busy}>
                Khởi tạo thiết lập MFA
              </Button>
            </form>

            {setupData && (
              <form
                onSubmit={handleConfirmSetup}
                className="rounded-3xl border border-brand-indigo/40 bg-brand-indigo/10 p-5 space-y-4"
              >
                <h2 className="font-semibold text-sm">Bước 2: Nhập khóa bí mật &amp; Xác minh</h2>
                <div className="space-y-2 text-xs">
                  <p className="text-ink-secondary">Khóa bí mật Base32 (Secret Key):</p>
                  <div className="flex flex-wrap items-center gap-2">
                    <code className="rounded-xl border vyro-border bg-canvas px-3 py-2 font-mono text-sm text-brand-pulse">
                      {setupData.secret}
                    </code>
                    <Button
                      type="button"
                      size="sm"
                      variant="secondary"
                      onClick={() => void handleCopyText(setupData.secret)}
                    >
                      <Copy className="h-3.5 w-3.5" />
                      Chép Secret
                    </Button>
                  </div>
                  <p className="text-ink-secondary pt-1">OTPAuth URI:</p>
                  <code className="block break-all rounded-xl border vyro-border bg-canvas p-2.5 font-mono text-[11px] text-ink-secondary">
                    {setupData.otpauth_uri}
                  </code>
                </div>

                <div className="flex flex-wrap items-end gap-2">
                  <div className="flex-1 min-w-[200px]">
                    <Input
                      label="Mã OTP 6 chữ số từ ứng dụng"
                      placeholder="123456"
                      value={verifyCode}
                      onChange={(e) => setVerifyCode(e.target.value)}
                      required
                    />
                  </div>
                  <Button type="submit" loading={busy}>
                    Xác minh &amp; Bật MFA
                  </Button>
                </div>
              </form>
            )}
          </div>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2">
            <form
              onSubmit={handleRegenerate}
              className="rounded-3xl border vyro-border bg-surface p-5 space-y-3"
            >
              <h2 className="font-semibold text-sm flex items-center gap-2">
                <RefreshCw className="h-4 w-4 text-brand-pulse" />
                Tạo lại mã khôi phục ({status.recovery_codes_remaining} còn lại)
              </h2>
              <Input
                label="Mật khẩu xác thực"
                type="password"
                value={regenPassword}
                onChange={(e) => setRegenPassword(e.target.value)}
              />
              <Input
                label="Mã TOTP 6 chữ số hiện tại"
                placeholder="123456"
                value={regenCode}
                onChange={(e) => setRegenCode(e.target.value)}
                required
              />
              <Button type="submit" size="sm" loading={busy}>
                Tạo lại 8 mã mới
              </Button>
            </form>

            <form
              onSubmit={handleDisable}
              className="rounded-3xl border border-red-500/30 bg-red-500/5 p-5 space-y-3"
            >
              <h2 className="font-semibold text-sm text-red-300 flex items-center gap-2">
                <ShieldOff className="h-4 w-4" />
                Tắt xác thực 2 bước (MFA)
              </h2>
              <Input
                label="Mật khẩu hiện tại"
                type="password"
                value={disablePassword}
                onChange={(e) => setDisablePassword(e.target.value)}
              />
              <Input
                label="Mã TOTP hoặc mã khôi phục"
                placeholder="123456 hoặc ABCD-EFGH"
                value={disableCode}
                onChange={(e) => setDisableCode(e.target.value)}
                required
              />
              <Button type="submit" size="sm" variant="danger" loading={busy}>
                Xác nhận tắt MFA
              </Button>
            </form>
          </div>
        )}
      </div>
    </AppShell>
  );
}
