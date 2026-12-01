"use client";

import { RefreshCw, Search, Send, Sparkles } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { PostCard } from "@/components/feed/PostCard";
import { AppShell } from "@/components/shell/AppShell";
import { BottomSheet } from "@/components/ui/BottomSheet";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import {
  apiFetch,
  type CommentOut,
  type HashtagOut,
  type InteractionCountOut,
  type PostOut,
} from "@/lib/api-client";
import { useAuth } from "@/lib/auth-store";
import { cn } from "@/lib/utils";

interface RecommendationFeedOut {
  personalized: boolean;
  signal_count: number;
  items: { post: PostOut; relevance_score: number; match_reason: string }[];
}

export default function FeedPage() {
  const { user } = useAuth();
  const [tab, setTab] = useState<"for-you" | "recommended" | "following">("for-you");
  const [posts, setPosts] = useState<PostOut[]>([]);
  const [recMeta, setRecMeta] = useState<{ personalized: boolean; signals: number } | null>(null);
  const [trending, setTrending] = useState<HashtagOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [muted, setMuted] = useState(true);
  const [activePostId, setActivePostId] = useState<string | null>(null);

  // Comments Drawer State
  const [commentPost, setCommentPost] = useState<PostOut | null>(null);
  const [comments, setComments] = useState<CommentOut[]>([]);
  const [commentText, setCommentText] = useState("");
  const [commentLoading, setCommentLoading] = useState(false);

  const loadFeed = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const trendPromise = apiFetch<HashtagOut[]>("/hashtags/trending?limit=8");
      if (tab === "recommended") {
        const [recRes, trendRes] = await Promise.all([
          apiFetch<RecommendationFeedOut>("/recommendations/for-you?limit=15"),
          trendPromise,
        ]);
        if (!recRes.success || !recRes.data) {
          setError(recRes.error?.message || "Không thể tải gợi ý Two-Tower.");
          setPosts([]);
        } else {
          const recPosts = recRes.data.items.map((it) => it.post);
          setPosts(recPosts);
          setActivePostId(recPosts[0]?.id ?? null);
          setRecMeta({
            personalized: recRes.data.personalized,
            signals: recRes.data.signal_count,
          });
        }
        if (trendRes.success && trendRes.data) setTrending(trendRes.data);
        return;
      }

      setRecMeta(null);
      const endpoint = tab === "for-you" ? "/feed/for-you?limit=15" : "/feed/following?limit=15";
      const [feedRes, trendRes] = await Promise.all([
        apiFetch<PostOut[]>(endpoint),
        trendPromise,
      ]);
      if (!feedRes.success || !feedRes.data) {
        setError(feedRes.error?.message || "Không thể tải bảng tin.");
        setPosts([]);
      } else {
        setPosts(feedRes.data);
        setActivePostId(feedRes.data[0]?.id ?? null);
      }
      if (trendRes.success && trendRes.data) {
        setTrending(trendRes.data);
      }
    } catch {
      setError("Lỗi kết nối máy chủ khi tải bảng tin.");
    } finally {
      setLoading(false);
    }
  }, [tab]);

  useEffect(() => {
    void loadFeed();
  }, [loadFeed]);

  const handleLike = async (post: PostOut) => {
    if (!user) return;
    const nextLike = !post.is_liked;
    setPosts((prev) =>
      prev.map((p) =>
        p.id === post.id
          ? { ...p, is_liked: nextLike, likes_count: Math.max(0, p.likes_count + (nextLike ? 1 : -1)) }
          : p
      )
    );
    const res = await apiFetch<InteractionCountOut>(`/posts/${post.id}/like`, {
      method: nextLike ? "POST" : "DELETE",
    });
    if (res.success && res.data) {
      setPosts((prev) =>
        prev.map((p) => (p.id === post.id ? { ...p, likes_count: res.data!.count } : p))
      );
    }
  };

  const handleBookmark = async (post: PostOut) => {
    if (!user) return;
    const nextSave = !post.is_bookmarked;
    setPosts((prev) =>
      prev.map((p) =>
        p.id === post.id
          ? {
              ...p,
              is_bookmarked: nextSave,
              bookmarks_count: Math.max(0, p.bookmarks_count + (nextSave ? 1 : -1)),
            }
          : p
      )
    );
    await apiFetch(`/posts/${post.id}/bookmark`, { method: nextSave ? "POST" : "DELETE" });
  };

  const handleShare = async (post: PostOut) => {
    const shareUrl = `${window.location.origin}/post/${post.id}`;
    if (navigator.clipboard) await navigator.clipboard.writeText(shareUrl).catch(() => {});
    const res = await apiFetch<InteractionCountOut>(`/posts/${post.id}/share`, { method: "POST" });
    if (res.success && res.data) {
      setPosts((prev) =>
        prev.map((p) => (p.id === post.id ? { ...p, shares_count: res.data!.count } : p))
      );
    }
  };

  const openComments = async (post: PostOut) => {
    setCommentPost(post);
    setCommentLoading(true);
    const res = await apiFetch<CommentOut[]>(`/posts/${post.id}/comments?limit=30`);
    setComments(res.success && res.data ? res.data : []);
    setCommentLoading(false);
  };

  const submitComment = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!commentPost || !commentText.trim() || !user) return;
    const res = await apiFetch<CommentOut>(`/posts/${commentPost.id}/comments`, {
      method: "POST",
      body: JSON.stringify({ content: commentText.trim() }),
    });
    if (res.success && res.data) {
      setComments((prev) => [res.data!, ...prev]);
      setCommentText("");
      setPosts((prev) =>
        prev.map((p) =>
          p.id === commentPost.id ? { ...p, comments_count: p.comments_count + 1 } : p
        )
      );
    }
  };

  const handleWatchReport = useCallback(
    (postId: string, watchedMs: number, durationMs: number | null) => {
      void apiFetch("/feed/watch-events", {
        method: "POST",
        body: JSON.stringify({
          events: [
            {
              post_id: postId,
              watch_duration_ms: watchedMs,
              video_duration_ms: durationMs,
              source_feed: tab === "for-you" ? "FOR_YOU" : "FOLLOWING",
            },
          ],
        }),
      });
    },
    [tab]
  );

  const rightPanel = (
    <div className="space-y-5">
      <Link
        href="/search"
        className="flex items-center gap-2.5 rounded-xl border vyro-border bg-elevated px-3.5 py-2.5 text-sm text-ink-secondary hover:text-ink-primary"
      >
        <Search className="h-4 w-4" />
        <span>Tìm tài khoản, video, #tag...</span>
      </Link>

      <div className="rounded-2xl border vyro-border bg-surface p-4">
        <h2 className="font-display text-sm font-semibold">Hashtag xu hướng</h2>
        {trending.length === 0 ? (
          <p className="mt-3 text-xs text-ink-secondary">Chưa có hashtag xu hướng.</p>
        ) : (
          <ul className="mt-3 space-y-2.5">
            {trending.map((t) => (
              <li key={t.tag} className="flex items-center justify-between text-xs">
                <Link
                  href={`/explore?tag=${encodeURIComponent(t.tag)}`}
                  className="font-medium text-brand-pulse hover:underline"
                >
                  #{t.display_tag}
                </Link>
                <span className="font-mono text-ink-secondary">{t.posts_count} bài</span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );

  return (
    <AppShell activeNav="feed" rightPanel={rightPanel}>
      <div className="mx-auto max-w-xl px-4 py-5">
        {/* Top Sticky Tab Switcher */}
        <div className="sticky top-0 z-30 mb-5 flex items-center justify-between rounded-2xl border vyro-border bg-surface/90 px-3 py-2 backdrop-blur-lg">
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={() => setTab("for-you")}
              className={cn(
                "rounded-xl px-3.5 py-1.5 text-sm font-medium transition-colors",
                tab === "for-you"
                  ? "bg-brand-indigo text-white"
                  : "text-ink-secondary hover:text-ink-primary"
              )}
            >
              Dành cho bạn
            </button>
            <button
              type="button"
              onClick={() => setTab("recommended")}
              className={cn(
                "rounded-xl px-3 py-1.5 text-sm font-medium transition-colors inline-flex items-center gap-1",
                tab === "recommended"
                  ? "bg-brand-indigo text-white"
                  : "text-ink-secondary hover:text-ink-primary"
              )}
            >
              <Sparkles className="h-3.5 w-3.5" /> Đề xuất AI
            </button>
            <button
              type="button"
              onClick={() => setTab("following")}
              className={cn(
                "rounded-xl px-3.5 py-1.5 text-sm font-medium transition-colors",
                tab === "following"
                  ? "bg-brand-indigo text-white"
                  : "text-ink-secondary hover:text-ink-primary"
              )}
            >
              Đang theo dõi
            </button>
          </div>

          <div className="flex items-center gap-2">
            <Link
              href="/search"
              aria-label="Tìm kiếm"
              className="xl:hidden rounded-xl p-2 text-ink-secondary hover:bg-white/10"
            >
              <Search className="h-4 w-4" />
            </Link>
            <button
              type="button"
              onClick={() => void loadFeed()}
              aria-label="Làm mới"
              className="rounded-xl p-2 text-ink-secondary hover:bg-white/10"
            >
              <RefreshCw className="h-4 w-4" />
            </button>
          </div>
        </div>

        {/* Feed Content States */}
        {recMeta && (
          <div className="mb-3 rounded-xl border vyro-border bg-surface px-3.5 py-2 text-xs text-ink-secondary flex items-center justify-between">
            <span>
              Two-Tower Ranking:{" "}
              <strong className="text-brand-pulse">
                {recMeta.personalized ? `Cá nhân hóa (${recMeta.signals} tín hiệu)` : "Xu hướng chung"}
              </strong>
            </span>
          </div>
        )}
        {loading ? (
          <div className="space-y-5">
            {[1, 2].map((i) => (
              <div
                key={i}
                className="h-[420px] rounded-3xl border vyro-border bg-surface animate-pulse"
              />
            ))}
          </div>
        ) : error ? (
          <div className="rounded-3xl border vyro-border bg-surface p-8 text-center">
            <p className="text-sm text-red-300">{error}</p>
            <Button variant="secondary" className="mt-4" onClick={() => void loadFeed()}>
              Thử lại
            </Button>
          </div>
        ) : posts.length === 0 ? (
          <div className="rounded-3xl border vyro-border bg-surface p-8 text-center">
            <p className="font-display text-lg font-semibold">
              {tab === "following"
                ? "Bạn chưa theo dõi nhà sáng tạo nào có bài mới"
                : "Chưa có bài đăng nào trên bảng tin"}
            </p>
            <p className="mt-2 text-sm text-ink-secondary">
              {user
                ? "Hãy đăng bài viết đầu tiên hoặc khám phá thêm nội dung nổi bật."
                : "Đăng nhập để tạo bài viết và theo dõi bạn bè."}
            </p>
            <div className="mt-5 flex justify-center gap-3">
              <Link href={user ? "/create" : "/login"}>
                <Button>{user ? "Tạo bài ngay" : "Đăng nhập"}</Button>
              </Link>
              <Link href="/explore">
                <Button variant="secondary">Khám phá</Button>
              </Link>
            </div>
          </div>
        ) : (
          <div className="space-y-6">
            {posts.map((post) => (
              <div key={post.id} onMouseEnter={() => setActivePostId(post.id)}>
                <PostCard
                  post={post}
                  active={activePostId === post.id}
                  muted={muted}
                  onToggleMute={() => setMuted((m) => !m)}
                  onLike={handleLike}
                  onBookmark={handleBookmark}
                  onShare={handleShare}
                  onOpenComments={openComments}
                  onWatchReport={handleWatchReport}
                />
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Quick Comments BottomSheet */}
      <BottomSheet
        open={Boolean(commentPost)}
        onClose={() => setCommentPost(null)}
        title={`Bình luận (${commentPost?.comments_count ?? 0})`}
      >
        <div className="max-h-[52dvh] overflow-y-auto space-y-3 pr-1">
          {commentLoading ? (
            <p className="text-xs text-ink-secondary">Đang tải bình luận...</p>
          ) : comments.length === 0 ? (
            <p className="text-xs text-ink-secondary">Hãy là người đầu tiên bình luận!</p>
          ) : (
            comments.map((c) => (
              <div key={c.id} className="rounded-xl border vyro-border bg-surface p-3 text-sm">
                <div className="flex items-center justify-between text-xs text-ink-secondary">
                  <span className="font-semibold text-ink-primary">@{c.author.username}</span>
                  {c.is_pinned && <span className="text-brand-pulse">Đã ghim</span>}
                </div>
                <p className="mt-1 text-ink-primary/95">{c.content}</p>
              </div>
            ))
          )}
        </div>

        {user ? (
          <form onSubmit={submitComment} className="mt-4 flex items-center gap-2">
            <div className="flex-1">
              <Input
                placeholder="Viết bình luận..."
                value={commentText}
                onChange={(e) => setCommentText(e.target.value)}
              />
            </div>
            <Button type="submit" size="md" aria-label="Gửi bình luận">
              <Send className="h-4 w-4" />
            </Button>
          </form>
        ) : (
          <p className="mt-4 text-xs text-ink-secondary">
            <Link href="/login" className="text-brand-pulse underline">
              Đăng nhập
            </Link>{" "}
            để tham gia bình luận.
          </p>
        )}
      </BottomSheet>
    </AppShell>
  );
}
