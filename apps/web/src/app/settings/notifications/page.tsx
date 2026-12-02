"use client";

import { Bell, BellRing, Smartphone, Trash2 } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { LoadingState } from "@/components/feedback/States";
import { SettingsNav } from "@/components/settings/SettingsNav";
import { AppShell } from "@/components/shell/AppShell";
import { Button } from "@/components/ui/Button";
import { useToast } from "@/components/ui/Toast";
import { apiFetch } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-store";
import type { NotificationPreferences, PushSubscriptionItem } from "@/lib/messaging-api";
import {
  isWebPushSupported,
  subscribeBrowserWebPush,
  unsubscribeBrowserWebPush,
} from "@/lib/push-client";

const TYPE_LABELS: [string, string][] = [
  ["NEW_MESSAGE", "Tin nhắn mới"],
  ["COMMENT_MENTION", "Được nhắc tên (@username) trong bình luận"],
  ["FOLLOW", "Người theo dõi mới"],
  ["POST_LIKE", "Lượt thích bài viết"],
  ["COMMENT", "Bình luận bài viết"],
  ["REPLY", "Phản hồi bình luận"],
  ["POST_SHARE", "Chia sẻ bài viết"],
  ["GROUP_INVITE", "Lời mời vào nhóm chat"],
  ["AI_AGENT_APPROVAL", "AI Agent yêu cầu phê duyệt"],
  ["AI_AGENT_RESULT", "Kết quả tác vụ AI Agent"],
  ["ACCOUNT_SECURITY", "Cảnh báo bảo mật tài khoản"],
  ["SYSTEM", "Thông báo hệ thống"],
];

export default function NotificationSettingsPage() {
  const { user, loading: authLoading } = useAuth();
  const { pushToast } = useToast();
  const [prefs, setPrefs] = useState<NotificationPreferences | null>(null);
  const [subs, setSubs] = useState<PushSubscriptionItem[]>([]);
  const [pushSupported, setPushSupported] = useState(false);
  const [busyPush, setBusyPush] = useState(false);

  const loadData = useCallback(async () => {
    const [pRes, sRes] = await Promise.all([
      apiFetch<NotificationPreferences>("/notification-preferences"),
      apiFetch<PushSubscriptionItem[]>("/notifications/push/subscriptions"),
    ]);
    if (pRes.success && pRes.data) setPrefs(pRes.data);
    if (sRes.success && sRes.data) setSubs(sRes.data);
  }, []);

  useEffect(() => {
    setPushSupported(isWebPushSupported());
    if (user) void loadData();
  }, [loadData, user]);

  const patchPrefs = async (patch: Record<string, unknown>) => {
    const res = await apiFetch<NotificationPreferences>("/notification-preferences", {
      method: "PATCH",
      body: JSON.stringify(patch),
    });
    if (!res.success || !res.data) {
      pushToast(res.error?.message || "Không thể lưu cài đặt thông báo.", "error");
      return;
    }
    setPrefs(res.data);
    pushToast("Đã cập nhật cài đặt thông báo.", "success");
  };

  if (authLoading) {
    return (
      <AppShell activeNav="settings">
        <div className="mx-auto max-w-2xl px-4 py-8">
          <LoadingState label="Đang tải cài đặt thông báo..." />
        </div>
      </AppShell>
    );
  }

  if (!user) {
    return (
      <AppShell activeNav="settings">
        <div className="mx-auto max-w-md p-8 text-center">
          <Link href="/login">
            <Button>Đăng nhập</Button>
          </Link>
        </div>
      </AppShell>
    );
  }

  return (
    <AppShell activeNav="settings">
      <div className="mx-auto max-w-2xl px-4 py-6 space-y-6">
        <h1 className="font-display text-2xl font-bold flex items-center gap-2">
          <Bell className="h-6 w-6 text-brand-pulse" />
          Cài đặt Thông báo &amp; Web Push
        </h1>

        <SettingsNav activeTab="notifications" />

        {prefs && (
          <>
            <div className="rounded-3xl border vyro-border bg-surface p-5 space-y-4">
              <label className="flex items-center justify-between cursor-pointer">
                <div>
                  <p className="text-sm font-medium">Thông báo trong ứng dụng (Realtime)</p>
                  <p className="text-xs text-ink-secondary">
                    Nhận badge chuông và thông báo tức thời khi đang mở VYRO.
                  </p>
                </div>
                <input
                  type="checkbox"
                  checked={prefs.in_app_enabled}
                  onChange={(e) => void patchPrefs({ in_app_enabled: e.target.checked })}
                  className="h-5 w-5 accent-brand-indigo"
                />
              </label>

              <label className="flex items-center justify-between cursor-pointer border-t vyro-border pt-4">
                <div>
                  <p className="text-sm font-medium">Cho phép Web Push Notifications</p>
                  <p className="text-xs text-ink-secondary">
                    Gửi thông báo đẩy qua trình duyệt PWA tới các thiết bị đã đăng ký.
                  </p>
                </div>
                <input
                  type="checkbox"
                  checked={prefs.web_push_enabled}
                  onChange={(e) => void patchPrefs({ web_push_enabled: e.target.checked })}
                  className="h-5 w-5 accent-brand-indigo"
                />
              </label>

              <div className="flex flex-wrap items-center justify-between gap-2 border-t vyro-border pt-4">
                <div>
                  <p className="text-sm font-medium">Tạm tắt toàn bộ thông báo</p>
                  <p className="text-xs text-ink-secondary">
                    {prefs.mute_all_until && new Date(prefs.mute_all_until).getTime() > Date.now()
                      ? `Đang tắt đến ${new Date(prefs.mute_all_until).toLocaleString("vi-VN")}`
                      : "Đang bật bình thường"}
                  </p>
                </div>
                <div className="flex gap-2">
                  <Button
                    size="sm"
                    variant="secondary"
                    onClick={() => void patchPrefs({ mute_minutes: 60 })}
                  >
                    Tắt 1 giờ
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() => void patchPrefs({ mute_minutes: 0 })}
                  >
                    Bật lại
                  </Button>
                </div>
              </div>
            </div>

            <div className="rounded-3xl border vyro-border bg-surface p-5 space-y-3">
              <h2 className="font-display text-sm font-semibold">Loại thông báo muốn nhận</h2>
              <div className="divide-y divide-white/5">
                {TYPE_LABELS.map(([key, label]) => (
                  <label
                    key={key}
                    className="flex items-center justify-between py-2.5 text-sm cursor-pointer"
                  >
                    <span>{label}</span>
                    <input
                      type="checkbox"
                      checked={prefs.type_settings[key] ?? true}
                      onChange={(e) =>
                        void patchPrefs({ type_settings: { [key]: e.target.checked } })
                      }
                      className="h-4 w-4 accent-brand-indigo"
                    />
                  </label>
                ))}
              </div>
            </div>
          </>
        )}

        <div className="rounded-3xl border vyro-border bg-surface p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="font-display text-sm font-semibold flex items-center gap-2">
                <BellRing className="h-4 w-4 text-brand-pulse" />
                Thiết bị nhận Web Push ({subs.length})
              </h2>
              <p className="text-xs text-ink-secondary">
                {pushSupported
                  ? "Trình duyệt hỗ trợ Push API & Service Worker."
                  : "Trình duyệt hiện tại không hỗ trợ Web Push; ứng dụng vẫn đồng bộ realtime qua WebSocket."}
              </p>
            </div>
            {pushSupported && (
              <div className="flex gap-2">
                <Button
                  size="sm"
                  loading={busyPush}
                  onClick={async () => {
                    setBusyPush(true);
                    const outcome = await subscribeBrowserWebPush();
                    pushToast(outcome.message, outcome.subscribed ? "success" : "info");
                    await loadData();
                    setBusyPush(false);
                  }}
                >
                  Đăng ký thiết bị này
                </Button>
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={async () => {
                    const removed = await unsubscribeBrowserWebPush();
                    pushToast(
                      removed ? "Đã hủy đăng ký push trên thiết bị này." : "Thiết bị chưa đăng ký.",
                      "info"
                    );
                    await loadData();
                  }}
                >
                  Hủy đăng ký
                </Button>
              </div>
            )}
          </div>

          {subs.length > 0 && (
            <div className="space-y-2">
              {subs.map((s) => (
                <div
                  key={s.id}
                  className="flex items-center justify-between gap-2 rounded-2xl border vyro-border bg-elevated/40 px-3 py-2 text-xs"
                >
                  <div className="min-w-0 flex items-center gap-2">
                    <Smartphone className="h-4 w-4 shrink-0 text-brand-pulse" />
                    <div className="min-w-0">
                      <p className="font-semibold truncate">{s.device_label || "Trình duyệt Web"}</p>
                      <p className="text-[11px] text-ink-secondary truncate">{s.endpoint}</p>
                    </div>
                  </div>
                  <button
                    type="button"
                    aria-label="Thu hồi thiết bị push"
                    onClick={async () => {
                      await apiFetch("/notifications/push/unsubscribe", {
                        method: "DELETE",
                        body: JSON.stringify({ endpoint: s.endpoint }),
                      });
                      await loadData();
                    }}
                    className="rounded-lg p-1.5 text-red-400 hover:bg-red-500/10"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </AppShell>
  );
}
