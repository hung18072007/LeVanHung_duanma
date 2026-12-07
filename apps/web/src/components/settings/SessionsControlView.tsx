"use client";

import { Laptop, LogOut, ShieldCheck, Trash2 } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { EmptyState, LoadingState } from "@/components/feedback/States";
import { SettingsNav } from "@/components/settings/SettingsNav";
import { AppShell } from "@/components/shell/AppShell";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { apiFetch, getStoredTokens } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-store";
import {
  revokeAllOtherSessions,
  type ExtendedAuthSessionOut,
} from "@/lib/privacy-security-api";

export function SessionsControlView() {
  const router = useRouter();
  const { user, loading: authLoading, logoutAll } = useAuth();
  const [sessions, setSessions] = useState<ExtendedAuthSessionOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [toast, setToast] = useState<string | null>(null);

  const loadSessions = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const { refresh } = getStoredTokens();
      const res = await apiFetch<ExtendedAuthSessionOut[]>("/users/me/sessions", {
        headers: refresh ? { "X-Refresh-Token": refresh } : undefined,
      });
      if (res.success && res.data) {
        setSessions(res.data);
      } else {
        setError(res.error?.message || "Không thể tải danh sách phiên.");
      }
    } catch {
      setError("Không thể kết nối tới máy chủ để tải phiên đăng nhập.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!user) return;
    void loadSessions();
  }, [user, loadSessions]);

  const handleRevokeOne = async (sessionId: string) => {
    const res = await apiFetch<{ revoked: boolean }>(`/users/me/sessions/${sessionId}`, {
      method: "DELETE",
    });
    if (res.success) {
      setSessions((prev) => prev.filter((item) => item.id !== sessionId));
      setToast("Đã thu hồi phiên đăng nhập ngay lập tức.");
      setTimeout(() => setToast(null), 2600);
    }
  };

  const handleRevokeOthers = async () => {
    const res = await revokeAllOtherSessions(true);
    if (res.success && res.data) {
      setToast(`Đã đăng xuất ${res.data.revoked_count} thiết bị khác.`);
      setTimeout(() => setToast(null), 2600);
      await loadSessions();
    }
  };

  if (authLoading) {
    return (
      <AppShell activeNav="settings">
        <div className="mx-auto max-w-3xl px-4 py-8">
          <LoadingState label="Đang tải danh sách thiết bị..." />
        </div>
      </AppShell>
    );
  }

  if (!user) {
    return (
      <AppShell activeNav="settings">
        <div className="mx-auto max-w-md p-8 text-center">
          <Link href="/login">
            <Button>Đăng nhập để quản lý thiết bị</Button>
          </Link>
        </div>
      </AppShell>
    );
  }

  return (
    <AppShell activeNav="settings">
      <div className="mx-auto max-w-3xl px-4 py-6 space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h1 className="font-display text-2xl font-bold flex items-center gap-2">
              <Laptop className="h-6 w-6 text-brand-pulse" />
              Phiên đăng nhập &amp; Thiết bị
            </h1>
            <p className="mt-1 text-xs text-ink-secondary">
              Thu hồi bất kỳ phiên nào sẽ vô hiệu hóa cả Access Token và Refresh Token ngay lập tức.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button size="sm" variant="secondary" onClick={() => void handleRevokeOthers()}>
              Đăng xuất thiết bị khác
            </Button>
            <Button
              variant="danger"
              size="sm"
              onClick={async () => {
                await logoutAll();
                router.push("/login");
              }}
            >
              <LogOut className="h-4 w-4" />
              Đăng xuất tất cả
            </Button>
          </div>
        </div>

        <SettingsNav activeTab="sessions" />

        {toast && (
          <div className="rounded-2xl border border-emerald-500/40 bg-emerald-500/10 px-4 py-2.5 text-xs text-emerald-300">
            {toast}
          </div>
        )}
        {error && (
          <div className="rounded-2xl border border-red-500/40 bg-red-500/10 px-4 py-2.5 text-xs text-red-300">
            {error}
          </div>
        )}

        {loading ? (
          <LoadingState label="Đang kiểm tra các thiết bị đang hoạt động..." />
        ) : sessions.length === 0 ? (
          <EmptyState title="Không có phiên hoạt động" description="Chưa có phiên nào được ghi nhận." />
        ) : (
          <div className="space-y-3">
            {sessions.map((s) => (
              <div
                key={s.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border vyro-border bg-surface p-4"
              >
                <div className="space-y-1 text-xs">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-sm font-semibold text-ink-primary">
                      {s.device_label || s.device_info || "Trình duyệt Web"}
                    </span>
                    {s.is_current && <Badge variant="success">Thiết bị hiện tại</Badge>}
                    {s.mfa_verified && (
                      <Badge variant="cyan">
                        <ShieldCheck className="mr-1 h-3 w-3 inline" />
                        Đã xác thực MFA
                      </Badge>
                    )}
                    {!s.is_active && <Badge variant="coral">Đã thu hồi</Badge>}
                  </div>
                  <p className="text-ink-secondary">
                    IP: {s.ip_address || "ẩn"} · Tạo lúc{" "}
                    {new Date(s.created_at).toLocaleString("vi-VN")}
                    {s.last_used_at
                      ? ` · Hoạt động cuối: ${new Date(s.last_used_at).toLocaleString("vi-VN")}`
                      : ""}
                  </p>
                </div>

                {s.is_active && (
                  <Button
                    size="sm"
                    variant="secondary"
                    onClick={() => void handleRevokeOne(s.id)}
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                    {s.is_current ? "Thu hồi phiên này" : "Đăng xuất"}
                  </Button>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </AppShell>
  );
}
