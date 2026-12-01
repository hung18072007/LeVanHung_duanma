"use client";

import { Search as SearchIcon } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

import { AppShell } from "@/components/shell/AppShell";
import { Input } from "@/components/ui/Input";
import { apiFetch, type SearchResultOut } from "@/lib/api-client";

export default function SearchPage() {
  const [query, setQuery] = useState("");
  const [tab, setTab] = useState<"all" | "users" | "posts" | "hashtags">("all");
  const [result, setResult] = useState<SearchResultOut | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    const trimmed = query.trim();
    if (!trimmed) {
      setResult(null);
      return;
    }
    const timer = setTimeout(async () => {
      setLoading(true);
      const res = await apiFetch<SearchResultOut>(
        `/search?q=${encodeURIComponent(trimmed)}&type=${tab}&limit=20`
      );
      setResult(res.success && res.data ? res.data : null);
      setLoading(false);
    }, 300);
    return () => clearTimeout(timer);
  }, [query, tab]);

  return (
    <AppShell activeNav="explore">
      <div className="mx-auto max-w-3xl px-4 py-6 space-y-5">
        <div className="relative">
          <Input
            placeholder="Tìm tài khoản, bài viết, video, #hashtag..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            autoFocus
          />
          <SearchIcon className="pointer-events-none absolute right-3.5 top-3 h-5 w-5 text-ink-secondary" />
        </div>

        <div className="flex items-center gap-2">
          {(
            [
              ["all", "Tất cả"],
              ["users", "Tài khoản"],
              ["posts", "Bài viết"],
              ["hashtags", "Hashtag"],
            ] as const
          ).map(([id, label]) => (
            <button
              key={id}
              type="button"
              onClick={() => setTab(id)}
              className={`rounded-xl px-3.5 py-1.5 text-xs font-medium border vyro-border ${
                tab === id ? "bg-brand-indigo text-white" : "bg-surface text-ink-secondary"
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        {loading ? (
          <div className="space-y-3">
            {[1, 2, 3].map((i) => (
              <div key={i} className="h-16 rounded-2xl bg-surface animate-pulse" />
            ))}
          </div>
        ) : !query.trim() ? (
          <div className="rounded-2xl border vyro-border bg-surface p-8 text-center text-sm text-ink-secondary">
            Nhập từ khóa để tìm kiếm trên hệ sinh thái VYRO.
          </div>
        ) : !result ||
          (result.users.length === 0 &&
            result.posts.length === 0 &&
            result.hashtags.length === 0) ? (
          <div className="rounded-2xl border vyro-border bg-surface p-8 text-center text-sm text-ink-secondary">
            Không tìm thấy kết quả cho &ldquo;{query}&rdquo;.
          </div>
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
                      <div className="flex h-10 w-10 items-center justify-center rounded-full bg-brand-indigo/25 text-xs font-bold text-brand-pulse">
                        {u.display_name.slice(0, 2).toUpperCase()}
                      </div>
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
                      #{h.display_tag} • {h.posts_count} bài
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
                      <p className="text-xs text-ink-secondary">@{p.author.username}</p>
                      <p className="mt-1 text-sm line-clamp-2">{p.caption || "(Bài đăng media)"}</p>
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
