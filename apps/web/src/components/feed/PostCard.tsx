"use client";

import { AnimatePresence, motion } from "framer-motion";
import {
  BadgeCheck,
  Bookmark,
  ChevronLeft,
  ChevronRight,
  Copy,
  Disc3,
  Flag,
  Heart,
  MessageCircle,
  MoreHorizontal,
  Send,
  Share2,
  Sparkles,
  Trash2,
} from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { HlsVideoPlayer } from "@/components/feed/HlsVideoPlayer";
import { ReportModal } from "@/components/safety/ReportModal";
import { Modal } from "@/components/ui/Modal";
import { useToast } from "@/components/ui/Toast";
import { apiFetch, type PostOut } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-store";
import type { ConversationItem } from "@/lib/messaging-api";
import { formatRelativeTime } from "@/lib/social-helpers";
import { cn } from "@/lib/utils";

export interface PostCardProps {
  post: PostOut;
  layout?: "card" | "tiktok";
  active?: boolean;
  muted?: boolean;
  isOwner?: boolean;
  onToggleMute?: () => void;
  onLike: (post: PostOut) => void;
  onBookmark: (post: PostOut) => void;
  onShare: (post: PostOut) => void;
  onOpenComments: (post: PostOut) => void;
  onDelete?: (post: PostOut) => void;
  onReport?: (post: PostOut) => void;
  onWatchReport?: (postId: string, watchedMs: number, durationMs: number | null) => void;
}

export function PostCard({
  post,
  layout = "card",
  active = false,
  muted = true,
  isOwner = false,
  onToggleMute,
  onLike,
  onBookmark,
  onShare,
  onOpenComments,
  onDelete,
  onReport,
  onWatchReport,
}: PostCardProps) {
  const { user } = useAuth();
  const { pushToast } = useToast();
  const [slideIdx, setSlideIdx] = useState(0);
  const [expanded, setExpanded] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const [reportOpen, setReportOpen] = useState(false);
  const [shareDmOpen, setShareDmOpen] = useState(false);
  const [shareConvs, setShareConvs] = useState<ConversationItem[]>([]);
  const [heartBursts, setHeartBursts] = useState<{ id: number; x: number; y: number }[]>([]);
  const mediaList = post.media;
  const currentMedia = mediaList[slideIdx];
  const isVideoSlide = currentMedia?.media_kind === "VIDEO" || post.post_type === "VIDEO";
  const hasMedia = mediaList.length > 0 && currentMedia;
  const longCaption = post.caption.length > 180;

  const triggerDoubleTapLike = (e: React.MouseEvent<HTMLDivElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const y = e.clientY - rect.top;
    const id = Date.now() + Math.random();
    setHeartBursts((prev) => [...prev.slice(-3), { id, x, y }]);
    window.setTimeout(() => {
      setHeartBursts((prev) => prev.filter((item) => item.id !== id));
    }, 800);
    if (!post.is_liked) {
      onLike(post);
    }
  };

  const renderOptionsMenu = (direction: "up" | "down" = "down") =>
    menuOpen && (
      <div
        className={cn(
          "absolute right-0 z-30 w-44 rounded-2xl border vyro-border bg-elevated p-1.5 shadow-xl text-xs",
          direction === "up" ? "bottom-11" : "top-8"
        )}
      >
        <button
          type="button"
          onClick={() => {
            setMenuOpen(false);
            onShare(post);
          }}
          className="flex w-full items-center gap-2 rounded-xl px-3 py-2 text-left hover:bg-surface"
        >
          <Copy className="h-3.5 w-3.5" /> Sao chép liên kết
        </button>
        {user && (
          <button
            type="button"
            onClick={async () => {
              setMenuOpen(false);
              setShareDmOpen(true);
              const res = await apiFetch<ConversationItem[]>("/conversations");
              if (res.success && res.data) setShareConvs(res.data);
            }}
            className="flex w-full items-center gap-2 rounded-xl px-3 py-2 text-left hover:bg-surface"
          >
            <Send className="h-3.5 w-3.5 text-brand-pulse" /> Gửi vào Tin nhắn
          </button>
        )}
        {isOwner && onDelete && (
          <button
            type="button"
            onClick={() => {
              setMenuOpen(false);
              onDelete(post);
            }}
            className="flex w-full items-center gap-2 rounded-xl px-3 py-2 text-left text-red-400 hover:bg-red-500/10"
          >
            <Trash2 className="h-3.5 w-3.5" /> Xóa bài viết
          </button>
        )}
        {!isOwner && user && (
          <button
            type="button"
            onClick={() => {
              setMenuOpen(false);
              setReportOpen(true);
              onReport?.(post);
            }}
            className="flex w-full items-center gap-2 rounded-xl px-3 py-2 text-left text-amber-300 hover:bg-amber-500/10"
          >
            <Flag className="h-3.5 w-3.5" /> Báo cáo nội dung
          </button>
        )}
      </div>
    );

  const renderTikTokActionButtons = (overlayMobile = false) => (
    <>
      <Link
        href={`/u/${post.author.username}`}
        className="relative flex h-11 w-11 items-center justify-center rounded-full border-2 border-white/80 bg-brand-indigo/40 text-xs font-bold text-white overflow-hidden shadow-lg hover:scale-105 transition-transform"
        aria-label={`Trang cá nhân @${post.author.username}`}
      >
        {post.author.avatar_url ? (
          /* eslint-disable-next-line @next/next/no-img-element */
          <img
            src={post.author.avatar_url}
            alt={post.author.display_name}
            className="h-full w-full object-cover"
          />
        ) : (
          post.author.display_name.slice(0, 2).toUpperCase()
        )}
      </Link>

      <motion.button
        type="button"
        whileTap={{ scale: 0.85 }}
        whileHover={{ scale: 1.07 }}
        onClick={() => onLike(post)}
        aria-label={`Thích bài viết (${post.likes_count})`}
        className="flex flex-col items-center gap-1 group"
      >
        <motion.span
          key={post.is_liked ? "liked" : "unliked"}
          initial={post.is_liked ? { scale: 0.7 } : false}
          animate={{ scale: 1 }}
          transition={{ type: "spring", stiffness: 500, damping: 18 }}
          className={cn(
            "flex h-11 w-11 items-center justify-center rounded-full border transition-colors",
            overlayMobile
              ? "border-white/20 bg-black/55 backdrop-blur-md text-white"
              : "vyro-border bg-elevated/90 backdrop-blur-md text-ink-primary shadow-md",
            post.is_liked &&
              "text-brand-coral border-brand-coral/50 bg-brand-coral/20 shadow-lg shadow-brand-coral/25"
          )}
        >
          <Heart className={cn("h-5 w-5", post.is_liked && "fill-brand-coral")} />
        </motion.span>
        <span
          className={cn(
            "text-[11px] font-mono font-semibold",
            overlayMobile ? "text-white drop-shadow" : "text-ink-secondary"
          )}
        >
          {post.likes_count}
        </span>
      </motion.button>

      <motion.button
        type="button"
        whileTap={{ scale: 0.88 }}
        whileHover={{ scale: 1.07 }}
        onClick={() => onOpenComments(post)}
        aria-label={`Bình luận (${post.comments_count})`}
        className="flex flex-col items-center gap-1 group"
      >
        <span
          className={cn(
            "flex h-11 w-11 items-center justify-center rounded-full border transition-colors",
            overlayMobile
              ? "border-white/20 bg-black/55 backdrop-blur-md text-white"
              : "vyro-border bg-elevated/90 backdrop-blur-md text-ink-primary shadow-md hover:border-brand-pulse/40"
          )}
        >
          <MessageCircle className="h-5 w-5" />
        </span>
        <span
          className={cn(
            "text-[11px] font-mono font-semibold",
            overlayMobile ? "text-white drop-shadow" : "text-ink-secondary"
          )}
        >
          {post.comments_count}
        </span>
      </motion.button>

      <motion.button
        type="button"
        whileTap={{ scale: 0.88 }}
        whileHover={{ scale: 1.07 }}
        onClick={() => onBookmark(post)}
        aria-label="Lưu bài viết"
        className="flex flex-col items-center gap-1 group"
      >
        <span
          className={cn(
            "flex h-11 w-11 items-center justify-center rounded-full border transition-colors",
            overlayMobile
              ? "border-white/20 bg-black/55 backdrop-blur-md text-white"
              : "vyro-border bg-elevated/90 backdrop-blur-md text-ink-primary shadow-md",
            post.is_bookmarked &&
              "text-brand-indigo border-brand-indigo/50 bg-brand-indigo/20 shadow-lg shadow-brand-indigo/25"
          )}
        >
          <Bookmark className={cn("h-5 w-5", post.is_bookmarked && "fill-brand-indigo")} />
        </span>
        <span
          className={cn(
            "text-[11px] font-mono font-semibold",
            overlayMobile ? "text-white drop-shadow" : "text-ink-secondary"
          )}
        >
          {post.bookmarks_count}
        </span>
      </motion.button>

      <motion.button
        type="button"
        whileTap={{ scale: 0.88 }}
        whileHover={{ scale: 1.07 }}
        onClick={() => onShare(post)}
        aria-label={`Chia sẻ bài viết (${post.shares_count})`}
        className="flex flex-col items-center gap-1 group"
      >
        <span
          className={cn(
            "flex h-11 w-11 items-center justify-center rounded-full border transition-colors",
            overlayMobile
              ? "border-white/20 bg-black/55 backdrop-blur-md text-white"
              : "vyro-border bg-elevated/90 backdrop-blur-md text-ink-primary shadow-md hover:border-brand-pulse/40"
          )}
        >
          <Share2 className="h-5 w-5" />
        </span>
        <span
          className={cn(
            "text-[11px] font-mono font-semibold",
            overlayMobile ? "text-white drop-shadow" : "text-ink-secondary"
          )}
        >
          {post.shares_count}
        </span>
      </motion.button>

      <div className="relative">
        <button
          type="button"
          aria-label="Tùy chọn bài viết"
          onClick={() => setMenuOpen((o) => !o)}
          className={cn(
            "flex h-10 w-10 items-center justify-center rounded-full border transition-colors",
            overlayMobile
              ? "border-white/20 bg-black/55 backdrop-blur-md text-white"
              : "vyro-border bg-elevated/90 backdrop-blur-md text-ink-secondary hover:text-ink-primary shadow-md"
          )}
        >
          <MoreHorizontal className="h-4 w-4" />
        </button>
        {renderOptionsMenu("up")}
      </div>

      {!overlayMobile && isVideoSlide && (
        <div
          title={`Âm thanh gốc · @${post.author.username}`}
          className={cn(
            "mt-1 flex h-10 w-10 items-center justify-center rounded-full bg-gradient-to-tr from-zinc-900 via-brand-indigo/70 to-brand-pulse/70 border border-white/25 shadow-lg",
            active && "vyro-spin-slow"
          )}
        >
          <Disc3 className="h-5 w-5 text-white/90" />
        </div>
      )}
    </>
  );

  const sharedModals = (
    <>
      <Modal
        open={shareDmOpen}
        onClose={() => setShareDmOpen(false)}
        title="Gửi bài viết vào Tin nhắn"
      >
        <div className="space-y-2 max-h-64 overflow-y-auto">
          {shareConvs.length === 0 ? (
            <p className="text-xs text-ink-secondary py-4 text-center">
              Chưa có cuộc trò chuyện nào.
            </p>
          ) : (
            shareConvs.map((c) => {
              const title =
                c.conv_type === "GROUP"
                  ? c.title || "Nhóm chat"
                  : c.members.find((m) => m.user_id !== user?.id)?.display_name || "Hội thoại";
              return (
                <button
                  key={c.id}
                  type="button"
                  onClick={async () => {
                    const res = await apiFetch(`/conversations/${c.id}/messages`, {
                      method: "POST",
                      body: JSON.stringify({
                        client_msg_id: crypto.randomUUID(),
                        message_type: "POST_SHARE",
                        body: post.caption.slice(0, 140) || "Chia sẻ bài viết từ VYRO",
                        shared_post_id: post.id,
                      }),
                    });
                    setShareDmOpen(false);
                    if (res.success) {
                      pushToast(`Đã gửi bài viết tới ${title}.`, "success");
                    } else {
                      pushToast(res.error?.message || "Không thể chia sẻ bài viết.", "error");
                    }
                  }}
                  className="w-full flex items-center justify-between rounded-xl border vyro-border bg-elevated/50 px-3 py-2 text-left text-xs hover:bg-white/10"
                >
                  <span className="font-semibold truncate">{title}</span>
                  <span className="text-brand-pulse">Gửi</span>
                </button>
              );
            })
          )}
        </div>
      </Modal>

      <ReportModal
        open={reportOpen}
        onClose={() => setReportOpen(false)}
        targetType="POST"
        targetId={post.id}
        targetLabel={`Bài viết của @${post.author.username}`}
      />
    </>
  );

  if (layout === "tiktok") {
    return (
      <motion.article
        initial={false}
        animate={{ scale: active ? 1 : 0.96, opacity: active ? 1 : 0.74 }}
        transition={{ type: "spring", stiffness: 280, damping: 28 }}
        className="relative h-full w-full flex items-center justify-center gap-4"
      >
        <div
          onDoubleClick={!isVideoSlide ? triggerDoubleTapLike : undefined}
          className="relative h-full min-h-[480px] sm:min-h-0 w-full max-w-[460px] md:max-w-[520px] rounded-2xl sm:rounded-3xl border border-white/15 bg-black overflow-hidden shadow-[0_24px_70px_-15px_rgba(99,102,241,0.32)]"
        >
          {hasMedia && isVideoSlide ? (
            <HlsVideoPlayer
              hlsUrl={currentMedia.hls_manifest_url}
              mp4Url={currentMedia.mp4_fallback_url || currentMedia.public_url}
              posterUrl={currentMedia.thumbnail_url}
              autoPlay={active}
              muted={muted}
              fit="cover"
              onDoubleTap={triggerDoubleTapLike}
              onToggleMute={onToggleMute}
              onWatchReport={(ms, dur) => onWatchReport?.(post.id, ms, dur)}
            />
          ) : hasMedia ? (
            /* eslint-disable-next-line @next/next/no-img-element */
            <img
              src={currentMedia.public_url || currentMedia.thumbnail_url || ""}
              alt={currentMedia.alt_text || post.caption.slice(0, 60) || "VYRO post"}
              className="h-full w-full object-contain bg-black"
            />
          ) : (
            <div className="relative h-full w-full p-7 pr-16 sm:p-10 bg-gradient-to-br from-[#1C1F3E] via-[#121426] to-[#0A0B14] flex flex-col items-center justify-center overflow-hidden">
              <div
                aria-hidden="true"
                className="pointer-events-none absolute -top-16 -right-16 h-52 w-52 rounded-full bg-brand-pulse/20 blur-3xl"
              />
              <div
                aria-hidden="true"
                className="pointer-events-none absolute -bottom-16 -left-16 h-56 w-56 rounded-full bg-brand-indigo/25 blur-3xl"
              />
              <span className="mb-4 inline-flex items-center gap-1.5 rounded-full border border-white/15 bg-white/10 px-3 py-1 text-[11px] font-mono text-brand-pulse backdrop-blur-md">
                <Sparkles className="h-3 w-3" /> VYRO Moment
              </span>
              <p className="relative z-10 text-lg sm:text-2xl font-display font-medium leading-relaxed text-white text-center whitespace-pre-wrap">
                {post.caption}
              </p>
            </div>
          )}

          {/* Double-Tap Floating Heart Burst */}
          <AnimatePresence>
            {heartBursts.map((b) => (
              <motion.div
                key={b.id}
                initial={{ opacity: 0.95, scale: 0.35, rotate: -14 }}
                animate={{ opacity: 0, scale: 1.9, y: -48, rotate: 10 }}
                exit={{ opacity: 0 }}
                transition={{ duration: 0.72, ease: "easeOut" }}
                style={{ left: b.x - 32, top: b.y - 32 }}
                className="pointer-events-none absolute z-30 flex h-16 w-16 items-center justify-center"
              >
                <Heart className="h-14 w-14 fill-brand-coral text-brand-coral drop-shadow-[0_0_20px_rgba(251,113,133,0.9)]" />
              </motion.div>
            ))}
          </AnimatePresence>

          {hasMedia && mediaList.length > 1 && (
            <>
              <span className="absolute top-3 left-3 rounded-full bg-black/60 px-2.5 py-1 font-mono text-xs text-white">
                {slideIdx + 1}/{mediaList.length}
              </span>
              {slideIdx > 0 && (
                <button
                  type="button"
                  aria-label="Media trước"
                  onClick={() => setSlideIdx((i) => i - 1)}
                  className="absolute left-2 top-1/2 -translate-y-1/2 flex h-9 w-9 items-center justify-center rounded-full bg-black/55 text-white hover:bg-black/80"
                >
                  <ChevronLeft className="h-5 w-5" />
                </button>
              )}
              {slideIdx < mediaList.length - 1 && (
                <button
                  type="button"
                  aria-label="Media sau"
                  onClick={() => setSlideIdx((i) => i + 1)}
                  className="absolute right-2 top-1/2 -translate-y-1/2 flex h-9 w-9 items-center justify-center rounded-full bg-black/55 text-white hover:bg-black/80"
                >
                  <ChevronRight className="h-5 w-5" />
                </button>
              )}
            </>
          )}

          {/* Mobile overlaid right action column */}
          <div className="sm:hidden absolute right-2.5 bottom-20 z-20 flex flex-col items-center gap-3">
            {renderTikTokActionButtons(true)}
          </div>

          {/* Bottom-left TikTok-style creator, caption & hashtags overlay */}
          <div className="pointer-events-none absolute inset-x-0 bottom-0 z-10 bg-gradient-to-t from-black/90 via-black/55 to-transparent p-4 pb-5 pr-16 sm:pr-5 text-white space-y-2">
            <div className="pointer-events-auto flex items-center justify-between gap-2">
              <Link
                href={`/u/${post.author.username}`}
                className="inline-flex items-center gap-1.5 text-sm font-semibold hover:underline truncate"
              >
                <span className="truncate">{post.author.display_name}</span>
                {post.author.is_verified && (
                  <BadgeCheck className="h-4 w-4 shrink-0 text-brand-pulse" />
                )}
                <span className="text-xs font-normal text-white/75 truncate">
                  @{post.author.username} · {formatRelativeTime(post.published_at)}
                </span>
              </Link>
              <Link
                href={`/post/${post.id}`}
                className="shrink-0 rounded-full bg-white/15 px-2.5 py-0.5 text-[11px] font-medium hover:bg-white/25"
              >
                Chi tiết →
              </Link>
            </div>

            {post.post_type !== "TEXT" && post.caption && (
              <div className="pointer-events-auto">
                <p
                  className={cn(
                    "text-xs sm:text-sm text-white/95 whitespace-pre-wrap",
                    !expanded && longCaption && "line-clamp-2"
                  )}
                >
                  {post.caption}
                </p>
                {longCaption && (
                  <button
                    type="button"
                    onClick={() => setExpanded((e) => !e)}
                    className="mt-0.5 text-[11px] font-semibold text-brand-pulse hover:underline"
                  >
                    {expanded ? "Thu gọn" : "Xem thêm"}
                  </button>
                )}
              </div>
            )}

            {post.hashtags.length > 0 && (
              <div className="pointer-events-auto flex flex-wrap gap-1.5">
                {post.hashtags.map((tag) => (
                  <Link
                    key={tag}
                    href={`/explore/tags/${encodeURIComponent(tag)}`}
                    className="text-xs font-medium text-brand-pulse hover:underline"
                  >
                    #{tag}
                  </Link>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Desktop & Tablet vertical action bar beside the video */}
        <div className="hidden sm:flex flex-col items-center justify-end gap-3.5 h-full pb-6 shrink-0">
          {renderTikTokActionButtons(false)}
        </div>

        {sharedModals}
      </motion.article>
    );
  }

  return (
    <article className="relative flex flex-col rounded-3xl border vyro-border bg-surface overflow-hidden shadow-2xl">
      {/* Media / Text Stage */}
      {hasMedia && isVideoSlide ? (
        <div className="relative aspect-[9/16] max-h-[76dvh] w-full bg-black">
          <HlsVideoPlayer
            hlsUrl={currentMedia.hls_manifest_url}
            mp4Url={currentMedia.mp4_fallback_url || currentMedia.public_url}
            posterUrl={currentMedia.thumbnail_url}
            autoPlay={active}
            muted={muted}
            onToggleMute={onToggleMute}
            onWatchReport={(ms, dur) => onWatchReport?.(post.id, ms, dur)}
          />
          {mediaList.length > 1 && (
            <>
              <span className="absolute top-3 left-3 rounded-full bg-black/60 px-2.5 py-1 font-mono text-xs text-white">
                {slideIdx + 1}/{mediaList.length}
              </span>
              {slideIdx > 0 && (
                <button
                  type="button"
                  aria-label="Media trước"
                  onClick={() => setSlideIdx((i) => i - 1)}
                  className="absolute left-2 top-1/2 -translate-y-1/2 flex h-9 w-9 items-center justify-center rounded-full bg-black/55 text-white hover:bg-black/80"
                >
                  <ChevronLeft className="h-5 w-5" />
                </button>
              )}
              {slideIdx < mediaList.length - 1 && (
                <button
                  type="button"
                  aria-label="Media sau"
                  onClick={() => setSlideIdx((i) => i + 1)}
                  className="absolute right-2 top-1/2 -translate-y-1/2 flex h-9 w-9 items-center justify-center rounded-full bg-black/55 text-white hover:bg-black/80"
                >
                  <ChevronRight className="h-5 w-5" />
                </button>
              )}
            </>
          )}
        </div>
      ) : hasMedia ? (
        <div className="relative aspect-[4/5] max-h-[72dvh] w-full bg-black flex items-center justify-center">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            src={currentMedia.public_url || currentMedia.thumbnail_url || ""}
            alt={currentMedia.alt_text || post.caption.slice(0, 60) || "VYRO post"}
            className="h-full w-full object-contain"
          />
          {mediaList.length > 1 && (
            <>
              <span className="absolute top-3 left-3 rounded-full bg-black/60 px-2.5 py-1 font-mono text-xs text-white">
                {slideIdx + 1}/{mediaList.length}
              </span>
              {slideIdx > 0 && (
                <button
                  type="button"
                  aria-label="Ảnh trước"
                  onClick={() => setSlideIdx((i) => i - 1)}
                  className="absolute left-2 top-1/2 -translate-y-1/2 flex h-9 w-9 items-center justify-center rounded-full bg-black/55 text-white hover:bg-black/80"
                >
                  <ChevronLeft className="h-5 w-5" />
                </button>
              )}
              {slideIdx < mediaList.length - 1 && (
                <button
                  type="button"
                  aria-label="Ảnh sau"
                  onClick={() => setSlideIdx((i) => i + 1)}
                  className="absolute right-2 top-1/2 -translate-y-1/2 flex h-9 w-9 items-center justify-center rounded-full bg-black/55 text-white hover:bg-black/80"
                >
                  <ChevronRight className="h-5 w-5" />
                </button>
              )}
            </>
          )}
        </div>
      ) : (
        <div className="p-6 bg-gradient-to-br from-surface via-elevated to-surface min-h-[160px] flex items-center">
          <p className="text-base sm:text-lg leading-relaxed text-ink-primary whitespace-pre-wrap">
            {post.caption}
          </p>
        </div>
      )}

      {/* Footer Info & Interactions */}
      <div className="p-4 flex flex-col gap-3">
        <div className="flex items-center justify-between gap-3">
          <Link href={`/u/${post.author.username}`} className="flex items-center gap-2.5 min-w-0">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-brand-indigo/25 text-xs font-bold text-brand-pulse overflow-hidden">
              {post.author.avatar_url ? (
                /* eslint-disable-next-line @next/next/no-img-element */
                <img
                  src={post.author.avatar_url}
                  alt={post.author.display_name}
                  className="h-full w-full object-cover"
                />
              ) : (
                post.author.display_name.slice(0, 2).toUpperCase()
              )}
            </div>
            <div className="min-w-0">
              <div className="flex items-center gap-1 text-sm font-semibold truncate">
                <span className="truncate">{post.author.display_name}</span>
                {post.author.is_verified && (
                  <BadgeCheck className="h-4 w-4 shrink-0 text-brand-pulse" />
                )}
              </div>
              <p className="text-xs text-ink-secondary truncate">
                @{post.author.username} · {formatRelativeTime(post.published_at)}
              </p>
            </div>
          </Link>

          <div className="relative flex items-center gap-2 shrink-0">
            <Link
              href={`/post/${post.id}`}
              className="text-xs text-ink-secondary hover:text-brand-pulse"
            >
              Chi tiết →
            </Link>
            <button
              type="button"
              aria-label="Tùy chọn bài viết"
              onClick={() => setMenuOpen((o) => !o)}
              className="rounded-lg p-1.5 text-ink-secondary hover:bg-elevated hover:text-ink-primary"
            >
              <MoreHorizontal className="h-4 w-4" />
            </button>
            {menuOpen && renderOptionsMenu("down")}
          </div>
        </div>

        {post.post_type !== "TEXT" && post.caption && (
          <div>
            <p
              className={cn(
                "text-sm text-ink-primary/95 whitespace-pre-wrap",
                !expanded && longCaption && "line-clamp-3"
              )}
            >
              {post.caption}
            </p>
            {longCaption && (
              <button
                type="button"
                onClick={() => setExpanded((e) => !e)}
                className="mt-1 text-xs font-medium text-brand-pulse hover:underline"
              >
                {expanded ? "Thu gọn" : "Xem thêm"}
              </button>
            )}
          </div>
        )}

        {post.hashtags.length > 0 && (
          <div className="flex flex-wrap gap-1.5">
            {post.hashtags.map((tag) => (
              <Link
                key={tag}
                href={`/hashtag/${encodeURIComponent(tag)}`}
                className="text-xs font-medium text-brand-pulse hover:underline"
              >
                #{tag}
              </Link>
            ))}
          </div>
        )}

        <div className="flex items-center justify-between border-t vyro-border pt-3 text-xs text-ink-secondary">
          <div className="flex items-center gap-4">
            <button
              type="button"
              onClick={() => onLike(post)}
              aria-label={`Thích bài viết (${post.likes_count})`}
              className={cn(
                "inline-flex items-center gap-1.5 transition-colors hover:text-brand-coral",
                post.is_liked && "text-brand-coral font-semibold"
              )}
            >
              <Heart className={cn("h-4 w-4", post.is_liked && "fill-brand-coral")} />
              <span>{post.likes_count}</span>
            </button>

            <button
              type="button"
              onClick={() => onOpenComments(post)}
              aria-label={`Bình luận (${post.comments_count})`}
              className="inline-flex items-center gap-1.5 transition-colors hover:text-ink-primary"
            >
              <MessageCircle className="h-4 w-4" />
              <span>{post.comments_count}</span>
            </button>

            <button
              type="button"
              onClick={() => onShare(post)}
              aria-label={`Chia sẻ bài viết (${post.shares_count})`}
              className="inline-flex items-center gap-1.5 transition-colors hover:text-brand-pulse"
            >
              <Share2 className="h-4 w-4" />
              <span>{post.shares_count}</span>
            </button>
          </div>

          <button
            type="button"
            onClick={() => onBookmark(post)}
            aria-label="Lưu bài viết"
            className={cn(
              "inline-flex items-center gap-1.5 transition-colors hover:text-brand-indigo",
              post.is_bookmarked && "text-brand-indigo font-semibold"
            )}
          >
            <Bookmark className={cn("h-4 w-4", post.is_bookmarked && "fill-brand-indigo")} />
            <span>{post.bookmarks_count}</span>
          </button>
        </div>
      </div>

      {sharedModals}
    </article>
  );
}
