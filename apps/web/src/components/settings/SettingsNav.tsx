"use client";

import {
  Bell,
  Database,
  KeyRound,
  Laptop,
  Lock,
  Shield,
  ShieldCheck,
  UserCheck,
} from "lucide-react";
import Link from "next/link";

import { cn } from "@/lib/utils";

const ITEMS = [
  { id: "privacy", label: "Quyền riêng tư", href: "/settings/privacy", icon: Shield },
  { id: "security", label: "Bảo mật & Tài khoản", href: "/settings/security", icon: KeyRound },
  { id: "mfa", label: "Xác thực 2 bước", href: "/settings/security/mfa", icon: Lock },
  { id: "sessions", label: "Phiên & Thiết bị", href: "/settings/security/sessions", icon: Laptop },
  { id: "account", label: "Dữ liệu & Xóa TK", href: "/settings/account", icon: Database },
  { id: "safety", label: "An toàn & Chặn", href: "/settings/safety", icon: ShieldCheck },
  { id: "notifications", label: "Thông báo", href: "/settings/notifications", icon: Bell },
  { id: "profile", label: "Hồ sơ", href: "/settings/profile", icon: UserCheck },
] as const;

export function SettingsNav({
  activeTab,
}: {
  activeTab: (typeof ITEMS)[number]["id"];
}) {
  return (
    <nav
      aria-label="Điều hướng cài đặt"
      className="flex flex-wrap gap-2 rounded-2xl border vyro-border bg-surface p-1.5"
    >
      {ITEMS.map((item) => {
        const Icon = item.icon;
        const active = item.id === activeTab;
        return (
          <Link
            key={item.id}
            href={item.href}
            className={cn(
              "inline-flex items-center gap-1.5 rounded-xl px-3 py-2 text-xs font-medium transition-colors",
              active
                ? "bg-brand-indigo/20 text-brand-indigo border border-brand-indigo/40"
                : "text-ink-secondary hover:bg-elevated hover:text-ink-primary"
            )}
          >
            <Icon className="h-3.5 w-3.5" />
            {item.label}
          </Link>
        );
      })}
    </nav>
  );
}
