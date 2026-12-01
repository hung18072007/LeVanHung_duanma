"use client";

import { motion } from "framer-motion";

import { cn } from "@/lib/utils";

export interface TabOption<T extends string = string> {
  id: T;
  label: string;
  count?: number;
}

export function Tabs<T extends string>({
  items,
  active,
  onChange,
  layoutId = "vyro-tabs-pill",
  className,
}: {
  items: readonly TabOption<T>[];
  active: T;
  onChange: (id: T) => void;
  layoutId?: string;
  className?: string;
}) {
  return (
    <div
      role="tablist"
      className={cn(
        "inline-flex items-center gap-1 rounded-2xl border vyro-border bg-surface p-1 overflow-x-auto max-w-full",
        className
      )}
    >
      {items.map((item) => {
        const isActive = active === item.id;
        return (
          <button
            key={item.id}
            role="tab"
            type="button"
            aria-selected={isActive}
            onClick={() => onChange(item.id)}
            className={cn(
              "relative shrink-0 rounded-xl px-2.5 py-1.5 text-[11px] sm:px-3.5 sm:text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-indigo/70",
              isActive ? "text-white" : "text-ink-secondary hover:text-ink-primary"
            )}
          >
            {isActive && (
              <motion.span
                layoutId={layoutId}
                transition={{ type: "spring", stiffness: 380, damping: 32 }}
                className="absolute inset-0 rounded-xl bg-brand-indigo shadow-sm"
              />
            )}
            <span className="relative z-10 inline-flex items-center gap-1.5">
              {item.label}
              {item.count !== undefined && (
                <span className="font-mono text-[10px] opacity-80">({item.count})</span>
              )}
            </span>
          </button>
        );
      })}
    </div>
  );
}
