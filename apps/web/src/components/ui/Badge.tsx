import { cn } from "@/lib/utils";

export interface BadgeProps {
  variant?: "default" | "primary" | "cyan" | "coral" | "success" | "warning";
  className?: string;
  children: React.ReactNode;
}

const BADGE_CLASSES: Record<NonNullable<BadgeProps["variant"]>, string> = {
  default: "bg-elevated text-ink-secondary border vyro-border",
  primary: "bg-brand-indigo/20 text-brand-indigo border border-brand-indigo/30",
  cyan: "bg-brand-pulse/15 text-brand-pulse border border-brand-pulse/30",
  coral: "bg-brand-coral/15 text-brand-coral border border-brand-coral/30",
  success: "bg-emerald-500/15 text-emerald-400 border border-emerald-500/30",
  warning: "bg-amber-500/15 text-amber-300 border border-amber-500/30",
};

export function Badge({ variant = "default", className, children }: BadgeProps) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 font-mono text-[11px] font-medium",
        BADGE_CLASSES[variant],
        className
      )}
    >
      {children}
    </span>
  );
}

export function Card({
  className,
  children,
}: {
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <div className={cn("rounded-3xl border vyro-border bg-surface p-5", className)}>
      {children}
    </div>
  );
}
