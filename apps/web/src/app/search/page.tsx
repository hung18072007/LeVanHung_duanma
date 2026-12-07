"use client";

import {
  CheckCircle2,
  Clock,
  Eye,
  Film,
  Hash,
  Heart,
  Image as ImageIcon,
  MessageSquare,
  Search as SearchIcon,
  SlidersHorizontal,
  Sparkles,
  Trash2,
  UserCheck,
  UserPlus,
  X,
} from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";

import { DiscoveryThumb } from "@/components/discovery/DiscoveryThumb";
import { EmptyState, ErrorState } from "@/components/feedback/States";
import { AppShell } from "@/components/shell/AppShell";
import { Avatar } from "@/components/ui/Avatar";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Skeleton } from "@/components/ui/Skeleton";
import { Tabs } from "@/components/ui/Tabs";
import { useToast } from "@/components/ui/Toast";
import { useAuth } from "@/lib/auth-store";
import { apiFetch, type FollowStatusOut, type PostOut } from "@/lib/api-client";
import {
  clearSearchHistory,
  deleteSearchHistoryItem,
  getSearchSuggestions,
  globalSearch,
  listSearchHistory,
  trackSearchClick,
  type GlobalSearchResponse,
  type SearchHistoryItem,
  type SearchScopeType,
  type SearchSortMode,
  type SearchSuggestionsResponse,
  type SearchUserItem,
} from "@/lib/discovery-api";
import {
  buildSearchUrlParams,
  formatCompactNumber,
  SEARCH_SCOPE_TABS,
  SEARCH_SORT_OPTIONS,
} from "@/lib/discovery-helpers";

const LOCAL_RECENT_KEY = "vyro_recent_searches";

function readLocalRecent(): string[] {
  if (typeof window === "undefined") return [];
  try {
    const raw = window.localStorage.getItem(LOCAL_RECENT_KEY);
    const parsed = raw ? (JSON.parse(raw) as unknown) : [];
    return Array.isArray(parsed) ? parsed.filter((x): x is string => typeof x === "string") : [];
  } catch {
    return [];
  }
}

function saveLocalRecent(q: string): string[] {
  if (typeof window === "undefined") return [];
  const clean = q.trim();
  if (!clean) return readLocalRecent();
  const next = [clean, ...readLocalRecent().filter((item) => item !== clean)].slice(0, 8);
  window.localStorage.setItem(LOCAL_RECENT_KEY, JSON.stringify(next));
  return next;
}

function SearchPageContent() {
  const sp = useSearchParams();
  const router = useRouter();
  const { user } = useAuth();
  const { pushToast } = useToast();

  const initialQ = sp.get("q") ?? "";
  const initialType = (sp.get("type") as SearchScopeType | null) || "all";
  const initialSort = (sp.get("sort") as SearchSortMode | null) || "relevant";
  const initialVerified = sp.get("verified_only") === "1";
  const initialCategory = sp.get("category") ?? "";
  const initialDays = sp.get("days") ? Number(sp.get("days")) : null;

  const [inputValue, setInputValue] = useState(initialQ);
  const [query, setQuery] = useState(initialQ);
  const [tab, setTab] = useState<SearchScopeType>(initialType);
  const [sort, setSort] = useState<SearchSortMode>(initialSort);
  const [verifiedOnly, setVerifiedOnly] = useState(initialVerified);
  const [category, setCategory] = useState(initialCategory);
  const [days, setDays] = useState<number | null>(initialDays);
  const [filtersOpen, setFiltersOpen] = useState(
    Boolean(initialVerified || initialCategory || initialDays)
  );

  const [loading, setLoading] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [result, setResult] = useState<GlobalSearchResponse | null>(null);
  const [followBusyId, setFollowBusyId] = useState<string | null>(null);

  const [suggestOpen, setSuggestOpen] = useState(false);
  const [suggestions, setSuggestions] = useState<SearchSuggestionsResponse | null>(null);
  const [historyItems, setHistoryItems] = useState<SearchHistoryItem[]>([]);
  const [localRecent, setLocalRecent] = useState<string[]>([]);
  const searchBoxRef = useRef<HTMLDivElement | null>(null);

  const loadHistory = useCallback(async () => {
    if (!user) {
      setLocalRecent(readLocalRecent());
      return;
    }
    const res = await listSearchHistory();
    if (res.success && res.data) {
      setHistoryItems(res.data);
    }
  }, [user]);

  useEffect(() => {
    void loadHistory();
  }, [loadHistory]);

  useEffect(() => {
    const onDocClick = (event: MouseEvent) => {
      if (searchBoxRef.current && !searchBoxRef.current.contains(event.target as Node)) {
        setSuggestOpen(false);
      }
    };
    document.addEventListener("mousedown", onDocClick);
    return () => document.removeEventListener("mousedown", onDocClick);
  }, []);

  // Debounced autocomplete with AbortController
  useEffect(() => {
    if (!suggestOpen) return;
    const ctrl = new AbortController();
    const timer = window.setTimeout(() => {
      void getSearchSuggestions(inputValue.trim(), ctrl.signal).then((res) => {
        if (!ctrl.signal.aborted && res.success && res.data) {
          setSuggestions(res.data);
        }
      });
    }, 180);
    return () => {
      ctrl.abort();
      window.clearTimeout(timer);
    };
  }, [inputValue, suggestOpen]);

  const executeSearch = useCallback(
    async (opts?: { cursor?: string | null; append?: boolean; overrideQuery?: string }) => {
      const activeQ = (opts?.overrideQuery ?? query).trim();
      if (!activeQ) {
        setResult(null);
        setErrorMsg(null);
        return;
      }
      const ctrl = new AbortController();
      if (opts?.append) setLoadingMore(true);
      else setLoading(true);
      setErrorMsg(null);

      const res = await globalSearch(
        {
          q: activeQ,
          type: tab,
          sort,
          verified_only: verifiedOnly,
          category: category.trim() || undefined,
          days: days ?? undefined,
          cursor: opts?.cursor ?? undefined,
          limit: 18,
        },
        ctrl.signal
      );

      if (res.success && res.data) {
        const incoming = res.data;
        if (opts?.append && result) {
          setResult({
            ...incoming,
            users: [...result.users, ...incoming.users],
            posts: [...result.posts, ...incoming.posts],
            videos: [...result.videos, ...incoming.videos],
            images: [...result.images, ...incoming.images],
            hashtags: [...result.hashtags, ...incoming.hashtags],
            comments: [...result.comments, ...incoming.comments],
          });
        } else {
          setResult(incoming);
          if (user) void loadHistory();
          else setLocalRecent(saveLocalRecent(activeQ));
        }
      } else {
        setErrorMsg(res.error?.message || "Không thể tải kết quả tìm kiếm.");
      }
      setLoading(false);
      setLoadingMore(false);
    },
    [category, days, loadHistory, query, result, sort, tab, user, verifiedOnly]
  );

  // Sync when URL or active filters change
  useEffect(() => {
    const clean = query.trim();
    const qs = buildSearchUrlParams({
      q: clean,
      type: tab,
      sort,
      verifiedOnly,
      category,
      days,
    });
    router.replace(qs ? `/search?${qs}` : "/search");
    if (!clean) {
      setResult(null);
      return;
    }
    const ctrl = new AbortController();
    setLoading(true);
    setErrorMsg(null);
    void globalSearch(
      {
        q: clean,
        type: tab,
        sort,
        verified_only: verifiedOnly,
        category: category.trim() || undefined,
        days: days ?? undefined,
        limit: 18,
      },
      ctrl.signal
    ).then((res) => {
      if (ctrl.signal.aborted) return;
      if (res.success && res.data) {
        setResult(res.data);
        if (user) void loadHistory();
        else setLocalRecent(saveLocalRecent(clean));
      } else {
        setErrorMsg(res.error?.message || "Không thể tải kết quả tìm kiếm.");
      }
      setLoading(false);
    });
    return () => ctrl.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [query, tab, sort, verifiedOnly, category, days]);

  const submitQuery = (nextQ: string) => {
    const clean = nextQ.trim();
    setInputValue(clean);
    setSuggestOpen(false);
    setQuery(clean);
  };

  const handleToggleFollow = async (target: SearchUserItem) => {
    if (!user) {
      pushToast("Vui lòng đăng nhập để theo dõi creator.", "error");
      return;
    }
    setFollowBusyId(target.id);
    const shouldFollow = target.following_status === "NONE";
    const res = await apiFetch<FollowStatusOut>(`/users/${target.id}/follow`, {
      method: shouldFollow ? "POST" : "DELETE",
    });
    setFollowBusyId(null);
    if (res.success && res.data && result) {
      const updated = res.data;
      setResult({
        ...result,
        users: result.users.map((u) =>
          u.id === target.id
            ? {
                ...u,
                following_status: updated.following_status,
                followers_count: updated.followers_count,
              }
            : u
        ),
      });
    } else if (!res.success) {
      pushToast(res.error?.message || "Không thể cập nhật theo dõi.", "error");
    }
  };

  const recordClick = (
    targetType: "USER" | "POST" | "VIDEO" | "IMAGE" | "HASHTAG" | "COMMENT",
    targetId: string,
    position: number,
    fromAutocomplete = false
  ) => {
    if (!query.trim()) return;
    void trackSearchClick({
      query: query.trim(),
      target_type: targetType,
      target_id: targetId,
      position,
      from_autocomplete: fromAutocomplete,
    });
  };

  const totalCount = useMemo(() => {
    if (!result) return 0;
    return (
      result.users.length +
      result.videos.length +
      result.images.length +
      result.posts.length +
      result.hashtags.length +
      result.comments.length
    );
  }, [result]);

  const showUsers = (tab === "all" || tab === "users" || tab === "creators") && (result?.users.length ?? 0) > 0;
  const showHashtags = (tab === "all" || tab === "hashtags") && (result?.hashtags.length ?? 0) > 0;
  const showVideos = (tab === "all" || tab === "videos") && (result?.videos.length ?? 0) > 0;
  const showImages = (tab === "all" || tab === "images") && (result?.images.length ?? 0) > 0;
  const showPosts = (tab === "all" || tab === "posts") && (result?.posts.length ?? 0) > 0;
  const showComments = (tab === "all" || tab === "comments") && (result?.comments.length ?? 0) > 0;

  return (
    <AppShell>
      <div className="space-y-5">
        {/* Global Search Bar + Autocomplete */}
        <div ref={searchBoxRef} className="relative z-30">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              submitQuery(inputValue);
            }}
            className="flex flex-wrap gap-2"
          >
            <div className="relative flex-1 min-w-[240px]">
              <SearchIcon className="h-4 w-4 text-ink-secondary absolute left-3.5 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                aria-label="Tìm kiếm toàn nền tảng VYRO"
                placeholder="Tìm creator, video, bài viết, bình luận hoặc #hashtag (có dấu hoặc không dấu)..."
                value={inputValue}
                onFocus={() => setSuggestOpen(true)}
                onKeyDown={(e) => {
                  if (e.key === "Escape") setSuggestOpen(false);
                }}
                onChange={(e) => {
                  setInputValue(e.target.value);
                  setSuggestOpen(true);
                }}
                className="w-full h-11 rounded-xl border vyro-border bg-elevated pl-10 pr-9 text-sm text-ink-primary placeholder:text-ink-secondary/60 focus:border-brand-indigo focus:outline-none"
              />
              {inputValue && (
                <button
                  type="button"
                  aria-label="Xóa từ khóa"
                  onClick={() => {
                    setInputValue("");
                    setQuery("");
                    setSuggestOpen(true);
                  }}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-ink-secondary hover:text-ink-primary"
                >
                  <X className="h-4 w-4" />
                </button>
              )}
            </div>
            <Button type="submit">Tìm kiếm</Button>
            <Button
              type="button"
              variant={filtersOpen ? "primary" : "secondary"}
              onClick={() => setFiltersOpen((prev) => !prev)}
            >
              <SlidersHorizontal className="h-4 w-4" />
              Bộ lọc
            </Button>
          </form>

          {suggestOpen && suggestions && (
            <div className="absolute left-0 right-0 mt-2 rounded-2xl border vyro-border bg-elevated/95 backdrop-blur-xl shadow-2xl p-3 space-y-3">
              {suggestions.users.length > 0 && (
                <div>
                  <p className="text-[11px] font-mono uppercase tracking-wider text-ink-secondary mb-1.5">
                    Tài khoản gợi ý
                  </p>
                  <div className="space-y-1">
                    {suggestions.users.map((u) => (
                      <Link
                        key={u.id}
                        href={`/u/${u.username}`}
                        onClick={() => setSuggestOpen(false)}
                        className="flex items-center gap-2.5 rounded-xl px-2.5 py-1.5 hover:bg-surface"
                      >
                        <Avatar size="sm" name={u.display_name} src={u.avatar_url} />
                        <div className="min-w-0 flex-1">
                          <p className="text-xs font-semibold truncate flex items-center gap-1">
                            {u.display_name}
                            {u.is_verified && <CheckCircle2 className="h-3.5 w-3.5 text-brand-pulse" />}
                          </p>
                          <p className="text-[11px] text-ink-secondary truncate">@{u.username}</p>
                        </div>
                      </Link>
                    ))}
                  </div>
                </div>
              )}

              {suggestions.hashtags.length > 0 && (
                <div>
                  <p className="text-[11px] font-mono uppercase tracking-wider text-ink-secondary mb-1.5">
                    Hashtag liên quan
                  </p>
                  <div className="flex flex-wrap gap-1.5">
                    {suggestions.hashtags.map((h) => (
                      <Link
                        key={h.tag}
                        href={`/explore/tags/${encodeURIComponent(h.tag)}`}
                        onClick={() => setSuggestOpen(false)}
                        className="rounded-xl border vyro-border bg-surface px-2.5 py-1 text-xs text-brand-pulse hover:bg-brand-pulse/10"
                      >
                        #{h.display_tag} ({h.posts_count})
                      </Link>
                    ))}
                  </div>
                </div>
              )}

              {(suggestions.recent_history.length > 0 || suggestions.popular_queries.length > 0) && (
                <div className="flex flex-wrap gap-1.5 pt-1 border-t vyro-border">
                  {suggestions.recent_history.map((item) => (
                    <button
                      key={`rh-${item}`}
                      type="button"
                      onClick={() => submitQuery(item)}
                      className="inline-flex items-center gap-1 rounded-full bg-surface border vyro-border px-2.5 py-1 text-xs text-ink-secondary hover:text-ink-primary"
                    >
                      <Clock className="h-3 w-3" />
                      {item}
                    </button>
                  ))}
                  {suggestions.popular_queries.map((item) => (
                    <button
                      key={`pq-${item}`}
                      type="button"
                      onClick={() => submitQuery(item)}
                      className="inline-flex items-center gap-1 rounded-full bg-brand-indigo/15 border border-brand-indigo/30 px-2.5 py-1 text-xs text-brand-pulse hover:bg-brand-indigo/25"
                    >
                      <Sparkles className="h-3 w-3" />
                      {item}
                    </button>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>

        {/* Filters Panel */}
        {filtersOpen && (
          <div className="rounded-2xl border vyro-border bg-surface p-4 grid gap-3 sm:grid-cols-4 items-end">
            <label className="space-y-1 text-xs">
              <span className="text-ink-secondary font-medium">Sắp xếp theo</span>
              <select
                value={sort}
                onChange={(e) => setSort(e.target.value as SearchSortMode)}
                className="w-full h-9 rounded-xl border vyro-border bg-elevated px-2.5 text-xs text-ink-primary"
              >
                {SEARCH_SORT_OPTIONS.map((opt) => (
                  <option key={opt.id} value={opt.id}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </label>

            <label className="space-y-1 text-xs">
              <span className="text-ink-secondary font-medium">Khoảng thời gian</span>
              <select
                value={days ?? ""}
                onChange={(e) => setDays(e.target.value ? Number(e.target.value) : null)}
                className="w-full h-9 rounded-xl border vyro-border bg-elevated px-2.5 text-xs text-ink-primary"
              >
                <option value="">Mọi thời điểm</option>
                <option value="1">24 giờ qua</option>
                <option value="7">7 ngày qua</option>
                <option value="30">30 ngày qua</option>
              </select>
            </label>

            <label className="space-y-1 text-xs">
              <span className="text-ink-secondary font-medium">Danh mục creator</span>
              <input
                type="text"
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                placeholder="VD: AI, Tech, Music"
                className="w-full h-9 rounded-xl border vyro-border bg-elevated px-2.5 text-xs text-ink-primary placeholder:text-ink-secondary/60"
              />
            </label>

            <label className="flex items-center gap-2 h-9 px-2 text-xs text-ink-primary cursor-pointer select-none">
              <input
                type="checkbox"
                checked={verifiedOnly}
                onChange={(e) => setVerifiedOnly(e.target.checked)}
                className="rounded border vyro-border accent-brand-indigo"
              />
              Chỉ tài khoản đã xác minh
            </label>
          </div>
        )}

        <Tabs
          layoutId="searchTabs"
          active={tab}
          onChange={(id) => setTab(id as SearchScopeType)}
          items={SEARCH_SCOPE_TABS}
        />

        {errorMsg && (
          <ErrorState message={errorMsg} onRetry={() => void executeSearch({ overrideQuery: query })} />
        )}

        {loading ? (
          <div className="space-y-3">
            <Skeleton className="h-24 w-full" />
            <Skeleton className="h-24 w-full" />
            <Skeleton className="h-24 w-full" />
          </div>
        ) : !query.trim() ? (
          <div className="space-y-4">
            {user && historyItems.length > 0 && (
              <div className="rounded-2xl border vyro-border bg-surface p-4 space-y-2.5">
                <div className="flex items-center justify-between text-xs text-ink-secondary">
                  <span className="font-medium">Lịch sử tìm kiếm riêng tư của bạn</span>
                  <button
                    type="button"
                    onClick={async () => {
                      await clearSearchHistory();
                      setHistoryItems([]);
                    }}
                    className="inline-flex items-center gap-1 hover:text-brand-coral"
                  >
                    <Trash2 className="h-3.5 w-3.5" /> Xóa tất cả
                  </button>
                </div>
                <div className="flex flex-wrap gap-2">
                  {historyItems.map((h) => (
                    <span
                      key={h.id}
                      className="inline-flex items-center gap-1.5 rounded-full border vyro-border bg-elevated px-3 py-1 text-xs"
                    >
                      <button
                        type="button"
                        onClick={() => submitQuery(h.query_text)}
                        className="hover:text-brand-pulse"
                      >
                        {h.query_text}
                      </button>
                      <button
                        type="button"
                        aria-label={`Xóa ${h.query_text}`}
                        onClick={async () => {
                          await deleteSearchHistoryItem(h.id);
                          setHistoryItems((prev) => prev.filter((item) => item.id !== h.id));
                        }}
                        className="text-ink-secondary hover:text-brand-coral"
                      >
                        <X className="h-3 w-3" />
                      </button>
                    </span>
                  ))}
                </div>
              </div>
            )}

            {!user && localRecent.length > 0 && (
              <div className="rounded-2xl border vyro-border bg-surface p-4 space-y-2">
                <div className="flex items-center justify-between text-xs text-ink-secondary">
                  <span>Tìm kiếm gần đây trên trình duyệt</span>
                  <button
                    type="button"
                    onClick={() => {
                      window.localStorage.removeItem(LOCAL_RECENT_KEY);
                      setLocalRecent([]);
                    }}
                    className="hover:text-brand-coral"
                  >
                    Xóa
                  </button>
                </div>
                <div className="flex flex-wrap gap-2">
                  {localRecent.map((item) => (
                    <button
                      key={item}
                      type="button"
                      onClick={() => submitQuery(item)}
                      className="rounded-full border vyro-border bg-elevated px-3 py-1 text-xs hover:text-brand-pulse"
                    >
                      {item}
                    </button>
                  ))}
                </div>
              </div>
            )}

            <EmptyState
              icon={SearchIcon}
              title="Nhập từ khóa để bắt đầu khám phá"
              description="Tìm nhà sáng tạo, video ngắn, ảnh, bài viết, bình luận hoặc #hashtag. Hỗ trợ tìm tiếng Việt có dấu lẫn không dấu."
            />
          </div>
        ) : !result || totalCount === 0 ? (
          <EmptyState
            title={`Không tìm thấy kết quả cho "${query}"`}
            description="Thử từ khóa ngắn gọn hơn, bỏ bộ lọc ngày hoặc chuyển sang tab Tất cả."
          />
        ) : (
          <div className="space-y-6">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-ink-secondary">
              <span>
                Tìm thấy <strong className="text-ink-primary">{totalCount}</strong> kết quả phù hợp cho{" "}
                <span className="text-brand-pulse font-medium">&ldquo;{result.query}&rdquo;</span>
              </span>
              <span className="font-mono">{result.took_ms} ms</span>
            </div>

            {showUsers && (
              <section className="space-y-2.5">
                <h2 className="font-display text-sm font-semibold text-ink-secondary">
                  Tài khoản &amp; Nhà sáng tạo ({result.users.length})
                </h2>
                <div className="grid gap-3 sm:grid-cols-2">
                  {result.users.map((u, idx) => (
                    <div
                      key={u.id}
                      className="flex items-center gap-3 rounded-2xl border vyro-border bg-surface p-3.5 hover:border-brand-indigo/40 transition-colors"
                    >
                      <Link
                        href={`/u/${u.username}`}
                        onClick={() => recordClick("USER", u.id, idx)}
                        className="flex items-center gap-3 min-w-0 flex-1"
                      >
                        <Avatar name={u.display_name} src={u.avatar_url} />
                        <div className="min-w-0 flex-1">
                          <p className="text-sm font-semibold truncate flex items-center gap-1">
                            {u.display_name}
                            {u.is_verified && <CheckCircle2 className="h-3.5 w-3.5 text-brand-pulse shrink-0" />}
                          </p>
                          <p className="text-xs text-ink-secondary truncate">
                            @{u.username} • {formatCompactNumber(u.followers_count)} người theo dõi
                          </p>
                          {(u.creator_category || u.bio) && (
                            <p className="mt-1 text-xs text-ink-secondary/90 truncate">
                              {u.creator_category ? `[${u.creator_category}] ` : ""}
                              {u.bio}
                            </p>
                          )}
                        </div>
                      </Link>
                      {user?.id !== u.id && (
                        <Button
                          size="sm"
                          variant={u.following_status === "NONE" ? "primary" : "secondary"}
                          loading={followBusyId === u.id}
                          onClick={() => void handleToggleFollow(u)}
                        >
                          {u.following_status === "NONE" ? (
                            <>
                              <UserPlus className="h-3.5 w-3.5" /> Theo dõi
                            </>
                          ) : u.following_status === "PENDING" ? (
                            "Đã yêu cầu"
                          ) : (
                            <>
                              <UserCheck className="h-3.5 w-3.5" /> Đang theo dõi
                            </>
                          )}
                        </Button>
                      )}
                    </div>
                  ))}
                </div>
              </section>
            )}

            {showHashtags && (
              <section className="space-y-2.5">
                <h2 className="font-display text-sm font-semibold text-ink-secondary flex items-center gap-1.5">
                  <Hash className="h-4 w-4 text-brand-pulse" />
                  Hashtag ({result.hashtags.length})
                </h2>
                <div className="flex flex-wrap gap-2">
                  {result.hashtags.map((h) => (
                    <Link
                      key={h.tag}
                      href={`/explore/tags/${encodeURIComponent(h.tag)}`}
                      className="inline-flex items-center gap-2 rounded-xl border vyro-border bg-surface px-3.5 py-2 text-xs text-brand-pulse hover:bg-elevated"
                    >
                      <span className="font-semibold">#{h.display_tag}</span>
                      <Badge>{formatCompactNumber(h.posts_count)} bài</Badge>
                    </Link>
                  ))}
                </div>
              </section>
            )}

            {showVideos && (
              <SearchPostSection
                title={`Video ngắn (${result.videos.length})`}
                icon={<Film className="h-4 w-4 text-brand-pulse" />}
                posts={result.videos}
                onSelect={(p, idx) => recordClick("VIDEO", p.id, idx)}
              />
            )}

            {showImages && (
              <SearchPostSection
                title={`Hình ảnh (${result.images.length})`}
                icon={<ImageIcon className="h-4 w-4 text-brand-indigo" />}
                posts={result.images}
                onSelect={(p, idx) => recordClick("IMAGE", p.id, idx)}
              />
            )}

            {showPosts && (
              <SearchPostSection
                title={`Bài viết (${result.posts.length})`}
                icon={<Sparkles className="h-4 w-4 text-brand-coral" />}
                posts={result.posts}
                onSelect={(p, idx) => recordClick("POST", p.id, idx)}
              />
            )}

            {showComments && (
              <section className="space-y-2.5">
                <h2 className="font-display text-sm font-semibold text-ink-secondary flex items-center gap-1.5">
                  <MessageSquare className="h-4 w-4 text-brand-indigo" />
                  Bình luận khớp từ khóa ({result.comments.length})
                </h2>
                <div className="space-y-2">
                  {result.comments.map((c, idx) => (
                    <Link
                      key={c.id}
                      href={`/post/${c.post_id}`}
                      onClick={() => recordClick("COMMENT", c.id, idx)}
                      className="block rounded-2xl border vyro-border bg-surface p-3.5 hover:bg-elevated"
                    >
                      <div className="flex items-center justify-between text-xs text-ink-secondary">
                        <span>
                          <strong className="text-ink-primary">{c.author_display_name}</strong> @
                          {c.author_username}
                        </span>
                        <span className="font-mono">{c.likes_count} thích</span>
                      </div>
                      <p className="mt-1.5 text-sm text-ink-primary line-clamp-2">{c.content}</p>
                    </Link>
                  ))}
                </div>
              </section>
            )}

            {result.has_more && result.next_cursor && (
              <div className="flex justify-center pt-2">
                <Button
                  variant="secondary"
                  loading={loadingMore}
                  onClick={() => void executeSearch({ cursor: result.next_cursor, append: true })}
                >
                  Tải thêm kết quả
                </Button>
              </div>
            )}
          </div>
        )}
      </div>
    </AppShell>
  );
}

function SearchPostSection({
  title,
  icon,
  posts,
  onSelect,
}: {
  title: string;
  icon: React.ReactNode;
  posts: PostOut[];
  onSelect: (post: PostOut, index: number) => void;
}) {
  return (
    <section className="space-y-2.5">
      <h2 className="font-display text-sm font-semibold text-ink-secondary flex items-center gap-1.5">
        {icon}
        {title}
      </h2>
      <div className="grid gap-3 sm:grid-cols-2">
        {posts.map((p, idx) => {
          const thumb = p.media[0]?.thumbnail_url || p.media[0]?.public_url;
          return (
            <Link
              key={p.id}
              href={`/post/${p.id}`}
              onClick={() => onSelect(p, idx)}
              className="flex gap-3 rounded-2xl border vyro-border bg-surface p-3.5 hover:bg-elevated transition-colors"
            >
              {thumb && (
                <div className="h-20 w-20 shrink-0 overflow-hidden rounded-xl border vyro-border bg-elevated">
                  <DiscoveryThumb
                    src={thumb}
                    alt={p.caption.slice(0, 40) || "Media"}
                    fallbackText={p.post_type}
                  />
                </div>
              )}
              <div className="min-w-0 flex-1 flex flex-col justify-between">
                <div>
                  <div className="flex items-center justify-between gap-2 text-xs text-ink-secondary">
                    <span className="truncate font-medium text-ink-primary">
                      @{p.author.username}
                    </span>
                    <Badge variant={p.post_type === "VIDEO" ? "cyan" : "default"}>
                      {p.post_type}
                    </Badge>
                  </div>
                  <p className="mt-1 text-sm text-ink-primary line-clamp-2">{p.caption}</p>
                </div>
                <div className="mt-2 flex items-center gap-3 text-[11px] font-mono text-ink-secondary">
                  <span className="inline-flex items-center gap-1">
                    <Eye className="h-3 w-3" /> {formatCompactNumber(p.views_count)}
                  </span>
                  <span className="inline-flex items-center gap-1">
                    <Heart className="h-3 w-3" /> {formatCompactNumber(p.likes_count)}
                  </span>
                  <span className="inline-flex items-center gap-1">
                    <MessageSquare className="h-3 w-3" /> {formatCompactNumber(p.comments_count)}
                  </span>
                </div>
              </div>
            </Link>
          );
        })}
      </div>
    </section>
  );
}

export default function SearchPage() {
  return (
    <Suspense>
      <SearchPageContent />
    </Suspense>
  );
}
