"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";

import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { apiFetch, type AuthTokenOut } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-store";

function VerifyEmailInner() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { setAuthSession } = useAuth();
  const [email, setEmail] = useState(searchParams.get("email") || "");
  const [otp, setOtp] = useState("");
  const [devOtp, setDevOtp] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const handleResend = async () => {
    setError(null);
    setMessage(null);
    if (!email.trim()) {
      setError("Vui lòng nhập email hoặc @username để nhận mã OTP.");
      return;
    }
    const res = await apiFetch<{
      sent: boolean;
      email?: string | null;
      dev_otp_preview?: string | null;
    }>("/auth/resend-verification", {
      method: "POST",
      body: JSON.stringify({ email: email.trim().toLowerCase() }),
    });
    if (!res.success) {
      setError(res.error?.message || "Không thể gửi lại mã.");
      return;
    }
    if (res.data?.email) setEmail(res.data.email);
    setDevOtp(res.data?.dev_otp_preview ?? null);
    setMessage("Đã gửi lại mã xác thực OTP nếu tài khoản đang chờ xác nhận.");
  };

  const handleVerify = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await apiFetch<AuthTokenOut>("/auth/verify-email", {
        method: "POST",
        body: JSON.stringify({ email: email.trim().toLowerCase(), token: otp.trim() }),
      });
      if (!res.success || !res.data) {
        setError(res.error?.message || "Mã OTP không hợp lệ hoặc đã hết hạn.");
        return;
      }
      setAuthSession(res.data);
      router.push("/feed");
    } catch {
      setError("Không thể kết nối máy chủ.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="w-full max-w-[420px] rounded-3xl border vyro-border bg-surface p-7 shadow-2xl">
      <Link href="/" className="flex items-center gap-2.5">
        <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-brand-indigo to-brand-pulse font-display font-bold text-[#09090D]">
          V
        </span>
        <span className="font-display text-xl font-bold">VYRO</span>
      </Link>
      <h1 className="mt-6 font-display text-2xl font-bold">Xác thực Email</h1>
      <p className="mt-1 text-sm text-ink-secondary">
        Nhập email đăng ký và mã OTP 6 chữ số để kích hoạt tài khoản.
      </p>

      <form onSubmit={handleVerify} className="mt-5 space-y-4">
        <Input
          label="Email"
          type="email"
          placeholder="ban@vyro.social"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          required
        />
        <Input
          label="Mã OTP"
          inputMode="numeric"
          maxLength={6}
          placeholder="000000"
          value={otp}
          onChange={(e) => setOtp(e.target.value)}
          required
        />

        {devOtp && (
          <div className="flex items-center justify-between gap-2 rounded-xl border border-brand-pulse/40 bg-brand-pulse/10 px-3.5 py-2.5 text-xs">
            <span>
              Dev OTP: <strong className="font-mono text-brand-pulse">{devOtp}</strong>
            </span>
            <button
              type="button"
              onClick={() => setOtp(devOtp)}
              className="rounded-lg bg-brand-pulse px-2.5 py-1 font-semibold text-[#09090D]"
            >
              Điền nhanh
            </button>
          </div>
        )}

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

        <Button type="submit" loading={loading} className="w-full">
          Xác nhận Email
        </Button>
        <Button type="button" variant="secondary" className="w-full" onClick={() => void handleResend()}>
          Gửi lại mã OTP
        </Button>
      </form>

      <p className="mt-5 text-center text-xs text-ink-secondary">
        Đã xác thực rồi?{" "}
        <Link href="/login" className="text-brand-pulse hover:underline font-medium">
          Đăng nhập
        </Link>
      </p>
    </div>
  );
}

export default function VerifyEmailPage() {
  return (
    <div className="min-h-dvh bg-canvas text-ink-primary flex items-center justify-center p-5">
      <Suspense fallback={<div className="text-sm text-ink-secondary">Đang tải...</div>}>
        <VerifyEmailInner />
      </Suspense>
    </div>
  );
}
