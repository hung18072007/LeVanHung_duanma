"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { apiFetch, type AuthTokenOut } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-store";

export default function LoginPage() {
  const router = useRouter();
  const { setAuthSession } = useAuth();
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await apiFetch<AuthTokenOut>("/auth/login", {
        method: "POST",
        body: JSON.stringify({ identifier, password }),
      });
      if (!res.success || !res.data) {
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
