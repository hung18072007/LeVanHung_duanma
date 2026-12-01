import type { PostOut } from "@/lib/api-client";

export function normalizeUtcTimestamp(isoDate: string): number {
  const trimmed = isoDate.trim();
  const hasTz = /(?:Z|[+-]\d{2}:?\d{2})$/i.test(trimmed);
  const normalized = !hasTz && /^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}/.test(trimmed)
    ? `${trimmed.replace(" ", "T")}Z`
    : trimmed;
  return new Date(normalized).getTime();
}

export function formatRelativeTime(isoDate: string, nowMs: number = Date.now()): string {
  const ts = normalizeUtcTimestamp(isoDate);
  if (Number.isNaN(ts)) return "";
  const diffSec = Math.max(0, Math.floor((nowMs - ts) / 1000));
  if (diffSec < 60) return "Vừa xong";
  const diffMin = Math.floor(diffSec / 60);
  if (diffMin < 60) return `${diffMin} phút trước`;
  const diffHr = Math.floor(diffMin / 60);
  if (diffHr < 24) return `${diffHr} giờ trước`;
  const diffDay = Math.floor(diffHr / 24);
  if (diffDay < 30) return `${diffDay} ngày trước`;
  return new Date(ts).toLocaleDateString("vi-VN");
}

export function applyOptimisticLike(post: PostOut): PostOut {
  const nextLike = !post.is_liked;
  return {
    ...post,
    is_liked: nextLike,
    likes_count: Math.max(0, post.likes_count + (nextLike ? 1 : -1)),
  };
}

export function applyOptimisticBookmark(post: PostOut): PostOut {
  const nextSave = !post.is_bookmarked;
  return {
    ...post,
    is_bookmarked: nextSave,
    bookmarks_count: Math.max(0, post.bookmarks_count + (nextSave ? 1 : -1)),
  };
}

export function extractHashtagsFromText(text: string): string[] {
  const matches = text.match(/#([a-zA-Z0-9_\u00C0-\u024F\u1E00-\u1EFF]{1,50})/g) ?? [];
  const seen = new Set<string>();
  const out: string[] = [];
  for (const m of matches) {
    const clean = m.slice(1);
    const key = clean.toLowerCase();
    if (!seen.has(key)) {
      seen.add(key);
      out.push(clean);
    }
  }
  return out;
}

export function moveArrayItem<T>(items: T[], fromIndex: number, toIndex: number): T[] {
  if (fromIndex < 0 || toIndex < 0 || fromIndex >= items.length || toIndex >= items.length) {
    return items;
  }
  const copy = [...items];
  const [moved] = copy.splice(fromIndex, 1);
  copy.splice(toIndex, 0, moved);
  return copy;
}
