"use client";

import { Film, Flame, Image as ImageIcon, Search } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useMemo, useState } from "react";

import { EmptyState } from "@/components/feedback/States";
import { AppShell } from "@/components/shell/AppShell";
import { Badge } from "@/components/ui/Badge";
import { Skeleton } from "@/components/ui/Skeleton";
import { Tabs } from "@/components/ui/Tabs";
import { apiFetch, type HashtagOut, type PostOut } from "@/lib/api-client";

const EXPLORE_FILTERS = [
  { id: "ALL", label: "Tất cả" },
  { id: "VIDEO", label: "Videos" },
  { id: "IMAGE", label: "Hình ảnh" },
  { id: "TEXT", label: "Bài viết" },
] as const;

function ExploreContent() {
  const params = useSearchParams();
  const activeTag = params.get("tag");
  const [hashtags, setHashtags] = useState<HashtagOut[]>([]);
  const [posts, setPosts] = useState<PostOut[]>([]);
  const [mediaFilter, setMediaFilter] = useState<"ALL" | "VIDEO" | "IMAGE" | "TEXT">("ALL");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function load() {
      setLoading(true);
      const [tagsRes, postsRes] = await Promise.all([
        apiFetch<HashtagOut[]>("/hashtags/trending?limit=15"),
        activeTag
          ? apiFetch<PostOut[]>(`/hashtags/${encodeURIComponent(activeTag)}/posts?limit=24`)
          : apiFetch<PostOut[]>("/feed/for-you?limit=24"),
      ]);
      if (tagsRes.success && tagsRes.data) setHashtags(tagsRes.data);
      if (postsRes.success && postsRes.data) setPosts(postsRes.data);
      setLoading(false);
    }
    void load();
  }, [activeTag]);

  const filteredPosts = useMemo(() => {
    if (mediaFilter === "ALL") return posts;
    return posts.filter((p) => p.post_type === mediaFilter);
  }, [posts, mediaFilter]);

  return (
    <AppShell activeNav="explore">
      <div className="mx-auto max-w-5xl px-4 py-6 space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="font-display text-2xl font-bold flex items-center gap-2">
              <Flame className="h-6 w-6 text-brand-coral" />
              {activeTag ? `#${activeTag}` : "Khám phá Xu hướng"}
            </h1>
            <p className="text-xs text-ink-secondary mt-0.5">
              Video thịnh hành, bộ ảnh nổi bật và các chủ đề được quan tâm trên VYRO.
            </p>
          </div>
          <Link
            href="/search"
            className="inline-flex items-center gap-2 rounded-xl border vyro-border bg-surface px-4 py-2 text-xs sm:text-sm text-ink-secondary hover:text-ink-primary"
          >
            <Search className="h-4 w-4" />
            <span>Tìm kiếm nâng cao</span>
          </Link>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3">
          <Tabs
            items={EXPLORE_FILTERS}
            active={mediaFilter}
            onChange={setMediaFilter}
            layoutId="explore-filter-tabs"
          />
        </div>

        {/* Trending Hashtag Chips */}
        <div className="flex items-center gap-2 overflow-x-auto pb-1">
          <Link
            href="/explore"
            className={`shrink-0 rounded-full px-4 py-1.5 text-xs font-medium border vyro-border ${
              !activeTag ? "bg-brand-indigo text-white" : "bg-surface text-ink-secondary"
            }`}
          >
            Tất cả chủ đề
          </Link>
          {hashtags.map((h) => (
            <Link
              key={h.tag}
              href={`/explore?tag=${encodeURIComponent(h.tag)}`}
              className={`shrink-0 rounded-full px-4 py-1.5 text-xs font-medium border vyro-border ${
                activeTag?.toLowerCase() === h.tag
                  ? "bg-brand-pulse text-[#09090D]"
                  : "bg-surface text-ink-secondary hover:text-ink-primary"
              }`}
            >
              #{h.display_tag} ({h.posts_count})
            </Link>
          ))}
        </div>

        {loading ? (
          <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-4">
            {[1, 2, 3, 4, 5, 6].map((i) => (
              <Skeleton key={i} className="aspect-[3/4] rounded-2xl" />
            ))}
          </div>
        ) : filteredPosts.length === 0 ? (
          <EmptyState
            title="Chưa có nội dung khớp bộ lọc"
            description="Hãy chuyển bộ lọc khác hoặc quay lại Bảng tin để tạo bài viết đầu tiên."
          />
        ) : (
          <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-4">
            {filteredPosts.map((p) => {
              const thumb = p.media[0]?.thumbnail_url || p.media[0]?.public_url;
              return (
                <Link
                  key={p.id}
                  href={`/post/${p.id}`}
                  className="group relative aspect-[3/4] rounded-2xl border vyro-border bg-surface overflow-hidden"
                >
                  <div className="absolute top-2.5 right-2.5 z-10">
                    <Badge>
                      {p.post_type === "VIDEO" ? (
                        <Film className="h-3 w-3 text-brand-pulse" />
                      ) : (
                        <ImageIcon className="h-3 w-3 text-brand-indigo" />
                      )}
                      {p.post_type}
                    </Badge>
                  </div>
                  {thumb ? (
                    /* eslint-disable-next-line @next/next/no-img-element */
                    <img
                      src={thumb}
                      alt={p.caption.slice(0, 40) || "VYRO"}
                      className="h-full w-full object-cover transition-transform duration-300 group-hover:scale-105"
                    />
                  ) : (
                    <div className="h-full w-full p-4 flex items-center justify-center text-xs text-ink-secondary line-clamp-5">
                      {p.caption}
                    </div>
                  )}
                  <div className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-black/85 via-black/35 to-transparent p-3 text-xs text-white">
                    <p className="truncate font-semibold">@{p.author.username}</p>
                    <p className="font-mono text-[11px] text-white/80">
                      {p.views_count} lượt xem • {p.likes_count} thích
                    </p>
                  </div>
                </Link>
              );
            })}
          </div>
        )}
      </div>
    </AppShell>
  );
}

export default function ExplorePage() {
  return (
    <Suspense>
      <ExploreContent />
    </Suspense>
  );
}
