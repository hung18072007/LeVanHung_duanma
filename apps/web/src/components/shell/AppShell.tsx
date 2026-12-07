"use client";

import { motion } from "framer-motion";
import {
  BadgeDollarSign,
  Bell,
  Clapperboard,
  Compass,
  Flame,
  Home,
  MessageCircle,
  PanelRightOpen,
  Plus,
  Search,
  Settings,
  Sparkles,
  User,
} from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

import { ThemeToggle } from "@/components/common/ThemeToggle";
import { NotificationBellDropdown } from "@/components/notifications/NotificationBellDropdown";
import { Avatar } from "@/components/ui/Avatar";
import { Drawer } from "@/components/ui/Overlay";
import { Skeleton } from "@/components/ui/Skeleton";
import { apiFetch, type HashtagOut } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-store";
import { useRealtime } from "@/lib/realtime-store";
import { cn } from "@/lib/utils";

export interface AppShellProps {
  activeNav?:
    | "feed"
    | "explore"
    | "search"
    | "create"
    | "studio"
    | "creator"
    | "messages"
    | "notifications"
    | "profile"
    | "settings"
    | "ai";
  rightPanel?: React.ReactNode;
  hideRightPanel?: boolean;
  fullHeight?: boolean;
  children: React.ReactNode;
}

const DESKTOP_NAV = [
  { id: "feed", label: "Trang chủ", href: "/feed", icon: Home },
  { id: "explore", label: "Khám phá", href: "/explore", icon: Compass },
  { id: "search", label: "Tìm kiếm", href: "/search", icon: Search },
  { id: "studio", label: "Video Studio", href: "/studio/video-editor", icon: Clapperboard },
  { id: "ai", label: "AI Assistant", href: "/ai", icon: Sparkles },
  { id: "creator", label: "Creator Hub", href: "/creator", icon: BadgeDollarSign },
  { id: "messages", label: "Tin nhắn", href: "/messages", icon: MessageCircle },
  { id: "notifications", label: "Thông báo", href: "/notifications", icon: Bell },
  { id: "profile", label: "Hồ sơ", href: "/profile", icon: User },
  { id: "settings", label: "Cài đặt", href: "/settings", icon: Settings },
] as const;

function DefaultRightPanel() {
  const { user, loading: authLoading } = useAuth();
  const [trending, setTrending] = useState<HashtagOut[]>([]);

  useEffect(() => {
    void apiFetch<HashtagOut[]>("/hashtags/trending?limit=5").then((res) => {
      if (res.success && res.data) setTrending(res.data);
    });
  }, []);

  return (
    <div className="space-y-5">
      <div className="rounded-2xl border vyro-border bg-elevated/70 p-4">
        {authLoading ? (
          <Skeleton className="h-12 w-full rounded-xl" />
        ) : user ? (
          <div className="flex items-center gap-3">
            <Avatar name={user.display_name} src={user.avatar_url} online />
            <div className="min-w-0 flex-1">
              <p className="text-sm font-semibold truncate">{user.display_name}</p>
              <p className="text-xs text-ink-secondary truncate">@{user.username}</p>
            </div>
            <Link
              href="/profile"
              className="rounded-lg bg-brand-indigo/20 px-2.5 py-1 text-[11px] font-medium text-brand-indigo hover:bg-brand-indigo/30"
            >
              Hồ sơ
            </Link>
          </div>
        ) : (
          <div className="space-y-2.5">
            <p className="font-display text-sm font-semibold">Tham gia VYRO Ecosystem</p>
            <p className="text-xs text-ink-secondary">
              Đăng nhập để sáng tạo video, dùng AI Agents và kết nối cộng đồng.
            </p>
            <div className="flex gap-2">
              <Link
                href="/login"
                className="flex-1 rounded-xl bg-brand-indigo px-3 py-2 text-center text-xs font-medium text-white"
              >
                Đăng nhập
              </Link>
              <Link
                href="/register"
                className="flex-1 rounded-xl border vyro-border bg-surface px-3 py-2 text-center text-xs font-medium"
              >
                Đăng ký
              </Link>
            </div>
          </div>
        )}
      </div>

      <div className="rounded-2xl border vyro-border bg-elevated/50 p-4 space-y-3">
        <h3 className="font-display text-sm font-semibold flex items-center gap-2">
          <Flame className="h-4 w-4 text-brand-coral" />
          Hashtag thịnh hành
        </h3>
        {trending.length === 0 ? (
          <p className="text-xs text-ink-secondary">Chưa có xu hướng nổi bật.</p>
        ) : (
          <ul className="space-y-2">
            {trending.map((t) => (
              <li key={t.tag} className="flex items-center justify-between text-xs">
                <Link
                  href={`/explore/tags/${encodeURIComponent(t.tag)}`}
                  className="font-medium text-brand-pulse hover:underline"
                >
                  #{t.display_tag}
                </Link>
                <span className="font-mono text-ink-secondary">{t.posts_count} bài</span>
              </li>
            ))}
          </ul>
        )}
      </div>

      <div className="rounded-2xl border vyro-border bg-elevated/50 p-4 space-y-2.5 text-xs">
        <p className="font-display text-sm font-semibold">Lối tắt Sáng tạo</p>
        <div className="grid grid-cols-2 gap-2">
          <Link
            href="/camera"
            className="rounded-xl border vyro-border bg-surface px-3 py-2 text-center hover:border-brand-indigo/60"
          >
            Camera Studio
          </Link>
          <Link
            href="/ai/chat"
            className="rounded-xl border vyro-border bg-surface px-3 py-2 text-center hover:border-brand-pulse/60"
          >
            AI Chatbot
          </Link>
        </div>
      </div>
    </div>
  );
}

export function AppShell({
  activeNav = "feed",
  rightPanel,
  hideRightPanel = false,
  fullHeight = false,
  children,
}: AppShellProps) {
  const [tabletDrawerOpen, setTabletDrawerOpen] = useState(false);
  const { unreadMessages, unreadNotifications } = useRealtime();
  const { user } = useAuth();
  const resolvedRightPanel = rightPanel ?? <DefaultRightPanel />;

  return (
    <div className="min-h-dvh bg-canvas text-ink-primary flex flex-col md:flex-row">
      {/* Tablet Rail (72px) & Desktop Left Sidebar (240px) */}
      <aside className="hidden md:flex md:w-[72px] lg:w-60 shrink-0 flex-col justify-between border-r vyro-border vyro-glass px-3 py-4 sticky top-0 h-dvh overflow-y-auto overflow-x-hidden">
        <div className="flex flex-col gap-4">
          <div className="flex items-center justify-between px-1.5">
            <Link href="/" className="flex items-center gap-2.5">
              <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-brand-indigo to-brand-pulse font-display font-bold text-[#09090F]">
                V
              </span>
              <span className="hidden lg:inline font-display text-xl font-bold tracking-tight">
                VYRO
              </span>
            </Link>
            <div className="hidden lg:flex items-center gap-1.5">
              {user && <NotificationBellDropdown align="left" />}
              <ThemeToggle />
            </div>
          </div>

          <nav className="flex flex-col gap-1" aria-label="Điều hướng chính">
            {DESKTOP_NAV.map((item) => {
              const Icon = item.icon;
              const isActive = activeNav === item.id;
              const badgeCount =
                item.id === "messages"
                  ? unreadMessages
                  : item.id === "notifications"
                  ? unreadNotifications
                  : 0;
              return (
                <Link
                  key={item.id}
                  href={item.href}
                  aria-label={item.label}
                  className={cn(
                    "relative flex items-center justify-center lg:justify-between gap-3 rounded-xl px-3 py-2 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-indigo/70",
                    isActive
                      ? "text-ink-primary"
                      : "text-ink-secondary hover:bg-white/5 hover:text-ink-primary"
                  )}
                >
                  {isActive && (
                    <motion.span
                      layoutId="desktop-nav-active"
                      transition={{ type: "spring", stiffness: 420, damping: 34 }}
                      className="absolute inset-0 rounded-xl bg-gradient-to-r from-brand-indigo/20 via-brand-indigo/12 to-brand-pulse/15 border border-brand-indigo/30 shadow-sm shadow-brand-indigo/15"
                    />
                  )}
                  <span className="relative z-10 flex items-center gap-3 min-w-0">
                    <Icon
                      className={cn("h-[18px] w-[18px] shrink-0 transition-transform", isActive && "text-brand-pulse scale-110")}
                    />
                    <span className="hidden lg:inline truncate">{item.label}</span>
                  </span>
                  {badgeCount > 0 && (
                    <span className="relative z-10 hidden lg:inline-flex min-w-[20px] h-5 items-center justify-center rounded-full bg-brand-coral px-1.5 font-mono text-[10px] font-bold text-white">
                      {badgeCount > 99 ? "99+" : badgeCount}
                    </span>
                  )}
                </Link>
              );
            })}
          </nav>

          <Link
            href="/create"
            className="flex items-center justify-center lg:justify-start gap-3 rounded-xl bg-gradient-to-r from-brand-indigo to-brand-coral px-3 py-2.5 text-sm font-semibold text-white shadow-lg shadow-brand-indigo/20 hover:opacity-95 transition-opacity"
          >
            <Plus className="h-5 w-5 shrink-0" />
            <span className="hidden lg:inline">Tạo nội dung</span>
          </Link>

          <button
            type="button"
            onClick={() => setTabletDrawerOpen(true)}
            aria-label="Mở bảng thông tin phụ"
            className="xl:hidden flex items-center justify-center lg:justify-start gap-2 rounded-xl border vyro-border bg-elevated/60 px-3 py-2 text-xs text-ink-secondary hover:text-ink-primary"
          >
            <PanelRightOpen className="h-4 w-4 shrink-0 text-brand-pulse" />
            <span className="hidden lg:inline">Khám phá nhanh</span>
          </button>

          <div className="lg:hidden flex flex-col items-center gap-2 pt-1">
            {user && <NotificationBellDropdown align="left" />}
            <ThemeToggle compact />
          </div>
        </div>

        <div className="hidden lg:block pt-2 text-[11px] font-mono text-ink-secondary px-2">
          VYRO Studio PWA
        </div>
      </aside>

      {/* Mobile Compact Top Header */}
      <header className="md:hidden sticky top-0 z-30 flex items-center justify-between border-b vyro-border vyro-glass px-4 py-2.5">
        <Link href="/" className="flex items-center gap-2">
          <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-gradient-to-br from-brand-indigo to-brand-pulse font-display font-bold text-[#09090F]">
            V
          </span>
          <span className="font-display text-base font-bold">VYRO</span>
        </Link>
        <div className="flex items-center gap-2">
          <Link
            href="/search"
            aria-label="Tìm kiếm"
            className="rounded-xl border vyro-border bg-elevated p-2 text-ink-secondary"
          >
            <Search className="h-4 w-4" />
          </Link>
          {user ? (
            <NotificationBellDropdown align="right" />
          ) : (
            <Link
              href="/notifications"
              aria-label="Thông báo"
              className="rounded-xl border vyro-border bg-elevated p-2 text-ink-secondary"
            >
              <Bell className="h-4 w-4" />
            </Link>
          )}
          <ThemeToggle compact />
        </div>
      </header>

      {/* Main Content Stage */}
      <motion.main
        initial={{ opacity: 0, y: 6 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.22 }}
        className={cn(
          "min-w-0 w-full",
          fullHeight
            ? "h-[calc(100dvh-7.5rem)] md:h-dvh md:flex-1 overflow-hidden"
            : "flex-1 pb-24 md:pb-6"
        )}
      >
        {children}
      </motion.main>

      {/* Desktop Right Panel (320px) */}
      {!hideRightPanel && (
        <aside className="hidden xl:block w-80 shrink-0 border-l vyro-border bg-surface/60 p-5 sticky top-0 h-dvh overflow-y-auto">
          {resolvedRightPanel}
        </aside>
      )}

      {/* Tablet & Mobile Right Insights Drawer */}
      <Drawer
        open={tabletDrawerOpen}
        onClose={() => setTabletDrawerOpen(false)}
        title="Bảng thông tin VYRO"
      >
        {resolvedRightPanel}
      </Drawer>

      {/* Mobile Bottom Tab Bar (Thumb-zone 5 nút) */}
      <nav
        aria-label="Điều hướng di động"
        className="md:hidden fixed bottom-0 inset-x-0 z-40 border-t vyro-border vyro-glass px-3 pt-2 safe-bottom flex items-center justify-around"
      >
        <Link
          href="/feed"
          className={cn(
            "flex flex-col items-center gap-0.5 text-[11px]",
            activeNav === "feed" ? "text-brand-pulse" : "text-ink-secondary"
          )}
        >
          <Home className="h-5 w-5" />
          <span>Trang chủ</span>
        </Link>
        <Link
          href="/explore"
          className={cn(
            "flex flex-col items-center gap-0.5 text-[11px]",
            activeNav === "explore" ? "text-brand-pulse" : "text-ink-secondary"
          )}
        >
          <Compass className="h-5 w-5" />
          <span>Khám phá</span>
        </Link>
        <Link
          href="/create"
          aria-label="Tạo nội dung mới"
          className="flex h-11 w-14 items-center justify-center rounded-2xl bg-gradient-to-r from-brand-indigo via-brand-coral to-brand-pulse text-white shadow-lg shadow-brand-indigo/30"
        >
          <Plus className="h-6 w-6" />
        </Link>
        <Link
          href="/messages"
          className={cn(
            "relative flex flex-col items-center gap-0.5 text-[11px]",
            activeNav === "messages" ? "text-brand-pulse" : "text-ink-secondary"
          )}
        >
          <MessageCircle className="h-5 w-5" />
          <span>Hộp thư</span>
          {unreadMessages > 0 && (
            <span className="absolute -top-1 right-0 flex min-w-[16px] h-4 items-center justify-center rounded-full bg-brand-coral px-1 font-mono text-[9px] font-bold text-white">
              {unreadMessages > 99 ? "99+" : unreadMessages}
            </span>
          )}
        </Link>
        <Link
          href="/profile"
          className={cn(
            "flex flex-col items-center gap-0.5 text-[11px]",
            activeNav === "profile" ? "text-brand-pulse" : "text-ink-secondary"
          )}
        >
          <User className="h-5 w-5" />
          <span>Hồ sơ</span>
        </Link>
      </nav>
    </div>
  );
}
