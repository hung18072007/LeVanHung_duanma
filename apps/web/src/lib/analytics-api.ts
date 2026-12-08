import { API_BASE, apiFetch, getStoredTokens } from "@/lib/api-client";

export type AnalyticsRangeKey = "7d" | "28d" | "30d" | "90d" | "12m" | "custom";
export type AnalyticsGranularity = "hourly" | "daily" | "weekly" | "monthly";
export type ContentSortKey = "views" | "engagement" | "watch_time" | "growth" | "underperforming";

export interface AnalyticsDailyPointOut {
  stat_date: string;
  views_count: number;
  impressions_count: number;
  unique_viewers: number;
  watch_time_seconds: number;
  avg_watch_duration_ms: number;
  completion_rate: number;
  likes_count: number;
  comments_count: number;
  shares_count: number;
  saves_count: number;
  new_followers: number;
  followers_lost: number;
  net_follower_growth: number;
  profile_visits: number;
  published_count: number;
  estimated_revenue_cents: number;
}

export interface CreatorAnalyticsSummaryV2Out {
  views: number;
  impressions: number;
  unique_viewers: number;
  total_engagement: number;
  watch_hours: number;
  total_watch_time_sec: number;
  avg_watch_duration_sec: number;
  completion_rate: number;
  rewatch_rate: number;
  engagement_rate: number;
  new_followers: number;
  followers_gained: number;
  followers_lost: number;
  net_follower_growth: number;
  published_content_count: number;
  profile_visits: number;
  likes: number;
  comments: number;
  shares: number;
  saves: number;
  returning_viewers: number;
  estimated_revenue_vnd: number;
}

export interface CreatorOverviewResponseOut {
  range: AnalyticsRangeKey;
  start_date: string;
  end_date: string;
  timezone_offset_minutes: number;
  summary: CreatorAnalyticsSummaryV2Out;
  daily_series: AnalyticsDailyPointOut[];
  top_posts: Array<{
    id: string;
    caption: string;
    post_type: string;
    is_sponsored: boolean;
    thumbnail_url?: string | null;
    published_at?: string | null;
    impressions_count: number;
    views_count: number;
    unique_viewers: number;
    likes_count: number;
    comments_count: number;
    shares_count: number;
    saves_count: number;
    engagement_rate: number;
    avg_watch_duration_sec: number;
  }>;
}

export interface AnalyticsTimeSeriesPointOut {
  bucket_key: string;
  label: string;
  impressions: number;
  views: number;
  unique_viewers: number;
  watch_time_seconds: number;
  likes: number;
  comments: number;
  shares: number;
  saves: number;
  engagements: number;
  engagement_rate: number;
  followers_gained: number;
  followers_lost: number;
  net_follower_growth: number;
  profile_visits: number;
}

export interface CreatorTimeSeriesOut {
  granularity: AnalyticsGranularity;
  range_key: AnalyticsRangeKey;
  start_date: string;
  end_date: string;
  timezone_offset_minutes: number;
  points: AnalyticsTimeSeriesPointOut[];
}

export interface CreatorContentItemOut {
  id: string;
  post_type: string;
  caption: string;
  thumbnail_url?: string | null;
  published_at: string;
  is_sponsored: boolean;
  impressions: number;
  views: number;
  unique_viewers: number;
  rewatches: number;
  rewatch_rate: number;
  watch_time_seconds: number;
  avg_watch_duration_sec: number;
  completion_rate: number;
  likes: number;
  comments: number;
  shares: number;
  saves: number;
  clicks: number;
  total_engagement: number;
  engagement_rate: number;
  growth_views: number;
}

export interface CreatorContentListOut {
  items: CreatorContentItemOut[];
  total_count: number;
  has_more: boolean;
  next_cursor?: string | null;
  sort: ContentSortKey;
  post_type?: string | null;
}

export interface CreatorContentDetailOut {
  content: CreatorContentItemOut;
  daily_series: AnalyticsTimeSeriesPointOut[];
  retention_milestones: Array<{ label: string; viewers_count: number; retention_pct: number }>;
  surface_breakdown: Array<{ surface: string; views: number; impressions: number }>;
  data_availability_note?: string | null;
}

export interface CreatorAudienceInsightsOut {
  range_key: AnalyticsRangeKey;
  start_date: string;
  end_date: string;
  followers_gained: number;
  followers_lost: number;
  net_follower_growth: number;
  total_followers: number;
  returning_viewers: number;
  new_viewers: number;
  hourly_activity: Array<{
    hour_utc: number;
    label: string;
    views: number;
    engagements: number;
    profile_visits: number;
  }>;
  follower_growth_series: AnalyticsTimeSeriesPointOut[];
  top_performing_content: CreatorContentItemOut[];
  privacy_notice: string;
}

export interface AnalyticsExportOut {
  id: string;
  status: string;
  range_key: string;
  start_date: string;
  end_date: string;
  row_count: number;
  file_size_bytes?: number | null;
  download_url?: string | null;
  expires_at?: string | null;
  error_message?: string | null;
  created_at: string;
  completed_at?: string | null;
}

export interface AdminPlatformAnalyticsOut {
  dau: number;
  wau: number;
  mau: number;
  published_volume: number;
  views_volume: number;
  impressions_volume: number;
  engagement_volume: number;
  ingestion_errors_count: number;
  failed_jobs_count: number;
  daily_series: Array<{
    stat_date: string;
    dau: number;
    wau: number;
    mau: number;
    published_count: number;
    impressions_count: number;
    views_count: number;
    engagements_count: number;
    ingestion_errors_count: number;
  }>;
  recent_errors: Array<{
    id: string;
    event_type: string;
    error_code: string;
    reason: string;
    surface: string;
    created_at: string;
  }>;
  recent_jobs: Array<{
    id: string;
    job_type: string;
    scope_key: string;
    status: string;
    attempts: number;
    max_attempts: number;
    records_processed: number;
    error_message?: string | null;
    started_at: string;
    completed_at?: string | null;
  }>;
}

export interface AnalyticsFilterParams {
  range: AnalyticsRangeKey;
  startDate?: string;
  endDate?: string;
  tzOffset?: number;
  refresh?: boolean;
}

function buildRangeQuery(params: AnalyticsFilterParams): string {
  const sp = new URLSearchParams();
  sp.set("range", params.range);
  if (params.range === "custom" && params.startDate && params.endDate) {
    sp.set("start_date", params.startDate);
    sp.set("end_date", params.endDate);
  }
  if (typeof params.tzOffset === "number") {
    sp.set("tz_offset", String(params.tzOffset));
  }
  if (params.refresh) {
    sp.set("refresh", "true");
  }
  return sp.toString();
}

export function getClientTzOffsetMinutes(): number {
  if (typeof window === "undefined") return 0;
  return -new Date().getTimezoneOffset();
}

export function formatWatchDuration(seconds: number): string {
  const s = Math.max(0, Math.round(seconds));
  const hrs = Math.floor(s / 3600);
  const mins = Math.floor((s % 3600) / 60);
  const rem = s % 60;
  if (hrs > 0) return `${hrs}g ${mins}p`;
  if (mins > 0) return `${mins}p ${rem}s`;
  return `${rem}s`;
}

export function formatPctRatio(ratio: number): string {
  if (!Number.isFinite(ratio) || ratio <= 0) return "0.0%";
  return `${(ratio * 100).toFixed(1)}%`;
}

export async function getCreatorAnalyticsOverview(params: AnalyticsFilterParams) {
  return apiFetch<CreatorOverviewResponseOut>(
    `/creator/analytics/overview?${buildRangeQuery(params)}`,
    { cache: "no-store" }
  );
}

export async function getCreatorTimeseries(
  params: AnalyticsFilterParams & { granularity: AnalyticsGranularity }
) {
  const qs = new URLSearchParams(buildRangeQuery(params));
  qs.set("granularity", params.granularity);
  return apiFetch<CreatorTimeSeriesOut>(`/creator/analytics/timeseries?${qs.toString()}`, {
    cache: "no-store",
  });
}

export async function listCreatorAnalyticsContent(
  params: AnalyticsFilterParams & {
    postType?: string;
    sort?: ContentSortKey;
    q?: string;
    cursor?: string | null;
    limit?: number;
  }
) {
  const qs = new URLSearchParams(buildRangeQuery(params));
  if (params.postType && params.postType !== "ALL") qs.set("type", params.postType);
  if (params.sort) qs.set("sort", params.sort);
  if (params.q && params.q.trim()) qs.set("q", params.q.trim());
  if (params.cursor) qs.set("cursor", params.cursor);
  qs.set("limit", String(params.limit ?? 20));
  return apiFetch<CreatorContentListOut>(`/creator/analytics/content?${qs.toString()}`, {
    cache: "no-store",
  });
}

export async function getCreatorContentDetail(
  contentId: string,
  params: AnalyticsFilterParams
) {
  return apiFetch<CreatorContentDetailOut>(
    `/creator/analytics/content/${contentId}?${buildRangeQuery(params)}`,
    { cache: "no-store" }
  );
}

export async function getCreatorAudienceInsights(params: AnalyticsFilterParams) {
  return apiFetch<CreatorAudienceInsightsOut>(
    `/creator/analytics/audience?${buildRangeQuery(params)}`,
    { cache: "no-store" }
  );
}

export async function createCreatorAnalyticsExport(payload: {
  range_key: AnalyticsRangeKey;
  start_date?: string;
  end_date?: string;
  post_type?: string | null;
}) {
  return apiFetch<AnalyticsExportOut>("/creator/analytics/export", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function listCreatorAnalyticsExports() {
  return apiFetch<AnalyticsExportOut[]>("/creator/analytics/export", { cache: "no-store" });
}

export async function downloadCreatorCsvExport(downloadUrl: string, exportId: string) {
  const { access } = getStoredTokens();
  const resolved = downloadUrl.startsWith("http")
    ? downloadUrl
    : `${API_BASE}${downloadUrl.replace(/^\/api\/v1/, "")}`;
  const res = await fetch(resolved, {
    credentials: "include",
    headers: access ? { Authorization: `Bearer ${access}` } : {},
  });
  if (!res.ok) {
    throw new Error("Không thể tải báo cáo CSV.");
  }
  const blob = await res.blob();
  const objUrl = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = objUrl;
  a.download = `vyro-creator-analytics-${exportId}.csv`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(objUrl);
}

export async function getAdminPlatformAnalytics(days = 14, refresh = false) {
  return apiFetch<AdminPlatformAnalyticsOut>(
    `/admin/analytics/overview?days=${days}&refresh=${refresh ? "true" : "false"}`,
    { cache: "no-store" }
  );
}

export async function triggerAdminPlatformAggregation(days = 30) {
  return apiFetch<{ id: string; status: string; records_processed: number }>(
    `/admin/analytics/aggregate?days=${days}`,
    { method: "POST" }
  );
}
