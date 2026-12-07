"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { apiFetch, type AuthTokenOut } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-store";
import { reactivateAccount, verifyLoginMfaChallenge } from "@/lib/privacy-security-api";

export default function LoginPage() {
  const router = useRouter();
  const { setAuthSession } = useAuth();
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [rememberMe, setRememberMe] = useState(true);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [needsVerify, setNeedsVerify] = useState(false);
  const [verifyEmail, setVerifyEmail] = useState("");
  const [otpInput, setOtpInput] = useState("");
  const [devOtp, setDevOtp] = useState<string | null>(null);
  const [mfaChallengeToken, setMfaChallengeToken] = useState<string | null>(null);
  const [mfaCode, setMfaCode] = useState("");
  const [needsReactivate, setNeedsReactivate] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setNeedsVerify(false);
    setNeedsReactivate(false);
    setLoading(true);
    try {
      const res = await apiFetch<AuthTokenOut>("/auth/login", {
        method: "POST",
        body: JSON.stringify({ identifier, password, remember_me: rememberMe }),
      });
      if (!res.success || !res.data) {
        if (res.error?.code === "MFA_REQUIRED") {
          const token = res.error.details?.challenge_token;
          if (typeof token === "string" && token.length > 0) {
            setMfaChallengeToken(token);
            return;
          }
        }
        if (res.error?.code === "ACCOUNT_DEACTIVATED") {
          setNeedsReactivate(true);
        }
        if (res.error?.code === "EMAIL_NOT_VERIFIED") {
          setNeedsVerify(true);
          if (identifier.includes("@")) setVerifyEmail(identifier.trim().toLowerCase());
        }
        setError(res.error?.message || "Đăng nhập thất bại.");
        return;
      }
      setAuthSession(res.data);
      router.push("/feed");
    } catch {
      setError("Không thể kết nối tới máy chủ VYRO.");
    } finally {
      setLoading(false);
    }
  };

  const handleVerifyMfa = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!mfaChallengeToken) return;
    setError(null);
    setLoading(true);
    try {
      const res = await verifyLoginMfaChallenge(mfaChallengeToken, mfaCode.trim());
      if (!res.success || !res.data) {
        setError(res.error?.message || "Mã OTP 2 bước hoặc mã khôi phục không đúng.");
        return;
      }
      setAuthSession(res.data);
      router.push("/feed");
    } finally {
      setLoading(false);
    }
  };

  const handleReactivate = async () => {
    setError(null);
    setLoading(true);
    try {
      const res = await reactivateAccount({
        email_or_username: identifier,
        password,
        mfa_code: mfaCode.trim() || undefined,
      });
      if (!res.success || !res.data) {
        setError(res.error?.message || "Không thể kích hoạt lại tài khoản.");
        return;
      }
      setAuthSession(res.data);
      router.push("/feed");
    } finally {
      setLoading(false);
    }
  };

  const handleSendOtp = async () => {
    setError(null);
    const target = (verifyEmail || identifier).trim();
    if (!target) return;
    const res = await apiFetch<{
      sent: boolean;
      email?: string | null;
      dev_otp_preview?: string | null;
    }>("/auth/resend-verification", {
      method: "POST",
      body: JSON.stringify({ email: target }),
    });
    if (!res.success) {
      setError(res.error?.message || "Không thể gửi lại mã OTP.");
      return;
    }
    if (res.data?.email) setVerifyEmail(res.data.email);
    setDevOtp(res.data?.dev_otp_preview ?? null);
  };

  const handleVerifyInline = async () => {
    setError(null);
    const targetEmail = verifyEmail.trim().toLowerCase();
    if (!targetEmail || !otpInput.trim()) {
      setError("Vui lòng nhập Email và mã OTP 6 chữ số.");
      return;
    }
    const res = await apiFetch<AuthTokenOut>("/auth/verify-email", {
      method: "POST",
      body: JSON.stringify({ email: targetEmail, token: otpInput.trim() }),
    });
    if (!res.success || !res.data) {
      setError(res.error?.message || "Mã OTP không hợp lệ hoặc đã hết hạn.");
      return;
    }
    setAuthSession(res.data);
    router.push("/feed");
  };

  const handleGoogleOAuth = async () => {
    setError(null);
    const verifier = `${crypto.randomUUID()}${crypto.randomUUID()}`.replace(/-/g, "");
    const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(verifier));
    const challenge = btoa(String.fromCharCode(...new Uint8Array(digest)))
      .replace(/\+/g, "-")
      .replace(/\//g, "_")
      .replace(/=+$/, "");
    window.sessionStorage.setItem("vyro_pkce_verifier", verifier);
    const res = await apiFetch<{ auth_url: string }>(
      `/auth/oauth/google/url?code_challenge=${encodeURIComponent(challenge)}`
    );
    if (res.success && res.data) {
      window.location.href = res.data.auth_url;
    } else {
      setError(res.error?.message || "Google OAuth chưa được cấu hình trên máy chủ.");
    }
  };

  return (
    <div className="min-h-dvh bg-canvas text-ink-primary flex items-center justify-center p-5 relative overflow-hidden">
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -top-24 right-0 h-80 w-80 rounded-full bg-brand-indigo/15 blur-[110px]"
      />
      <div className="relative z-10 w-full max-w-[420px] rounded-3xl border vyro-border bg-surface p-7 shadow-2xl">
        <Link href="/" className="flex items-center gap-2.5">
          <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-brand-indigo to-brand-pulse font-display font-bold text-[#09090D]">
            V
          </span>
          <span className="font-display text-xl font-bold">VYRO</span>
        </Link>

        <h1 className="mt-6 font-display text-2xl font-bold">Đăng nhập</h1>
        <p className="mt-1 text-sm text-ink-secondary">
          Chào mừng trở lại không gian sáng tạo của bạn.
        </p>

        <Button
          type="button"
          variant="secondary"
          className="mt-5 w-full"
          onClick={handleGoogleOAuth}
        >
          Tiếp tục với Google
        </Button>

        <div className="my-5 flex items-center gap-3 text-xs text-ink-secondary">
          <span className="h-px flex-1 bg-white/10" />
          <span>hoặc dùng tài khoản</span>
          <span className="h-px flex-1 bg-white/10" />
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          <Input
            label="Email hoặc @username"
            placeholder="creator@vyro.social"
            value={identifier}
            onChange={(e) => setIdentifier(e.target.value)}
            required
          />
          <Input
            label="Mật khẩu"
            type="password"
            placeholder="••••••••"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
          />

          <div className="flex items-center justify-between text-xs">
            <label className="flex items-center gap-2 text-ink-secondary cursor-pointer">
              <input
                type="checkbox"
                checked={rememberMe}
                onChange={(e) => setRememberMe(e.target.checked)}
                className="h-3.5 w-3.5 accent-brand-indigo rounded"
              />
              Ghi nhớ đăng nhập
            </label>
            <Link href="/forgot-password" className="text-brand-pulse hover:underline">
              Quên mật khẩu?
            </Link>
          </div>

          {error && (
            <div
              role="alert"
              className="rounded-xl border border-red-500/40 bg-red-500/10 px-3.5 py-2.5 text-xs text-red-300"
            >
              {error}
            </div>
          )}

          <Button type="submit" loading={loading} className="w-full">
            Đăng nhập
          </Button>
        </form>

        {mfaChallengeToken && (
          <form
            onSubmit={handleVerifyMfa}
            className="mt-4 rounded-2xl border border-brand-indigo/40 bg-brand-indigo/10 p-4 space-y-3 text-xs"
          >
            <p className="font-semibold text-ink-primary">
              Xác thực 2 bước (MFA / TOTP)
            </p>
            <p className="text-ink-secondary">
              Nhập mã 6 chữ số từ ứng dụng Authenticator hoặc mã khôi phục một lần.
            </p>
            <Input
              placeholder="123456 hoặc ABCD-EFGH"
              value={mfaCode}
              onChange={(e) => setMfaCode(e.target.value)}
              required
            />
            <div className="flex gap-2">
              <Button type="submit" size="sm" loading={loading}>
                Xác nhận đăng nhập
              </Button>
              <Button
                type="button"
                size="sm"
                variant="secondary"
                onClick={() => {
                  setMfaChallengeToken(null);
                  setMfaCode("");
                }}
              >
                Quay lại
              </Button>
            </div>
          </form>
        )}

        {needsReactivate && (
          <div className="mt-4 rounded-2xl border border-amber-500/40 bg-amber-500/10 p-4 space-y-2.5 text-xs">
            <p className="font-semibold text-amber-200">
              Tài khoản đang ở trạng thái tạm vô hiệu hóa
            </p>
            <p className="text-amber-100/80">
              Bạn có thể kích hoạt lại tài khoản ngay với mật khẩu vừa nhập.
            </p>
            <Input
              placeholder="Mã MFA (nếu tài khoản đã bật 2FA)"
              value={mfaCode}
              onChange={(e) => setMfaCode(e.target.value)}
            />
            <Button type="button" size="sm" loading={loading} onClick={() => void handleReactivate()}>
              Kích hoạt lại tài khoản
            </Button>
          </div>
        )}

        {needsVerify && (
          <div className="mt-4 rounded-2xl border border-brand-pulse/40 bg-brand-pulse/10 p-4 space-y-3 text-xs">
            <p className="font-semibold text-ink-primary">
              Tài khoản đang chờ xác thực Email
            </p>
            <div className="flex gap-2">
              <Button type="button" size="sm" variant="secondary" onClick={() => void handleSendOtp()}>
                Nhận / Gửi lại mã OTP
              </Button>
            </div>
            {devOtp && (
              <p className="font-mono text-brand-pulse">
                Chế độ Dev OTP: <strong>{devOtp}</strong>
              </p>
            )}
            <div className="grid grid-cols-3 gap-2">
              <div className="col-span-2">
                <Input
                  placeholder="Nhập mã OTP 6 số"
                  value={otpInput}
                  onChange={(e) => setOtpInput(e.target.value)}
                />
              </div>
              <Button type="button" size="sm" onClick={() => void handleVerifyInline()}>
                Xác thực
              </Button>
            </div>
          </div>
        )}

        <div className="mt-5 flex items-center justify-between text-xs text-ink-secondary">
          <Link href="/feed" className="hover:text-ink-primary">
            Xem bảng tin (Khách)
          </Link>
          <Link href="/register" className="text-brand-pulse hover:underline font-medium">
            Chưa có tài khoản? Đăng ký
          </Link>
        </div>
      </div>
    </div>
  );
}
