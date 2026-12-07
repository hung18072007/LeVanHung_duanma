"use client";

import { UserCheck } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

import { LoadingState } from "@/components/feedback/States";
import { SettingsNav } from "@/components/settings/SettingsNav";
import { AppShell } from "@/components/shell/AppShell";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { apiFetch, type UserProfileOut } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-store";

export default function SettingsProfilePage() {
  const { user, loading: authLoading, refreshUser } = useAuth();
  const [fullName, setFullName] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [bio, setBio] = useState("");
  const [creatorCategory, setCreatorCategory] = useState("");
  const [websiteUrl, setWebsiteUrl] = useState("");
  const [saving, setSaving] = useState(false);
  const [toast, setToast] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!user) return;
    void apiFetch<UserProfileOut>("/users/me").then((res) => {
      if (res.success && res.data) {
        setFullName(res.data.full_name || "");
        setDisplayName(res.data.display_name || "");
        setBio(res.data.bio || "");
        setCreatorCategory(res.data.creator_category || "");
        setWebsiteUrl(res.data.website_url || "");
      }
    });
  }, [user]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setToast(null);
    setSaving(true);
    try {
      const res = await apiFetch<UserProfileOut>("/users/me", {
        method: "PATCH",
        body: JSON.stringify({
          full_name: fullName.trim() || null,
          display_name: displayName.trim(),
          bio: bio.trim(),
          creator_category: creatorCategory.trim() || null,
          website_url: websiteUrl.trim() || null,
        }),
      });
      if (!res.success || !res.data) {
        setError(res.error?.message || "Không thể cập nhật hồ sơ.");
        return;
      }
      await refreshUser();
      setToast("Đã lưu thông tin hồ sơ.");
    } catch {
      setError("Lỗi kết nối máy chủ.");
    } finally {
      setSaving(false);
    }
  };

  if (authLoading) {
    return (
      <AppShell activeNav="settings">
        <div className="mx-auto max-w-2xl px-4 py-8">
          <LoadingState label="Đang tải hồ sơ..." />
        </div>
      </AppShell>
    );
  }

  if (!user) {
    return (
      <AppShell activeNav="settings">
        <div className="mx-auto max-w-md p-8 text-center">
          <Link href="/login">
            <Button>Đăng nhập để chỉnh sửa hồ sơ</Button>
          </Link>
        </div>
      </AppShell>
    );
  }

  return (
    <AppShell activeNav="settings">
      <div className="mx-auto max-w-2xl px-4 py-6 space-y-6">
        <div className="flex items-center justify-between">
          <h1 className="font-display text-2xl font-bold flex items-center gap-2">
            <UserCheck className="h-6 w-6 text-brand-pulse" />
            Chỉnh sửa hồ sơ
          </h1>
          {toast && (
            <span className="rounded-xl bg-brand-pulse/15 px-3 py-1.5 text-xs text-brand-pulse">
              {toast}
            </span>
          )}
        </div>

        <SettingsNav activeTab="profile" />

        <form onSubmit={handleSave} className="rounded-3xl border vyro-border bg-surface p-6 space-y-4">
          <Input
            label="Họ và tên"
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
            placeholder="Nguyễn Minh Anh"
          />
          <Input
            label="Tên hiển thị"
            value={displayName}
            onChange={(e) => setDisplayName(e.target.value)}
            required
          />
          <div className="flex flex-col gap-1.5">
            <label htmlFor="profile-bio" className="text-sm font-medium text-ink-primary">
              Tiểu sử (Bio)
            </label>
            <textarea
              id="profile-bio"
              value={bio}
              onChange={(e) => setBio(e.target.value)}
              rows={3}
              maxLength={160}
              placeholder="Giới thiệu ngắn về bạn..."
              className="w-full rounded-xl border vyro-border bg-surface px-4 py-3 text-sm text-ink-primary placeholder:text-ink-secondary/60 transition-colors focus:border-brand-indigo focus:outline-none focus:ring-2 focus:ring-brand-indigo/25"
            />
          </div>
          <Input
            label="Danh mục nhà sáng tạo"
            value={creatorCategory}
            onChange={(e) => setCreatorCategory(e.target.value)}
            maxLength={50}
            placeholder="VD: AI, Tech, Music, Video Creator"
          />
          <Input
            label="Liên kết cá nhân"
            value={websiteUrl}
            onChange={(e) => setWebsiteUrl(e.target.value)}
            placeholder="https://vyro.social"
          />
          {error && (
            <div
              role="alert"
              className="rounded-xl border border-red-500/40 bg-red-500/10 px-3.5 py-2.5 text-xs text-red-300"
            >
              {error}
            </div>
          )}
          <div className="flex justify-end">
            <Button type="submit" loading={saving}>
              Lưu thay đổi
            </Button>
          </div>
        </form>
      </div>
    </AppShell>
  );
}
