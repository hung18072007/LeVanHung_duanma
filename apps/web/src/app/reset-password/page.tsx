"use client";

import { ArrowLeft, CheckCircle2 } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";

import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { apiFetch } from "@/lib/api-client";
import { evaluatePasswordStrength, passwordsMatch } from "@/lib/auth-validation";

function ResetPasswordForm() {
  const searchParams = useSearchParams();
  const [token, setToken] = useState(searchParams.get("token") || "");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [done, setDone] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const strength = evaluatePasswordStrength(newPassword);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!passwordsMatch(newPassword, confirmPassword)) {
      setError("Mật khẩu xác nhận không khớp.");
      return;
    }
    setLoading(true);
    try {
      const res = await apiFetch<{ reset: boolean }>("/auth/reset-password", {
        method: "POST",
        body: JSON.stringify({ token: token.trim(), new_password: newPassword }),
      });
      if (!res.success) {
        setError(res.error?.message || "Token không hợp lệ hoặc đã hết hạn.");
        return;
      }
      setDone(true);
    } catch {
      setError("Không thể kết nối tới máy chủ.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="w-full max-w-[430px] rounded-3xl border vyro-border bg-surface p-7 shadow-2xl">
      <Link href="/" className="flex items-center gap-2.5">
        <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-brand-indigo to-brand-pulse font-display font-bold text-[#09090D]">
          V
        </span>
        <span className="font-display text-xl font-bold">VYRO</span>
      </Link>

      {!done ? (
        <>
          <h1 className="mt-6 font-display text-2xl font-bold">Đặt lại mật khẩu</h1>
          <p className="mt-1 text-sm text-ink-secondary">
            Toàn bộ phiên đăng nhập cũ sẽ tự động đăng xuất sau khi bạn đổi mật khẩu.
          </p>
          <form onSubmit={handleSubmit} className="mt-5 space-y-4">
            <Input
              label="Mã khôi phục (Reset Token)"
              placeholder="Dán mã đã nhận qua email"
              value={token}
              onChange={(e) => setToken(e.target.value)}
              required
            />
            <div>
              <Input
                label="Mật khẩu mới"
                type="password"
                placeholder="Tối thiểu 8 ký tự (Hoa, thường, số)"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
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
            {error && (
              <div
                role="alert"
                className="rounded-xl border border-red-500/40 bg-red-500/10 px-3.5 py-2.5 text-xs text-red-300"
              >
                {error}
              </div>
            )}
            <Button type="submit" loading={loading} className="w-full">
              Cập nhật mật khẩu
            </Button>
          </form>
        </>
      ) : (
        <div className="mt-6 space-y-4">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-emerald-500/15 text-emerald-400">
            <CheckCircle2 className="h-6 w-6" />
          </div>
          <h1 className="font-display text-xl font-bold">Đặt lại mật khẩu thành công</h1>
          <p className="text-sm text-ink-secondary">
            Bạn có thể đăng nhập lại với mật khẩu mới ngay bây giờ.
          </p>
          <Link href="/login" className="block">
            <Button className="w-full">Đăng nhập ngay</Button>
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
  );
}

export default function ResetPasswordPage() {
  return (
    <div className="min-h-dvh bg-canvas text-ink-primary flex items-center justify-center p-5">
      <Suspense fallback={<div className="text-sm text-ink-secondary">Đang tải...</div>}>
        <ResetPasswordForm />
      </Suspense>
    </div>
  );
}
