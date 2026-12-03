"use client";

import { Ban, BookOpen, ShieldAlert, ShieldCheck, ShieldOff, VolumeX } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { LoadingState } from "@/components/feedback/States";
import { SettingsNav } from "@/components/settings/SettingsNav";
import { AppShell } from "@/components/shell/AppShell";
import { Button } from "@/components/ui/Button";
import { useToast } from "@/components/ui/Toast";
import type { UserSummary } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-store";
import {
  listBlockedUsers,
  listMutedUsers,
  listRestrictedUsers,
  unblockUser,
  unmuteUser,
  unrestrictUser,
  type MutedUserItem,
  type RestrictedUserItem,
} from "@/lib/trust-safety-api";

export default function SafetySettingsPage() {
  const { user, loading: authLoading } = useAuth();
  const { pushToast } = useToast();
  const [blocked, setBlocked] = useState<UserSummary[]>([]);
  const [muted, setMuted] = useState<MutedUserItem[]>([]);
  const [restricted, setRestricted] = useState<RestrictedUserItem[]>([]);
  const [loading, setLoading] = useState(true);

  const loadAll = useCallback(async () => {
    setLoading(true);
    const [bRes, mRes, rRes] = await Promise.all([
      listBlockedUsers(),
      listMutedUsers(),
      listRestrictedUsers(),
    ]);
    if (bRes.success && bRes.data) setBlocked(bRes.data);
    if (mRes.success && mRes.data) setMuted(mRes.data);
    if (rRes.success && rRes.data) setRestricted(rRes.data);
    setLoading(false);
  }, []);

  useEffect(() => {
    if (user) void loadAll();
  }, [user, loadAll]);

  if (authLoading) {
    return (
      <AppShell activeNav="settings">
        <div className="mx-auto max-w-3xl px-4 py-8">
          <LoadingState label="Đang tải cài đặt an toàn..." />
        </div>
      </AppShell>
    );
  }

  if (!user) {
    return (
      <AppShell activeNav="settings">
        <div className="mx-auto max-w-md p-8 text-center">
          <Link href="/login">
            <Button>Đăng nhập để quản lý an toàn tài khoản</Button>
          </Link>
        </div>
      </AppShell>
    );
  }

  return (
    <AppShell activeNav="settings">
      <div className="mx-auto max-w-3xl px-4 py-6 space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="font-display text-2xl font-bold flex items-center gap-2">
              <ShieldCheck className="h-6 w-6 text-brand-pulse" />
              An toàn, Chặn &amp; Hạn chế
            </h1>
            <p className="text-xs text-ink-secondary mt-1">
              Kiểm soát tài khoản đã chặn, ẩn (mute) hoặc hạn chế tương tác trên VYRO.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Link href="/safety/account-status">
              <Button size="sm" variant="secondary">
                <ShieldAlert className="h-3.5 w-3.5" /> Trạng thái tài khoản &amp; Khiếu nại
              </Button>
            </Link>
            <Link href="/guidelines">
              <Button size="sm" variant="ghost">
                <BookOpen className="h-3.5 w-3.5" /> Tiêu chuẩn cộng đồng
              </Button>
            </Link>
          </div>
        </div>

        <SettingsNav activeTab="safety" />

        {loading ? (
          <LoadingState label="Đang tải danh sách tài khoản..." />
        ) : (
          <div className="space-y-6">
            {/* Blocked Accounts */}
            <section className="rounded-3xl border vyro-border bg-surface p-5 space-y-3">
              <h2 className="font-display text-base font-semibold flex items-center gap-2">
                <Ban className="h-4 w-4 text-brand-coral" />
                Tài khoản đã chặn ({blocked.length})
              </h2>
              <p className="text-xs text-ink-secondary">
                Người bị chặn không thể xem hồ sơ, theo dõi, nhắc tên hay gửi tin nhắn cho bạn.
              </p>
              {blocked.length === 0 ? (
                <p className="text-xs text-ink-secondary py-2">Bạn chưa chặn tài khoản nào.</p>
              ) : (
                <div className="space-y-2">
                  {blocked.map((u) => (
                    <div
                      key={u.id}
                      className="flex items-center justify-between rounded-2xl border vyro-border bg-elevated px-4 py-3 text-xs"
                    >
                      <div>
                        <p className="font-semibold text-ink-primary">{u.display_name}</p>
                        <p className="text-ink-secondary">@{u.username}</p>
                      </div>
                      <Button
                        size="sm"
                        variant="secondary"
                        onClick={async () => {
                          const res = await unblockUser(u.id);
                          if (res.success) {
                            pushToast(`Đã bỏ chặn @${u.username}.`, "success");
                            void loadAll();
                          }
                        }}
                      >
                        Gỡ chặn
                      </Button>
                    </div>
                  ))}
                </div>
              )}
            </section>

            {/* Muted Accounts */}
            <section className="rounded-3xl border vyro-border bg-surface p-5 space-y-3">
              <h2 className="font-display text-base font-semibold flex items-center gap-2">
                <VolumeX className="h-4 w-4 text-brand-pulse" />
                Tài khoản đã Mute ({muted.length})
              </h2>
              <p className="text-xs text-ink-secondary">
                Ẩn nội dung khỏi Bảng tin và tắt thông báo trong im lặng (không gửi thông báo tới họ).
              </p>
              {muted.length === 0 ? (
                <p className="text-xs text-ink-secondary py-2">Chưa có tài khoản nào bị mute.</p>
              ) : (
                <div className="space-y-2">
                  {muted.map((u) => (
                    <div
                      key={u.id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border vyro-border bg-elevated px-4 py-3 text-xs"
                    >
                      <div>
                        <p className="font-semibold text-ink-primary">{u.display_name}</p>
                        <p className="text-ink-secondary">
                          @{u.username} ·{" "}
                          {[
                            u.mute_posts ? "Ẩn bài viết" : null,
                            u.mute_stories ? "Ẩn story" : null,
                            u.mute_notifications ? "Tắt thông báo" : null,
                          ]
                            .filter(Boolean)
                            .join(" • ")}
                        </p>
                      </div>
                      <Button
                        size="sm"
                        variant="secondary"
                        onClick={async () => {
                          const res = await unmuteUser(u.id);
                          if (res.success) {
                            pushToast(`Đã bỏ mute @${u.username}.`, "success");
                            void loadAll();
                          }
                        }}
                      >
                        Bỏ Mute
                      </Button>
                    </div>
                  ))}
                </div>
              )}
            </section>

            {/* Restricted Accounts */}
            <section className="rounded-3xl border vyro-border bg-surface p-5 space-y-3">
              <h2 className="font-display text-base font-semibold flex items-center gap-2">
                <ShieldOff className="h-4 w-4 text-amber-400" />
                Tài khoản đang bị Hạn chế ({restricted.length})
              </h2>
              <p className="text-xs text-ink-secondary">
                Bình luận của họ trên bài viết của bạn sẽ được ẩn khỏi người khác và hạn chế nhắn tin/tương tác.
              </p>
              {restricted.length === 0 ? (
                <p className="text-xs text-ink-secondary py-2">
                  Chưa có tài khoản nào bị hạn chế.
                </p>
              ) : (
                <div className="space-y-2">
                  {restricted.map((u) => (
                    <div
                      key={u.id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border vyro-border bg-elevated px-4 py-3 text-xs"
                    >
                      <div>
                        <p className="font-semibold text-ink-primary">{u.display_name}</p>
                        <p className="text-ink-secondary">
                          @{u.username} ·{" "}
                          {[
                            u.restrict_comments ? "Ẩn bình luận" : null,
                            u.restrict_messages ? "Hạn chế tin nhắn" : null,
                            u.restrict_interactions ? "Tắt thông báo tương tác" : null,
                          ]
                            .filter(Boolean)
                            .join(" • ")}
                        </p>
                      </div>
                      <Button
                        size="sm"
                        variant="secondary"
                        onClick={async () => {
                          const res = await unrestrictUser(u.id);
                          if (res.success) {
                            pushToast(`Đã gỡ hạn chế @${u.username}.`, "success");
                            void loadAll();
                          }
                        }}
                      >
                        Gỡ hạn chế
                      </Button>
                    </div>
                  ))}
                </div>
              )}
            </section>
          </div>
        )}
      </div>
    </AppShell>
  );
}
