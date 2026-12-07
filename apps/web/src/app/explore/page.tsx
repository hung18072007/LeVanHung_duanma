"use client";

import {
  CheckCircle2,
  Compass,
  EyeOff,
  Flame,
  Hash,
  Heart,
  SlidersHorizontal,
  Sparkles,
  ThumbsUp,
  UserCheck,
  UserPlus,
  Users,
} from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useMemo, useState } from "react";

import { DiscoveryThumb } from "@/components/discovery/DiscoveryThumb";
import { EmptyState, ErrorState } from "@/components/feedback/States";
import { AppShell } from "@/components/shell/AppShell";
import { Avatar } from "@/components/ui/Avatar";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Modal } from "@/components/ui/Modal";
import { Skeleton } from "@/components/ui/Skeleton";
import { Tabs } from "@/components/ui/Tabs";
import { useToast } from "@/components/ui/Toast";
import { useAuth } from "@/lib/auth-store";
import { apiFetch, type FollowStatusOut, type PostOut } from "@/lib/api-client";
import {
  getExploreBundle,
  getExploreRecommended,
  getExploreTrending,
  getMyInterests,
  submitRecommendationFeedback,
  updateMyInterests,
  type ExploreFeedBundle,
  type TrendingBundle,
  type TrendingCreator,
  type TrendingWindow,
  type UserInterests,
} from "@/lib/discovery-api";
import { formatCompactNumber, TRENDING_WINDOW_OPTIONS } from "@/lib/discovery-helpers";

type ExploreTab = "all" | "trending" | "recommended" | "creators";

function ExploreContent() {
  const sp = useSearchParams();
  const router = useRouter();
  const { user } = useAuth();
  const { pushToast } = useToast();

  const legacyTag = sp.get("tag");
  const [windowMode, setWindowMode] = useState<TrendingWindow>("24h");
  const [activeTab, setActiveTab] = useState<ExploreTab>("all");

  const [bundle, setBundle] = useState<ExploreFeedBundle | null>(null);
  const [trendingBundle, setTrendingBundle] = useState<TrendingBundle | null>(null);
  const [moreRecs, setMoreRecs] = useState<PostOut[]>([]);
  const [recsCursor, setRecsCursor] = useState<string | null>(null);
  const [hasMoreRecs, setHasMoreRecs] = useState(false);

  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [hiddenPostIds, setHiddenPostIds] = useState<Set<string>>(new Set());
  const [followBusyId, setFollowBusyId] = useState<string | null>(null);

  const [interestsOpen, setInterestsOpen] = useState(false);
  const [interests, setInterests] = useState<UserInterests | null>(null);
  const [newTopic, setNewTopic] = useState("");
  const [savingInterests, setSavingInterests] = useState(false);

  useEffect(() => {
    if (legacyTag) {
      router.replace(`/explore/tags/${encodeURIComponent(legacyTag.replace(/^#/, ""))}`);
    }
  }, [legacyTag, router]);

  const loadExplore = useCallback(async () => {
    setLoading(true);
    setErrorMsg(null);
    const [bRes, tRes] = await Promise.all([
      getExploreBundle(windowMode),
      getExploreTrending(windowMode),
    ]);
    if (bRes.success && bRes.data) {
      setBundle(bRes.data);
      setMoreRecs([]);
      setRecsCursor(bRes.data.next_cursor ?? null);
      setHasMoreRecs(Boolean(bRes.data.has_more));
    } else {
      setErrorMsg(bRes.error?.message || "Không thể tải bảng khám phá.");
    }
    if (tRes.success && tRes.data) {
      setTrendingBundle(tRes.data);
    }
    setLoading(false);
  }, [windowMode]);

  useEffect(() => {
    void loadExplore();
  }, [loadExplore]);

  const openInterestsModal = async () => {
    if (!user) {
      pushToast("Đăng nhập để tùy chỉnh chủ đề quan tâm của bạn.", "error");
      return;
    }
    setInterestsOpen(true);
    const res = await getMyInterests();
    if (res.success && res.data) {
      setInterests(res.data);
    }
  };

  const handleLoadMoreRecommended = async () => {
    setLoadingMore(true);
    const res = await getExploreRecommended(undefined, recsCursor);
    if (res.success && res.data) {
      setMoreRecs((prev) => [...prev, ...res.data!]);
      setRecsCursor(res.meta.next_cursor ?? null);
      setHasMoreRecs(Boolean(res.meta.has_more));
    }
    setLoadingMore(false);
  };

  const handleFeedback = async (
    post: PostOut,
    feedbackType: "NOT_INTERESTED" | "HIDE_TOPIC" | "MORE_LIKE_THIS"
  ) => {
    if (!user) {
      pushToast("Đăng nhập để cá nhân hóa gợi ý nội dung.", "error");
      return;
    }
    const topic = post.hashtags[0];
    const res = await submitRecommendationFeedback(post.id, {
      feedback_type: feedbackType,
      topic: feedbackType === "HIDE_TOPIC" ? topic : undefined,
    });
    if (res.success) {
      if (feedbackType === "MORE_LIKE_THIS") {
        pushToast("Đã ghi nhận nội dung bạn thích để gợi ý tốt hơn.", "success");
      } else {
        setHiddenPostIds((prev) => new Set([...prev, post.id]));
        pushToast(
          feedbackType === "HIDE_TOPIC" && topic
            ? `Đã ẩn các gợi ý chủ đề #${topic}.`
            : "Đã ẩn bài viết khỏi mục Khám phá.",
          "info"
        );
      }
    }
  };

  const handleCreatorFollow = async (creator: TrendingCreator) => {
    if (!user) {
      pushToast("Vui lòng đăng nhập để theo dõi creator.", "error");
      return;
    }
    setFollowBusyId(creator.id);
    const shouldFollow = creator.following_status === "NONE";
    const res = await apiFetch<FollowStatusOut>(`/users/${creator.id}/follow`, {
      method: shouldFollow ? "POST" : "DELETE",
    });
    setFollowBusyId(null);
    if (res.success && res.data && bundle) {
      const updated = res.data;
      const patch = (list: TrendingCreator[]) =>
        list.map((c) =>
          c.id === creator.id
            ? {
                ...c,
                following_status: updated.following_status,
                followers_count: updated.followers_count,
              }
            : c
        );
      setBundle({
        ...bundle,
        popular_creators: patch(bundle.popular_creators),
        suggested_accounts: patch(bundle.suggested_accounts),
      });
    }
  };

  const allRecommended = useMemo(() => {
    const base = [
      ...(bundle?.recommended_videos ?? []),
      ...(bundle?.recommended_posts ?? []),
      ...moreRecs,
    ];
    const seen = new Set<string>();
    return base.filter((p) => {
      if (seen.has(p.id) || hiddenPostIds.has(p.id)) return false;
      seen.add(p.id);
      return true;
    });
  }, [bundle, hiddenPostIds, moreRecs]);

  const trendingItems = useMemo(() => {
    const base = [...(trendingBundle?.videos ?? []), ...(trendingBundle?.posts ?? [])];
    const seen = new Set<string>();
    return base.filter((p) => {
      if (seen.has(p.id) || hiddenPostIds.has(p.id)) return false;
      seen.add(p.id);
      return true;
    });
  }, [trendingBundle, hiddenPostIds]);

  const creatorsList = useMemo(() => {
    const base = [...(bundle?.popular_creators ?? []), ...(bundle?.suggested_accounts ?? [])];
    const seen = new Set<string>();
    return base.filter((c) => {
      if (seen.has(c.id)) return false;
      seen.add(c.id);
      return true;
    });
  }, [bundle]);

  return (
    <AppShell>
      <div className="space-y-6">
        {/* Header */}
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="font-display text-2xl font-bold flex items-center gap-2">
              <Compass className="h-6 w-6 text-brand-pulse" />
              Khám phá &amp; Xu hướng
            </h1>
            <p className="text-xs text-ink-secondary mt-0.5">
              {trendingBundle?.label || "Nội dung nổi bật, hashtag và nhà sáng tạo phù hợp với bạn"}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <div className="inline-flex rounded-xl border vyro-border bg-surface p-1">
              {TRENDING_WINDOW_OPTIONS.map((w) => (
                <button
                  key={w.id}
                  type="button"
                  onClick={() => setWindowMode(w.id)}
                  className={`rounded-lg px-2.5 py-1 text-xs font-medium transition-colors ${
                    windowMode === w.id
                      ? "bg-brand-indigo text-white"
                      : "text-ink-secondary hover:text-ink-primary"
                  }`}
                >
                  {w.label}
                </button>
              ))}
            </div>
            <Button size="sm" variant="secondary" onClick={() => void openInterestsModal()}>
              <SlidersHorizontal className="h-3.5 w-3.5" />
              Sở thích
            </Button>
          </div>
        </div>

        <Tabs
          layoutId="exploreTabs"
          active={activeTab}
          onChange={(id) => setActiveTab(id as ExploreTab)}
          items={[
            { id: "all", label: "Tổng hợp" },
            { id: "trending", label: "Thịnh hành" },
            { id: "recommended", label: "Đề xuất cho bạn" },
            { id: "creators", label: "Creators nổi bật" },
          ]}
        />

        {errorMsg && <ErrorState message={errorMsg} onRetry={() => void loadExplore()} />}

        {loading ? (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {Array.from({ length: 6 }).map((_, i) => (
              <Skeleton key={i} className="h-64 rounded-3xl" />
            ))}
          </div>
        ) : (
          <div className="space-y-7">
            {/* Trending Hashtags & Topics */}
            {(bundle?.trending_hashtags.length ?? 0) > 0 && (
              <section className="space-y-2.5">
                <div className="flex items-center justify-between">
                  <h2 className="font-display text-sm font-semibold text-ink-secondary flex items-center gap-1.5">
                    <Hash className="h-4 w-4 text-brand-pulse" />
                    Hashtag &amp; Chủ đề nổi bật
                  </h2>
                  {!trendingBundle?.has_sufficient_data && (
                    <Badge variant="default">Phổ biến &amp; Mới nhất</Badge>
                  )}
                </div>
                <div className="flex gap-2 overflow-x-auto pb-1">
                  {bundle!.trending_hashtags.map((h) => (
                    <Link
                      key={h.tag}
                      href={`/explore/tags/${encodeURIComponent(h.tag)}`}
                      className="shrink-0 rounded-full border vyro-border bg-surface px-3.5 py-1.5 text-xs text-ink-primary hover:border-brand-pulse/60 hover:text-brand-pulse transition-colors"
                    >
                      #{h.display_tag}{" "}
                      <span className="font-mono text-ink-secondary">
                        ({formatCompactNumber(h.posts_count)})
                      </span>
                    </Link>
                  ))}
                </div>
              </section>
            )}

            {/* Popular Creators */}
            {(activeTab === "all" || activeTab === "creators") && creatorsList.length > 0 && (
              <section className="space-y-3">
                <h2 className="font-display text-sm font-semibold text-ink-secondary flex items-center gap-1.5">
                  <Users className="h-4 w-4 text-brand-indigo" />
                  Nhà sáng tạo đề xuất
                </h2>
                <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                  {creatorsList.slice(0, activeTab === "creators" ? 18 : 6).map((c) => (
                    <div
                      key={c.id}
                      className="rounded-2xl border vyro-border bg-surface p-3.5 flex items-center gap-3"
                    >
                      <Link href={`/u/${c.username}`} className="flex items-center gap-3 min-w-0 flex-1">
                        <Avatar name={c.display_name} src={c.avatar_url} />
                        <div className="min-w-0">
                          <p className="text-sm font-semibold truncate flex items-center gap-1">
                            {c.display_name}
                            {c.is_verified && <CheckCircle2 className="h-3.5 w-3.5 text-brand-pulse shrink-0" />}
                          </p>
                          <p className="text-xs text-ink-secondary truncate">
                            @{c.username} • {formatCompactNumber(c.followers_count)} theo dõi
                          </p>
                          {c.creator_category && (
                            <Badge className="mt-1" variant="cyan">
                              {c.creator_category}
                            </Badge>
                          )}
                        </div>
                      </Link>
                      {user?.id !== c.id && (
                        <Button
                          size="sm"
                          variant={c.following_status === "NONE" ? "primary" : "secondary"}
                          loading={followBusyId === c.id}
                          onClick={() => void handleCreatorFollow(c)}
                        >
                          {c.following_status === "NONE" ? (
                            <UserPlus className="h-3.5 w-3.5" />
                          ) : (
                            <UserCheck className="h-3.5 w-3.5" />
                          )}
                        </Button>
                      )}
                    </div>
                  ))}
                </div>
              </section>
            )}

            {/* Trending Videos & Posts */}
            {(activeTab === "all" || activeTab === "trending") && trendingItems.length > 0 && (
              <section className="space-y-3">
                <h2 className="font-display text-sm font-semibold text-ink-secondary flex items-center gap-1.5">
                  <Flame className="h-4 w-4 text-brand-coral" />
                  {trendingBundle?.label || "Đang thịnh hành"}
                </h2>
                <ExploreMediaGrid
                  posts={trendingItems}
                  onFeedback={handleFeedback}
                  showFeedback={Boolean(user)}
                />
              </section>
            )}

            {/* Personalized Recommendations */}
            {(activeTab === "all" || activeTab === "recommended") && (
              <section className="space-y-3">
                <h2 className="font-display text-sm font-semibold text-ink-secondary flex items-center gap-1.5">
                  <Sparkles className="h-4 w-4 text-brand-pulse" />
                  Dành riêng cho bạn
                </h2>
                {allRecommended.length === 0 ? (
                  <EmptyState
                    title="Chưa có nội dung đề xuất mới"
                    description="Hãy khám phá thêm bài viết, theo dõi #hashtag hoặc đặt lại sở thích để cập nhật."
                  />
                ) : (
                  <>
                    <ExploreMediaGrid
                      posts={allRecommended}
                      onFeedback={handleFeedback}
                      showFeedback={Boolean(user)}
                    />
                    {hasMoreRecs && recsCursor && (
                      <div className="flex justify-center pt-2">
                        <Button
                          variant="secondary"
                          loading={loadingMore}
                          onClick={() => void handleLoadMoreRecommended()}
                        >
                          Xem thêm gợi ý
                        </Button>
                      </div>
                    )}
                  </>
                )}
              </section>
            )}
          </div>
        )}
      </div>

      {/* Interests Personalization Modal */}
      <Modal
        open={interestsOpen}
        onClose={() => setInterestsOpen(false)}
        title="Tùy chỉnh sở thích khám phá"
        description="Thêm chủ đề bạn yêu thích hoặc khôi phục lại bộ lọc nội dung đã ẩn."
      >
        <div className="space-y-4">
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              const clean = newTopic.trim().replace(/^#/, "");
              if (!clean) return;
              setSavingInterests(true);
              const next = Array.from(
                new Set([...(interests?.preferred_topics ?? []), clean])
              );
              const res = await updateMyInterests({ preferred_topics: next });
              setSavingInterests(false);
              if (res.success && res.data) {
                setInterests(res.data);
                setNewTopic("");
                void loadExplore();
              }
            }}
            className="flex gap-2"
          >
            <input
              type="text"
              value={newTopic}
              onChange={(e) => setNewTopic(e.target.value)}
              placeholder="Thêm chủ đề (VD: AI, Camera, Music)"
              className="flex-1 h-9 rounded-xl border vyro-border bg-surface px-3 text-xs text-ink-primary"
            />
            <Button size="sm" type="submit" loading={savingInterests}>
              Thêm
            </Button>
          </form>

          <div className="space-y-1.5">
            <p className="text-xs font-medium text-ink-secondary">Chủ đề ưu tiên</p>
            <div className="flex flex-wrap gap-1.5">
              {(interests?.preferred_topics ?? []).length === 0 ? (
                <span className="text-xs text-ink-secondary">Chưa chọn chủ đề ưu tiên nào.</span>
              ) : (
                interests!.preferred_topics.map((t) => (
                  <button
                    key={t}
                    type="button"
                    onClick={async () => {
                      const next = interests!.preferred_topics.filter((x) => x !== t);
                      const res = await updateMyInterests({ preferred_topics: next });
                      if (res.success && res.data) {
                        setInterests(res.data);
                        void loadExplore();
                      }
                    }}
                    className="rounded-full bg-brand-indigo/20 border border-brand-indigo/30 px-2.5 py-1 text-xs text-brand-pulse hover:bg-red-500/20"
                  >
                    #{t} ×
                  </button>
                ))
              )}
            </div>
          </div>

          {(interests?.hidden_topics.length ?? 0) > 0 && (
            <div className="space-y-1.5">
              <p className="text-xs font-medium text-ink-secondary">Chủ đề đang ẩn</p>
              <div className="flex flex-wrap gap-1.5">
                {interests!.hidden_topics.map((t) => (
                  <button
                    key={t}
                    type="button"
                    onClick={async () => {
                      const next = interests!.hidden_topics.filter((x) => x !== t);
                      const res = await updateMyInterests({ hidden_topics: next });
                      if (res.success && res.data) {
                        setInterests(res.data);
                        void loadExplore();
                      }
                    }}
                    className="rounded-full bg-surface border vyro-border px-2.5 py-1 text-xs text-ink-secondary hover:text-ink-primary"
                  >
                    {t} (bỏ ẩn)
                  </button>
                ))}
              </div>
            </div>
          )}

          <div className="flex items-center justify-between pt-2 border-t vyro-border">
            <Button
              size="sm"
              variant="ghost"
              onClick={async () => {
                setSavingInterests(true);
                const res = await updateMyInterests({ reset: true });
                setSavingInterests(false);
                if (res.success && res.data) {
                  setInterests(res.data);
                  setHiddenPostIds(new Set());
                  pushToast("Đã đặt lại toàn bộ tùy chọn gợi ý.", "success");
                  void loadExplore();
                }
              }}
            >
              Đặt lại tất cả
            </Button>
            <Button size="sm" onClick={() => setInterestsOpen(false)}>
              Xong
            </Button>
          </div>
        </div>
      </Modal>
    </AppShell>
  );
}

function ExploreMediaGrid({
  posts,
  showFeedback,
  onFeedback,
}: {
  posts: PostOut[];
  showFeedback: boolean;
  onFeedback: (
    post: PostOut,
    feedbackType: "NOT_INTERESTED" | "HIDE_TOPIC" | "MORE_LIKE_THIS"
  ) => void;
}) {
  return (
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
      {posts.map((p) => {
        const thumb = p.media[0]?.thumbnail_url || p.media[0]?.public_url;
        return (
          <div
            key={p.id}
            className="group relative aspect-[4/5] rounded-3xl overflow-hidden border vyro-border bg-elevated"
          >
            <Link href={`/post/${p.id}`} className="block h-full w-full">
              <DiscoveryThumb
                src={thumb}
                alt={p.caption.slice(0, 40) || "VYRO"}
                fallbackText={p.caption}
                className="h-full w-full object-cover transition-transform duration-300 group-hover:scale-105"
              />
              <div className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-black/90 via-black/45 to-transparent p-3.5 text-xs text-white">
                <div className="flex items-center justify-between gap-2">
                  <p className="truncate font-semibold">@{p.author.username}</p>
                  <Badge variant={p.post_type === "VIDEO" ? "cyan" : "default"}>
                    {p.post_type}
                  </Badge>
                </div>
                <p className="mt-1 line-clamp-2 text-[11px] text-white/85">{p.caption}</p>
                <p className="mt-1.5 font-mono text-[11px] text-white/75 flex items-center gap-3">
                  <span>{formatCompactNumber(p.views_count)} xem</span>
                  <span className="inline-flex items-center gap-1">
                    <Heart className="h-3 w-3" /> {formatCompactNumber(p.likes_count)}
                  </span>
                </p>
              </div>
            </Link>

            {showFeedback && (
              <div className="absolute top-2.5 right-2.5 flex items-center gap-1 opacity-0 group-hover:opacity-100 focus-within:opacity-100 transition-opacity">
                <button
                  type="button"
                  title="Thích thêm nội dung tương tự"
                  onClick={(e) => {
                    e.preventDefault();
                    onFeedback(p, "MORE_LIKE_THIS");
                  }}
                  className="rounded-full bg-black/70 p-1.5 text-white hover:bg-brand-indigo"
                >
                  <ThumbsUp className="h-3.5 w-3.5" />
                </button>
                <button
                  type="button"
                  title="Không quan tâm"
                  onClick={(e) => {
                    e.preventDefault();
                    onFeedback(p, "NOT_INTERESTED");
                  }}
                  className="rounded-full bg-black/70 p-1.5 text-white hover:bg-brand-coral"
                >
                  <EyeOff className="h-3.5 w-3.5" />
                </button>
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}

export default function ExplorePage() {
  return (
    <Suspense>
      <ExploreContent />
    </Suspense>
  );
}
