"use client";

import { forwardRef, useId } from "react";

import { cn } from "@/lib/utils";

export interface TextareaProps extends React.TextareaHTMLAttributes<HTMLTextAreaElement> {
  label?: string;
  error?: string;
  hint?: string;
  showCount?: boolean;
}

export const Textarea = forwardRef<HTMLTextAreaElement, TextareaProps>(
  ({ className, label, error, hint, showCount, maxLength, value, id, ...props }, ref) => {
    const generatedId = useId();
    const textareaId = id ?? generatedId;
    const len = typeof value === "string" ? value.length : 0;

    return (
      <div className="flex flex-col gap-1.5">
        {label && (
          <label htmlFor={textareaId} className="text-sm font-medium text-ink-primary">
            {label}
          </label>
        )}
        <textarea
          ref={ref}
          id={textareaId}
          value={value}
          maxLength={maxLength}
          aria-invalid={Boolean(error)}
          className={cn(
            "w-full rounded-2xl border vyro-border bg-surface p-3.5 text-sm text-ink-primary placeholder:text-ink-secondary/60 transition-colors focus:border-brand-indigo focus:outline-none focus:ring-2 focus:ring-brand-indigo/25",
            error && "border-red-500/80 focus:border-red-500 focus:ring-red-500/20",
            className
          )}
          {...props}
        />
        <div className="flex items-center justify-between gap-2 text-xs">
          {error ? (
            <span className="text-red-400" role="alert">
              {error}
            </span>
          ) : hint ? (
            <span className="text-ink-secondary">{hint}</span>
          ) : (
            <span />
          )}
          {showCount && maxLength && (
            <span className="font-mono text-ink-secondary">
              {len}/{maxLength}
            </span>
          )}
        </div>
      </div>
    );
  }
);

Textarea.displayName = "Textarea";
