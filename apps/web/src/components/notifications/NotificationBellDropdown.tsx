"use client";

import { Bell, CheckCheck, Settings } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";

import { parseUtcDate, type NotificationItem } from "@/lib/messaging-api";
import { useRealtime } from "@/lib/realtime-store";
import { cn } from "@/lib/utils";

function resolveNotificationHref(n: NotificationItem): string {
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
  return "/notifications";
}

export function NotificationBellDropdown({
  align = "left",
}: {
  align?: "left" | "right";
}) {
  const { unreadNotifications, recentNotifications, markNotificationRead, markAllNotificationsRead } =
    useRealtime();
  const [open, setOpen] = useState(false);
  const [pos, setPos] = useState<{ top: number; left: number }>({ top: 56, left: 16 });
  const rootRef = useRef<HTMLDivElement | null>(null);
  const btnRef = useRef<HTMLButtonElement | null>(null);
  const popoverRef = useRef<HTMLDivElement | null>(null);

  const toggleOpen = () => {
    if (!open && btnRef.current && typeof window !== "undefined") {
      const rect = btnRef.current.getBoundingClientRect();
      const panelWidth = Math.min(360, window.innerWidth - 24);
      const rawLeft = align === "right" ? rect.right - panelWidth : rect.left;
      const clampedLeft = Math.max(12, Math.min(rawLeft, window.innerWidth - panelWidth - 12));
      setPos({ top: rect.bottom + 8, left: clampedLeft });
    }
    setOpen((v) => !v);
  };

  useEffect(() => {
    if (!open) return;
    const onDocClick = (ev: MouseEvent) => {
      const target = ev.target as Node;
      if (
        (!rootRef.current || !rootRef.current.contains(target)) &&
        (!popoverRef.current || !popoverRef.current.contains(target))
      ) {
        setOpen(false);
      }
    };
    const onKeyDown = (ev: KeyboardEvent) => {
      if (ev.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", onDocClick);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onDocClick);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  return (
    <div className="relative" ref={rootRef}>
      <button
        ref={btnRef}
        type="button"
        onClick={toggleOpen}
        aria-label="Mở thông báo"
        aria-expanded={open}
        className="relative inline-flex h-9 w-9 items-center justify-center rounded-xl border vyro-border bg-elevated text-ink-secondary hover:text-ink-primary transition-colors"
      >
        <Bell className="h-4 w-4" />
        {unreadNotifications > 0 && (
          <span
            aria-label={`${unreadNotifications} thông báo chưa đọc`}
            className="absolute -top-1 -right-1 flex min-w-[18px] h-[18px] items-center justify-center rounded-full bg-brand-coral px-1 font-mono text-[10px] font-bold text-white"
          >
            {unreadNotifications > 99 ? "99+" : unreadNotifications}
          </span>
        )}
      </button>

      {open &&
        typeof document !== "undefined" &&
        createPortal(
          <div
            ref={popoverRef}
            role="dialog"
            aria-label="Thông báo gần đây"
            style={{ top: pos.top, left: pos.left }}
            className="fixed z-[90] w-[min(360px,calc(100vw-24px))] rounded-2xl border vyro-border bg-surface shadow-2xl overflow-hidden"
          >
            <div className="flex items-center justify-between border-b vyro-border px-4 py-3">
              <span className="font-display text-sm font-semibold">
                Thông báo {unreadNotifications > 0 ? `(${unreadNotifications})` : ""}
              </span>
              <div className="flex items-center gap-2">
                {unreadNotifications > 0 && (
                  <button
                    type="button"
                    onClick={() => void markAllNotificationsRead()}
                    className="inline-flex items-center gap-1 text-[11px] font-medium text-brand-pulse hover:underline"
                  >
                    <CheckCheck className="h-3.5 w-3.5" /> Đọc tất cả
                  </button>
                )}
                <Link
                  href="/settings/notifications"
                  onClick={() => setOpen(false)}
                  aria-label="Cài đặt thông báo"
                  className="rounded-lg p-1 text-ink-secondary hover:bg-white/10"
                >
                  <Settings className="h-3.5 w-3.5" />
                </Link>
              </div>
            </div>

            <div className="max-h-80 overflow-y-auto divide-y divide-white/5">
              {recentNotifications.length === 0 ? (
                <div className="p-6 text-center text-xs text-ink-secondary">
                  Chưa có thông báo mới.
                </div>
              ) : (
                recentNotifications.map((n) => (
                  <Link
                    key={n.id}
                    href={resolveNotificationHref(n)}
                    onClick={() => {
                      if (!n.is_read) void markNotificationRead(n.id);
                      setOpen(false);
                    }}
                    className={cn(
                      "block px-4 py-3 text-xs transition-colors hover:bg-white/5",
                      !n.is_read && "bg-brand-indigo/10"
                    )}
                  >
                    <p className="text-ink-primary leading-snug break-words">
                      {n.actor && (
                        <strong className="font-semibold">@{n.actor.username} </strong>
                      )}
                      <span className="text-ink-secondary">
                        {n.payload_json?.text || n.notif_type}
                      </span>
                    </p>
                    <p className="mt-1 text-[10px] font-mono text-ink-secondary">
                      {parseUtcDate(n.created_at).toLocaleString("vi-VN")}
                    </p>
                  </Link>
                ))
              )}
            </div>

            <div className="border-t vyro-border p-2 text-center">
              <Link
                href="/notifications"
                onClick={() => setOpen(false)}
                className="block rounded-xl py-1.5 text-xs font-medium text-brand-pulse hover:bg-white/5"
              >
                Xem tất cả thông báo
              </Link>
            </div>
          </div>,
          document.body
        )}
    </div>
  );
}
