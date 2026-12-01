"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import {
  apiFetch,
  type HashtagOut,
  type InteractionCountOut,
  type PostOut,
  type UserSummary,
} from "@/lib/api-client";
import { applyOptimisticBookmark, applyOptimisticLike } from "@/lib/social-helpers";

export type FeedTab = "for-you" | "recommended" | "following" | "trending";

interface RecommendationFeedOut {
  personalized: boolean;
  signal_count: number;
  items: { post: PostOut; relevance_score: number; match_reason: string }[];
}

export function useTrendingHashtags(limit = 8) {
  const [hashtags, setHashtags] = useState<HashtagOut[]>([]);

  const reload = useCallback(async () => {
    const res = await apiFetch<HashtagOut[]>(`/hashtags/trending?limit=${limit}`);
    if (res.success && res.data) {
      setHashtags(res.data);
    }
  }, [limit]);

  useEffect(() => {
    void reload();
  }, [reload]);

  return { hashtags, reload };
}

export function useSuggestedUsers(limit = 5) {
  const [suggestions, setSuggestions] = useState<UserSummary[]>([]);

  const reload = useCallback(async () => {
    const res = await apiFetch<UserSummary[]>(`/users/suggestions?limit=${limit}`);
    if (res.success && res.data) {
      setSuggestions(res.data);
    }
  }, [limit]);

  useEffect(() => {
    void reload();
  }, [reload]);

  return { suggestions, setSuggestions, reload };
}

export function useFollowUser() {
  const [busyUserIds, setBusyUserIds] = useState<Record<string, boolean>>({});

  const followUser = useCallback(async (userId: string, currentlyFollowing: boolean) => {
    setBusyUserIds((prev) => ({ ...prev, [userId]: true }));
    try {
      const res = await apiFetch<{
        following_status: "NONE" | "PENDING" | "ACCEPTED";
        followers_count: number;
      }>(`/users/${userId}/follow`, {
        method: currentlyFollowing ? "DELETE" : "POST",
      });
      return res;
    } finally {
      setBusyUserIds((prev) => ({ ...prev, [userId]: false }));
    }
  }, []);

  return { followUser, busyUserIds };
}

export function useFeed(tab: FeedTab) {
  const [posts, setPosts] = useState<PostOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [nextCursor, setNextCursor] = useState<string | null>(null);
  const [hasMore, setHasMore] = useState(false);
  const [recMeta, setRecMeta] = useState<{ personalized: boolean; signals: number } | null>(null);
  const loadingMoreLock = useRef(false);

  const loadInitial = useCallback(async () => {
    setLoading(true);
    setError(null);
    setNextCursor(null);
    setHasMore(false);
    try {
      if (tab === "recommended") {
        const recRes = await apiFetch<RecommendationFeedOut>("/recommendations/for-you?limit=15");
        if (!recRes.success || !recRes.data) {
          setError(recRes.error?.message || "Không thể tải gợi ý Two-Tower.");
          setPosts([]);
        } else {
          setPosts(recRes.data.items.map((it) => it.post));
          setRecMeta({
            personalized: recRes.data.personalized,
            signals: recRes.data.signal_count,
          });
        }
        return;
      }

      setRecMeta(null);
      const endpoint = tab === "following" ? "/feed/following?limit=15" : "/feed/for-you?limit=15";
      const res = await apiFetch<PostOut[]>(endpoint);
      if (!res.success || !res.data) {
        setError(res.error?.message || "Không thể tải bảng tin.");
        setPosts([]);
        return;
      }
      const list =
        tab === "trending"
          ? [...res.data].sort(
              (a, b) => b.views_count + b.likes_count * 2 - (a.views_count + a.likes_count * 2)
            )
          : res.data;
      setPosts(list);
      setNextCursor(res.meta.next_cursor ?? null);
      setHasMore(Boolean(res.meta.has_more && tab !== "trending"));
    } catch {
      setError("Lỗi kết nối máy chủ khi tải bảng tin.");
    } finally {
      setLoading(false);
    }
  }, [tab]);

  const loadMore = useCallback(async () => {
    if (!hasMore || !nextCursor || loadingMoreLock.current || tab === "recommended" || tab === "trending") {
      return;
    }
    loadingMoreLock.current = true;
    setLoadingMore(true);
    try {
      const base = tab === "following" ? "/feed/following" : "/feed/for-you";
      const res = await apiFetch<PostOut[]>(
        `${base}?limit=15&cursor=${encodeURIComponent(nextCursor)}`
      );
      if (res.success && res.data) {
        setPosts((prev) => {
          const seen = new Set(prev.map((p) => p.id));
          const uniqueNew = res.data!.filter((p) => !seen.has(p.id));
          return [...prev, ...uniqueNew];
        });
        setNextCursor(res.meta.next_cursor ?? null);
        setHasMore(Boolean(res.meta.has_more));
      }
    } finally {
      loadingMoreLock.current = false;
      setLoadingMore(false);
    }
  }, [hasMore, nextCursor, tab]);

  useEffect(() => {
    void loadInitial();
  }, [loadInitial]);

  return {
    posts,
    setPosts,
    loading,
    loadingMore,
    error,
    hasMore,
    recMeta,
    reload: loadInitial,
    loadMore,
  };
}

export function usePostInteractions(
  setPosts: React.Dispatch<React.SetStateAction<PostOut[]>>,
  onError?: (msg: string) => void
) {
  const toggleLike = useCallback(
    async (post: PostOut) => {
      const snapshot = post;
      const optimistic = applyOptimisticLike(post);
      setPosts((prev) => prev.map((p) => (p.id === post.id ? optimistic : p)));
      try {
        const res = await apiFetch<InteractionCountOut>(`/posts/${post.id}/like`, {
          method: optimistic.is_liked ? "POST" : "DELETE",
        });
        if (!res.success || !res.data) {
          // Rollback khi API thất bại
          setPosts((prev) => prev.map((p) => (p.id === post.id ? snapshot : p)));
          onError?.(res.error?.message || "Không thể cập nhật lượt thích.");
          return;
        }
        setPosts((prev) =>
          prev.map((p) =>
            p.id === post.id
              ? { ...p, is_liked: res.data!.active, likes_count: res.data!.count }
              : p
          )
        );
      } catch {
        setPosts((prev) => prev.map((p) => (p.id === post.id ? snapshot : p)));
        onError?.("Lỗi mạng khi cập nhật lượt thích.");
      }
    },
    [setPosts, onError]
  );

  const toggleBookmark = useCallback(
    async (post: PostOut) => {
      const snapshot = post;
      const optimistic = applyOptimisticBookmark(post);
      setPosts((prev) => prev.map((p) => (p.id === post.id ? optimistic : p)));
      try {
        const res = await apiFetch<InteractionCountOut>(`/posts/${post.id}/bookmark`, {
          method: optimistic.is_bookmarked ? "POST" : "DELETE",
        });
        if (!res.success || !res.data) {
          setPosts((prev) => prev.map((p) => (p.id === post.id ? snapshot : p)));
          onError?.(res.error?.message || "Không thể lưu bài viết.");
          return;
        }
        setPosts((prev) =>
          prev.map((p) =>
            p.id === post.id
              ? { ...p, is_bookmarked: res.data!.active, bookmarks_count: res.data!.count }
              : p
          )
        );
      } catch {
        setPosts((prev) => prev.map((p) => (p.id === post.id ? snapshot : p)));
        onError?.("Lỗi mạng khi lưu bài viết.");
      }
    },
    [setPosts, onError]
  );

  return { toggleLike, toggleBookmark };
}
