"use client";

import { ArrowLeft, CheckCircle2, Flame, Hash, Heart } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { DiscoveryThumb } from "@/components/discovery/DiscoveryThumb";
import { EmptyState, ErrorState } from "@/components/feedback/States";
import { AppShell } from "@/components/shell/AppShell";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Skeleton } from "@/components/ui/Skeleton";
import { Tabs } from "@/components/ui/Tabs";
import { useToast } from "@/components/ui/Toast";
import { useAuth } from "@/lib/auth-store";
import type { PostOut } from "@/lib/api-client";
import {
  followHashtag,
  getHashtagDetail,
  listHashtagPosts,
  type HashtagDetail,
} from "@/lib/discovery-api";
import { formatCompactNumber, normalizeTagSlug } from "@/lib/discovery-helpers";

export default function HashtagDetailPage() {
  const params = useParams<{ tag: string }>();
  const cleanTag = normalizeTagSlug(params.tag || "");
  const { user } = useAuth();
  const { pushToast } = useToast();

  const [detail, setDetail] = useState<HashtagDetail | null>(null);
  const [posts, setPosts] = useState<PostOut[]>([]);
  const [sort, setSort] = useState<"top" | "recent">("top");
  const [loading, setLoading] = useState(true);
  const [followBusy, setFollowBusy] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    if (!cleanTag) return;
    setLoading(true);
    setErrorMsg(null);
    const [dRes, pRes] = await Promise.all([
      getHashtagDetail(cleanTag),
      listHashtagPosts(cleanTag, sort, 24),
    ]);
    if (dRes.success && dRes.data) {
      setDetail(dRes.data);
    } else {
      setErrorMsg(dRes.error?.message || `Không tìm thấy hashtag #${cleanTag}.`);
    }
    if (pRes.success && pRes.data) {
      setPosts(pRes.data);
    }
    setLoading(false);
  }, [cleanTag, sort]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleFollowTag = async () => {
    if (!user) {
      pushToast("Vui lòng đăng nhập để theo dõi hashtag.", "error");
      return;
    }
    if (!detail) return;
    setFollowBusy(true);
    const next = !detail.is_following;
    const res = await followHashtag(detail.tag, next);
    setFollowBusy(false);
    if (res.success && res.data) {
      setDetail({ ...detail, is_following: res.data.following });
      pushToast(
        res.data.following
          ? `Đã theo dõi #${detail.display_tag}`
          : `Đã bỏ theo dõi #${detail.display_tag}`,
        "success"
      );
    }
  };

  return (
    <AppShell>
      <div className="space-y-6">
        <div className="flex items-center gap-2 text-xs text-ink-secondary">
          <Link href="/explore" className="inline-flex items-center gap-1 hover:text-ink-primary">
            <ArrowLeft className="h-3.5 w-3.5" /> Khám phá
          </Link>
          <span>/</span>
          <span className="text-brand-pulse">#{cleanTag}</span>
        </div>

        {errorMsg ? (
          <ErrorState message={errorMsg} onRetry={() => void loadData()} />
        ) : loading ? (
          <div className="space-y-4">
            <Skeleton className="h-28 rounded-3xl" />
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {Array.from({ length: 6 }).map((_, i) => (
                <Skeleton key={i} className="h-60 rounded-3xl" />
              ))}
            </div>
          </div>
        ) : detail ? (
          <>
            <div className="rounded-3xl border vyro-border bg-surface p-5 flex flex-wrap items-center justify-between gap-4">
              <div className="space-y-1.5">
                <div className="flex items-center gap-2.5 flex-wrap">
                  <div className="h-11 w-11 rounded-2xl bg-brand-pulse/15 border border-brand-pulse/30 flex items-center justify-center text-brand-pulse">
                    <Hash className="h-6 w-6" />
                  </div>
                  <div>
                    <h1 className="font-display text-2xl font-bold">#{detail.display_tag}</h1>
                    <p className="text-xs text-ink-secondary">
                      {formatCompactNumber(detail.posts_count)} bài viết • Điểm xu hướng{" "}
                      <span className="font-mono text-brand-pulse">
                        {detail.trend_score.toFixed(1)}
                      </span>
                    </p>
                  </div>
                  {detail.is_trending && (
                    <Badge variant="coral">
                      <Flame className="h-3 w-3" /> Đang thịnh hành
                    </Badge>
                  )}
                </div>
              </div>

              <Button
                variant={detail.is_following ? "secondary" : "primary"}
                loading={followBusy}
                onClick={() => void handleFollowTag()}
              >
                {detail.is_following ? (
                  <>
                    <CheckCircle2 className="h-4 w-4" /> Đang theo dõi
                  </>
                ) : (
                  "Theo dõi hashtag"
                )}
              </Button>
            </div>

            {detail.related_hashtags.length > 0 && (
              <section className="space-y-2">
                <p className="text-xs font-medium text-ink-secondary">Hashtag liên quan</p>
                <div className="flex flex-wrap gap-2">
                  {detail.related_hashtags.map((rel) => (
                    <Link
                      key={rel.tag}
                      href={`/explore/tags/${encodeURIComponent(rel.tag)}`}
                      className="rounded-full border vyro-border bg-surface px-3 py-1 text-xs text-brand-pulse hover:bg-elevated"
                    >
                      #{rel.display_tag} ({rel.posts_count})
                    </Link>
                  ))}
                </div>
              </section>
            )}

            <Tabs
              layoutId="tagSortTabs"
              active={sort}
              onChange={(id) => setSort(id as "top" | "recent")}
              items={[
                { id: "top", label: "Nổi bật nhất" },
                { id: "recent", label: "Mới nhất" },
              ]}
            />

            {posts.length === 0 ? (
              <EmptyState
                title={`Chưa có bài viết nào với #${detail.display_tag}`}
                description="Hãy là người đầu tiên đăng nội dung với hashtag này!"
              />
            ) : (
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                {posts.map((p) => {
                  const thumb = p.media[0]?.thumbnail_url || p.media[0]?.public_url;
                  return (
                    <Link
                      key={p.id}
                      href={`/post/${p.id}`}
                      className="group relative aspect-[4/5] rounded-3xl overflow-hidden border vyro-border bg-elevated"
                    >
                      <DiscoveryThumb
                        src={thumb}
                        alt={p.caption.slice(0, 40) || detail.display_tag}
                        fallbackText={p.caption}
                        className="h-full w-full object-cover transition-transform duration-300 group-hover:scale-105"
                      />
                      <div className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-black/85 via-black/35 to-transparent p-3.5 text-xs text-white">
                        <p className="truncate font-semibold">@{p.author.username}</p>
                        <p className="mt-1 line-clamp-2 text-[11px] text-white/85">{p.caption}</p>
                        <p className="mt-1 font-mono text-[11px] text-white/80 flex items-center gap-3">
                          <span>{formatCompactNumber(p.views_count)} xem</span>
                          <span className="inline-flex items-center gap-1">
                            <Heart className="h-3 w-3" /> {formatCompactNumber(p.likes_count)}
                          </span>
                        </p>
                      </div>
                    </Link>
                  );
                })}
              </div>
            )}
          </>
        ) : null}
      </div>
    </AppShell>
  );
}
