"use client";

import { Moon, Sun } from "lucide-react";

import { useTheme } from "@/lib/theme-store";

export function ThemeToggle({ compact = false }: { compact?: boolean }) {
  const { theme, toggleTheme } = useTheme();
  const isLight = theme === "light";

  return (
    <button
      type="button"
      onClick={toggleTheme}
      aria-label={isLight ? "Chuyển sang Dark Mode" : "Chuyển sang Light Mode"}
      className="inline-flex items-center justify-center gap-2 rounded-xl border vyro-border bg-elevated px-3 py-2 text-xs font-medium text-ink-secondary hover:text-ink-primary transition-colors"
    >
      {isLight ? (
        <Moon className="h-4 w-4 text-brand-indigo shrink-0" />
      ) : (
        <Sun className="h-4 w-4 text-brand-pulse shrink-0" />
      )}
      {!compact && <span className="hidden lg:inline">{isLight ? "Tối" : "Sáng"}</span>}
    </button>
  );
}
