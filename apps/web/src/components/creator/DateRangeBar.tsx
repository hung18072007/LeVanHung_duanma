"use client";

import { Download, RefreshCw } from "lucide-react";

import { Button } from "@/components/ui/Button";
import type { AnalyticsRangeKey } from "@/lib/analytics-api";
import { cn } from "@/lib/utils";

const RANGE_CHOICES: Array<{ id: AnalyticsRangeKey; label: string }> = [
  { id: "7d", label: "7 ngày" },
  { id: "28d", label: "28 ngày" },
  { id: "90d", label: "90 ngày" },
  { id: "12m", label: "12 tháng" },
  { id: "custom", label: "Tùy chọn" },
];

export function DateRangeBar({
  range,
  onRangeChange,
  startDate,
  endDate,
  onStartDateChange,
  onEndDateChange,
  onRefresh,
  onExportCsv,
  refreshing = false,
  exporting = false,
}: {
  range: AnalyticsRangeKey;
  onRangeChange: (next: AnalyticsRangeKey) => void;
  startDate: string;
  endDate: string;
  onStartDateChange: (val: string) => void;
  onEndDateChange: (val: string) => void;
  onRefresh: () => void;
  onExportCsv?: () => void;
  refreshing?: boolean;
  exporting?: boolean;
}) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border vyro-border bg-surface p-3">
      <div className="flex flex-wrap items-center gap-1.5">
        {RANGE_CHOICES.map((choice) => (
          <button
            key={choice.id}
            type="button"
            onClick={() => onRangeChange(choice.id)}
            className={cn(
              "rounded-xl px-3 py-1.5 text-xs font-medium transition-colors",
              range === choice.id
                ? "bg-brand-indigo text-white"
                : "bg-elevated/60 text-ink-secondary hover:text-ink-primary"
            )}
          >
            {choice.label}
          </button>
        ))}

        {range === "custom" && (
          <div className="flex flex-wrap items-center gap-2 ml-1 text-xs">
            <input
              type="date"
              aria-label="Ngày bắt đầu"
              value={startDate}
              onChange={(e) => onStartDateChange(e.target.value)}
              className="rounded-lg border vyro-border bg-elevated px-2.5 py-1 text-ink-primary"
            />
            <span className="text-ink-secondary">→</span>
            <input
              type="date"
              aria-label="Ngày kết thúc"
              value={endDate}
              onChange={(e) => onEndDateChange(e.target.value)}
              className="rounded-lg border vyro-border bg-elevated px-2.5 py-1 text-ink-primary"
            />
          </div>
        )}
      </div>

      <div className="flex items-center gap-2">
        <Button size="sm" variant="secondary" onClick={onRefresh} loading={refreshing}>
          <RefreshCw className="h-3.5 w-3.5" />
          Làm mới số liệu
        </Button>
        {onExportCsv && (
          <Button size="sm" onClick={onExportCsv} loading={exporting}>
            <Download className="h-3.5 w-3.5" />
            Xuất CSV
          </Button>
        )}
      </div>
    </div>
  );
}
