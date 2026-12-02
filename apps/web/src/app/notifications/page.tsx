"use client";

import { Bell, BellRing, CheckCheck, Settings, Trash2 } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { AppShell } from "@/components/shell/AppShell";
import { Button } from "@/components/ui/Button";
import { Skeleton } from "@/components/ui/Skeleton";
import { useToast } from "@/components/ui/Toast";
import { apiFetch } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-store";
import {
  parseUtcDate,
  type NotificationItem,
  type NotificationsListResponse,
} from "@/lib/messaging-api";
import { isWebPushSupported, subscribeBrowserWebPush } from "@/lib/push-client";
import { useRealtime } from "@/lib/realtime-store";
import { wsClient } from "@/lib/ws-client";

const FILTERS = [
  ["ALL", "Tất cả"],
  ["NEW_MESSAGE", "Tin nhắn"],
  ["COMMENT_MENTION", "Nhắc tên"],
  ["POST_LIKE", "Thích"],
  ["COMMENT", "Bình luận"],
  ["REPLY", "Trả lời"],
  ["POST_SHARE", "Chia sẻ"],
  ["FOLLOW", "Theo dõi"],
  ["GROUP_INVITE", "Nhóm chat"],
  ["AI_AGENT_RESULT", "AI Agent"],
  ["ACCOUNT_SECURITY", "Bảo mật"],
] as const;

function resolveNotificationTarget(n: NotificationItem): string {
  if (n.notif_type === "NEW_MESSAGE" || n.entity_type === "conversation") {
    return n.entity_id ? `/messages?conversationId=${n.entity_id}` : "/messages";
  }
  if (n.entity_type === "post" && n.entity_id) {
    return `/post/${n.entity_id}`;
  }
  if (n.entity_type === "ai_task" || n.notif_type.startsWith("AI_AGENT")) {
    return n.entity_id ? `/ai/agents?taskId=${n.entity_id}` : "/ai/agents";
  }
  if (n.notif_type === "ACCOUNT_SECURITY") {
    return "/settings/security";
  }
  if (n.actor?.username) {
    return `/u/${n.actor.username}`;
  }
  return "/feed";
}

export default function NotificationsPage() {
  const { user, loading: authLoading } = useAuth();
  const { refreshBadges } = useRealtime();
  const { pushToast } = useToast();
  const [filter, setFilter] = useState<string>("ALL");
  const [items, setItems] = useState<NotificationItem[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [nextCursor, setNextCursor] = useState<string | null>(null);
  const [hasMore, setHasMore] = useState(false);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [pushSupported, setPushSupported] = useState(false);

  useEffect(() => {
    setPushSupported(isWebPushSupported());
  }, []);

  const loadNotifications = useCallback(async () => {
    setLoading(true);
    const res = await apiFetch<NotificationsListResponse>(
      `/notifications?notif_type=${encodeURIComponent(filter)}&limit=30`
    );
    if (res.success && res.data) {
      setItems(res.data.items);
      setUnreadCount(res.data.unread_count);
      setNextCursor(res.data.next_cursor ?? null);
      setHasMore(Boolean(res.data.has_more));
    }
    setLoading(false);
  }, [filter]);

  const loadMore = async () => {
    if (!nextCursor || loadingMore) return;
    setLoadingMore(true);
    const res = await apiFetch<NotificationsListResponse>(
      `/notifications?notif_type=${encodeURIComponent(filter)}&cursor=${nextCursor}&limit=30`
    );
    if (res.success && res.data) {
      setItems((prev) => {
        const seen = new Set(prev.map((x) => x.id));
        return [...prev, ...res.data!.items.filter((x) => !seen.has(x.id))];
      });
      setNextCursor(res.data.next_cursor ?? null);
      setHasMore(Boolean(res.data.has_more));
    }
    setLoadingMore(false);
  };

  useEffect(() => {
    if (!user) return;
    void loadNotifications();
    const unsub = wsClient.subscribe((ev) => {
      if (
        ev.event_type === "notification:new" ||
        ev.event_type === "notification.new" ||
        ev.event_type === "notification:sync"
      ) {
        void loadNotifications();
      }
    });
    return () => unsub();
  }, [loadNotifications, user]);

  const markAllRead = async () => {
    const res = await apiFetch<{ unread_count: number }>("/notifications/read-all", {
      method: "POST",
    });
    if (res.success && res.data) {
      setUnreadCount(res.data.unread_count);
      setItems((prev) => prev.map((n) => ({ ...n, is_read: true })));
      void refreshBadges();
    }
  };

  const deleteItem = async (id: string) => {
    const res = await apiFetch<{ unread_count: number }>(`/notifications/${id}`, {
      method: "DELETE",
    });
    if (!res.success) {
      pushToast(res.error?.message || "Không thể xóa thông báo.", "error");
      return;
    }
    setItems((prev) => prev.filter((x) => x.id !== id));
    if (res.data) setUnreadCount(res.data.unread_count);
    void refreshBadges();
  };

  const handleEnablePush = async () => {
    const res = await subscribeBrowserWebPush();
    pushToast(res.message, res.subscribed ? "success" : "info");
  };

  if (!authLoading && !user) {
    return (
      <AppShell activeNav="notifications">
        <div className="mx-auto max-w-md p-8 text-center space-y-4">
          <p className="font-display text-lg font-semibold">Đăng nhập để xem Thông báo</p>
          <Link href="/login" className="inline-block">
            <Button>Đăng nhập</Button>
          </Link>
        </div>
      </AppShell>
    );
  }

  return (
    <AppShell activeNav="notifications">
      <div className="mx-auto max-w-2xl px-4 py-6 space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h1 className="font-display text-2xl font-bold flex items-center gap-2">
            <Bell className="h-6 w-6 text-brand-pulse" />
            Thông báo {unreadCount > 0 && `(${unreadCount})`}
          </h1>
          <div className="flex items-center gap-2">
            <Button
              variant="secondary"
              size="sm"
              onClick={() => void markAllRead()}
              disabled={unreadCount === 0}
            >
              <CheckCheck className="h-4 w-4" /> Đánh dấu tất cả đã đọc
            </Button>
            <Link href="/settings/notifications">
              <Button variant="ghost" size="sm" aria-label="Cài đặt thông báo">
                <Settings className="h-4 w-4" />
              </Button>
            </Link>
          </div>
        </div>

        {pushSupported && (
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border vyro-border bg-surface px-4 py-3">
            <div className="min-w-0">
              <p className="text-xs font-semibold flex items-center gap-1.5">
                <BellRing className="h-4 w-4 text-brand-pulse" />
                Thông báo đẩy trình duyệt (PWA Web Push)
              </p>
              <p className="text-[11px] text-ink-secondary">
                Nhận thông báo khi không mở tab VYRO (nội dung tin nhắn được bảo vệ mặc định).
              </p>
            </div>
            <Button size="sm" variant="secondary" onClick={() => void handleEnablePush()}>
              Bật Push
            </Button>
          </div>
        )}

        <div className="flex flex-wrap items-center gap-2">
          {FILTERS.map(([id, label]) => (
            <button
              key={id}
              type="button"
              onClick={() => setFilter(id)}
              className={`shrink-0 rounded-full border vyro-border px-3.5 py-1.5 text-xs font-medium transition-colors ${
                filter === id ? "bg-brand-indigo text-white" : "bg-surface text-ink-secondary"
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        {loading ? (
          <div className="space-y-3">
            {[1, 2, 3, 4].map((i) => (
              <Skeleton key={i} className="h-16 rounded-2xl" />
            ))}
          </div>
        ) : items.length === 0 ? (
          <div className="rounded-3xl border vyro-border bg-surface p-10 text-center text-sm text-ink-secondary">
            Mọi thứ đều yên tĩnh — Chưa có thông báo trong mục này.
          </div>
        ) : (
          <div className="space-y-2.5">
            {items.map((n) => {
              const targetHref = resolveNotificationTarget(n);
              return (
                <div
                  key={n.id}
                  className={`flex items-center justify-between gap-3 rounded-2xl border vyro-border p-4 transition-colors ${
                    n.is_read ? "bg-surface" : "bg-brand-indigo/10 border-brand-indigo/40"
                  }`}
                >
                  <Link
                    href={targetHref}
                    onClick={() => {
                      if (!n.is_read) {
                        void apiFetch(`/notifications/${n.id}/read`, { method: "POST" }).then(() =>
                          refreshBadges()
                        );
                      }
                    }}
                    className="min-w-0 flex-1"
                  >
                    <p className="text-sm">
                      {n.actor && (
                        <strong className="font-semibold text-ink-primary">
                          @{n.actor.username}{" "}
                        </strong>
                      )}
                      <span className="text-ink-secondary">
                        {n.payload_json?.text || n.notif_type}
                      </span>
                    </p>
                    <p className="mt-1 text-[11px] font-mono text-ink-secondary">
                      {n.category} · {parseUtcDate(n.created_at).toLocaleString("vi-VN")}
                    </p>
                  </Link>
                  <div className="flex items-center gap-2 shrink-0">
                    {!n.is_read && (
                      <span
                        title="Chưa đọc"
                        className="h-2.5 w-2.5 rounded-full bg-brand-pulse shrink-0"
                      />
                    )}
                    <button
                      type="button"
                      aria-label="Xóa thông báo"
                      onClick={() => void deleteItem(n.id)}
                      className="rounded-lg p-1.5 text-ink-secondary hover:bg-red-500/10 hover:text-red-400"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>
                </div>
              );
            })}

            {hasMore && (
              <div className="pt-2 text-center">
                <Button variant="secondary" size="sm" loading={loadingMore} onClick={() => void loadMore()}>
                  Tải thêm thông báo
                </Button>
              </div>
            )}
          </div>
        )}
      </div>
    </AppShell>
  );
}
