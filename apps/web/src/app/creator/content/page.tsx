"use client";

import { Film, Search, TrendingUp } from "lucide-react";
import Image from "next/image";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";

import { AccessibleTrendChart } from "@/components/creator/AnalyticsCharts";
import { CreatorNav } from "@/components/creator/CreatorNav";
import { DateRangeBar } from "@/components/creator/DateRangeBar";
import { EmptyState, ErrorState } from "@/components/feedback/States";
import { AppShell } from "@/components/shell/AppShell";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { Skeleton } from "@/components/ui/Skeleton";
import { useAuth } from "@/lib/auth-store";
import {
  formatPctRatio,
  formatWatchDuration,
  getCreatorContentDetail,
  listCreatorAnalyticsContent,
  type AnalyticsRangeKey,
  type ContentSortKey,
  type CreatorContentDetailOut,
  type CreatorContentItemOut,
} from "@/lib/analytics-api";

const SORT_OPTIONS: Array<{ value: ContentSortKey; label: string }> = [
  { value: "views", label: "Nhiều lượt xem nhất" },
  { value: "engagement", label: "Tương tác cao nhất" },
  { value: "watch_time", label: "Watch time tốt nhất" },
  { value: "growth", label: "Tăng trưởng nhanh gần đây" },
  { value: "underperforming", label: "Hiệu suất thấp để tối ưu" },
];

function CreatorContentInner() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const selectedParam = searchParams.get("selected");
  const { user, loading: authLoading } = useAuth();

  const [range, setRange] = useState<AnalyticsRangeKey>("28d");
  const [startDate, setStartDate] = useState(() =>
    new Date(Date.now() - 27 * 86400_000).toISOString().slice(0, 10)
  );
  const [endDate, setEndDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [postType, setPostType] = useState("ALL");
  const [sort, setSort] = useState<ContentSortKey>("views");
  const [query, setQuery] = useState("");

  const [items, setItems] = useState<CreatorContentItemOut[]>([]);
  const [hasMore, setHasMore] = useState(false);
  const [nextCursor, setNextCursor] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [detail, setDetail] = useState<CreatorContentDetailOut | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);

  const loadList = useCallback(
    async (cursor?: string | null, append = false) => {
      if (!append) setLoading(true);
      setError(null);
      try {
        const res = await listCreatorAnalyticsContent({
          range,
          startDate,
          endDate,
          postType,
          sort,
          q: query,
          cursor,
          limit: 15,
        });
        if (!res.success || !res.data) {
          setError(res.error?.message || "Không thể tải bảng hiệu quả nội dung.");
          return;
        }
        setItems((prev) => (append ? [...prev, ...res.data!.items] : res.data!.items));
        setHasMore(res.data.has_more);
        setNextCursor(res.data.next_cursor ?? null);
      } catch {
        setError("Lỗi kết nối máy chủ.");
      } finally {
        setLoading(false);
      }
    },
    [range, startDate, endDate, postType, sort, query]
  );

  const openDetail = useCallback(
    async (contentId: string) => {
      setDetailLoading(true);
      try {
        const res = await getCreatorContentDetail(contentId, { range, startDate, endDate });
        if (res.success && res.data) {
          setDetail(res.data);
        }
      } finally {
        setDetailLoading(false);
      }
    },
    [range, startDate, endDate]
  );

  useEffect(() => {
    if (!authLoading && !user) router.replace("/login");
  }, [authLoading, user, router]);

  useEffect(() => {
    if (user) void loadList(null, false);
  }, [user, loadList]);

  useEffect(() => {
    if (user && selectedParam) {
      void openDetail(selectedParam);
    }
  }, [user, selectedParam, openDetail]);

  return (
    <AppShell activeNav="creator">
      <div className="mx-auto w-full max-w-6xl min-w-0 overflow-x-hidden px-4 py-6 space-y-6">
        <div>
          <h1 className="font-display text-2xl font-bold flex items-center gap-2">
            <Film className="h-6 w-6 text-brand-pulse" />
            Hiệu quả từng Nội dung (Content Analytics)
          </h1>
          <p className="mt-1 text-xs text-ink-secondary">
            Bảng chi tiết Video, Ảnh và Bài viết với xếp hạng, giữ chân người xem và nguồn lưu lượng.
          </p>
        </div>

        <CreatorNav activeTab="content" />

        <DateRangeBar
          range={range}
          onRangeChange={setRange}
          startDate={startDate}
          endDate={endDate}
          onStartDateChange={setStartDate}
          onEndDateChange={setEndDate}
          onRefresh={() => void loadList(null, false)}
          refreshing={loading}
        />

        {/* Filters & Sorting */}
        <div className="flex flex-wrap items-center gap-3 rounded-2xl border vyro-border bg-surface p-3 text-xs">
          <div className="w-full sm:w-auto sm:flex-1 min-w-0 relative">
            <Search className="h-3.5 w-3.5 text-ink-secondary absolute left-3 top-2.5" />
            <Input
              className="pl-8"
              placeholder="Tìm theo caption nội dung..."
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
          </div>
          <select
            aria-label="Lọc loại nội dung"
            value={postType}
            onChange={(e) => setPostType(e.target.value)}
            className="w-full sm:w-auto max-w-full rounded-xl border vyro-border bg-elevated px-3 py-2 text-ink-primary"
          >
            <option value="ALL">Tất cả định dạng</option>
            <option value="VIDEO">Video</option>
            <option value="IMAGE">Ảnh</option>
            <option value="TEXT">Văn bản</option>
            <option value="MIXED">Hỗn hợp</option>
          </select>
          <select
            aria-label="Sắp xếp nội dung"
            value={sort}
            onChange={(e) => setSort(e.target.value as ContentSortKey)}
            className="w-full sm:w-auto max-w-full rounded-xl border vyro-border bg-elevated px-3 py-2 text-ink-primary"
          >
            {SORT_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>

        {error && <ErrorState message={error} onRetry={() => void loadList(null, false)} />}

        {/* Content Detail Panel */}
        {(detailLoading || detail) && (
          <section className="min-w-0 max-w-full rounded-3xl border border-brand-indigo/40 bg-surface p-4 sm:p-5 space-y-4">
            {detailLoading && !detail ? (
              <Skeleton className="h-44 w-full rounded-2xl" />
            ) : (
              detail && (
                <>
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <div className="flex items-center gap-2">
                        <Badge variant="primary">{detail.content.post_type}</Badge>
                        <span className="text-xs text-ink-secondary">
                          Xuất bản:{" "}
                          {new Date(detail.content.published_at).toLocaleDateString("vi-VN")}
                        </span>
                      </div>
                      <h2 className="mt-1 font-semibold text-sm text-ink-primary">
                        {detail.content.caption || "(Nội dung không có tiêu đề)"}
                      </h2>
                    </div>
                    <Button size="sm" variant="secondary" onClick={() => setDetail(null)}>
                      Đóng chi tiết
                    </Button>
                  </div>

                  <div className="grid grid-cols-2 sm:grid-cols-5 gap-2 text-xs">
                    <div className="rounded-xl border vyro-border bg-elevated/40 p-2.5">
                      <p className="text-ink-secondary">Views / Unique</p>
                      <p className="font-bold text-ink-primary">
                        {detail.content.views} / {detail.content.unique_viewers}
                      </p>
                    </div>
                    <div className="rounded-xl border vyro-border bg-elevated/40 p-2.5">
                      <p className="text-ink-secondary">TB Xem / Completion</p>
                      <p className="font-bold text-ink-primary">
                        {formatWatchDuration(detail.content.avg_watch_duration_sec)} ·{" "}
                        {formatPctRatio(detail.content.completion_rate)}
                      </p>
                    </div>
                    <div className="rounded-xl border vyro-border bg-elevated/40 p-2.5">
                      <p className="text-ink-secondary">Rewatch rate</p>
                      <p className="font-bold text-ink-primary">
                        {formatPctRatio(detail.content.rewatch_rate)}
                      </p>
                    </div>
                    <div className="rounded-xl border vyro-border bg-elevated/40 p-2.5">
                      <p className="text-ink-secondary">Impressions / Clicks</p>
                      <p className="font-bold text-ink-primary">
                        {detail.content.impressions} / {detail.content.clicks}
                      </p>
                    </div>
                    <div className="rounded-xl border vyro-border bg-elevated/40 p-2.5">
                      <p className="text-ink-secondary">Engagement rate</p>
                      <p className="font-bold text-brand-pulse">
                        {formatPctRatio(detail.content.engagement_rate)}
                      </p>
                    </div>
                  </div>

                  <div className="grid gap-4 lg:grid-cols-2 min-w-0 [&>*]:min-w-0">
                    <AccessibleTrendChart
                      title="Lượt xem hàng ngày của nội dung"
                      points={detail.daily_series.map((p) => ({ label: p.label, value: p.views }))}
                      height={140}
                    />
                    <div className="rounded-2xl border vyro-border bg-elevated/30 p-4 space-y-2 text-xs">
                      <h3 className="font-semibold text-ink-primary flex items-center gap-1.5">
                        <TrendingUp className="h-4 w-4 text-brand-pulse" />
                        Giữ chân người xem &amp; Nguồn truy cập
                      </h3>
                      {detail.retention_milestones.length > 0 ? (
                        <div className="grid grid-cols-4 gap-2 pt-1">
                          {detail.retention_milestones.map((m) => (
                            <div
                              key={m.label}
                              className="rounded-xl border vyro-border bg-surface p-2 text-center"
                            >
                              <p className="text-ink-secondary">{m.label}</p>
                              <p className="font-bold text-brand-pulse">{m.retention_pct}%</p>
                            </div>
                          ))}
                        </div>
                      ) : (
                        <p className="text-ink-secondary">
                          {detail.data_availability_note || "Chưa có dữ liệu retention theo mốc."}
                        </p>
                      )}
                      {detail.surface_breakdown.length > 0 && (
                        <div className="flex flex-wrap gap-2 pt-2">
                          {detail.surface_breakdown.map((sb) => (
                            <Badge key={sb.surface} variant="cyan">
                              {sb.surface}: {sb.views} views / {sb.impressions} imp
                            </Badge>
                          ))}
                        </div>
                      )}
                    </div>
                  </div>
                </>
              )
            )}
          </section>
        )}

        {/* Content Table */}
        {loading && items.length === 0 ? (
          <Skeleton className="h-64 w-full rounded-3xl" />
        ) : items.length === 0 ? (
          <EmptyState
            title="Không tìm thấy nội dung phù hợp"
            description="Thử đổi bộ lọc thời gian hoặc từ khóa tìm kiếm."
          />
        ) : (
          <section className="w-full max-w-full min-w-0 rounded-3xl border vyro-border bg-surface overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b vyro-border text-ink-secondary bg-elevated/40">
                <tr>
                  <th className="px-4 py-3 font-medium">Nội dung</th>
                  <th className="px-3 py-3 font-medium">Ngày đăng</th>
                  <th className="px-3 py-3 font-medium text-right">Views</th>
                  <th className="px-3 py-3 font-medium text-right">Likes</th>
                  <th className="px-3 py-3 font-medium text-right">Bình luận</th>
                  <th className="px-3 py-3 font-medium text-right">Chia sẻ</th>
                  <th className="px-3 py-3 font-medium text-right">Lưu</th>
                  <th className="px-3 py-3 font-medium text-right">ER %</th>
                  <th className="px-4 py-3 font-medium text-right">TB Xem</th>
                </tr>
              </thead>
              <tbody className="divide-y vyro-border">
                {items.map((item) => (
                  <tr
                    key={item.id}
                    onClick={() => void openDetail(item.id)}
                    className="cursor-pointer hover:bg-elevated/40 transition-colors"
                  >
                    <td className="px-4 py-3 max-w-[260px]">
                      <div className="flex items-center gap-2.5">
                        {item.thumbnail_url ? (
                          <Image
                            src={item.thumbnail_url}
                            alt={item.caption ? `Ảnh thu nhỏ: ${item.caption}` : "Ảnh thu nhỏ nội dung"}
                            width={36}
                            height={36}
                            unoptimized
                            className="h-9 w-9 rounded-lg object-cover shrink-0 border vyro-border"
                          />
                        ) : (
                          <div className="h-9 w-9 rounded-lg bg-elevated flex items-center justify-center shrink-0 text-[10px] font-bold text-ink-secondary">
                            {item.post_type}
                          </div>
                        )}
                        <span className="truncate font-medium text-ink-primary">
                          {item.caption || "(Không có chú thích)"}
                        </span>
                      </div>
                    </td>
                    <td className="px-3 py-3 text-ink-secondary whitespace-nowrap">
                      {new Date(item.published_at).toLocaleDateString("vi-VN")}
                    </td>
                    <td className="px-3 py-3 text-right font-mono text-ink-primary">
                      {item.views.toLocaleString("vi-VN")}
                    </td>
                    <td className="px-3 py-3 text-right font-mono">{item.likes}</td>
                    <td className="px-3 py-3 text-right font-mono">{item.comments}</td>
                    <td className="px-3 py-3 text-right font-mono">{item.shares}</td>
                    <td className="px-3 py-3 text-right font-mono">{item.saves}</td>
                    <td className="px-3 py-3 text-right font-mono text-brand-pulse">
                      {formatPctRatio(item.engagement_rate)}
                    </td>
                    <td className="px-4 py-3 text-right font-mono text-ink-secondary">
                      {item.post_type === "VIDEO" || item.watch_time_seconds > 0
                        ? formatWatchDuration(item.avg_watch_duration_sec)
                        : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        )}

        {hasMore && nextCursor && (
          <div className="flex justify-center">
            <Button variant="secondary" onClick={() => void loadList(nextCursor, true)}>
              Tải thêm nội dung
            </Button>
          </div>
        )}
      </div>
    </AppShell>
  );
}

export default function CreatorContentPage() {
  return (
    <Suspense fallback={null}>
      <CreatorContentInner />
    </Suspense>
  );
}
