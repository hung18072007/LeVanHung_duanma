"use client";

import {
  BadgeDollarSign,
  Bell,
  Compass,
  Home,
  MessageCircle,
  Plus,
  Sparkles,
  User,
} from "lucide-react";
import Link from "next/link";

import { cn } from "@/lib/utils";

export interface AppShellProps {
  activeNav?:
    | "feed"
    | "explore"
    | "create"
    | "creator"
    | "messages"
    | "notifications"
    | "profile"
    | "ai";
  rightPanel?: React.ReactNode;
  children: React.ReactNode;
}

const DESKTOP_NAV = [
  { id: "feed", label: "Trang chủ", href: "/feed", icon: Home },
  { id: "explore", label: "Khám phá", href: "/explore", icon: Compass },
  { id: "ai", label: "AI Studio", href: "/ai/studio", icon: Sparkles },
  { id: "creator", label: "Creator Hub", href: "/creator", icon: BadgeDollarSign },
  { id: "messages", label: "Tin nhắn", href: "/messages", icon: MessageCircle },
  { id: "notifications", label: "Thông báo", href: "/notifications", icon: Bell },
  { id: "profile", label: "Hồ sơ", href: "/profile", icon: User },
] as const;

export function AppShell({ activeNav = "feed", rightPanel, children }: AppShellProps) {
  return (
    <div className="min-h-dvh bg-canvas text-ink-primary flex flex-col md:flex-row">
      {/* Tablet Rail (72px) & Desktop Sidebar (240px) */}
      <aside className="hidden md:flex md:w-[72px] lg:w-60 shrink-0 flex-col justify-between border-r vyro-border bg-surface/80 backdrop-blur-xl px-3 py-5 sticky top-0 h-dvh">
        <div className="flex flex-col gap-6">
          <Link href="/" className="flex items-center gap-3 px-2.5">
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-brand-indigo to-brand-pulse font-display font-bold text-[#09090D]">
              V
            </span>
            <span className="hidden lg:inline font-display text-xl font-bold tracking-tight">
              VYRO
            </span>
          </Link>

          <nav className="flex flex-col gap-1.5" aria-label="Điều hướng chính">
            {DESKTOP_NAV.map((item) => {
              const Icon = item.icon;
              const isActive = activeNav === item.id;
              return (
                <Link
                  key={item.id}
                  href={item.href}
                  className={cn(
                    "flex items-center gap-3.5 rounded-xl px-3 py-2.5 text-sm font-medium transition-colors",
                    isActive
                      ? "bg-brand-indigo/15 text-ink-primary"
                      : "text-ink-secondary hover:bg-white/5 hover:text-ink-primary"
                  )}
                >
                  <Icon
                    className={cn("h-5 w-5 shrink-0", isActive && "text-brand-pulse")}
                  />
                  <span className="hidden lg:inline">{item.label}</span>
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
        </div>

        <div className="hidden lg:block rounded-xl border vyro-border bg-elevated/60 p-3 text-xs text-ink-secondary">
          Obsidian Studio v0.1 • Modular Monolith
        </div>
      </aside>

      {/* Center Stage */}
      <main className="flex-1 min-w-0 pb-20 md:pb-0">{children}</main>

      {/* Optional Desktop Right Panel (320px) */}
      {rightPanel && (
        <aside className="hidden xl:block w-80 shrink-0 border-l vyro-border bg-surface/50 p-5 sticky top-0 h-dvh overflow-y-auto">
          {rightPanel}
        </aside>
      )}

      {/* Mobile Bottom Tab Bar (Thumb-zone 5 nút) */}
      <nav
        aria-label="Điều hướng di động"
        className="md:hidden fixed bottom-0 inset-x-0 z-40 h-16 border-t vyro-border bg-surface/95 backdrop-blur-lg px-3 flex items-center justify-around"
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
            "flex flex-col items-center gap-0.5 text-[11px]",
            activeNav === "messages" ? "text-brand-pulse" : "text-ink-secondary"
          )}
        >
          <MessageCircle className="h-5 w-5" />
          <span>Tin nhắn</span>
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
