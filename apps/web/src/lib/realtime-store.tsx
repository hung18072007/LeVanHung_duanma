"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";

import { apiFetch } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-store";
import type { ConversationItem, NotificationItem, NotificationsListResponse } from "@/lib/messaging-api";
import { wsClient, type WsConnectionStatus } from "@/lib/ws-client";

interface RealtimeContextValue {
  wsStatus: WsConnectionStatus;
  unreadNotifications: number;
  unreadMessages: number;
  recentNotifications: NotificationItem[];
  refreshBadges: () => Promise<void>;
  markNotificationRead: (id: string) => Promise<void>;
  markAllNotificationsRead: () => Promise<void>;
}

const RealtimeContext = createContext<RealtimeContextValue | null>(null);

export function RealtimeProvider({ children }: { children: React.ReactNode }) {
  const { user } = useAuth();
  const [wsStatus, setWsStatus] = useState<WsConnectionStatus>("disconnected");
  const [unreadNotifications, setUnreadNotifications] = useState(0);
  const [unreadMessages, setUnreadMessages] = useState(0);
  const [recentNotifications, setRecentNotifications] = useState<NotificationItem[]>([]);

  const refreshBadges = useCallback(async () => {
    if (!user) {
      setUnreadNotifications(0);
      setUnreadMessages(0);
      setRecentNotifications([]);
      return;
    }
    const [notifRes, convRes] = await Promise.all([
      apiFetch<NotificationsListResponse>("/notifications?limit=8"),
      apiFetch<ConversationItem[]>("/conversations"),
    ]);
    if (notifRes.success && notifRes.data) {
      setUnreadNotifications(notifRes.data.unread_count);
      setRecentNotifications(notifRes.data.items);
    }
    if (convRes.success && convRes.data) {
      const totalUnread = convRes.data.reduce((sum, c) => sum + (c.unread_count || 0), 0);
      setUnreadMessages(totalUnread);
    }
  }, [user]);

  useEffect(() => {
    if (!user) {
      wsClient.disconnect();
      setUnreadNotifications(0);
      setUnreadMessages(0);
      setRecentNotifications([]);
      return;
    }

    void refreshBadges();
    void wsClient.connect();

    const unsubStatus = wsClient.subscribeStatus((status) => {
      setWsStatus(status);
      if (status === "connected") {
        void refreshBadges();
      }
    });

    const unsubEvents = wsClient.subscribe((ev) => {
      if (ev.event_type === "notification:new" || ev.event_type === "notification.new") {
        const incoming = ev.payload as unknown as NotificationItem;
        setUnreadNotifications((n) => n + 1);
        if (incoming?.id) {
          setRecentNotifications((prev) => [
            incoming,
            ...prev.filter((x) => x.id !== incoming.id),
          ].slice(0, 8));
        }
      } else if (ev.event_type === "notification:sync") {
        const nextCount = ev.payload?.unread_count;
        if (typeof nextCount === "number") {
          setUnreadNotifications(nextCount);
        } else {
          void refreshBadges();
        }
        if (ev.payload?.mark_all) {
          setRecentNotifications((prev) => prev.map((x) => ({ ...x, is_read: true })));
        }
      } else if (ev.event_type === "message:new" || ev.event_type === "message.new") {
        const convId = String(ev.payload?.conversation_id || ev.conversation_id || "");
        const msgId = String(ev.payload?.id || "");
        const senderId = String(ev.payload?.sender_id || ev.sender_id || "");
        if (senderId && senderId !== user.id && convId && msgId) {
          void apiFetch(`/conversations/${convId}/delivered`, {
            method: "POST",
            body: JSON.stringify({ message_ids: [msgId], device_id: "vyro-web" }),
          });
          void refreshBadges();
        }
      } else if (
        ev.event_type === "message:read" ||
        ev.event_type === "message.read_receipt" ||
        ev.event_type === "conversation:created" ||
        ev.event_type === "conversation:member_removed"
      ) {
        void refreshBadges();
      }
    });

    return () => {
      unsubStatus();
      unsubEvents();
    };
  }, [refreshBadges, user]);

  const markNotificationRead = useCallback(async (id: string) => {
    const res = await apiFetch<{ unread_count: number }>(`/notifications/${id}/read`, {
      method: "POST",
    });
    if (res.success && res.data) {
      setUnreadNotifications(res.data.unread_count);
    } else {
      setUnreadNotifications((n) => Math.max(0, n - 1));
    }
    setRecentNotifications((prev) => prev.map((x) => (x.id === id ? { ...x, is_read: true } : x)));
  }, []);

  const markAllNotificationsRead = useCallback(async () => {
    const res = await apiFetch<{ unread_count: number }>("/notifications/read-all", {
      method: "POST",
    });
    if (res.success && res.data) {
      setUnreadNotifications(res.data.unread_count);
      setRecentNotifications((prev) => prev.map((x) => ({ ...x, is_read: true })));
    }
  }, []);

  const value = useMemo<RealtimeContextValue>(
    () => ({
      wsStatus,
      unreadNotifications,
      unreadMessages,
      recentNotifications,
      refreshBadges,
      markNotificationRead,
      markAllNotificationsRead,
    }),
    [
      markAllNotificationsRead,
      markNotificationRead,
      recentNotifications,
      refreshBadges,
      unreadMessages,
      unreadNotifications,
      wsStatus,
    ]
  );

  return <RealtimeContext.Provider value={value}>{children}</RealtimeContext.Provider>;
}

export function useRealtime(): RealtimeContextValue {
  const ctx = useContext(RealtimeContext);
  if (!ctx) {
    return {
      wsStatus: "disconnected",
      unreadNotifications: 0,
      unreadMessages: 0,
      recentNotifications: [],
      refreshBadges: async () => {},
      markNotificationRead: async () => {},
      markAllNotificationsRead: async () => {},
    };
  }
  return ctx;
}
