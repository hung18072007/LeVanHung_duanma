"use client";

import { cn } from "@/lib/utils";

export interface AvatarProps {
  src?: string | null;
  name: string;
  size?: "sm" | "md" | "lg" | "xl";
  online?: boolean;
  className?: string;
}

const SIZE_CLASSES = {
  sm: "h-8 w-8 text-[11px]",
  md: "h-10 w-10 text-xs",
  lg: "h-14 w-14 text-sm",
  xl: "h-20 w-20 text-lg",
} as const;

export function Avatar({ src, name, size = "md", online, className }: AvatarProps) {
  const initials = name.trim().slice(0, 2).toUpperCase() || "VY";
  return (
    <div className={cn("relative inline-flex shrink-0", className)}>
      <div
        className={cn(
          "overflow-hidden rounded-full border vyro-border bg-gradient-to-br from-brand-indigo/30 to-brand-pulse/20 flex items-center justify-center font-display font-bold text-ink-primary",
          SIZE_CLASSES[size]
        )}
      >
        {src ? (
          /* eslint-disable-next-line @next/next/no-img-element */
          <img src={src} alt={name} className="h-full w-full object-cover" />
        ) : (
          <span>{initials}</span>
        )}
      </div>
      {online && (
        <span
          aria-label="Đang hoạt động"
          className="absolute bottom-0 right-0 h-2.5 w-2.5 rounded-full bg-emerald-400 ring-2 ring-surface"
        />
      )}
    </div>
  );
}

export function AvatarGroup({
  items,
  max = 4,
}: {
  items: { name: string; src?: string | null }[];
  max?: number;
}) {
  const visible = items.slice(0, max);
  const extra = items.length - visible.length;
  return (
    <div className="flex items-center -space-x-2">
      {visible.map((item, idx) => (
        <Avatar key={`${item.name}-${idx}`} name={item.name} src={item.src} size="sm" />
      ))}
      {extra > 0 && (
        <span className="flex h-8 w-8 items-center justify-center rounded-full border vyro-border bg-elevated font-mono text-[10px] text-ink-secondary">
          +{extra}
        </span>
      )}
    </div>
  );
}
