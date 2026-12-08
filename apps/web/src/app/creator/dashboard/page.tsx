"use client";

import { BarChart3, Download, LayoutDashboard, Sparkles } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";

import {
  AccessibleTrendChart,
  HorizontalComparisonChart,
  MetricKpiCard,
} from "@/components/creator/AnalyticsCharts";
import { CreatorNav } from "@/components/creator/CreatorNav";
import { DateRangeBar } from "@/components/creator/DateRangeBar";
import { EmptyState, ErrorState } from "@/components/feedback/States";
import { AppShell } from "@/components/shell/AppShell";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Skeleton } from "@/components/ui/Skeleton";
import { useAuth } from "@/lib/auth-store";
import {
  createCreatorAnalyticsExport,
  downloadCreatorCsvExport,
  formatPctRatio,
  formatWatchDuration,
  getClientTzOffsetMinutes,
  getCreatorAnalyticsOverview,
  listCreatorAnalyticsExports,
  type AnalyticsExportOut,
  type AnalyticsRangeKey,
  type CreatorOverviewResponseOut,
} from "@/lib/analytics-api";

export default function CreatorDashboardPage() {
  const router = useRouter();
  const { user, loading: authLoading } = useAuth();
  const [range, setRange] = useState<AnalyticsRangeKey>("28d");
  const [startDate, setStartDate] = useState(() => {
    const d = new Date(Date.now() - 27 * 86400_000);
    return d.toISOString().slice(0, 10);
  });
  const [endDate, setEndDate] = useState(() => new Date().toISOString().slice(0, 10));

  const [data, setData] = useState<CreatorOverviewResponseOut | null>(null);
  const [exports, setExports] = useState<AnalyticsExportOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadDashboard = useCallback(
    async (forceRefresh = false) => {
      if (forceRefresh) setRefreshing(true);
      else setLoading(true);
      setError(null);
      try {
        const [ovRes, expRes] = await Promise.all([
          getCreatorAnalyticsOverview({
            range,
            startDate,
            endDate,
            tzOffset: getClientTzOffsetMinutes(),
            refresh: forceRefresh,
          }),
          listCreatorAnalyticsExports(),
        ]);
        if (!ovRes.success || !ovRes.data) {
          setError(ovRes.error?.message || "Không thể tải dữ liệu Creator Dashboard.");
          return;
        }
        setData(ovRes.data);
        if (expRes.success && expRes.data) setExports(expRes.data);
      } catch {
        setError("Lỗi kết nối tới máy chủ Analytics.");
      } finally {
        setLoading(false);
        setRefreshing(false);
      }
    },
    [range, startDate, endDate]
  );

  useEffect(() => {
    if (!authLoading && !user) {
      router.replace("/login");
    }
  }, [authLoading, user, router]);

  useEffect(() => {
    if (user) {
      void loadDashboard(false);
    }
  }, [user, loadDashboard]);

  const handleExportCsv = async () => {
    setError(null);
    setNotice(null);
    setExporting(true);
    try {
      const res = await createCreatorAnalyticsExport({
        range_key: range,
        start_date: range === "custom" ? startDate : undefined,
        end_date: range === "custom" ? endDate : undefined,
      });
      if (!res.success || !res.data) {
        setError(res.error?.message || "Không thể tạo tệp xuất CSV.");
        return;
      }
      setExports((prev) => [res.data!, ...prev]);
      setNotice(`Đã xuất báo cáo CSV (${res.data.row_count} nội dung, hết hạn sau 1 giờ).`);
    } finally {
      setExporting(false);
    }
  };

  const chartViews = useMemo(
    () =>
      (data?.daily_series ?? []).map((p) => ({
        label: p.stat_date.slice(5),
        value: p.views_count,
      })),
    [data]
  );

  const chartFollowers = useMemo(
    () =>
      (data?.daily_series ?? []).map((p) => ({
        label: p.stat_date.slice(5),
        value: p.net_follower_growth,
      })),
    [data]
  );

  const chartEngagement = useMemo(
    () =>
      (data?.daily_series ?? []).map((p) => ({
        label: p.stat_date.slice(5),
        value: p.likes_count + p.comments_count + p.shares_count + p.saves_count,
      })),
    [data]
  );

  const chartWatchTime = useMemo(
    () =>
      (data?.daily_series ?? []).map((p) => ({
        label: p.stat_date.slice(5),
        value: Math.round(p.watch_time_seconds / 60),
      })),
    [data]
  );

  const topComparison = useMemo(
    () =>
      (data?.top_posts ?? []).map((p) => ({
        label: p.caption || `[${p.post_type}]`,
        value: p.views_count,
        hint: `${p.likes_count} thích · ${p.comments_count} bình luận · ${formatPctRatio(p.engagement_rate)} tương tác`,
      })),
    [data]
  );

  return (
    <AppShell activeNav="creator">
      <div className="mx-auto w-full max-w-6xl min-w-0 overflow-x-hidden px-4 py-6 space-y-6">
        <header className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="font-display text-2xl font-bold flex items-center gap-2">
              <LayoutDashboard className="h-6 w-6 text-brand-pulse" />
              Creator Analytics Dashboard
            </h1>
            <p className="mt-1 text-xs text-ink-secondary">
              Theo dõi lượt xem hợp lệ (≥ 3s video / ≥ 1.5s ảnh &amp; bài viết), thời lượng xem,
              tăng trưởng follower và hiệu quả nội dung.
            </p>
          </div>
          <Link href="/ai/creator">
            <Button size="sm" variant="secondary">
              <Sparkles className="h-3.5 w-3.5" />
              AI Creator Insights
            </Button>
          </Link>
        </header>

        <CreatorNav activeTab="dashboard" />

        <DateRangeBar
          range={range}
          onRangeChange={setRange}
          startDate={startDate}
          endDate={endDate}
          onStartDateChange={setStartDate}
          onEndDateChange={setEndDate}
          onRefresh={() => void loadDashboard(true)}
          onExportCsv={() => void handleExportCsv()}
          refreshing={refreshing}
          exporting={exporting}
        />

        {notice && (
          <div className="rounded-2xl border border-emerald-500/40 bg-emerald-500/10 p-3 text-xs text-emerald-300">
            {notice}
          </div>
        )}
        {error && <ErrorState message={error} onRetry={() => void loadDashboard(true)} />}

        {loading && !data ? (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {Array.from({ length: 8 }).map((_, i) => (
              <Skeleton key={i} className="h-28 w-full rounded-2xl" />
            ))}
          </div>
        ) : !data ? (
          <EmptyState
            title="Chưa có dữ liệu thống kê"
            description="Hãy đăng bài viết hoặc video đầu tiên để hệ thống bắt đầu ghi nhận hiệu quả."
            action={
              <Link href="/create">
                <Button size="sm">Tạo nội dung mới</Button>
              </Link>
            }
          />
        ) : (
          <>
            {/* Overview KPI Cards */}
            <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <MetricKpiCard
                label="Tổng lượt xem hợp lệ"
                value={data.summary.views.toLocaleString("vi-VN")}
                subtext={`${data.summary.unique_viewers.toLocaleString("vi-VN")} người xem duy nhất · ${data.summary.impressions.toLocaleString("vi-VN")} hiển thị`}
                tooltip="Chỉ tính lượt xem vượt ngưỡng chống buff (≥ 3s cho video/mixed hoặc ≥ 1.5s cho ảnh/văn bản) và khử trùng lặp 5 phút."
              />
              <MetricKpiCard
                label="Tương tác & Tỷ lệ"
                value={data.summary.total_engagement.toLocaleString("vi-VN")}
                subtext={`Engagement rate: ${formatPctRatio(data.summary.engagement_rate)} (${data.summary.likes} thích, ${data.summary.saves} lưu)`}
                tooltip="Tổng (Likes + Comments + Shares + Saves) chia cho Views (hoặc Impressions nếu Views = 0)."
                accentClass="text-brand-pulse"
              />
              <MetricKpiCard
                label="Tăng trưởng Follower"
                value={`${data.summary.net_follower_growth >= 0 ? "+" : ""}${data.summary.net_follower_growth.toLocaleString("vi-VN")}`}
                subtext={`+${data.summary.followers_gained} mới · -${data.summary.followers_lost} hủy theo dõi`}
                tooltip="Số người theo dõi mới trừ số người hủy theo dõi trong khoảng thời gian đã chọn."
                accentClass="text-emerald-400"
              />
              <MetricKpiCard
                label="Thời lượng xem & Giữ chân"
                value={`${data.summary.watch_hours} giờ`}
                subtext={`TB: ${formatWatchDuration(data.summary.avg_watch_duration_sec)} · Hoàn tất: ${formatPctRatio(data.summary.completion_rate)}`}
                tooltip="Tổng thời gian xem hợp lệ, trung bình mỗi lượt xem và tỷ lệ hoàn tất video."
                accentClass="text-brand-indigo"
              />
            </section>

            {/* Secondary Overview Row */}
            <section className="grid gap-4 sm:grid-cols-3">
              <MetricKpiCard
                label="Lượt ghé thăm hồ sơ"
                value={data.summary.profile_visits.toLocaleString("vi-VN")}
                tooltip="Số lần người dùng khác mở trang hồ sơ của bạn (khử trùng lặp theo cửa sổ 5 phút)."
              />
              <MetricKpiCard
                label="Nội dung đã xuất bản"
                value={data.summary.published_content_count.toLocaleString("vi-VN")}
                tooltip="Số bài viết và video được đăng mới trong khoảng thời gian."
              />
              <MetricKpiCard
                label="Tỷ lệ xem lại (Rewatch)"
                value={formatPctRatio(data.summary.rewatch_rate)}
                subtext={`${data.summary.returning_viewers.toLocaleString("vi-VN")} lượt xem quay lại nhiều ngày`}
                tooltip="Tỷ lệ lượt phát lại (VIDEO_REWATCH) trên tổng lượt xem hợp lệ."
              />
            </section>

            {/* Charts Grid */}
            <div className="grid gap-4 lg:grid-cols-2">
              <AccessibleTrendChart
                title="Lượt xem theo thời gian (Views over time)"
                subtitle={`${data.start_date} → ${data.end_date}`}
                points={chartViews}
                strokeColor="#22D3EE"
              />
              <AccessibleTrendChart
                title="Tăng trưởng người theo dõi ròng (Follower growth)"
                subtitle="New followers - Followers lost mỗi ngày"
                points={chartFollowers}
                strokeColor="#10B981"
              />
              <AccessibleTrendChart
                title="Xu hướng tương tác (Engagement trend)"
                subtitle="Likes + Comments + Shares + Saves"
                points={chartEngagement}
                strokeColor="#6366F1"
              />
              <AccessibleTrendChart
                title="Thời lượng xem (Watch-time trend)"
                subtitle="Đơn vị: phút xem hợp lệ mỗi ngày"
                points={chartWatchTime}
                strokeColor="#F59E0B"
                valueUnit=" phút"
              />
            </div>

            {/* Content Comparison + Top Posts Preview */}
            <div className="grid gap-4 lg:grid-cols-2">
              <HorizontalComparisonChart
                title="So sánh hiệu quả top nội dung (Lượt xem)"
                items={topComparison}
                valueUnit=" views"
              />

              <section className="rounded-3xl border vyro-border bg-surface p-5 space-y-3">
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-semibold flex items-center gap-2 text-ink-primary">
                    <BarChart3 className="h-4 w-4 text-brand-pulse" />
                    Bảng xếp hạng nội dung nổi bật
                  </h3>
                  <Link href="/creator/content" className="text-xs text-brand-pulse hover:underline">
                    Xem tất cả →
                  </Link>
                </div>
                {data.top_posts.length === 0 ? (
                  <p className="text-xs text-ink-secondary">Chưa có bài viết nào trong kỳ.</p>
                ) : (
                  <div className="space-y-2">
                    {data.top_posts.map((post) => (
                      <Link
                        key={post.id}
                        href={`/creator/content?selected=${post.id}`}
                        className="flex items-center justify-between gap-3 rounded-2xl border vyro-border bg-elevated/40 px-3.5 py-2.5 text-xs hover:border-brand-indigo/40"
                      >
                        <div className="min-w-0">
                          <div className="flex items-center gap-2">
                            <Badge variant="primary">{post.post_type}</Badge>
                            {post.is_sponsored && <Badge variant="warning">Tài trợ</Badge>}
                          </div>
                          <p className="mt-1 truncate font-medium text-ink-primary">
                            {post.caption || "(Không có chú thích)"}
                          </p>
                        </div>
                        <div className="shrink-0 text-right font-mono text-ink-secondary">
                          <p className="text-ink-primary font-semibold">
                            {post.views_count.toLocaleString("vi-VN")} views
                          </p>
                          <p>{formatPctRatio(post.engagement_rate)} ER</p>
                        </div>
                      </Link>
                    ))}
                  </div>
                )}
              </section>
            </div>

            {/* CSV Exports History */}
            {exports.length > 0 && (
              <section className="rounded-3xl border vyro-border bg-surface p-5 space-y-3">
                <h3 className="text-sm font-semibold text-ink-primary">
                  Báo cáo CSV Analytics đã xuất (Signed URL hết hạn sau 1 giờ)
                </h3>
                <div className="space-y-2">
                  {exports.slice(0, 5).map((ex) => (
                    <div
                      key={ex.id}
                      className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border vyro-border bg-elevated/40 px-3.5 py-2.5 text-xs"
                    >
                      <div>
                        <span className="font-semibold text-ink-primary">
                          {ex.start_date} → {ex.end_date} ({ex.row_count} dòng)
                        </span>
                        <p className="text-ink-secondary">
                          Trạng thái: {ex.status} · Tạo lúc{" "}
                          {new Date(ex.created_at).toLocaleString("vi-VN")}
                        </p>
                      </div>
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
                </div>
              </section>
            )}
          </>
        )}
      </div>
    </AppShell>
  );
}
