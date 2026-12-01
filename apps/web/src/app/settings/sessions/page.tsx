"use client";

import { Laptop, LogOut, Trash2 } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { EmptyState, LoadingState } from "@/components/feedback/States";
import { SettingsNav } from "@/components/settings/SettingsNav";
import { AppShell } from "@/components/shell/AppShell";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { apiFetch, getStoredTokens, type AuthSessionOut } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-store";

export default function SettingsSessionsPage() {
  const router = useRouter();
  const { user, loading: authLoading, logoutAll } = useAuth();
  const [sessions, setSessions] = useState<AuthSessionOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [toast, setToast] = useState<string | null>(null);

  const loadSessions = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const { refresh } = getStoredTokens();
      const res = await apiFetch<AuthSessionOut[]>("/users/me/sessions", {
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

  const handleRevoke = async (sessionId: string) => {
    const res = await apiFetch<{ revoked: boolean }>(`/users/me/sessions/${sessionId}`, {
      method: "DELETE",
    });
    if (res.success) {
      setSessions((prev) => prev.filter((item) => item.id !== sessionId));
      setToast("Đã thu hồi phiên đăng nhập.");
      setTimeout(() => setToast(null), 2500);
    }
  };

  if (authLoading) {
    return (
      <AppShell activeNav="settings">
        <div className="mx-auto max-w-2xl px-4 py-8">
          <LoadingState label="Đang tải phiên đăng nhập..." />
        </div>
      </AppShell>
    );
  }

  if (!user) {
    return (
      <AppShell activeNav="settings">
        <div className="mx-auto max-w-md p-8 text-center">
          <Link href="/login">
            <Button>Đăng nhập để xem thiết bị</Button>
          </Link>
        </div>
      </AppShell>
    );
  }

  return (
    <AppShell activeNav="settings">
      <div className="mx-auto max-w-2xl px-4 py-6 space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h1 className="font-display text-2xl font-bold flex items-center gap-2">
            <Laptop className="h-6 w-6 text-brand-pulse" />
            Phiên đăng nhập &amp; Thiết bị
          </h1>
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

        <SettingsNav activeTab="sessions" />

        {toast && (
          <div className="rounded-xl bg-brand-pulse/15 px-3.5 py-2 text-xs text-brand-pulse">
            {toast}
          </div>
        )}
        {error && (
          <div
            role="alert"
            className="rounded-xl border border-red-500/40 bg-red-500/10 px-3.5 py-2 text-xs text-red-300"
          >
            {error}
          </div>
        )}

        {loading ? (
          <LoadingState label="Đang tải danh sách thiết bị..." />
        ) : sessions.length === 0 ? (
          <EmptyState
            title="Chưa có phiên hoạt động"
            description="Các thiết bị đăng nhập gần đây sẽ hiển thị tại đây."
          />
        ) : (
          <div className="space-y-3">
            {sessions.map((sess) => (
              <div
                key={sess.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-3xl border vyro-border bg-surface p-5"
              >
                <div className="space-y-1 min-w-0">
                  <div className="flex items-center gap-2">
                    <p className="text-sm font-semibold truncate">
                      {sess.device_info || "Trình duyệt / Thiết bị"}
                    </p>
                    {sess.is_current && <Badge variant="cyan">Phiên hiện tại</Badge>}
                  </div>
                  <p className="text-xs text-ink-secondary">
                    IP: {sess.ip_address || "Không rõ"} · Đăng nhập lúc{" "}
                    {new Date(sess.created_at).toLocaleString("vi-VN")}
                  </p>
                </div>
                {!sess.is_current && (
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={() => void handleRevoke(sess.id)}
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                    Thu hồi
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
