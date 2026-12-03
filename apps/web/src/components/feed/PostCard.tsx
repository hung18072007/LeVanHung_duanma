"use client";

import {
  BadgeCheck,
  Bookmark,
  ChevronLeft,
  ChevronRight,
  Copy,
  Flag,
  Heart,
  MessageCircle,
  MoreHorizontal,
  Send,
  Share2,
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
  const mediaList = post.media;
  const currentMedia = mediaList[slideIdx];
  const isVideoSlide = currentMedia?.media_kind === "VIDEO" || post.post_type === "VIDEO";
  const hasMedia = mediaList.length > 0 && currentMedia;
  const longCaption = post.caption.length > 180;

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
            {menuOpen && (
              <div className="absolute right-0 top-8 z-30 w-44 rounded-2xl border vyro-border bg-elevated p-1.5 shadow-xl text-xs">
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
            )}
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
    </article>
  );
}
