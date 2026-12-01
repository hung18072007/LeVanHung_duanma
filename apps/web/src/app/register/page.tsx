"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { apiFetch, type AuthTokenOut } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-store";
import {
  evaluatePasswordStrength,
  passwordsMatch,
} from "@/lib/auth-validation";

export default function RegisterPage() {
  const router = useRouter();
  const { setAuthSession } = useAuth();
  const [step, setStep] = useState<"FORM" | "OTP">("FORM");
  const [email, setEmail] = useState("");
  const [username, setUsername] = useState("");
  const [fullName, setFullName] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [acceptedTerms, setAcceptedTerms] = useState(false);
  const [otp, setOtp] = useState("");
  const [devOtp, setDevOtp] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const strength = evaluatePasswordStrength(password);
  const passwordScore = strength.score;

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!passwordsMatch(password, confirmPassword)) {
      setError("Mật khẩu xác nhận không khớp.");
      return;
    }
    if (!acceptedTerms) {
      setError("Vui lòng đồng ý với Điều khoản dịch vụ và Chính sách bảo mật.");
      return;
    }
    setLoading(true);
    try {
      const res = await apiFetch<{ dev_otp_preview?: string | null }>("/auth/register", {
        method: "POST",
        body: JSON.stringify({
          email,
          username,
          full_name: fullName || displayName,
          display_name: displayName,
          password,
          accepted_terms: acceptedTerms,
        }),
      });
      if (!res.success) {
        setError(res.error?.message || "Đăng ký thất bại.");
        return;
      }
      setDevOtp(res.data?.dev_otp_preview ?? null);
      setStep("OTP");
    } catch {
      setError("Không thể kết nối máy chủ.");
    } finally {
      setLoading(false);
    }
  };

  const handleVerifyOtp = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await apiFetch<AuthTokenOut>("/auth/verify-email", {
        method: "POST",
        body: JSON.stringify({ email, token: otp }),
      });
      if (!res.success || !res.data) {
        setError(res.error?.message || "Mã OTP không đúng hoặc đã hết hạn.");
        return;
      }
      setAuthSession(res.data);
      router.push("/feed");
    } catch {
      setError("Không thể xác thực OTP.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-dvh bg-canvas text-ink-primary flex items-center justify-center p-5">
      <div className="w-full max-w-[440px] rounded-3xl border vyro-border bg-surface p-7 shadow-2xl">
        <Link href="/" className="flex items-center gap-2.5">
          <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-brand-indigo to-brand-pulse font-display font-bold text-[#09090D]">
            V
          </span>
          <span className="font-display text-xl font-bold">VYRO</span>
        </Link>

        {step === "FORM" ? (
          <>
            <h1 className="mt-6 font-display text-2xl font-bold">Tạo tài khoản</h1>
            <p className="mt-1 text-sm text-ink-secondary">
              Tham gia cộng đồng sáng tạo video &amp; hình ảnh thế hệ mới.
            </p>
            <form onSubmit={handleRegister} className="mt-5 space-y-4">
              <Input
                label="Email"
                type="email"
                placeholder="ban@vyro.social"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
              />
              <Input
                label="Username (@handle)"
                placeholder="minh_creator"
                value={username}
                onChange={(e) => setUsername(e.target.value.toLowerCase())}
                hint="3–30 ký tự gồm chữ thường, số, '_' hoặc '.'"
                required
              />
              <Input
                label="Họ và tên"
                placeholder="Nguyễn Minh Anh"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                required
              />
              <Input
                label="Tên hiển thị"
                placeholder="Minh Anh"
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                required
              />
              <div>
                <Input
                  label="Mật khẩu"
                  type="password"
                  placeholder="Tối thiểu 8 ký tự (Hoa, thường, số)"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                />
                <div className="mt-2 grid grid-cols-4 gap-1.5">
                  {[1, 2, 3, 4].map((lvl) => (
                    <span
                      key={lvl}
                      className={`h-1.5 rounded-full transition-colors ${
                        passwordScore >= lvl ? "bg-brand-pulse" : "bg-white/10"
                      }`}
                    />
                  ))}
                </div>
                {password.length > 0 && (
                  <p className="mt-1 text-[11px] text-ink-secondary">
                    Độ mạnh: <strong className="text-ink-primary">{strength.label}</strong>
                  </p>
                )}
              </div>

              <Input
                label="Xác nhận mật khẩu"
                type="password"
                placeholder="Nhập lại mật khẩu"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                error={
                  confirmPassword.length > 0 && !passwordsMatch(password, confirmPassword)
                    ? "Mật khẩu xác nhận chưa khớp."
                    : undefined
                }
                required
              />

              <label className="flex items-start gap-2.5 text-xs text-ink-secondary cursor-pointer">
                <input
                  type="checkbox"
                  checked={acceptedTerms}
                  onChange={(e) => setAcceptedTerms(e.target.checked)}
                  className="mt-0.5 h-4 w-4 accent-brand-indigo rounded"
                />
                <span>
                  Tôi đồng ý với Điều khoản dịch vụ, Nguyên tắc cộng đồng và Chính sách bảo mật của VYRO.
                </span>
              </label>

              {error && (
                <div
                  role="alert"
                  className="rounded-xl border border-red-500/40 bg-red-500/10 px-3.5 py-2.5 text-xs text-red-300"
                >
                  {error}
                </div>
              )}

              <Button type="submit" loading={loading} className="w-full">
                Đăng ký &amp; Nhận mã OTP
              </Button>
            </form>
          </>
        ) : (
          <>
            <h1 className="mt-6 font-display text-2xl font-bold">Xác thực Email</h1>
            <p className="mt-1 text-sm text-ink-secondary">
              Nhập mã OTP 6 chữ số đã gửi tới <strong className="text-ink-primary">{email}</strong>.
            </p>
            {devOtp && (
              <div className="mt-3 flex items-center justify-between gap-2 rounded-xl border border-brand-pulse/40 bg-brand-pulse/10 px-3.5 py-2.5 text-xs">
                <span>
                  Chế độ Dev: Mã OTP là <strong className="font-mono text-brand-pulse">{devOtp}</strong>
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
            <form onSubmit={handleVerifyOtp} className="mt-5 space-y-4">
              <Input
                label="Mã OTP"
                inputMode="numeric"
                maxLength={6}
                placeholder="000000"
                value={otp}
                onChange={(e) => setOtp(e.target.value)}
                required
              />
              {error && (
                <div
                  role="alert"
                  className="rounded-xl border border-red-500/40 bg-red-500/10 px-3.5 py-2.5 text-xs text-red-300"
                >
                  {error}
                </div>
              )}
              <Button type="submit" loading={loading} className="w-full">
                Xác nhận &amp; Vào VYRO
              </Button>
              <Button
                type="button"
                variant="ghost"
                className="w-full"
                onClick={() => setStep("FORM")}
              >
                Quay lại sửa email
              </Button>
            </form>
          </>
        )}

        <p className="mt-5 text-center text-xs text-ink-secondary">
          Đã có tài khoản?{" "}
          <Link href="/login" className="text-brand-pulse hover:underline font-medium">
            Đăng nhập ngay
          </Link>
        </p>
      </div>
    </div>
  );
}
