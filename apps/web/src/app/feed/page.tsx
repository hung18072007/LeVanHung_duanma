"use client";

import { Copy, RefreshCw, Search, Send } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { EmptyState, ErrorState } from "@/components/feedback/States";
import { PostCard } from "@/components/feed/PostCard";
import { AppShell } from "@/components/shell/AppShell";
import { BottomSheet } from "@/components/ui/BottomSheet";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { Modal } from "@/components/ui/Modal";
import { FeedCardSkeleton } from "@/components/ui/Skeleton";
import { Tabs } from "@/components/ui/Tabs";
import { useToast } from "@/components/ui/Toast";
import {
  apiFetch,
  type CommentOut,
  type HashtagOut,
  type InteractionCountOut,
  type PostOut,
} from "@/lib/api-client";
import { useAuth } from "@/lib/auth-store";

interface RecommendationFeedOut {
  personalized: boolean;
  signal_count: number;
  items: { post: PostOut; relevance_score: number; match_reason: string }[];
}

const FEED_TABS = [
  { id: "for-you", label: "Cho bạn" },
  { id: "recommended", label: "AI Gợi ý" },
  { id: "following", label: "Theo dõi" },
  { id: "trending", label: "Xu hướng" },
] as const;

export default function FeedPage() {
  const { user } = useAuth();
  const { showToast } = useToast();
  const [tab, setTab] = useState<"for-you" | "recommended" | "following" | "trending">("for-you");
  const [posts, setPosts] = useState<PostOut[]>([]);
  const [recMeta, setRecMeta] = useState<{ personalized: boolean; signals: number } | null>(null);
  const [trending, setTrending] = useState<HashtagOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [muted, setMuted] = useState(true);
  const [activePostId, setActivePostId] = useState<string | null>(null);
  const [sharePost, setSharePost] = useState<PostOut | null>(null);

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
      const endpoint = tab === "following" ? "/feed/following?limit=15" : "/feed/for-you?limit=24";
      const [feedRes, trendRes] = await Promise.all([
        apiFetch<PostOut[]>(endpoint),
        trendPromise,
      ]);
      if (!feedRes.success || !feedRes.data) {
        setError(feedRes.error?.message || "Không thể tải bảng tin.");
        setPosts([]);
      } else {
        const list =
          tab === "trending"
            ? [...feedRes.data].sort(
                (a, b) =>
                  b.views_count + b.likes_count * 2 - (a.views_count + a.likes_count * 2)
              )
            : feedRes.data;
        setPosts(list);
        setActivePostId(list[0]?.id ?? null);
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
    setSharePost(post);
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
      setCommentPost((prev) =>
        prev ? { ...prev, comments_count: prev.comments_count + 1 } : prev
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
        <div className="sticky top-0 z-30 mb-5 flex items-center justify-between gap-2 rounded-2xl border vyro-border vyro-glass px-2.5 py-2">
          <Tabs
            items={FEED_TABS}
            active={tab}
            onChange={setTab}
            layoutId="feed-main-tabs"
            className="border-0 bg-transparent p-0"
          />

          <div className="flex items-center gap-1 shrink-0">
            <Link
              href="/search"
              aria-label="Tìm kiếm"
              className="hidden sm:inline-flex xl:hidden rounded-xl p-2 text-ink-secondary hover:bg-white/10"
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
            <FeedCardSkeleton />
            <FeedCardSkeleton />
          </div>
        ) : error ? (
          <ErrorState message={error} onRetry={() => void loadFeed()} />
        ) : posts.length === 0 ? (
          <EmptyState
            title={
              tab === "following"
                ? "Bạn chưa theo dõi nhà sáng tạo nào có bài mới"
                : "Chưa có bài đăng nào trên bảng tin"
            }
            description={
              user
                ? "Hãy đăng bài viết đầu tiên hoặc khám phá thêm nội dung nổi bật."
                : "Đăng nhập để tạo bài viết và theo dõi bạn bè."
            }
            action={
              <div className="flex justify-center gap-3">
                <Link href={user ? "/create" : "/login"}>
                  <Button>{user ? "Tạo bài ngay" : "Đăng nhập"}</Button>
                </Link>
                <Link href="/explore">
                  <Button variant="secondary">Khám phá</Button>
                </Link>
              </div>
            }
          />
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

      <Modal
        open={Boolean(sharePost)}
        onClose={() => setSharePost(null)}
        title="Chia sẻ bài viết"
        description={`Sao chép liên kết bài viết của @${sharePost?.author.username ?? "vyro"}`}
      >
        <div className="space-y-3">
          <Input
            readOnly
            value={
              sharePost && typeof window !== "undefined"
                ? `${window.location.origin}/post/${sharePost.id}`
                : ""
            }
          />
          <div className="flex justify-end gap-2">
            <Button variant="ghost" size="sm" onClick={() => setSharePost(null)}>
              Đóng
            </Button>
            <Button
              size="sm"
              onClick={async () => {
                if (sharePost && navigator.clipboard) {
                  await navigator.clipboard.writeText(
                    `${window.location.origin}/post/${sharePost.id}`
                  );
                  showToast({ title: "Đã sao chép liên kết", variant: "success" });
                }
                setSharePost(null);
              }}
            >
              <Copy className="h-3.5 w-3.5" /> Sao chép
            </Button>
          </div>
        </div>
      </Modal>
    </AppShell>
  );
}
