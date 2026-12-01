"use client";

import { ArrowLeft, MailCheck } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { apiFetch } from "@/lib/api-client";
import { isValidEmail } from "@/lib/auth-validation";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [loading, setLoading] = useState(false);
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!isValidEmail(email)) {
      setError("Vui lòng nhập địa chỉ email hợp lệ.");
      return;
    }
    setLoading(true);
    try {
      const res = await apiFetch<{ message: string }>("/auth/forgot-password", {
        method: "POST",
        body: JSON.stringify({ email: email.trim().toLowerCase() }),
      });
      if (!res.success) {
        setError(res.error?.message || "Không thể xử lý yêu cầu.");
        return;
      }
      setSent(true);
    } catch {
      setError("Không thể kết nối tới máy chủ VYRO.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-dvh bg-canvas text-ink-primary flex items-center justify-center p-5">
      <div className="w-full max-w-[420px] rounded-3xl border vyro-border bg-surface p-7 shadow-2xl">
        <Link href="/" className="flex items-center gap-2.5">
          <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-brand-indigo to-brand-pulse font-display font-bold text-[#09090D]">
            V
          </span>
          <span className="font-display text-xl font-bold">VYRO</span>
        </Link>

        {!sent ? (
          <>
            <h1 className="mt-6 font-display text-2xl font-bold">Quên mật khẩu</h1>
            <p className="mt-1 text-sm text-ink-secondary">
              Nhập email đăng ký để nhận mã đặt lại mật khẩu có hiệu lực trong 15 phút.
            </p>
            <form onSubmit={handleSubmit} className="mt-5 space-y-4">
              <Input
                label="Email tài khoản"
                type="email"
                placeholder="ban@vyro.social"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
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
                Gửi yêu cầu đặt lại mật khẩu
              </Button>
            </form>
          </>
        ) : (
          <div className="mt-6 space-y-4">
            <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-brand-pulse/15 text-brand-pulse">
              <MailCheck className="h-6 w-6" />
            </div>
            <h1 className="font-display text-xl font-bold">Kiểm tra hộp thư của bạn</h1>
            <p className="text-sm text-ink-secondary">
              Nếu email <strong className="text-ink-primary">{email}</strong> tồn tại trong hệ thống, mã đặt lại mật khẩu đã được gửi đi.
            </p>
            <Link href="/reset-password" className="block">
              <Button className="w-full">Nhập mã đặt lại mật khẩu</Button>
            </Link>
          </div>
        )}

        <div className="mt-5 text-xs">
          <Link href="/login" className="inline-flex items-center gap-1.5 text-ink-secondary hover:text-ink-primary">
            <ArrowLeft className="h-3.5 w-3.5" />
            Quay lại đăng nhập
          </Link>
        </div>
      </div>
    </div>
  );
}
