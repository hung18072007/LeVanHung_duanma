"use client";

import { BadgeCheck, Ban, Flag, MessageCircle, Settings, ShieldOff, VolumeX } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { ReportModal } from "@/components/safety/ReportModal";
import {
  BlockConfirmModal,
  MuteSettingsModal,
  RestrictSettingsModal,
} from "@/components/safety/UserSafetyControls";
import { AppShell } from "@/components/shell/AppShell";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { Modal } from "@/components/ui/Modal";
import { useToast } from "@/components/ui/Toast";
import { apiFetch, type PostOut, type UserProfileOut, type UserSummary } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-store";

export function ProfileView({ username }: { username: string }) {
  const router = useRouter();
  const { pushToast } = useToast();
  const { user, refreshUser } = useAuth();
  const [profile, setProfile] = useState<UserProfileOut | null>(null);
  const [tab, setTab] = useState<"posts" | "saved" | "liked">("posts");
  const [posts, setPosts] = useState<PostOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Edit Profile & Follow List Modals
  const [editOpen, setEditOpen] = useState(false);
  const [editName, setEditName] = useState("");
  const [editBio, setEditBio] = useState("");
  const [editWebsite, setEditWebsite] = useState("");
  const [followModalType, setFollowModalType] = useState<"followers" | "following" | null>(null);
  const [followList, setFollowList] = useState<UserSummary[]>([]);
  const [followLoading, setFollowLoading] = useState(false);
  const [blockOpen, setBlockOpen] = useState(false);
  const [muteOpen, setMuteOpen] = useState(false);
  const [restrictOpen, setRestrictOpen] = useState(false);
  const [reportOpen, setReportOpen] = useState(false);

  const loadProfile = useCallback(async () => {
    setLoading(true);
    setError(null);
    const res = await apiFetch<UserProfileOut>(`/users/${encodeURIComponent(username)}`);
    if (!res.success || !res.data) {
      setError(res.error?.message || "Không thể tải hồ sơ.");
      setLoading(false);
      return;
    }
    setProfile(res.data);
    setEditName(res.data.display_name);
    setEditBio(res.data.bio);
    setEditWebsite(res.data.website_url || "");
    setLoading(false);
  }, [username]);

  useEffect(() => {
    void loadProfile();
  }, [loadProfile]);

  useEffect(() => {
    if (!profile) return;
    async function loadTabPosts() {
      const path =
        tab === "posts"
          ? `/users/${encodeURIComponent(profile!.username)}/posts`
          : tab === "saved"
          ? "/users/me/bookmarks"
          : `/users/${encodeURIComponent(profile!.username)}/liked-posts`;
      const res = await apiFetch<PostOut[]>(path);
      setPosts(res.success && res.data ? res.data : []);
    }
    void loadTabPosts();
  }, [profile, tab]);

  const handleFollowToggle = async () => {
    if (!profile || !user) return;
    const isFollowing = profile.following_status !== "NONE";
    const res = await apiFetch<{ following_status: UserProfileOut["following_status"]; followers_count: number }>(
      `/users/${profile.id}/follow`,
      { method: isFollowing ? "DELETE" : "POST" }
    );
    if (res.success && res.data) {
      setProfile((p) =>
        p
          ? {
              ...p,
              following_status: res.data!.following_status,
              followers_count: res.data!.followers_count,
            }
          : p
      );
    }
  };

  const handleBlock = () => {
    setBlockOpen(true);
  };

  const handleReport = () => {
    setReportOpen(true);
  };

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    const res = await apiFetch<UserProfileOut>("/users/me/profile", {
      method: "PATCH",
      body: JSON.stringify({
        display_name: editName,
        bio: editBio,
        website_url: editWebsite || null,
      }),
    });
    if (res.success && res.data) {
      setProfile(res.data);
      setEditOpen(false);
      await refreshUser();
    }
  };

  const openFollowModal = async (kind: "followers" | "following") => {
    if (!profile) return;
    setFollowModalType(kind);
    setFollowLoading(true);
    setFollowList([]);
    const res = await apiFetch<UserSummary[]>(`/users/${profile.id}/${kind}?limit=30`);
    if (res.success && res.data) setFollowList(res.data);
    setFollowLoading(false);
  };

  if (loading) {
    return (
      <AppShell activeNav="profile">
        <div className="mx-auto max-w-4xl p-6 space-y-4">
          <div className="h-44 rounded-3xl bg-surface animate-pulse" />
          <div className="h-64 rounded-3xl bg-surface animate-pulse" />
        </div>
      </AppShell>
    );
  }

  if (error || !profile) {
    return (
      <AppShell activeNav="profile">
        <div className="mx-auto max-w-md p-8 text-center">
          <p className="text-red-300">{error || "Không tìm thấy người dùng."}</p>
        </div>
      </AppShell>
    );
  }

  return (
    <AppShell activeNav="profile">
      <div className="mx-auto max-w-4xl px-4 py-6 space-y-6">
        {/* Cover & Avatar Header */}
        <div className="rounded-3xl border vyro-border bg-surface overflow-hidden">
          <div className="h-36 sm:h-48 bg-gradient-to-r from-brand-indigo/30 via-elevated to-brand-pulse/20 relative">
            {profile.cover_url && (
              /* eslint-disable-next-line @next/next/no-img-element */
              <img src={profile.cover_url} alt="Cover" className="h-full w-full object-cover" />
            )}
          </div>
          <div className="px-6 pb-6">
            <div className="flex flex-wrap items-end justify-between gap-4 -mt-12 relative z-10">
              <div className="flex h-24 w-24 items-center justify-center rounded-3xl border-4 border-surface bg-elevated text-2xl font-bold text-brand-pulse overflow-hidden">
                {profile.avatar_url ? (
                  /* eslint-disable-next-line @next/next/no-img-element */
                  <img
                    src={profile.avatar_url}
                    alt={profile.display_name}
                    className="h-full w-full object-cover"
                  />
                ) : (
                  profile.display_name.slice(0, 2).toUpperCase()
                )}
              </div>

              <div className="flex items-center gap-2">
                {profile.is_own_profile ? (
                  <>
                    <Button variant="secondary" size="sm" onClick={() => setEditOpen(true)}>
                      Chỉnh sửa hồ sơ
                    </Button>
                    <Link
                      href="/settings"
                      aria-label="Cài đặt"
                      className="inline-flex h-9 w-9 items-center justify-center rounded-xl text-ink-secondary hover:bg-white/5 hover:text-ink-primary transition-colors"
                    >
                      <Settings className="h-4 w-4" />
                    </Link>
                  </>
                ) : user ? (
                  <>
                    <Button
                      size="sm"
                      variant={profile.following_status === "NONE" ? "primary" : "secondary"}
                      onClick={handleFollowToggle}
                    >
                      {profile.following_status === "ACCEPTED"
                        ? "Đang theo dõi"
                        : profile.following_status === "PENDING"
                        ? "Đã gửi yêu cầu"
                        : "Theo dõi"}
                    </Button>
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={async () => {
                        const convRes = await apiFetch<{ id: string }>("/conversations", {
                          method: "POST",
                          body: JSON.stringify({
                            conv_type: "DIRECT",
                            participant_ids: [profile.id],
                          }),
                        });
                        if (!convRes.success || !convRes.data) {
                          pushToast(
                            convRes.error?.message || "Không thể mở cuộc trò chuyện.",
                            "error"
                          );
                          return;
                        }
                        router.push(`/messages?conversationId=${convRes.data.id}`);
                      }}
                    >
                      <MessageCircle className="h-4 w-4" /> Nhắn tin
                    </Button>
                    <Button
                      variant={profile.is_muted ? "secondary" : "ghost"}
                      size="sm"
                      onClick={() => setMuteOpen(true)}
                      aria-label="Mute tài khoản"
                      title="Ẩn bài viết & thông báo (Mute)"
                    >
                      <VolumeX className="h-4 w-4" />
                    </Button>
                    <Button
                      variant={profile.is_restricted ? "secondary" : "ghost"}
                      size="sm"
                      onClick={() => setRestrictOpen(true)}
                      aria-label="Hạn chế tài khoản"
                      title="Hạn chế bình luận & tin nhắn (Restrict)"
                    >
                      <ShieldOff className="h-4 w-4" />
                    </Button>
                    <Button variant="ghost" size="sm" onClick={handleBlock} aria-label="Chặn">
                      <Ban className="h-4 w-4" />
                    </Button>
                    <Button variant="ghost" size="sm" onClick={handleReport} aria-label="Báo cáo">
                      <Flag className="h-4 w-4" />
                    </Button>
                  </>
                ) : null}
              </div>
            </div>

            <div className="mt-4">
              <div className="flex items-center gap-1.5">
                <h1 className="font-display text-2xl font-bold">{profile.display_name}</h1>
                {profile.is_verified && <BadgeCheck className="h-5 w-5 text-brand-pulse" />}
              </div>
              <p className="text-sm text-ink-secondary">@{profile.username}</p>
              {profile.bio && <p className="mt-2.5 text-sm text-ink-primary/95">{profile.bio}</p>}
              {profile.website_url && (
                <a
                  href={profile.website_url}
                  target="_blank"
                  rel="noreferrer"
                  className="mt-1 inline-block text-xs text-brand-pulse hover:underline"
                >
                  {profile.website_url}
                </a>
              )}

              <div className="mt-4 flex flex-wrap gap-6 text-sm">
                <button
                  type="button"
                  onClick={() => void openFollowModal("following")}
                  className="hover:underline text-left"
                >
                  <strong className="font-mono">{profile.following_count}</strong>{" "}
                  <span className="text-ink-secondary">Đang theo dõi</span>
                </button>
                <button
                  type="button"
                  onClick={() => void openFollowModal("followers")}
                  className="hover:underline text-left"
                >
                  <strong className="font-mono">{profile.followers_count}</strong>{" "}
                  <span className="text-ink-secondary">Người theo dõi</span>
                </button>
                <span>
                  <strong className="font-mono">{profile.likes_received_count}</strong>{" "}
                  <span className="text-ink-secondary">Lượt thích</span>
                </span>
              </div>
            </div>
          </div>
        </div>

        {/* Profile Tabs */}
        <div className="flex items-center gap-2 border-b vyro-border pb-3">
          <button
            type="button"
            onClick={() => setTab("posts")}
            className={`rounded-xl px-4 py-2 text-sm font-medium ${
              tab === "posts" ? "bg-brand-indigo text-white" : "text-ink-secondary"
            }`}
          >
            Bài đăng ({profile.posts_count})
          </button>
          {profile.is_own_profile && (
            <button
              type="button"
              onClick={() => setTab("saved")}
              className={`rounded-xl px-4 py-2 text-sm font-medium ${
                tab === "saved" ? "bg-brand-indigo text-white" : "text-ink-secondary"
              }`}
            >
              Đã lưu
            </button>
          )}
          <button
            type="button"
            onClick={() => setTab("liked")}
            className={`rounded-xl px-4 py-2 text-sm font-medium ${
              tab === "liked" ? "bg-brand-indigo text-white" : "text-ink-secondary"
            }`}
          >
            Đã thích
          </button>
        </div>

        {/* Posts Grid */}
        {posts.length === 0 ? (
          <div className="rounded-2xl border vyro-border bg-surface p-8 text-center text-sm text-ink-secondary">
            Chưa có bài viết nào trong mục này.
          </div>
        ) : (
          <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-3">
            {posts.map((p) => {
              const thumb = p.media[0]?.thumbnail_url || p.media[0]?.public_url;
              return (
                <Link
                  key={p.id}
                  href={`/post/${p.id}`}
                  className="aspect-[3/4] rounded-2xl border vyro-border bg-surface overflow-hidden relative group"
                >
                  {thumb ? (
                    /* eslint-disable-next-line @next/next/no-img-element */
                    <img
                      src={thumb}
                      alt={p.caption.slice(0, 30) || "VYRO"}
                      className="h-full w-full object-cover group-hover:scale-105 transition-transform"
                    />
                  ) : (
                    <div className="p-3 text-xs text-ink-secondary line-clamp-6">{p.caption}</div>
                  )}
                </Link>
              );
            })}
          </div>
        )}
      </div>

      <Modal open={editOpen} onClose={() => setEditOpen(false)} title="Chỉnh sửa hồ sơ">
        <form onSubmit={handleSaveProfile} className="space-y-4">
          <Input
            label="Tên hiển thị"
            value={editName}
            onChange={(e) => setEditName(e.target.value)}
            required
          />
          <Input
            label="Tiểu sử (Bio)"
            maxLength={160}
            value={editBio}
            onChange={(e) => setEditBio(e.target.value)}
          />
          <Input
            label="Liên kết website"
            placeholder="https://..."
            value={editWebsite}
            onChange={(e) => setEditWebsite(e.target.value)}
          />
          <div className="flex justify-end gap-2">
            <Button type="button" variant="ghost" onClick={() => setEditOpen(false)}>
              Hủy
            </Button>
            <Button type="submit">Lưu thay đổi</Button>
          </div>
        </form>
      </Modal>

      <Modal
        open={Boolean(followModalType)}
        onClose={() => setFollowModalType(null)}
        title={followModalType === "followers" ? "Người theo dõi" : "Đang theo dõi"}
      >
        <div className="max-h-72 overflow-y-auto space-y-2.5">
          {followLoading ? (
            <p className="text-xs text-ink-secondary">Đang tải danh sách...</p>
          ) : followList.length === 0 ? (
            <p className="text-xs text-ink-secondary">Chưa có tài khoản nào.</p>
          ) : (
            followList.map((item) => (
              <Link
                key={item.id}
                href={`/u/${item.username}`}
                onClick={() => setFollowModalType(null)}
                className="flex items-center justify-between rounded-2xl border vyro-border bg-elevated px-3.5 py-2.5 text-xs hover:border-brand-indigo/60"
              >
                <div>
                  <p className="font-semibold text-ink-primary">{item.display_name}</p>
                  <p className="text-ink-secondary">@{item.username}</p>
                </div>
              </Link>
            ))
          )}
        </div>
      </Modal>

      <BlockConfirmModal
        open={blockOpen}
        onClose={() => setBlockOpen(false)}
        targetUserId={profile.id}
        targetUsername={profile.username}
        onCompleted={() => void loadProfile()}
      />
      <MuteSettingsModal
        open={muteOpen}
        onClose={() => setMuteOpen(false)}
        targetUserId={profile.id}
        targetUsername={profile.username}
        isMuted={Boolean(profile.is_muted)}
        onChanged={(muted) => setProfile((p) => (p ? { ...p, is_muted: muted } : p))}
      />
      <RestrictSettingsModal
        open={restrictOpen}
        onClose={() => setRestrictOpen(false)}
        targetUserId={profile.id}
        targetUsername={profile.username}
        isRestricted={Boolean(profile.is_restricted)}
        onChanged={(restricted) =>
          setProfile((p) => (p ? { ...p, is_restricted: restricted } : p))
        }
      />
      <ReportModal
        open={reportOpen}
        onClose={() => setReportOpen(false)}
        targetType="USER"
        targetId={profile.id}
        targetLabel={`@${profile.username}`}
      />
    </AppShell>
  );
}
