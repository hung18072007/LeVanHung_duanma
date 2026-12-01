"use client";

import { AlertTriangle, Inbox, Loader2 } from "lucide-react";

import { Button } from "@/components/ui/Button";

export function EmptyState({
  title,
  description,
  action,
  icon: Icon = Inbox,
}: {
  title: string;
  description?: string;
  action?: React.ReactNode;
  icon?: React.ComponentType<{ className?: string }>;
}) {
  return (
    <div className="rounded-3xl border vyro-border bg-surface p-8 text-center flex flex-col items-center gap-3">
      <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-brand-indigo/15 text-brand-pulse">
        <Icon className="h-6 w-6" />
      </div>
      <h3 className="font-display text-base font-semibold text-ink-primary">{title}</h3>
      {description && (
        <p className="max-w-md text-xs sm:text-sm text-ink-secondary">{description}</p>
      )}
      {action && <div className="mt-2">{action}</div>}
    </div>
  );
}

export function ErrorState({
  message,
  onRetry,
}: {
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div
      role="alert"
      className="rounded-3xl border border-red-500/35 bg-red-500/10 p-6 text-center flex flex-col items-center gap-3"
    >
      <AlertTriangle className="h-7 w-7 text-brand-coral" />
      <p className="text-sm text-red-200">{message}</p>
      {onRetry && (
        <Button size="sm" variant="secondary" onClick={onRetry}>
          Thử lại
        </Button>
      )}
    </div>
  );
}

export function LoadingState({ label = "Đang tải dữ liệu..." }: { label?: string }) {
  return (
    <div className="rounded-3xl border vyro-border bg-surface p-10 flex flex-col items-center justify-center gap-3 text-ink-secondary">
      <Loader2 className="h-6 w-6 animate-spin text-brand-pulse" />
      <span className="text-xs font-mono">{label}</span>
    </div>
  );
}
