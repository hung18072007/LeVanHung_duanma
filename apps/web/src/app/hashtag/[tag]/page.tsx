"use client";

import { ArrowLeft, Hash } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { EmptyState, ErrorState } from "@/components/feedback/States";
import { PostCard } from "@/components/feed/PostCard";
import { AppShell } from "@/components/shell/AppShell";
import { FeedCardSkeleton } from "@/components/ui/Skeleton";
import { Tabs } from "@/components/ui/Tabs";
import { useToast } from "@/components/ui/Toast";
import { usePostInteractions } from "@/hooks/useSocialFeed";
import { apiFetch, type InteractionCountOut, type PostOut } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-store";

const SORT_TABS = [
  { id: "top", label: "Nổi bật" },
  { id: "recent", label: "Mới nhất" },
] as const;

export default function HashtagDetailPage() {
  const params = useParams<{ tag: string }>();
  const rawTag = decodeURIComponent(params.tag || "");
  const { user } = useAuth();
  const { showToast } = useToast();
  const [sort, setSort] = useState<"top" | "recent">("top");
  const [posts, setPosts] = useState<PostOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const { toggleLike, toggleBookmark } = usePostInteractions(setPosts, (msg) =>
    showToast({ title: msg, variant: "error" })
  );

  const loadPosts = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiFetch<PostOut[]>(
        `/hashtags/${encodeURIComponent(rawTag)}/posts?sort=${sort}&limit=30`
      );
      if (!res.success || !res.data) {
        setError(res.error?.message || "Không thể tải danh sách bài viết theo hashtag.");
        setPosts([]);
        return;
      }
      setPosts(res.data);
    } catch {
      setError("Lỗi kết nối máy chủ.");
    } finally {
      setLoading(false);
    }
  }, [rawTag, sort]);

  useEffect(() => {
    void loadPosts();
  }, [loadPosts]);

  const handleShare = async (post: PostOut) => {
    const res = await apiFetch<InteractionCountOut>(`/posts/${post.id}/share`, { method: "POST" });
    if (res.success && res.data) {
      setPosts((prev) =>
        prev.map((p) => (p.id === post.id ? { ...p, shares_count: res.data!.count } : p))
      );
      if (typeof window !== "undefined" && navigator.clipboard) {
        await navigator.clipboard.writeText(`${window.location.origin}/post/${post.id}`);
        showToast({ title: "Đã sao chép liên kết bài viết", variant: "success" });
      }
    }
  };

  return (
    <AppShell activeNav="explore">
      <div className="mx-auto max-w-xl px-4 py-6 space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-3xl border vyro-border bg-surface p-5">
          <div>
            <Link
              href="/explore"
              className="inline-flex items-center gap-1.5 text-xs text-ink-secondary hover:text-ink-primary"
            >
              <ArrowLeft className="h-3.5 w-3.5" /> Khám phá
            </Link>
            <h1 className="mt-2 font-display text-2xl font-bold flex items-center gap-2">
              <Hash className="h-6 w-6 text-brand-pulse" />
              {rawTag}
            </h1>
            <p className="text-xs text-ink-secondary mt-1">
              {posts.length} bài viết công khai đang gắn #{rawTag}
            </p>
          </div>
          <Tabs items={SORT_TABS} active={sort} onChange={setSort} layoutId="hashtag-sort-tabs" />
        </div>

        {loading ? (
          <div className="space-y-4">
            <FeedCardSkeleton />
            <FeedCardSkeleton />
          </div>
        ) : error ? (
          <ErrorState message={error} onRetry={() => void loadPosts()} />
        ) : posts.length === 0 ? (
          <EmptyState
            title={`Chưa có bài viết công khai cho #${rawTag}`}
            description="Hãy đăng bài viết mới và gắn hashtag này để khởi tạo chủ đề."
          />
        ) : (
          <div className="space-y-6">
            {posts.map((post) => (
              <PostCard
                key={post.id}
                post={post}
                isOwner={user?.id === post.author.id}
                onLike={(p) => {
                  if (user) void toggleLike(p);
                }}
                onBookmark={(p) => {
                  if (user) void toggleBookmark(p);
                }}
                onShare={(p) => void handleShare(p)}
                onOpenComments={(p) => {
                  window.location.href = `/post/${p.id}`;
                }}
              />
            ))}
          </div>
        )}
      </div>
    </AppShell>
  );
}
