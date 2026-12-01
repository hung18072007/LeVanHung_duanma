"use client";

import {
  BadgeCheck,
  Bookmark,
  ChevronLeft,
  ChevronRight,
  Heart,
  MessageCircle,
  Share2,
} from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { HlsVideoPlayer } from "@/components/feed/HlsVideoPlayer";
import { type PostOut } from "@/lib/api-client";
import { cn } from "@/lib/utils";

export interface PostCardProps {
  post: PostOut;
  active?: boolean;
  muted?: boolean;
  onToggleMute?: () => void;
  onLike: (post: PostOut) => void;
  onBookmark: (post: PostOut) => void;
  onShare: (post: PostOut) => void;
  onOpenComments: (post: PostOut) => void;
  onWatchReport?: (postId: string, watchedMs: number, durationMs: number | null) => void;
}

export function PostCard({
  post,
  active = false,
  muted = true,
  onToggleMute,
  onLike,
  onBookmark,
  onShare,
  onOpenComments,
  onWatchReport,
}: PostCardProps) {
  const [slideIdx, setSlideIdx] = useState(0);
  const mediaList = post.media;
  const currentMedia = mediaList[slideIdx];

  return (
    <article className="relative flex flex-col rounded-3xl border vyro-border bg-surface overflow-hidden shadow-2xl">
      {/* Media / Text Stage */}
      {post.post_type === "VIDEO" && currentMedia ? (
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
        </div>
      ) : post.post_type === "IMAGE" && mediaList.length > 0 ? (
        <div className="relative aspect-[4/5] max-h-[72dvh] w-full bg-black flex items-center justify-center">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            src={currentMedia?.public_url || currentMedia?.thumbnail_url || ""}
            alt={currentMedia?.alt_text || post.caption.slice(0, 60) || "VYRO post"}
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
              <p className="text-xs text-ink-secondary truncate">@{post.author.username}</p>
            </div>
          </Link>

          <Link
            href={`/post/${post.id}`}
            className="text-xs text-ink-secondary hover:text-brand-pulse shrink-0"
          >
            Chi tiết →
          </Link>
        </div>

        {post.post_type !== "TEXT" && post.caption && (
          <p className="text-sm text-ink-primary/95 line-clamp-3 whitespace-pre-wrap">
            {post.caption}
          </p>
        )}

        {post.hashtags.length > 0 && (
          <div className="flex flex-wrap gap-1.5">
            {post.hashtags.map((tag) => (
              <Link
                key={tag}
                href={`/explore?tag=${encodeURIComponent(tag)}`}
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
    </article>
  );
}
