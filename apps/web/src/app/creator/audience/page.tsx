"use client";

import { Clock, ShieldCheck, Users } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import {
  AccessibleTrendChart,
  HorizontalComparisonChart,
  MetricKpiCard,
} from "@/components/creator/AnalyticsCharts";
import { CreatorNav } from "@/components/creator/CreatorNav";
import { DateRangeBar } from "@/components/creator/DateRangeBar";
import { EmptyState, ErrorState } from "@/components/feedback/States";
import { AppShell } from "@/components/shell/AppShell";
import { Button } from "@/components/ui/Button";
import { Skeleton } from "@/components/ui/Skeleton";
import { useAuth } from "@/lib/auth-store";
import {
  formatPctRatio,
  getClientTzOffsetMinutes,
  getCreatorAudienceInsights,
  type AnalyticsRangeKey,
  type CreatorAudienceInsightsOut,
} from "@/lib/analytics-api";

export default function CreatorAudiencePage() {
  const router = useRouter();
  const { user, loading: authLoading } = useAuth();
  const [range, setRange] = useState<AnalyticsRangeKey>("28d");
  const [startDate, setStartDate] = useState(() =>
    new Date(Date.now() - 27 * 86400_000).toISOString().slice(0, 10)
  );
  const [endDate, setEndDate] = useState(() => new Date().toISOString().slice(0, 10));

  const [audience, setAudience] = useState<CreatorAudienceInsightsOut | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadAudience = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await getCreatorAudienceInsights({
        range,
        startDate,
        endDate,
        tzOffset: getClientTzOffsetMinutes(),
      });
      if (!res.success || !res.data) {
        setError(res.error?.message || "Không thể tải Audience Insights.");
        return;
      }
      setAudience(res.data);
    } catch {
      setError("Lỗi kết nối máy chủ.");
    } finally {
      setLoading(false);
    }
  }, [range, startDate, endDate]);

  useEffect(() => {
    if (!authLoading && !user) router.replace("/login");
  }, [authLoading, user, router]);

  useEffect(() => {
    if (user) void loadAudience();
  }, [user, loadAudience]);

  return (
    <AppShell activeNav="creator">
      <div className="mx-auto w-full max-w-6xl min-w-0 overflow-x-hidden px-4 py-6 space-y-6">
        <div>
          <h1 className="font-display text-2xl font-bold flex items-center gap-2">
            <Users className="h-6 w-6 text-brand-pulse" />
            Phân tích Khán giả (Audience Insights)
          </h1>
          <p className="mt-1 text-xs text-ink-secondary">
            Theo dõi tăng trưởng follower, khung giờ khán giả hoạt động sôi nổi và người xem quay
            lại.
          </p>
        </div>

        <CreatorNav activeTab="audience" />

        <DateRangeBar
          range={range}
          onRangeChange={setRange}
          startDate={startDate}
          endDate={endDate}
          onStartDateChange={setStartDate}
          onEndDateChange={setEndDate}
          onRefresh={() => void loadAudience()}
          refreshing={loading}
        />

        {error && <ErrorState message={error} onRetry={() => void loadAudience()} />}

        {loading && !audience ? (
          <Skeleton className="h-64 w-full rounded-3xl" />
        ) : !audience ? (
          <EmptyState title="Chưa có dữ liệu khán giả" description="Hãy chia sẻ nội dung để bắt đầu thu thập dữ liệu tổng hợp." />
        ) : (
          <>
            <div className="rounded-2xl border border-emerald-500/30 bg-emerald-500/5 px-4 py-3 text-xs text-emerald-200 flex items-center gap-2">
              <ShieldCheck className="h-4 w-4 shrink-0 text-emerald-400" />
              <span>{audience.privacy_notice}</span>
            </div>

            <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <MetricKpiCard
                label="Tổng Follower hiện tại"
                value={audience.total_followers.toLocaleString("vi-VN")}
                tooltip="Tổng số tài khoản đang theo dõi bạn (ACCEPTED)."
              />
              <MetricKpiCard
                label="Tăng trưởng Follower ròng"
                value={`${audience.net_follower_growth >= 0 ? "+" : ""}${audience.net_follower_growth}`}
                subtext={`+${audience.followers_gained} mới · -${audience.followers_lost} bỏ theo dõi`}
                tooltip="Số người theo dõi mới trừ số lượt unfollow trong kỳ."
                accentClass="text-emerald-400"
              />
              <MetricKpiCard
                label="Người xem mới"
                value={audience.new_viewers.toLocaleString("vi-VN")}
                tooltip="Người xem lần đầu xuất hiện trong kỳ."
                accentClass="text-brand-pulse"
              />
              <MetricKpiCard
                label="Người xem quay lại"
                value={audience.returning_viewers.toLocaleString("vi-VN")}
                tooltip="Người xem đã xem nội dung của bạn từ những ngày trước đó trong kỳ."
                accentClass="text-brand-indigo"
              />
            </section>

            {/* Hourly Activity */}
            <section className="rounded-3xl border vyro-border bg-surface p-5 space-y-3">
              <h2 className="text-sm font-semibold flex items-center gap-2">
                <Clock className="h-4 w-4 text-brand-pulse" />
                Mức độ hoạt động theo khung giờ (00:00 – 23:00 theo giờ thiết bị)
              </h2>
              <div className="grid grid-cols-6 sm:grid-cols-12 gap-2 items-end pt-3">
                {audience.hourly_activity.map((h) => {
                  const maxH = Math.max(
                    1,
                    ...audience.hourly_activity.map((x) => x.views + x.engagements)
                  );
                  const score = h.views + h.engagements;
                  const heightPct = Math.max(6, Math.round((score / maxH) * 100));
                  return (
                    <div
                      key={h.hour_utc}
                      title={`${h.label}: ${h.views} views, ${h.engagements} tương tác, ${h.profile_visits} ghé hồ sơ`}
                      className="flex flex-col items-center gap-1"
                    >
                      <div className="w-full h-24 rounded-md bg-elevated/40 flex items-end overflow-hidden">
                        <div
                          className="w-full rounded-t bg-gradient-to-t from-brand-indigo to-brand-pulse"
                          style={{ height: `${heightPct}%` }}
                        />
                      </div>
                      <span className="text-[10px] font-mono text-ink-secondary">
                        {h.hour_utc}h
                      </span>
                    </div>
                  );
                })}
              </div>
            </section>

            <div className="grid gap-4 lg:grid-cols-2">
              <AccessibleTrendChart
                title="Follower tăng trưởng theo ngày"
                points={audience.follower_growth_series.map((p) => ({
                  label: p.label,
                  value: p.net_follower_growth,
                }))}
                strokeColor="#10B981"
              />
              <HorizontalComparisonChart
                title="Nội dung thu hút khán giả tốt nhất"
                items={audience.top_performing_content.map((c) => ({
                  label: c.caption || `[${c.post_type}]`,
                  value: c.views,
                  hint: `${c.unique_viewers} người xem duy nhất · ${formatPctRatio(c.engagement_rate)} ER`,
                }))}
                valueUnit=" views"
              />
            </div>

            <div className="flex justify-end">
              <Link href="/creator/content">
                <Button size="sm" variant="secondary">
                  Xem toàn bộ bảng nội dung →
                </Button>
              </Link>
            </div>
          </>
        )}
      </div>
    </AppShell>
  );
}
