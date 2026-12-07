"use client";

import { Check, Database, Shield, Trash2, UserPlus, X } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { LoadingState } from "@/components/feedback/States";
import { SettingsNav } from "@/components/settings/SettingsNav";
import { AppShell } from "@/components/shell/AppShell";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { apiFetch } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-store";
import {
  getExtendedPrivacy,
  listFollowRequests,
  resolveFollowRequest,
  updateExtendedPrivacy,
  type ContentVisibility,
  type ExtendedPrivacySettingsOut,
  type FollowAudience,
  type FollowRequestItemOut,
  type InteractionAudience,
} from "@/lib/privacy-security-api";

const AUDIENCE_OPTIONS: Array<{ value: InteractionAudience; label: string }> = [
  { value: "EVERYONE", label: "Mọi người" },
  { value: "FOLLOWERS", label: "Người theo dõi bạn" },
  { value: "FOLLOWING", label: "Người bạn theo dõi" },
  { value: "MUTUAL", label: "Theo dõi lẫn nhau" },
  { value: "NOBODY", label: "Không ai cả" },
];

const FOLLOW_OPTIONS: Array<{ value: FollowAudience; label: string }> = [
  { value: "EVERYONE", label: "Mọi người" },
  { value: "NOBODY", label: "Tắt nhận theo dõi mới" },
];

const VISIBILITY_OPTIONS: Array<{ value: ContentVisibility; label: string }> = [
  { value: "PUBLIC", label: "Công khai" },
  { value: "FOLLOWERS", label: "Chỉ người theo dõi" },
  { value: "PRIVATE", label: "Chỉ mình tôi (Riêng tư)" },
];

function PrivacyToggleRow({
  label,
  hint,
  checked,
  onChange,
}: {
  label: string;
  hint: string;
  checked: boolean;
  onChange: (next: boolean) => void;
}) {
  return (
    <label className="flex items-start justify-between gap-4 rounded-xl border vyro-border bg-elevated/40 p-3 text-sm cursor-pointer">
      <div>
        <p className="font-medium text-ink-primary">{label}</p>
        <p className="mt-0.5 text-xs text-ink-secondary">{hint}</p>
      </div>
      <input
        type="checkbox"
        checked={checked}
        onChange={(e) => onChange(e.target.checked)}
        className="mt-1 h-4 w-4 accent-brand-indigo rounded"
      />
    </label>
  );
}

export function PrivacyCenterView() {
  const { user, loading: authLoading } = useAuth();
  const [privacy, setPrivacy] = useState<ExtendedPrivacySettingsOut | null>(null);
  const [requests, setRequests] = useState<FollowRequestItemOut[]>([]);
  const [toast, setToast] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const flashToast = (msg: string) => {
    setToast(msg);
    setTimeout(() => setToast(null), 2600);
  };

  const loadData = useCallback(async () => {
    const [pRes, rRes] = await Promise.all([getExtendedPrivacy(), listFollowRequests()]);
    if (pRes.success && pRes.data) setPrivacy(pRes.data);
    if (rRes.success && rRes.data) setRequests(rRes.data);
  }, []);

  useEffect(() => {
    if (!user) return;
    void loadData();
  }, [user, loadData]);

  const handlePatch = async (patch: Partial<ExtendedPrivacySettingsOut>) => {
    if (!privacy) return;
    setError(null);
    const prev = privacy;
    setPrivacy({ ...privacy, ...patch });
    const res = await updateExtendedPrivacy(patch);
    if (res.success && res.data) {
      setPrivacy(res.data);
      flashToast("Đã lưu cài đặt quyền riêng tư.");
    } else {
      setPrivacy(prev);
      setError(res.error?.message || "Không thể cập nhật quyền riêng tư.");
    }
  };

  const handleResolveFollow = async (followerId: string, approve: boolean) => {
    const res = await resolveFollowRequest(followerId, approve);
    if (res.success) {
      setRequests((prev) => prev.filter((item) => item.follower.id !== followerId));
      flashToast(approve ? "Đã chấp nhận yêu cầu theo dõi." : "Đã từ chối yêu cầu theo dõi.");
    }
  };

  const handleClearWatchHistory = async () => {
    await apiFetch("/users/me/watch-history", { method: "DELETE" });
    flashToast("Đã xóa toàn bộ lịch sử xem video.");
  };

  if (authLoading) {
    return (
      <AppShell activeNav="settings">
        <div className="mx-auto max-w-3xl px-4 py-8">
          <LoadingState label="Đang tải Trung tâm quyền riêng tư..." />
        </div>
      </AppShell>
    );
  }

  if (!user) {
    return (
      <AppShell activeNav="settings">
        <div className="mx-auto max-w-md p-8 text-center">
          <Link href="/login">
            <Button>Đăng nhập để quản lý quyền riêng tư</Button>
          </Link>
        </div>
      </AppShell>
    );
  }

  return (
    <AppShell activeNav="settings">
      <div className="mx-auto max-w-3xl px-4 py-6 space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h1 className="font-display text-2xl font-bold flex items-center gap-2">
              <Shield className="h-6 w-6 text-brand-pulse" />
              Trung tâm Quyền riêng tư
            </h1>
            <p className="mt-1 text-xs text-ink-secondary">
              Kiểm soát người có thể tìm thấy hồ sơ, tương tác nội dung và dữ liệu cá nhân hóa AI.
            </p>
          </div>
          {toast && (
            <span className="rounded-full bg-emerald-500/20 px-3 py-1 text-xs text-emerald-300">
              {toast}
            </span>
          )}
        </div>

        <SettingsNav activeTab="privacy" />

        {error && (
          <div className="rounded-2xl border border-red-500/40 bg-red-500/10 px-4 py-2.5 text-xs text-red-300">
            {error}
          </div>
        )}

        {!privacy ? (
          <LoadingState label="Đang tải cấu hình quyền riêng tư..." />
        ) : (
          <div className="space-y-6">
            {/* 1. Account & Discovery Privacy */}
            <section className="rounded-3xl border vyro-border bg-surface p-5 space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="font-semibold text-sm text-ink-primary">
                  1. Quyền riêng tư tài khoản &amp; Khám phá hồ sơ
                </h2>
                <Badge variant={privacy.is_private_account ? "warning" : "default"}>
                  {privacy.is_private_account ? "Tài khoản Riêng tư" : "Tài khoản Công khai"}
                </Badge>
              </div>
              <PrivacyToggleRow
                label="Tài khoản riêng tư"
                hint="Chỉ những người được bạn duyệt theo dõi mới xem được bài viết và danh sách của bạn."
                checked={privacy.is_private_account}
                onChange={(v) => void handlePatch({ is_private_account: v })}
              />
              <PrivacyToggleRow
                label="Cho phép khám phá tài khoản trong tìm kiếm & gợi ý"
                hint="Khi tắt, hồ sơ của bạn sẽ bị ẩn khỏi kết quả tìm kiếm và gợi ý nhà sáng tạo."
                checked={privacy.allow_profile_discovery}
                onChange={(v) => void handlePatch({ allow_profile_discovery: v })}
              />
              <PrivacyToggleRow
                label="Hiển thị trạng thái trực tuyến"
                hint="Cho phép bạn bè trong cuộc trò chuyện biết khi bạn đang hoạt động."
                checked={privacy.show_online_status}
                onChange={(v) => void handlePatch({ show_online_status: v })}
              />
              <PrivacyToggleRow
                label="Hiển thị trạng thái hoạt động gần đây"
                hint="Hiển thị thời điểm hoạt động gần nhất trên hồ sơ và hộp thư."
                checked={privacy.show_activity_status}
                onChange={(v) => void handlePatch({ show_activity_status: v })}
              />
              <div className="grid gap-3 sm:grid-cols-2">
                <PrivacyToggleRow
                  label="Công khai danh sách Người theo dõi"
                  hint="Cho phép người khác xem danh sách followers của bạn."
                  checked={privacy.show_followers_list}
                  onChange={(v) => void handlePatch({ show_followers_list: v })}
                />
                <PrivacyToggleRow
                  label="Công khai danh sách Đang theo dõi"
                  hint="Cho phép người khác xem những tài khoản bạn đang theo dõi."
                  checked={privacy.show_following_list}
                  onChange={(v) => void handlePatch({ show_following_list: v })}
                />
              </div>
              <PrivacyToggleRow
                label="Hiển thị bài viết đã thích trên hồ sơ"
                hint="Người ghé thăm hồ sơ có thể xem tab bài viết đã thích."
                checked={privacy.show_liked_posts}
                onChange={(v) => void handlePatch({ show_liked_posts: v })}
              />
            </section>

            {/* Follow Requests Inline Manager */}
            {requests.length > 0 && (
              <section className="rounded-3xl border border-amber-500/30 bg-amber-500/5 p-5 space-y-3">
                <h2 className="font-semibold text-sm flex items-center gap-2 text-amber-200">
                  <UserPlus className="h-4 w-4" />
                  Yêu cầu theo dõi đang chờ ({requests.length})
                </h2>
                <div className="space-y-2">
                  {requests.map((item) => (
                    <div
                      key={item.follower.id}
                      className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border vyro-border bg-surface px-3.5 py-2.5 text-sm"
                    >
                      <div>
                        <p className="font-medium text-ink-primary">{item.follower.display_name}</p>
                        <p className="text-xs text-ink-secondary">@{item.follower.username}</p>
                      </div>
                      <div className="flex items-center gap-2">
                        <Button
                          size="sm"
                          onClick={() => void handleResolveFollow(item.follower.id, true)}
                        >
                          <Check className="h-3.5 w-3.5" />
                          Chấp nhận
                        </Button>
                        <Button
                          size="sm"
                          variant="secondary"
                          onClick={() => void handleResolveFollow(item.follower.id, false)}
                        >
                          <X className="h-3.5 w-3.5" />
                          Từ chối
                        </Button>
                      </div>
                    </div>
                  ))}
                </div>
              </section>
            )}

            {/* 2. Interaction Privacy */}
            <section className="rounded-3xl border vyro-border bg-surface p-5 space-y-4">
              <h2 className="font-semibold text-sm text-ink-primary">
                2. Kiểm soát tương tác &amp; Nội dung mặc định
              </h2>
              <div className="grid gap-3 sm:grid-cols-2 text-sm">
                <label className="block space-y-1">
                  <span className="text-xs text-ink-secondary">Ai có thể bình luận bài viết</span>
                  <select
                    value={privacy.who_can_comment}
                    onChange={(e) =>
                      void handlePatch({
                        who_can_comment: e.target.value as InteractionAudience,
                      })
                    }
                    className="w-full rounded-xl border vyro-border bg-elevated px-3 py-2 text-xs text-ink-primary"
                  >
                    {AUDIENCE_OPTIONS.map((opt) => (
                      <option key={opt.value} value={opt.value}>
                        {opt.label}
                      </option>
                    ))}
                  </select>
                </label>

                <label className="block space-y-1">
                  <span className="text-xs text-ink-secondary">Ai có thể gửi tin nhắn mới</span>
                  <select
                    value={privacy.who_can_message}
                    onChange={(e) =>
                      void handlePatch({
                        who_can_message: e.target.value as InteractionAudience,
                      })
                    }
                    className="w-full rounded-xl border vyro-border bg-elevated px-3 py-2 text-xs text-ink-primary"
                  >
                    {AUDIENCE_OPTIONS.map((opt) => (
                      <option key={opt.value} value={opt.value}>
                        {opt.label}
                      </option>
                    ))}
                  </select>
                </label>

                <label className="block space-y-1">
                  <span className="text-xs text-ink-secondary">Ai có thể nhắc đến (@mention)</span>
                  <select
                    value={privacy.who_can_mention}
                    onChange={(e) =>
                      void handlePatch({
                        who_can_mention: e.target.value as InteractionAudience,
                      })
                    }
                    className="w-full rounded-xl border vyro-border bg-elevated px-3 py-2 text-xs text-ink-primary"
                  >
                    {AUDIENCE_OPTIONS.map((opt) => (
                      <option key={opt.value} value={opt.value}>
                        {opt.label}
                      </option>
                    ))}
                  </select>
                </label>

                <label className="block space-y-1">
                  <span className="text-xs text-ink-secondary">Ai có thể gắn thẻ (tag) bạn</span>
                  <select
                    value={privacy.who_can_tag}
                    onChange={(e) =>
                      void handlePatch({
                        who_can_tag: e.target.value as InteractionAudience,
                      })
                    }
                    className="w-full rounded-xl border vyro-border bg-elevated px-3 py-2 text-xs text-ink-primary"
                  >
                    {AUDIENCE_OPTIONS.map((opt) => (
                      <option key={opt.value} value={opt.value}>
                        {opt.label}
                      </option>
                    ))}
                  </select>
                </label>

                <label className="block space-y-1">
                  <span className="text-xs text-ink-secondary">Ai có thể thêm bạn vào nhóm chat</span>
                  <select
                    value={privacy.who_can_add_to_group}
                    onChange={(e) =>
                      void handlePatch({
                        who_can_add_to_group: e.target.value as InteractionAudience,
                      })
                    }
                    className="w-full rounded-xl border vyro-border bg-elevated px-3 py-2 text-xs text-ink-primary"
                  >
                    {AUDIENCE_OPTIONS.map((opt) => (
                      <option key={opt.value} value={opt.value}>
                        {opt.label}
                      </option>
                    ))}
                  </select>
                </label>

                <label className="block space-y-1">
                  <span className="text-xs text-ink-secondary">Ai có thể theo dõi bạn</span>
                  <select
                    value={privacy.who_can_follow}
                    onChange={(e) =>
                      void handlePatch({
                        who_can_follow: e.target.value as FollowAudience,
                      })
                    }
                    className="w-full rounded-xl border vyro-border bg-elevated px-3 py-2 text-xs text-ink-primary"
                  >
                    {FOLLOW_OPTIONS.map((opt) => (
                      <option key={opt.value} value={opt.value}>
                        {opt.label}
                      </option>
                    ))}
                  </select>
                </label>
              </div>

              <label className="block space-y-1 text-sm">
                <span className="text-xs text-ink-secondary">
                  Chế độ hiển thị mặc định cho bài đăng mới
                </span>
                <select
                  value={privacy.default_post_visibility}
                  onChange={(e) =>
                    void handlePatch({
                      default_post_visibility: e.target.value as ContentVisibility,
                    })
                  }
                  className="w-full rounded-xl border vyro-border bg-elevated px-3 py-2 text-xs text-ink-primary"
                >
                  {VISIBILITY_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>
                      {opt.label}
                    </option>
                  ))}
                </select>
              </label>
            </section>

            {/* 3. AI & Data Privacy */}
            <section className="rounded-3xl border vyro-border bg-surface p-5 space-y-3">
              <h2 className="font-semibold text-sm text-ink-primary">
                3. Quyền riêng tư AI &amp; Dữ liệu cá nhân
              </h2>
              <PrivacyToggleRow
                label="Cho phép AI lưu ghi nhớ cá nhân hóa (AI Memory)"
                hint="AI Assistant chỉ ghi nhớ ngữ cảnh hỗ trợ khi tùy chọn này bật."
                checked={privacy.allow_ai_memory}
                onChange={(v) => void handlePatch({ allow_ai_memory: v })}
              />
              <PrivacyToggleRow
                label="Cá nhân hóa bảng tin bằng AI Recommendation"
                hint="Tắt để chỉ xem bảng tin theo xu hướng chung và người bạn theo dõi."
                checked={privacy.allow_personalized_feed}
                onChange={(v) => void handlePatch({ allow_personalized_feed: v })}
              />

              <div className="flex flex-wrap gap-2 pt-2">
                <Button size="sm" variant="secondary" onClick={() => void handleClearWatchHistory()}>
                  <Trash2 className="h-3.5 w-3.5" />
                  Xóa lịch sử xem
                </Button>
                <Link href="/settings/account/data">
                  <Button size="sm" variant="secondary">
                    <Database className="h-3.5 w-3.5" />
                    Xuất &amp; Xóa dữ liệu AI
                  </Button>
                </Link>
              </div>
            </section>
          </div>
        )}
      </div>
    </AppShell>
  );
}
