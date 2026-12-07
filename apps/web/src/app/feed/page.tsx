"use client";

import {
  ChevronDown,
  ChevronUp,
  Copy,
  PanelRightOpen,
  Plus,
  PlusCircle,
  RefreshCw,
  Search,
  Send,
  UserPlus,
} from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";

import { EmptyState, ErrorState } from "@/components/feedback/States";
import { PostCard } from "@/components/feed/PostCard";
import { AppShell } from "@/components/shell/AppShell";
import { Avatar } from "@/components/ui/Avatar";
import { BottomSheet } from "@/components/ui/BottomSheet";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { Modal } from "@/components/ui/Modal";
import { FeedCardSkeleton } from "@/components/ui/Skeleton";
import { Tabs } from "@/components/ui/Tabs";
import { useToast } from "@/components/ui/Toast";
import {
  type FeedTab,
  useFeed,
  useFollowUser,
  usePostInteractions,
  useSuggestedUsers,
  useTrendingHashtags,
} from "@/hooks/useSocialFeed";
import {
  apiFetch,
  type CommentOut,
  type InteractionCountOut,
  type PostOut,
} from "@/lib/api-client";
import { useAuth } from "@/lib/auth-store";

const FEED_TABS = [
  { id: "for-you", label: "Cho bạn" },
  { id: "recommended", label: "AI Gợi ý" },
  { id: "following", label: "Theo dõi" },
  { id: "trending", label: "Xu hướng" },
] as const;

export default function FeedPage() {
  const { user } = useAuth();
  const { showToast } = useToast();
  const [tab, setTab] = useState<FeedTab>("for-you");
  const {
    posts,
    setPosts,
    loading,
    loadingMore,
    error,
    hasMore,
    recMeta,
    reload: loadFeed,
    loadMore,
  } = useFeed(tab);
  const { hashtags: trending } = useTrendingHashtags(8);
  const { suggestions, setSuggestions } = useSuggestedUsers(5);
  const { followUser, busyUserIds } = useFollowUser();
  const { toggleLike, toggleBookmark } = usePostInteractions(setPosts, (msg) =>
    showToast({ title: msg, variant: "error" })
  );

  const [muted, setMuted] = useState(true);
  const [activePostId, setActivePostId] = useState<string | null>(null);
  const [sharePost, setSharePost] = useState<PostOut | null>(null);
  const [insightsOpen, setInsightsOpen] = useState(false);
  const [composerOpen, setComposerOpen] = useState(false);

  const scrollContainerRef = useRef<HTMLDivElement | null>(null);
  const slideRefs = useRef<Record<string, HTMLDivElement | null>>({});

  // Quick Text Composer State
  const [quickText, setQuickText] = useState("");
  const [quickPublishing, setQuickPublishing] = useState(false);

  useEffect(() => {
    const root = scrollContainerRef.current;
    if (!root || posts.length === 0) return;

    const observer = new IntersectionObserver(
      (entries) => {
        let bestId: string | null = null;
        let bestRatio = 0;
        for (const entry of entries) {
          const pid = (entry.target as HTMLElement).dataset.postId;
          if (pid && entry.isIntersecting && entry.intersectionRatio > bestRatio) {
            bestRatio = entry.intersectionRatio;
            bestId = pid;
          }
        }
        if (bestId && bestRatio >= 0.55) {
          setActivePostId(bestId);
          const idx = posts.findIndex((p) => p.id === bestId);
          if (idx >= posts.length - 2 && hasMore && !loadingMore) {
            void loadMore();
          }
        }
      },
      { root, threshold: [0.35, 0.6, 0.85] }
    );

    for (const p of posts) {
      const el = slideRefs.current[p.id];
      if (el) observer.observe(el);
    }
    return () => observer.disconnect();
  }, [hasMore, loadMore, loadingMore, posts]);

  const jumpSlide = useCallback(
    (delta: number) => {
      if (posts.length === 0) return;
      const currentIdx = Math.max(
        0,
        posts.findIndex((p) => p.id === (activePostId ?? posts[0]?.id))
      );
      const nextIdx = Math.min(posts.length - 1, Math.max(0, currentIdx + delta));
      const target = posts[nextIdx];
      if (target) {
        slideRefs.current[target.id]?.scrollIntoView({ behavior: "smooth", block: "start" });
        setActivePostId(target.id);
      }
    },
    [activePostId, posts]
  );

  // Comments Drawer State
  const [commentPost, setCommentPost] = useState<PostOut | null>(null);
  const [comments, setComments] = useState<CommentOut[]>([]);
  const [commentText, setCommentText] = useState("");
  const [commentLoading, setCommentLoading] = useState(false);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || composerOpen || Boolean(commentPost)) return;
      if (e.key === "ArrowDown") {
        e.preventDefault();
        jumpSlide(1);
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        jumpSlide(-1);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [commentPost, composerOpen, jumpSlide]);

  const handleQuickPost = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!user || !quickText.trim() || quickPublishing) return;
    setQuickPublishing(true);
    try {
      const res = await apiFetch<PostOut>("/posts", {
        method: "POST",
        body: JSON.stringify({
          post_type: "TEXT",
          caption: quickText.trim(),
          visibility: "PUBLIC",
          allow_comments: true,
        }),
      });
      if (!res.success || !res.data) {
        showToast({ title: res.error?.message || "Không thể đăng bài.", variant: "error" });
        return;
      }
      setQuickText("");
      setComposerOpen(false);
      setPosts((prev) => [res.data!, ...prev]);
      setActivePostId(res.data!.id);
      showToast({ title: "Đã xuất bản bài viết mới", variant: "success" });
    } finally {
      setQuickPublishing(false);
    }
  };

  const handleFollowSuggestion = async (targetId: string) => {
    if (!user) return;
    const res = await followUser(targetId, false);
    if (res.success) {
      setSuggestions((prev) => prev.filter((u) => u.id !== targetId));
      showToast({ title: "Đã theo dõi tài khoản", variant: "success" });
    }
  };

  const handleDeletePost = async (post: PostOut) => {
    const res = await apiFetch(`/posts/${post.id}`, { method: "DELETE" });
    if (res.success) {
      setPosts((prev) => prev.filter((p) => p.id !== post.id));
      showToast({ title: "Đã xóa bài viết", variant: "success" });
    }
  };

  const handleReportPost = async (post: PostOut) => {
    const res = await apiFetch(`/posts/${post.id}/report`, {
      method: "POST",
      body: JSON.stringify({ reason_code: "SPAM", description: "Báo cáo từ bảng tin" }),
    });
    if (res.success) {
      showToast({ title: "Đã gửi báo cáo bài viết", variant: "success" });
    }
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

      {suggestions.length > 0 && (
        <div className="rounded-2xl border vyro-border bg-surface p-4 space-y-3">
          <h2 className="font-display text-sm font-semibold">Gợi ý theo dõi</h2>
          <ul className="space-y-2.5">
            {suggestions.map((acc) => (
              <li key={acc.id} className="flex items-center justify-between gap-2 text-xs">
                <Link href={`/u/${acc.username}`} className="flex items-center gap-2 min-w-0">
                  <Avatar name={acc.display_name} src={acc.avatar_url} size="sm" />
                  <div className="min-w-0">
                    <p className="font-semibold truncate">{acc.display_name}</p>
                    <p className="text-ink-secondary truncate">@{acc.username}</p>
                  </div>
                </Link>
                {user && (
                  <Button
                    size="sm"
                    variant="secondary"
                    disabled={Boolean(busyUserIds[acc.id])}
                    onClick={() => void handleFollowSuggestion(acc.id)}
                  >
                    <UserPlus className="h-3.5 w-3.5" /> Theo dõi
                  </Button>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="rounded-2xl border vyro-border bg-surface p-4">
        <h2 className="font-display text-sm font-semibold">Hashtag xu hướng</h2>
        {trending.length === 0 ? (
          <p className="mt-3 text-xs text-ink-secondary">Chưa có hashtag xu hướng.</p>
        ) : (
          <ul className="mt-3 space-y-2.5">
            {trending.map((t) => (
              <li key={t.tag} className="flex items-center justify-between text-xs">
                <Link
                  href={`/hashtag/${encodeURIComponent(t.tag)}`}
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

  const currentSlideIndex = Math.max(
    0,
    posts.findIndex((p) => p.id === (activePostId ?? posts[0]?.id))
  );

  return (
    <AppShell
      activeNav="feed"
      fullHeight
      hideRightPanel={!insightsOpen}
      rightPanel={rightPanel}
    >
      <div className="relative flex h-full flex-col overflow-hidden">
        {/* Ambient Cinema Glow Backdrop */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 overflow-hidden z-0"
        >
          <div className="absolute top-[18%] left-[22%] h-72 w-72 rounded-full bg-brand-indigo/15 blur-[110px]" />
          <div className="absolute bottom-[16%] right-[20%] h-80 w-80 rounded-full bg-brand-pulse/12 blur-[120px]" />
          <div className="hidden sm:block absolute top-[45%] right-[35%] h-56 w-56 rounded-full bg-brand-coral/10 blur-[110px]" />
        </div>
        {/* Compact Sticky Top Bar */}
        <header className="shrink-0 z-30 flex flex-wrap items-center justify-between gap-2 border-b vyro-border vyro-glass px-3 sm:px-6 py-2">
          <Tabs
            items={FEED_TABS}
            active={tab}
            onChange={(nextTab) => {
              setTab(nextTab);
              setActivePostId(null);
            }}
            layoutId="feed-main-tabs"
            className="border-0 bg-transparent p-0"
          />

          <div className="flex items-center gap-1.5 shrink-0">
            {user && (
              <Button
                size="sm"
                variant="secondary"
                onClick={() => setComposerOpen(true)}
                className="h-8 px-3 text-xs"
              >
                <Plus className="h-3.5 w-3.5" /> Đăng nhanh
              </Button>
            )}
            <button
              type="button"
              onClick={() => setInsightsOpen((o) => !o)}
              aria-label="Hiện/ẩn bảng gợi ý & hashtag"
              title="Khám phá nhanh & Hashtag"
              className={`hidden xl:inline-flex items-center gap-1.5 rounded-xl border px-2.5 py-1.5 text-xs transition-colors ${
                insightsOpen
                  ? "border-brand-pulse/50 bg-brand-pulse/15 text-brand-pulse"
                  : "vyro-border bg-elevated/60 text-ink-secondary hover:text-ink-primary"
              }`}
            >
              <PanelRightOpen className="h-3.5 w-3.5" />
              <span>Khám phá</span>
            </button>
            <button
              type="button"
              onClick={() => void loadFeed()}
              aria-label="Làm mới"
              className="rounded-xl p-2 text-ink-secondary hover:bg-white/10"
            >
              <RefreshCw className="h-4 w-4" />
            </button>
          </div>
        </header>

        {recMeta && (
          <div className="shrink-0 border-b vyro-border bg-surface/80 px-4 py-1.5 text-[11px] text-ink-secondary flex items-center justify-center">
            <span>
              Two-Tower Ranking:{" "}
              <strong className="text-brand-pulse">
                {recMeta.personalized ? `Cá nhân hóa (${recMeta.signals} tín hiệu)` : "Xu hướng chung"}
              </strong>
            </span>
          </div>
        )}

        {/* TikTok-style Scrollbar Snap Stage */}
        {loading ? (
          <div className="flex-1 flex items-center justify-center p-6">
            <div className="w-full max-w-[460px]">
              <FeedCardSkeleton />
            </div>
          </div>
        ) : error ? (
          <div className="flex-1 flex items-center justify-center p-6">
            <ErrorState message={error} onRetry={() => void loadFeed()} />
          </div>
        ) : posts.length === 0 ? (
          <div className="flex-1 flex items-center justify-center p-6">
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
          </div>
        ) : (
          <div
            ref={scrollContainerRef}
            className="relative z-10 flex-1 min-h-0 overflow-y-auto overscroll-y-contain snap-y snap-mandatory scroll-smooth vyro-scrollbar"
          >
            {posts.map((post, idx) => (
              <div
                key={post.id}
                ref={(el) => {
                  slideRefs.current[post.id] = el;
                }}
                data-post-id={post.id}
                onMouseEnter={() => setActivePostId(post.id)}
                className="snap-start snap-always h-full min-h-[500px] w-full flex items-center justify-center px-2 sm:px-6 py-2 sm:py-3"
              >
                <PostCard
                  post={post}
                  layout="tiktok"
                  active={(activePostId ?? posts[0]?.id) === post.id || (idx === 0 && !activePostId)}
                  muted={muted}
                  isOwner={user?.id === post.author.id}
                  onToggleMute={() => setMuted((m) => !m)}
                  onLike={(p) => {
                    if (user) void toggleLike(p);
                  }}
                  onBookmark={(p) => {
                    if (user) void toggleBookmark(p);
                  }}
                  onShare={handleShare}
                  onOpenComments={openComments}
                  onDelete={handleDeletePost}
                  onReport={handleReportPost}
                  onWatchReport={handleWatchReport}
                />
              </div>
            ))}

            {hasMore && (
              <div className="snap-start h-32 flex items-center justify-center">
                <Button variant="secondary" loading={loadingMore} onClick={() => void loadMore()}>
                  Tải thêm bài viết
                </Button>
              </div>
            )}
          </div>
        )}

        {/* Quick Up / Down Floating Glass Capsule & Progress Dots for Desktop */}
        {posts.length > 1 && (
          <div className="hidden md:flex flex-col items-center gap-2 fixed bottom-6 right-5 z-20 rounded-2xl border vyro-border vyro-glass p-2 shadow-2xl">
            <button
              type="button"
              aria-label="Video trước"
              onClick={() => jumpSlide(-1)}
              disabled={currentSlideIndex <= 0}
              className="flex h-9 w-9 items-center justify-center rounded-xl bg-elevated/80 text-ink-primary transition-all hover:bg-brand-indigo/25 hover:text-brand-pulse disabled:opacity-35"
            >
              <ChevronUp className="h-5 w-5" />
            </button>
            <div className="flex flex-col items-center gap-1 py-1">
              {posts.slice(0, 8).map((p, i) => {
                const isCurr = i === currentSlideIndex;
                return (
                  <button
                    key={p.id}
                    type="button"
                    aria-label={`Chuyển đến bài ${i + 1}`}
                    onClick={() => {
                      slideRefs.current[p.id]?.scrollIntoView({
                        behavior: "smooth",
                        block: "start",
                      });
                      setActivePostId(p.id);
                    }}
                    className={`rounded-full transition-all ${
                      isCurr
                        ? "h-4 w-1.5 bg-gradient-to-b from-brand-indigo to-brand-pulse"
                        : "h-1.5 w-1.5 bg-ink-secondary/35 hover:bg-ink-secondary/70"
                    }`}
                  />
                );
              })}
              <span className="mt-1 font-mono text-[10px] text-ink-secondary">
                {currentSlideIndex + 1}/{posts.length}
              </span>
            </div>
            <button
              type="button"
              aria-label="Video tiếp theo"
              onClick={() => jumpSlide(1)}
              disabled={currentSlideIndex >= posts.length - 1}
              className="flex h-9 w-9 items-center justify-center rounded-xl bg-elevated/80 text-ink-primary transition-all hover:bg-brand-indigo/25 hover:text-brand-pulse disabled:opacity-35"
            >
              <ChevronDown className="h-5 w-5" />
            </button>
          </div>
        )}
      </div>

      {/* Quick Post Modal */}
      <Modal
        open={composerOpen}
        onClose={() => setComposerOpen(false)}
        title="Đăng nhanh lên bảng tin"
        description="Chia sẻ trạng thái nhanh hoặc chuyển sang trình tạo video/ảnh đầy đủ."
      >
        <form onSubmit={handleQuickPost} className="space-y-4">
          <div className="flex items-start gap-3">
            {user && <Avatar name={user.display_name} src={user.avatar_url} size="sm" />}
            <textarea
              rows={3}
              maxLength={2200}
              placeholder={`Bạn đang nghĩ gì${user ? `, ${user.display_name}` : ""}? Dùng #hashtag...`}
              value={quickText}
              onChange={(e) => setQuickText(e.target.value)}
              className="flex-1 rounded-xl border vyro-border bg-elevated px-3.5 py-2.5 text-sm text-ink-primary placeholder:text-ink-secondary/60 focus:border-brand-indigo focus:outline-none"
            />
          </div>
          <div className="flex items-center justify-between gap-2">
            <Link
              href="/create"
              className="inline-flex items-center gap-1.5 text-xs text-brand-pulse hover:underline"
            >
              <PlusCircle className="h-3.5 w-3.5" /> Thêm ảnh / video / nháp
            </Link>
            <div className="flex gap-2">
              <Button type="button" variant="ghost" size="sm" onClick={() => setComposerOpen(false)}>
                Hủy
              </Button>
              <Button
                type="submit"
                size="sm"
                loading={quickPublishing}
                disabled={!quickText.trim()}
              >
                Đăng nhanh
              </Button>
            </div>
          </div>
        </form>
      </Modal>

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
