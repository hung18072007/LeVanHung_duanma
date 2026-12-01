"use client";

import { Bell, CheckCheck } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { AppShell } from "@/components/shell/AppShell";
import { Button } from "@/components/ui/Button";
import { apiFetch } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-store";
import { wsClient } from "@/lib/ws-client";

interface NotificationItem {
  id: string;
  notif_type: string;
  entity_type?: string | null;
  entity_id?: string | null;
  payload_json: { text?: string };
  is_read: boolean;
  created_at: string;
  actor?: {
    id: string;
    username: string;
    display_name: string;
  } | null;
}

const FILTERS = [
  ["ALL", "Tất cả"],
  ["POST_LIKE", "Thích"],
  ["COMMENT", "Bình luận"],
  ["FOLLOW", "Theo dõi"],
] as const;

export default function NotificationsPage() {
  const { user, loading: authLoading } = useAuth();
  const [filter, setFilter] = useState<string>("ALL");
  const [items, setItems] = useState<NotificationItem[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [loading, setLoading] = useState(true);

  const loadNotifications = useCallback(async () => {
    setLoading(true);
    const res = await apiFetch<{ items: NotificationItem[]; unread_count: number }>(
      `/notifications?notif_type=${filter}&limit=40`
    );
    if (res.success && res.data) {
      setItems(res.data.items);
      setUnreadCount(res.data.unread_count);
    }
    setLoading(false);
  }, [filter]);

  useEffect(() => {
    if (!user) return;
    void loadNotifications();
    void wsClient.connect();
    const unsub = wsClient.subscribe((ev) => {
      if (ev.type === "notification.new") {
        void loadNotifications();
      }
    });
    return () => unsub();
  }, [loadNotifications, user]);

  const markAllRead = async () => {
    const res = await apiFetch<{ unread_count: number }>("/notifications/mark-read", {
      method: "POST",
      body: JSON.stringify({ mark_all: true }),
    });
    if (res.success && res.data) {
      setUnreadCount(res.data.unread_count);
      setItems((prev) => prev.map((n) => ({ ...n, is_read: true })));
    }
  };

  if (!authLoading && !user) {
    return (
      <AppShell activeNav="notifications">
        <div className="mx-auto max-w-md p-8 text-center">
          <Link href="/login">
            <Button>Đăng nhập để xem Thông báo</Button>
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
          <Button variant="secondary" size="sm" onClick={markAllRead} disabled={unreadCount === 0}>
            <CheckCheck className="h-4 w-4" /> Đánh dấu tất cả đã đọc
          </Button>
        </div>

        <div className="flex items-center gap-2 overflow-x-auto">
          {FILTERS.map(([id, label]) => (
            <button
              key={id}
              type="button"
              onClick={() => setFilter(id)}
              className={`rounded-full border vyro-border px-4 py-1.5 text-xs font-medium ${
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
              <div key={i} className="h-16 rounded-2xl bg-surface animate-pulse" />
            ))}
          </div>
        ) : items.length === 0 ? (
          <div className="rounded-3xl border vyro-border bg-surface p-10 text-center text-sm text-ink-secondary">
            Mọi thứ đều yên tĩnh — Chưa có thông báo mới.
          </div>
        ) : (
          <div className="space-y-2.5">
            {items.map((n) => {
              const targetHref =
                n.entity_type === "post" && n.entity_id
                  ? `/post/${n.entity_id}`
                  : n.actor
                  ? `/u/${n.actor.username}`
                  : "/feed";
              return (
                <Link
                  key={n.id}
                  href={targetHref}
                  onClick={() => {
                    if (!n.is_read) {
                      void apiFetch("/notifications/mark-read", {
                        method: "POST",
                        body: JSON.stringify({ notification_ids: [n.id] }),
                      });
                    }
                  }}
                  className={`flex items-center justify-between gap-3 rounded-2xl border vyro-border p-4 transition-colors ${
                    n.is_read ? "bg-surface" : "bg-brand-indigo/10 border-brand-indigo/40"
                  }`}
                >
                  <div className="min-w-0">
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
                    <p className="mt-1 font-mono text-[11px] text-ink-secondary">
                      {new Date(n.created_at).toLocaleString("vi-VN")}
                    </p>
                  </div>
                  {!n.is_read && <span className="h-2.5 w-2.5 shrink-0 rounded-full bg-brand-pulse" />}
                </Link>
              );
            })}
          </div>
        )}
      </div>
    </AppShell>
  );
}
