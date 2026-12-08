"use client";

import { BarChart3, Download } from "lucide-react";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { AccessibleTrendChart } from "@/components/creator/AnalyticsCharts";
import { CreatorNav } from "@/components/creator/CreatorNav";
import { DateRangeBar } from "@/components/creator/DateRangeBar";
import { EmptyState, ErrorState } from "@/components/feedback/States";
import { AppShell } from "@/components/shell/AppShell";
import { Button } from "@/components/ui/Button";
import { Skeleton } from "@/components/ui/Skeleton";
import { useAuth } from "@/lib/auth-store";
import {
  createCreatorAnalyticsExport,
  downloadCreatorCsvExport,
  getClientTzOffsetMinutes,
  getCreatorTimeseries,
  listCreatorAnalyticsExports,
  type AnalyticsExportOut,
  type AnalyticsGranularity,
  type AnalyticsRangeKey,
  type CreatorTimeSeriesOut,
} from "@/lib/analytics-api";
import { cn } from "@/lib/utils";

const GRANULARITY_TABS: Array<{ id: AnalyticsGranularity; label: string }> = [
  { id: "hourly", label: "Theo giờ" },
  { id: "daily", label: "Theo ngày" },
  { id: "weekly", label: "Theo tuần" },
  { id: "monthly", label: "Theo tháng" },
];

export default function CreatorAnalyticsTrendsPage() {
  const router = useRouter();
  const { user, loading: authLoading } = useAuth();
  const [granularity, setGranularity] = useState<AnalyticsGranularity>("daily");
  const [range, setRange] = useState<AnalyticsRangeKey>("28d");
  const [startDate, setStartDate] = useState(() =>
    new Date(Date.now() - 27 * 86400_000).toISOString().slice(0, 10)
  );
  const [endDate, setEndDate] = useState(() => new Date().toISOString().slice(0, 10));

  const [ts, setTs] = useState<CreatorTimeSeriesOut | null>(null);
  const [exports, setExports] = useState<AnalyticsExportOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [exporting, setExporting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [res, expRes] = await Promise.all([
        getCreatorTimeseries({
          granularity,
          range,
          startDate,
          endDate,
          tzOffset: getClientTzOffsetMinutes(),
        }),
        listCreatorAnalyticsExports(),
      ]);
      if (!res.success || !res.data) {
        setError(res.error?.message || "Không thể tải chuỗi thời gian Analytics.");
        return;
      }
      setTs(res.data);
      if (expRes.success && expRes.data) setExports(expRes.data);
    } catch {
      setError("Lỗi kết nối máy chủ.");
    } finally {
      setLoading(false);
    }
  }, [granularity, range, startDate, endDate]);

  useEffect(() => {
    if (!authLoading && !user) router.replace("/login");
  }, [authLoading, user, router]);

  useEffect(() => {
    if (user) void loadData();
  }, [user, loadData]);

  const handleExport = async () => {
    setExporting(true);
    try {
      const res = await createCreatorAnalyticsExport({
        range_key: range,
        start_date: range === "custom" ? startDate : undefined,
        end_date: range === "custom" ? endDate : undefined,
      });
      if (res.success && res.data) {
        setExports((prev) => [res.data!, ...prev]);
      }
    } finally {
      setExporting(false);
    }
  };

  const points = ts?.points ?? [];

  return (
    <AppShell activeNav="creator">
      <div className="mx-auto w-full max-w-6xl min-w-0 overflow-x-hidden px-4 py-6 space-y-6">
        <div>
          <h1 className="font-display text-2xl font-bold flex items-center gap-2">
            <BarChart3 className="h-6 w-6 text-brand-pulse" />
            Xu hướng &amp; Chuỗi thời gian
          </h1>
          <p className="mt-1 text-xs text-ink-secondary">
            Phân tích dữ liệu theo khung giờ, ngày, tuần hoặc tháng trong múi giờ hiển thị của bạn.
          </p>
        </div>

        <CreatorNav activeTab="analytics" />

        <div className="flex flex-wrap items-center gap-2">
          {GRANULARITY_TABS.map((tab) => (
            <button
              key={tab.id}
              type="button"
              onClick={() => setGranularity(tab.id)}
              className={cn(
                "rounded-xl border px-3 py-1.5 text-xs font-medium transition-colors",
                granularity === tab.id
                  ? "border-brand-pulse/50 bg-brand-pulse/15 text-brand-pulse"
                  : "vyro-border bg-surface text-ink-secondary hover:text-ink-primary"
              )}
            >
              {tab.label}
            </button>
          ))}
        </div>

        <DateRangeBar
          range={range}
          onRangeChange={setRange}
          startDate={startDate}
          endDate={endDate}
          onStartDateChange={setStartDate}
          onEndDateChange={setEndDate}
          onRefresh={() => void loadData()}
          onExportCsv={() => void handleExport()}
          refreshing={loading}
          exporting={exporting}
        />

        {error && <ErrorState message={error} onRetry={() => void loadData()} />}

        {loading && !ts ? (
          <div className="grid gap-4 lg:grid-cols-2">
            <Skeleton className="h-60 w-full rounded-3xl" />
            <Skeleton className="h-60 w-full rounded-3xl" />
          </div>
        ) : points.length === 0 ? (
          <EmptyState
            title="Chưa có điểm dữ liệu"
            description="Chưa có sự kiện nào được ghi nhận ở mức độ chi tiết này."
          />
        ) : (
          <div className="grid gap-4 lg:grid-cols-2">
            <AccessibleTrendChart
              title="Lượt xem (Views)"
              points={points.map((p) => ({ label: p.label, value: p.views }))}
              strokeColor="#22D3EE"
            />
            <AccessibleTrendChart
              title="Hiển thị (Impressions)"
              points={points.map((p) => ({ label: p.label, value: p.impressions }))}
              strokeColor="#818CF8"
            />
            <AccessibleTrendChart
              title="Tương tác (Engagements)"
              points={points.map((p) => ({ label: p.label, value: p.engagements }))}
              strokeColor="#6366F1"
            />
            <AccessibleTrendChart
              title="Thời lượng xem (Giây)"
              points={points.map((p) => ({ label: p.label, value: p.watch_time_seconds }))}
              strokeColor="#F59E0B"
              valueUnit="s"
            />
          </div>
        )}

        {exports.length > 0 && (
          <section className="rounded-3xl border vyro-border bg-surface p-5 space-y-2.5">
            <h2 className="text-sm font-semibold">Tệp xuất CSV gần đây</h2>
            {exports.slice(0, 5).map((ex) => (
              <div
                key={ex.id}
                className="flex items-center justify-between rounded-xl border vyro-border bg-elevated/40 px-3 py-2 text-xs"
              >
                <span>
                  {ex.start_date} → {ex.end_date} ({ex.row_count} nội dung)
                </span>
                {ex.download_url && (
                  <Button
                    size="sm"
                    variant="secondary"
                    onClick={() => void downloadCreatorCsvExport(ex.download_url!, ex.id)}
                  >
                    <Download className="h-3.5 w-3.5" />
                    Tải CSV
                  </Button>
                )}
              </div>
            ))}
          </section>
        )}
      </div>
    </AppShell>
  );
}
