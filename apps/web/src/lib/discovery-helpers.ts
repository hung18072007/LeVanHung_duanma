import type { SearchScopeType, SearchSortMode, TrendingWindow } from "@/lib/discovery-api";

export const SEARCH_SCOPE_TABS: { id: SearchScopeType; label: string }[] = [
  { id: "all", label: "Tất cả" },
  { id: "users", label: "Tài khoản" },
  { id: "videos", label: "Video" },
  { id: "images", label: "Ảnh" },
  { id: "posts", label: "Bài viết" },
  { id: "hashtags", label: "Hashtag" },
  { id: "comments", label: "Bình luận" },
];

export const SEARCH_SORT_OPTIONS: { id: SearchSortMode; label: string }[] = [
  { id: "relevant", label: "Liên quan nhất" },
  { id: "recent", label: "Mới nhất" },
  { id: "viewed", label: "Nhiều lượt xem" },
  { id: "liked", label: "Nhiều lượt thích" },
];

export const TRENDING_WINDOW_OPTIONS: { id: TrendingWindow; label: string }[] = [
  { id: "1h", label: "1 giờ" },
  { id: "6h", label: "6 giờ" },
  { id: "24h", label: "24 giờ" },
  { id: "7d", label: "7 ngày" },
];

export function normalizeTagSlug(raw: string): string {
  return decodeURIComponent(raw).replace(/^#/, "").trim().toLowerCase();
}

export function formatCompactNumber(value: number): string {
  if (!Number.isFinite(value) || value < 0) return "0";
  if (value >= 1_000_000) return `${(value / 1_000_000).toFixed(1).replace(/\.0$/, "")}M`;
  if (value >= 1_000) return `${(value / 1_000).toFixed(1).replace(/\.0$/, "")}K`;
  return String(Math.round(value));
}

export function buildSearchUrlParams(input: {
  q: string;
  type: SearchScopeType;
  sort: SearchSortMode;
  verifiedOnly?: boolean;
  category?: string;
  days?: number | null;
}): string {
  const sp = new URLSearchParams();
  if (input.q.trim()) sp.set("q", input.q.trim());
  if (input.type !== "all") sp.set("type", input.type);
  if (input.sort !== "relevant") sp.set("sort", input.sort);
  if (input.verifiedOnly) sp.set("verified_only", "1");
  if (input.category?.trim()) sp.set("category", input.category.trim());
  if (input.days && input.days > 0) sp.set("days", String(input.days));
  return sp.toString();
}
