"use client";

import {
  Activity,
  BadgeDollarSign,
  BarChart3,
  Film,
  LayoutDashboard,
  Users,
} from "lucide-react";
import Link from "next/link";

import { cn } from "@/lib/utils";

const CREATOR_TABS = [
  { id: "dashboard", label: "Dashboard", href: "/creator/dashboard", icon: LayoutDashboard },
  { id: "analytics", label: "Xu hướng", href: "/creator/analytics", icon: BarChart3 },
  { id: "content", label: "Nội dung", href: "/creator/content", icon: Film },
  { id: "audience", label: "Khán giả", href: "/creator/audience", icon: Users },
  { id: "hub", label: "Ví & Commerce", href: "/creator", icon: BadgeDollarSign },
] as const;

export function CreatorNav({
  activeTab,
}: {
  activeTab: (typeof CREATOR_TABS)[number]["id"];
}) {
  return (
    <nav
      aria-label="Điều hướng Creator Studio"
      className="flex flex-wrap items-center gap-2 rounded-2xl border vyro-border bg-surface p-1.5"
    >
      {CREATOR_TABS.map((tab) => {
        const Icon = tab.icon;
        const active = tab.id === activeTab;
        return (
          <Link
            key={tab.id}
            href={tab.href}
            className={cn(
              "inline-flex items-center gap-1.5 rounded-xl px-3 py-2 text-xs font-medium transition-colors",
              active
                ? "bg-brand-indigo/20 text-brand-indigo border border-brand-indigo/40"
                : "text-ink-secondary hover:bg-elevated hover:text-ink-primary"
            )}
          >
            <Icon className="h-3.5 w-3.5" />
            {tab.label}
          </Link>
        );
      })}
      <span className="ml-auto hidden sm:inline-flex items-center gap-1 px-2 text-[11px] text-ink-secondary">
        <Activity className="h-3 w-3 text-brand-pulse" />
        Dữ liệu thật (UTC + Local TZ)
      </span>
    </nav>
  );
}
