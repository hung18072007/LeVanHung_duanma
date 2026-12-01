"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";

import { LoadingState } from "@/components/feedback/States";
import { Button } from "@/components/ui/Button";
import { apiFetch, type AuthTokenOut } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-store";

function OAuthCallbackInner() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { setAuthSession } = useAuth();
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const oauthErr = searchParams.get("error");
    const code = searchParams.get("code");
    const state = searchParams.get("state");
    if (oauthErr) {
      setError(`Đăng nhập Google bị từ chối (${oauthErr}).`);
      return;
    }
    if (!code || !state) {
      setError("Thiếu tham số xác thực OAuth từ Google.");
      return;
    }
    const verifier = window.sessionStorage.getItem("vyro_pkce_verifier") || "";
    window.sessionStorage.removeItem("vyro_pkce_verifier");
    if (!verifier) {
      setError("Phiên PKCE không hợp lệ hoặc đã hết hạn.");
      return;
    }

    void apiFetch<AuthTokenOut>("/auth/oauth/google/callback", {
      method: "POST",
      body: JSON.stringify({ code, state, code_verifier: verifier }),
    }).then((res) => {
      if (!res.success || !res.data) {
        setError(res.error?.message || "Không thể hoàn tất đăng nhập Google.");
        return;
      }
      setAuthSession(res.data);
      router.replace("/feed");
    });
  }, [router, searchParams, setAuthSession]);

  if (error) {
    return (
      <div className="w-full max-w-[420px] rounded-3xl border vyro-border bg-surface p-7 text-center space-y-4">
        <h1 className="font-display text-xl font-bold text-red-400">Đăng nhập OAuth thất bại</h1>
        <p className="text-sm text-ink-secondary">{error}</p>
        <Link href="/login" className="block">
          <Button className="w-full">Quay lại Đăng nhập</Button>
        </Link>
      </div>
    );
  }

  return <LoadingState label="Đang hoàn tất đăng nhập Google..." />;
}

export default function AuthCallbackPage() {
  return (
    <div className="min-h-dvh bg-canvas text-ink-primary flex items-center justify-center p-5">
      <Suspense fallback={<LoadingState label="Đang xác thực..." />}>
        <OAuthCallbackInner />
      </Suspense>
    </div>
  );
}
