"use client";

import { Clock, Search as SearchIcon, Trash2 } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

import { EmptyState, ErrorState } from "@/components/feedback/States";
import { AppShell } from "@/components/shell/AppShell";
import { Avatar } from "@/components/ui/Avatar";
import { Input } from "@/components/ui/Input";
import { Skeleton } from "@/components/ui/Skeleton";
import { Tabs } from "@/components/ui/Tabs";
import { apiFetch, type HashtagOut, type SearchResultOut } from "@/lib/api-client";

const SEARCH_HISTORY_KEY = "vyro_search_history_v1";

const SEARCH_TABS = [
  { id: "all", label: "Tất cả" },
  { id: "users", label: "Tài khoản" },
  { id: "posts", label: "Bài viết & Video" },
  { id: "hashtags", label: "Hashtag" },
] as const;

export default function SearchPage() {
  const [query, setQuery] = useState("");
  const [tab, setTab] = useState<"all" | "users" | "posts" | "hashtags">("all");
  const [result, setResult] = useState<SearchResultOut | null>(null);
  const [trending, setTrending] = useState<HashtagOut[]>([]);
  const [history, setHistory] = useState<string[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    try {
      const saved = window.localStorage.getItem(SEARCH_HISTORY_KEY);
      if (saved) setHistory(JSON.parse(saved) as string[]);
    } catch {
      /* ignore invalid localStorage */
    }
    void apiFetch<HashtagOut[]>("/hashtags/trending?limit=8").then((res) => {
      if (res.success && res.data) setTrending(res.data);
    });
  }, []);

  useEffect(() => {
    const trimmed = query.trim();
    if (!trimmed) {
      setResult(null);
      setError(null);
      return;
    }
    const timer = setTimeout(async () => {
      setLoading(true);
      setError(null);
      const res = await apiFetch<SearchResultOut>(
        `/search?q=${encodeURIComponent(trimmed)}&type=${tab}&limit=20`
      );
      if (!res.success) {
        setError(res.error?.message || "Không thể thực hiện tìm kiếm.");
        setResult(null);
      } else {
        setResult(res.data);
        setHistory((prev) => {
          const next = [trimmed, ...prev.filter((item) => item !== trimmed)].slice(0, 6);
          try {
            window.localStorage.setItem(SEARCH_HISTORY_KEY, JSON.stringify(next));
          } catch {
            /* ignore */
          }
          return next;
        });
      }
      setLoading(false);
    }, 300);
    return () => clearTimeout(timer);
  }, [query, tab]);

  const clearHistory = () => {
    setHistory([]);
    window.localStorage.removeItem(SEARCH_HISTORY_KEY);
  };

  return (
    <AppShell activeNav="search">
      <div className="mx-auto max-w-3xl px-4 py-6 space-y-5">
        <h1 className="font-display text-2xl font-bold">Tìm kiếm trên VYRO</h1>

        <div className="relative">
          <Input
            placeholder="Tìm tài khoản, bài viết, video, #hashtag..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            aria-label="Từ khóa tìm kiếm"
            autoFocus
          />
          <SearchIcon className="pointer-events-none absolute right-3.5 top-3 h-5 w-5 text-ink-secondary" />
        </div>

        <Tabs
          items={SEARCH_TABS}
          active={tab}
          onChange={setTab}
          layoutId="search-type-tabs"
        />

        {loading ? (
          <div className="space-y-3">
            {[1, 2, 3].map((i) => (
              <Skeleton key={i} className="h-16 rounded-2xl" />
            ))}
          </div>
        ) : error ? (
          <ErrorState message={error} onRetry={() => setQuery((q) => q)} />
        ) : !query.trim() ? (
          <div className="space-y-5">
            {history.length > 0 && (
              <section className="rounded-3xl border vyro-border bg-surface p-5 space-y-3">
                <div className="flex items-center justify-between text-xs text-ink-secondary">
                  <span className="flex items-center gap-1.5 font-semibold">
                    <Clock className="h-3.5 w-3.5" /> Tìm kiếm gần đây
                  </span>
                  <button
                    type="button"
                    onClick={clearHistory}
                    className="inline-flex items-center gap-1 hover:text-brand-coral"
                  >
                    <Trash2 className="h-3 w-3" /> Xóa lịch sử
                  </button>
                </div>
                <div className="flex flex-wrap gap-2">
                  {history.map((term) => (
                    <button
                      key={term}
                      type="button"
                      onClick={() => setQuery(term)}
                      className="rounded-xl border vyro-border bg-elevated px-3 py-1.5 text-xs hover:border-brand-indigo"
                    >
                      {term}
                    </button>
                  ))}
                </div>
              </section>
            )}

            {trending.length > 0 && (
              <section className="rounded-3xl border vyro-border bg-surface p-5 space-y-3">
                <p className="text-xs font-semibold text-ink-secondary">Từ khóa gợi ý thịnh hành</p>
                <div className="flex flex-wrap gap-2">
                  {trending.map((t) => (
                    <button
                      key={t.tag}
                      type="button"
                      onClick={() => setQuery(`#${t.display_tag}`)}
                      className="rounded-xl border vyro-border bg-elevated px-3 py-1.5 text-xs text-brand-pulse hover:border-brand-pulse/60"
                    >
                      #{t.display_tag}
                    </button>
                  ))}
                </div>
              </section>
            )}

            <EmptyState
              icon={SearchIcon}
              title="Nhập từ khóa để bắt đầu"
              description="Tìm kiếm nhà sáng tạo, video ngắn, bài viết hoặc #hashtag thịnh hành."
            />
          </div>
        ) : !result ||
          (result.users.length === 0 &&
            result.posts.length === 0 &&
            result.hashtags.length === 0) ? (
          <EmptyState
            title={`Không tìm thấy kết quả cho "${query}"`}
            description="Thử từ khóa khác ngắn hơn hoặc chuyển sang tab Tất cả."
          />
        ) : (
          <div className="space-y-6">
            {result.users.length > 0 && (
              <section className="space-y-2.5">
                <h2 className="font-display text-sm font-semibold text-ink-secondary">Tài khoản</h2>
                <div className="grid gap-2.5 sm:grid-cols-2">
                  {result.users.map((u) => (
                    <Link
                      key={u.id}
                      href={`/u/${u.username}`}
                      className="flex items-center gap-3 rounded-2xl border vyro-border bg-surface p-3 hover:bg-elevated"
                    >
                      <Avatar name={u.display_name} src={u.avatar_url} />
                      <div className="min-w-0">
                        <p className="text-sm font-semibold truncate">{u.display_name}</p>
                        <p className="text-xs text-ink-secondary truncate">@{u.username}</p>
                      </div>
                    </Link>
                  ))}
                </div>
              </section>
            )}

            {result.hashtags.length > 0 && (
              <section className="space-y-2.5">
                <h2 className="font-display text-sm font-semibold text-ink-secondary">Hashtag</h2>
                <div className="flex flex-wrap gap-2">
                  {result.hashtags.map((h) => (
                    <Link
                      key={h.tag}
                      href={`/explore?tag=${encodeURIComponent(h.tag)}`}
                      className="rounded-xl border vyro-border bg-surface px-3.5 py-2 text-xs text-brand-pulse hover:bg-elevated"
                    >
                      #{h.display_tag} • {h.posts_count}
                    </Link>
                  ))}
                </div>
              </section>
            )}

            {result.posts.length > 0 && (
              <section className="space-y-2.5">
                <h2 className="font-display text-sm font-semibold text-ink-secondary">Bài viết</h2>
                <div className="space-y-2.5">
                  {result.posts.map((p) => (
                    <Link
                      key={p.id}
                      href={`/post/${p.id}`}
                      className="block rounded-2xl border vyro-border bg-surface p-4 hover:bg-elevated"
                    >
                      <div className="flex items-center justify-between text-xs text-ink-secondary">
                        <span>@{p.author.username}</span>
                        <span className="font-mono">{p.post_type}</span>
                      </div>
                      <p className="mt-1.5 text-sm line-clamp-2">{p.caption}</p>
                    </Link>
                  ))}
                </div>
              </section>
            )}
          </div>
        )}
      </div>
    </AppShell>
  );
}
