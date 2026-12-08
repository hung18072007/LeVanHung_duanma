"use client";

import {
  ArrowDownToLine,
  BadgeDollarSign,
  BarChart3,
  Coins,
  Eye,
  HeartHandshake,
  Plus,
  ShoppingBag,
  Sparkles,
  Wallet,
} from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { CreatorNav } from "@/components/creator/CreatorNav";
import { AppShell } from "@/components/shell/AppShell";
import { Button } from "@/components/ui/Button";
import { apiFetch } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-store";

interface DailyPoint {
  stat_date: string;
  views_count: number;
  watch_time_seconds: number;
  likes_count: number;
  comments_count: number;
  shares_count: number;
  new_followers: number;
  estimated_revenue_cents: number;
}

interface TopPost {
  id: string;
  caption: string;
  post_type: string;
  is_sponsored: boolean;
  views_count: number;
  likes_count: number;
  comments_count: number;
  shares_count: number;
}

interface AnalyticsOverview {
  range: "7d" | "30d" | "90d";
  summary: {
    views: number;
    watch_hours: number;
    engagement_rate: number;
    new_followers: number;
    likes: number;
    comments: number;
    shares: number;
    estimated_revenue_vnd: number;
  };
  daily_series: DailyPoint[];
  top_posts: TopPost[];
}

interface WalletOut {
  user_id: string;
  currency: string;
  available_balance: number;
  pending_balance: number;
  monetization_tier: string;
  monetization_enabled: boolean;
}

interface LedgerEntry {
  id: string;
  entry_type: string;
  amount: number;
  balance_after: number;
  note: string;
  created_at: string;
}

interface PayoutItem {
  id: string;
  amount: number;
  destination_info: string;
  status: string;
  review_note?: string | null;
  created_at: string;
}

interface CommerceProduct {
  id: string;
  title: string;
  price_amount: number;
  external_or_shop_url: string;
}

function formatVnd(amount: number): string {
  return `${amount.toLocaleString("vi-VN")} ₫`;
}

export default function CreatorDashboardPage() {
  const router = useRouter();
  const { user, loading: authLoading } = useAuth();
  const [range, setRange] = useState<"7d" | "30d" | "90d">("30d");
  const [analytics, setAnalytics] = useState<AnalyticsOverview | null>(null);
  const [wallet, setWallet] = useState<WalletOut | null>(null);
  const [ledger, setLedger] = useState<LedgerEntry[]>([]);
  const [payouts, setPayouts] = useState<PayoutItem[]>([]);
  const [products, setProducts] = useState<CommerceProduct[]>([]);

  const [payoutAmount, setPayoutAmount] = useState("20000");
  const [payoutDest, setPayoutDest] = useState("");
  const [prodTitle, setProdTitle] = useState("");
  const [prodPrice, setProdPrice] = useState("150000");
  const [prodUrl, setProdUrl] = useState("");
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    setError(null);
    const [anRes, walRes, ledRes, payRes, prodRes] = await Promise.all([
      apiFetch<AnalyticsOverview>(`/creator/analytics/overview?range=${range}`),
      apiFetch<WalletOut>("/creator/wallet"),
      apiFetch<LedgerEntry[]>("/creator/wallet/ledger?limit=25"),
      apiFetch<PayoutItem[]>("/creator/payouts"),
      apiFetch<CommerceProduct[]>(
        user ? `/commerce/products?seller_id=${user.id}` : "/commerce/products"
      ),
    ]);
    if (anRes.success && anRes.data) setAnalytics(anRes.data);
    if (walRes.success && walRes.data) setWallet(walRes.data);
    if (ledRes.success && ledRes.data) setLedger(ledRes.data);
    if (payRes.success && payRes.data) setPayouts(payRes.data);
    if (prodRes.success && prodRes.data) setProducts(prodRes.data);
  }, [range, user]);

  useEffect(() => {
    if (!authLoading && !user) {
      router.replace("/login");
    }
  }, [authLoading, user, router]);

  useEffect(() => {
    if (user) {
      void loadAll();
    }
  }, [user, loadAll]);

  const toggleMonetization = async () => {
    if (!wallet) return;
    const res = await apiFetch<WalletOut>("/creator/wallet/monetization", {
      method: "PATCH",
      body: JSON.stringify({ monetization_enabled: !wallet.monetization_enabled }),
    });
    if (res.success && res.data) {
      setWallet(res.data);
      setNotice(
        res.data.monetization_enabled
          ? "Đã kích hoạt chế độ Creator Partner."
          : "Đã tạm tắt chế độ kiếm tiền."
      );
    }
  };

  const sandboxTopup = async () => {
    setError(null);
    const res = await apiFetch("/creator/wallet/topup", {
      method: "POST",
      headers: { "Idempotency-Key": `web-topup-${Date.now()}` },
      body: JSON.stringify({ amount: 100000, provider: "VNPAY_SANDBOX" }),
    });
    if (!res.success) {
      setError(res.error?.message || "Nạp tiền sandbox thất bại.");
      return;
    }
    setNotice("Đã nạp thử 100.000 ₫ vào ví (VNPay Sandbox).");
    void loadAll();
  };

  const handlePayout = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    const amount = Number(payoutAmount);
    if (!Number.isFinite(amount) || amount < 10000 || !payoutDest.trim()) {
      setError("Nhập số tiền >= 10.000 ₫ và thông tin tài khoản nhận.");
      return;
    }
    const res = await apiFetch("/creator/payouts", {
      method: "POST",
      headers: { "Idempotency-Key": `web-payout-${Date.now()}` },
      body: JSON.stringify({ amount, destination_info: payoutDest.trim() }),
    });
    if (!res.success) {
      setError(res.error?.message || "Không thể gửi yêu cầu rút tiền.");
      return;
    }
    setPayoutDest("");
    setNotice("Đã tạo yêu cầu rút tiền, chờ Admin xét duyệt.");
    void loadAll();
  };

  const handleCreateProduct = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    const price = Number(prodPrice);
    if (!prodTitle.trim() || !prodUrl.trim() || !Number.isFinite(price)) return;
    const res = await apiFetch("/commerce/products", {
      method: "POST",
      body: JSON.stringify({
        title: prodTitle.trim(),
        price_amount: price,
        external_or_shop_url: prodUrl.trim(),
      }),
    });
    if (!res.success) {
      setError(res.error?.message || "Không thể thêm sản phẩm.");
      return;
    }
    setProdTitle("");
    setProdUrl("");
    setNotice("Đã thêm sản phẩm vào danh mục Social Commerce.");
    void loadAll();
  };

  const maxDailyViews = Math.max(1, ...(analytics?.daily_series.map((d) => d.views_count) ?? [1]));

  return (
    <AppShell activeNav="creator">
      <div className="mx-auto max-w-6xl px-4 py-6 space-y-6">
        <header className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="font-display text-2xl font-bold flex items-center gap-2">
              <BadgeDollarSign className="h-6 w-6 text-brand-pulse" />
              Creator Economy &amp; Analytics
            </h1>
            <p className="text-xs text-ink-secondary mt-1">
              Thống kê lượt xem hợp lệ (≥ 3 giây), Ví Creator bất biến &amp; Social Commerce.
            </p>
          </div>
          <div className="flex items-center gap-2">
            {(["7d", "30d", "90d"] as const).map((r) => (
              <button
                key={r}
                type="button"
                onClick={() => setRange(r)}
                className={`rounded-xl border px-3 py-1.5 text-xs font-mono ${
                  range === r
                    ? "border-brand-indigo bg-brand-indigo/20 text-ink-primary"
                    : "vyro-border bg-surface text-ink-secondary"
                }`}
              >
                {r}
              </button>
            ))}
            <Link
              href="/creator/dashboard"
              className="rounded-xl border border-brand-indigo/60 bg-brand-indigo/15 px-3 py-1.5 text-xs font-medium text-ink-primary hover:bg-brand-indigo/25 flex items-center gap-1"
            >
              <BarChart3 className="h-3.5 w-3.5 text-brand-pulse" /> Dashboard Chi tiết
            </Link>
            <Link
              href="/ai/studio"
              className="rounded-xl border vyro-border bg-surface px-3 py-1.5 text-xs text-brand-pulse hover:border-brand-indigo flex items-center gap-1"
            >
              <Sparkles className="h-3.5 w-3.5" /> AI Analytics Agent
            </Link>
          </div>
        </header>

        <CreatorNav activeTab="hub" />

        {notice && (
          <div className="rounded-2xl border border-green-500/40 bg-green-500/10 px-4 py-2.5 text-xs text-green-300">
            {notice}
          </div>
        )}
        {error && (
          <div className="rounded-2xl border border-red-500/40 bg-red-500/10 px-4 py-2.5 text-xs text-red-300">
            {error}
          </div>
        )}

        {analytics && (
          <section className="grid grid-cols-2 lg:grid-cols-4 gap-4">
            <div className="rounded-2xl border vyro-border bg-surface p-4">
              <p className="text-xs text-ink-secondary flex items-center gap-1.5">
                <Eye className="h-4 w-4 text-brand-pulse" /> Lượt xem hợp lệ
              </p>
              <p className="mt-2 font-mono text-2xl font-bold">{analytics.summary.views}</p>
            </div>
            <div className="rounded-2xl border vyro-border bg-surface p-4">
              <p className="text-xs text-ink-secondary flex items-center gap-1.5">
                <BarChart3 className="h-4 w-4 text-brand-indigo" /> Thời gian xem (giờ)
              </p>
              <p className="mt-2 font-mono text-2xl font-bold">{analytics.summary.watch_hours}h</p>
            </div>
            <div className="rounded-2xl border vyro-border bg-surface p-4">
              <p className="text-xs text-ink-secondary flex items-center gap-1.5">
                <HeartHandshake className="h-4 w-4 text-brand-coral" /> Tương tác / Follower
              </p>
              <p className="mt-2 font-mono text-2xl font-bold">
                {(analytics.summary.engagement_rate * 100).toFixed(1)}% • +{analytics.summary.new_followers}
              </p>
            </div>
            <div className="rounded-2xl border vyro-border bg-surface p-4">
              <p className="text-xs text-ink-secondary flex items-center gap-1.5">
                <Coins className="h-4 w-4 text-amber-400" /> Doanh thu kỳ ({range})
              </p>
              <p className="mt-2 font-mono text-2xl font-bold text-amber-300">
                {formatVnd(analytics.summary.estimated_revenue_vnd)}
              </p>
            </div>
          </section>
        )}

        <div className="grid gap-6 lg:grid-cols-12">
          <section className="lg:col-span-7 rounded-3xl border vyro-border bg-surface p-5 space-y-4">
            <h2 className="font-display text-base font-semibold">Biểu đồ lượt xem theo ngày</h2>
            <div className="flex items-end gap-2 h-40 pt-4 border-b vyro-border pb-2">
              {(analytics?.daily_series ?? []).map((pt) => {
                const hPct = Math.max(8, Math.round((pt.views_count / maxDailyViews) * 100));
                return (
                  <div
                    key={pt.stat_date}
                    className="flex-1 flex flex-col items-center justify-end gap-1 h-full"
                    title={`${pt.stat_date}: ${pt.views_count} lượt xem`}
                  >
                    <div
                      className="w-full max-w-[28px] rounded-t-lg bg-gradient-to-t from-brand-indigo to-brand-pulse transition-all"
                      style={{ height: `${hPct}%` }}
                    />
                    <span className="font-mono text-[10px] text-ink-secondary">
                      {pt.stat_date.slice(5)}
                    </span>
                  </div>
                );
              })}
            </div>

            <div className="space-y-2">
              <h3 className="text-xs font-semibold text-ink-secondary uppercase tracking-wide">
                Top bài viết hiệu suất cao
              </h3>
              {(analytics?.top_posts ?? []).length === 0 ? (
                <p className="text-xs text-ink-secondary">Chưa có bài viết nào.</p>
              ) : (
                analytics?.top_posts.map((p) => (
                  <div
                    key={p.id}
                    className="flex items-center justify-between gap-3 rounded-xl border vyro-border bg-elevated px-3.5 py-2.5 text-xs"
                  >
                    <div className="min-w-0">
                      <p className="truncate font-medium">
                        {p.caption || `Bài đăng ${p.post_type}`}
                      </p>
                      <div className="mt-1 flex items-center gap-2 font-mono text-[11px] text-ink-secondary">
                        <span>{p.post_type}</span>
                        {p.is_sponsored && (
                          <span className="rounded bg-amber-500/20 px-1.5 py-0.5 text-amber-300">
                            Tài trợ
                          </span>
                        )}
                      </div>
                    </div>
                    <span className="font-mono text-brand-pulse shrink-0">
                      {p.views_count} views • {p.likes_count} ❤
                    </span>
                  </div>
                ))
              )}
            </div>
          </section>

          <section className="lg:col-span-5 rounded-3xl border vyro-border bg-surface p-5 space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="font-display text-base font-semibold flex items-center gap-2">
                <Wallet className="h-4 w-4 text-brand-pulse" />
                Ví Creator ({wallet?.monetization_tier ?? "STARTER"})
              </h2>
              <Button size="sm" variant="secondary" onClick={() => void toggleMonetization()}>
                {wallet?.monetization_enabled ? "Đang bật kiếm tiền" : "Bật kiếm tiền"}
              </Button>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div className="rounded-2xl border vyro-border bg-elevated p-3.5">
                <p className="text-[11px] text-ink-secondary">Số dư khả dụng</p>
                <p className="mt-1 font-mono text-lg font-bold text-green-300">
                  {formatVnd(wallet?.available_balance ?? 0)}
                </p>
              </div>
              <div className="rounded-2xl border vyro-border bg-elevated p-3.5">
                <p className="text-[11px] text-ink-secondary">Đang chờ rút</p>
                <p className="mt-1 font-mono text-lg font-bold text-amber-300">
                  {formatVnd(wallet?.pending_balance ?? 0)}
                </p>
              </div>
            </div>

            <Button size="sm" variant="secondary" className="w-full" onClick={() => void sandboxTopup()}>
              <Plus className="h-3.5 w-3.5" /> Nạp thử 100.000 ₫ (VNPay Sandbox)
            </Button>

            <form onSubmit={(e) => void handlePayout(e)} className="space-y-2.5 border-t vyro-border pt-3">
              <h3 className="text-xs font-semibold flex items-center gap-1.5">
                <ArrowDownToLine className="h-3.5 w-3.5 text-brand-coral" /> Yêu cầu rút tiền
              </h3>
              <div className="grid grid-cols-2 gap-2">
                <input
                  type="number"
                  min={10000}
                  value={payoutAmount}
                  onChange={(e) => setPayoutAmount(e.target.value)}
                  placeholder="Số tiền (VND)"
                  className="rounded-xl border vyro-border bg-elevated px-3 py-2 text-xs"
                />
                <input
                  type="text"
                  value={payoutDest}
                  onChange={(e) => setPayoutDest(e.target.value)}
                  placeholder="Số TK / MoMo..."
                  className="rounded-xl border vyro-border bg-elevated px-3 py-2 text-xs"
                />
              </div>
              <Button type="submit" size="sm" className="w-full">
                Gửi yêu cầu rút tiền
              </Button>
            </form>

            {payouts.length > 0 && (
              <div className="space-y-1.5">
                <p className="text-[11px] font-mono text-ink-secondary">Lịch sử rút tiền gần đây</p>
                {payouts.slice(0, 3).map((p) => (
                  <div
                    key={p.id}
                    className="flex justify-between rounded-xl border vyro-border bg-elevated px-3 py-2 text-xs"
                  >
                    <span>{formatVnd(p.amount)} • {p.destination_info}</span>
                    <span className="font-mono text-brand-pulse">{p.status}</span>
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>

        <div className="grid gap-6 lg:grid-cols-12">
          <section className="lg:col-span-7 rounded-3xl border vyro-border bg-surface p-5 space-y-3">
            <h2 className="font-display text-base font-semibold">Sổ cái Giao dịch (Ledger)</h2>
            {ledger.length === 0 ? (
              <p className="text-xs text-ink-secondary">Chưa có giao dịch ví nào.</p>
            ) : (
              <div className="space-y-2 max-h-72 overflow-y-auto">
                {ledger.map((item) => (
                  <div
                    key={item.id}
                    className="flex items-center justify-between gap-2 rounded-xl border vyro-border bg-elevated px-3.5 py-2.5 text-xs"
                  >
                    <div>
                      <p className="font-mono font-semibold text-brand-indigo">{item.entry_type}</p>
                      <p className="text-ink-secondary">{item.note}</p>
                    </div>
                    <div className="text-right font-mono">
                      <p className={item.amount >= 0 ? "text-green-300" : "text-red-300"}>
                        {item.amount >= 0 ? `+${formatVnd(item.amount)}` : formatVnd(item.amount)}
                      </p>
                      <p className="text-[10px] text-ink-secondary">
                        Sau GD: {formatVnd(item.balance_after)}
                      </p>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>

          <section className="lg:col-span-5 rounded-3xl border vyro-border bg-surface p-5 space-y-3">
            <h2 className="font-display text-base font-semibold flex items-center gap-2">
              <ShoppingBag className="h-4 w-4 text-brand-indigo" /> Social Commerce Catalog
            </h2>
            <form onSubmit={(e) => void handleCreateProduct(e)} className="space-y-2">
              <input
                type="text"
                value={prodTitle}
                onChange={(e) => setProdTitle(e.target.value)}
                placeholder="Tên sản phẩm gắn thẻ video..."
                className="w-full rounded-xl border vyro-border bg-elevated px-3 py-2 text-xs"
              />
              <div className="grid grid-cols-2 gap-2">
                <input
                  type="number"
                  min={1000}
                  value={prodPrice}
                  onChange={(e) => setProdPrice(e.target.value)}
                  placeholder="Giá (VND)"
                  className="rounded-xl border vyro-border bg-elevated px-3 py-2 text-xs"
                />
                <input
                  type="url"
                  value={prodUrl}
                  onChange={(e) => setProdUrl(e.target.value)}
                  placeholder="https://shop..."
                  className="rounded-xl border vyro-border bg-elevated px-3 py-2 text-xs"
                />
              </div>
              <Button type="submit" size="sm" variant="secondary" className="w-full">
                Thêm sản phẩm
              </Button>
            </form>
            <div className="space-y-1.5 max-h-40 overflow-y-auto">
              {products.map((pr) => (
                <div
                  key={pr.id}
                  className="flex items-center justify-between rounded-xl border vyro-border bg-elevated px-3 py-2 text-xs"
                >
                  <span className="truncate font-medium">{pr.title}</span>
                  <span className="font-mono text-brand-pulse">{formatVnd(pr.price_amount)}</span>
                </div>
              ))}
            </div>
          </section>
        </div>
      </div>
    </AppShell>
  );
}
