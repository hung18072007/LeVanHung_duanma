"use client";

import { LogOut, Shield, Trash2 } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { LoadingState } from "@/components/feedback/States";
import { SettingsNav } from "@/components/settings/SettingsNav";
import { AppShell } from "@/components/shell/AppShell";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { Modal } from "@/components/ui/Modal";
import { apiFetch, type PrivacySettingsOut } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-store";

export default function SettingsPage() {
  const router = useRouter();
  const { user, loading: authLoading, logout } = useAuth();
  const [privacy, setPrivacy] = useState<PrivacySettingsOut | null>(null);
  const [savedToast, setSavedToast] = useState<string | null>(null);
  const [deleteModal, setDeleteModal] = useState(false);
  const [deletePassword, setDeletePassword] = useState("");
  const [deleteErr, setDeleteErr] = useState<string | null>(null);

  useEffect(() => {
    if (!user) return;
    void apiFetch<PrivacySettingsOut>("/users/me/privacy").then((res) => {
      if (res.success && res.data) setPrivacy(res.data);
    });
  }, [user]);

  const updatePrivacy = async (patch: Partial<PrivacySettingsOut>) => {
    if (!privacy) return;
    setPrivacy({ ...privacy, ...patch });
    const res = await apiFetch<PrivacySettingsOut>("/users/me/privacy", {
      method: "PATCH",
      body: JSON.stringify(patch),
    });
    if (res.success && res.data) {
      setPrivacy(res.data);
      setSavedToast("Đã lưu cài đặt quyền riêng tư.");
      setTimeout(() => setSavedToast(null), 2500);
    }
  };

  const handleClearWatchHistory = async () => {
    await apiFetch("/users/me/watch-history", { method: "DELETE" });
    setSavedToast("Đã xóa toàn bộ lịch sử xem.");
    setTimeout(() => setSavedToast(null), 2500);
  };

  const handleDeactivate = async () => {
    await apiFetch("/users/me/deactivate", { method: "POST" });
    await logout();
    router.push("/login");
  };

  const handleDeleteRequest = async (e: React.FormEvent) => {
    e.preventDefault();
    setDeleteErr(null);
    const res = await apiFetch("/users/me/delete-request", {
      method: "POST",
      body: JSON.stringify({ password: deletePassword }),
    });
    if (!res.success) {
      setDeleteErr(res.error?.message || "Mật khẩu xác nhận không đúng.");
      return;
    }
    await logout();
    router.push("/");
  };

  if (authLoading) {
    return (
      <AppShell activeNav="settings">
        <div className="mx-auto max-w-2xl px-4 py-8">
          <LoadingState label="Đang tải cài đặt..." />
        </div>
      </AppShell>
    );
  }

  if (!user) {
    return (
      <AppShell activeNav="settings">
        <div className="mx-auto max-w-md p-8 text-center">
          <Link href="/login">
            <Button>Đăng nhập để vào Cài đặt</Button>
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
            <Shield className="h-6 w-6 text-brand-pulse" />
            Cài đặt &amp; Quyền riêng tư
          </h1>
          {savedToast && (
            <span className="rounded-xl bg-brand-pulse/15 px-3 py-1.5 text-xs text-brand-pulse">
              {savedToast}
            </span>
          )}
        </div>

        <SettingsNav activeTab="privacy" />

        {privacy && (
          <div className="rounded-3xl border vyro-border bg-surface p-5 space-y-4">
            <label className="flex items-center justify-between cursor-pointer">
              <div>
                <p className="text-sm font-medium">Tài khoản riêng tư</p>
                <p className="text-xs text-ink-secondary">
                  Chỉ người theo dõi được duyệt mới xem được bài viết của bạn.
                </p>
              </div>
              <input
                type="checkbox"
                checked={privacy.is_private_account}
                onChange={(e) => void updatePrivacy({ is_private_account: e.target.checked })}
                className="h-4 w-4 accent-brand-indigo"
              />
            </label>

            <div className="flex items-center justify-between border-t vyro-border pt-4">
              <div>
                <p className="text-sm font-medium">Ai có thể bình luận</p>
              </div>
              <select
                value={privacy.who_can_comment}
                onChange={(e) =>
                  void updatePrivacy({
                    who_can_comment: e.target.value as PrivacySettingsOut["who_can_comment"],
                  })
                }
                className="h-9 rounded-xl border vyro-border bg-elevated px-3 text-xs"
              >
                <option value="EVERYONE">Mọi người</option>
                <option value="FOLLOWERS">Người theo dõi</option>
                <option value="NO_ONE">Không ai</option>
              </select>
            </div>

            <label className="flex items-center justify-between border-t vyro-border pt-4 cursor-pointer">
              <div>
                <p className="text-sm font-medium">Hiển thị danh sách Đã thích</p>
              </div>
              <input
                type="checkbox"
                checked={privacy.show_liked_posts}
                onChange={(e) => void updatePrivacy({ show_liked_posts: e.target.checked })}
                className="h-4 w-4 accent-brand-indigo"
              />
            </label>
          </div>
        )}

        <div className="rounded-3xl border vyro-border bg-surface p-5 space-y-3">
          <div className="flex items-center justify-between">
            <span className="text-sm">Xóa lịch sử xem video</span>
            <Button variant="secondary" size="sm" onClick={handleClearWatchHistory}>
              Xóa lịch sử
            </Button>
          </div>
          <div className="flex items-center justify-between border-t vyro-border pt-3">
            <span className="text-sm">Đăng xuất phiên hiện tại</span>
            <Button
              variant="secondary"
              size="sm"
              onClick={async () => {
                await logout();
                router.push("/login");
              }}
            >
              <LogOut className="h-4 w-4" />
              Đăng xuất
            </Button>
          </div>
          <div className="flex items-center justify-between border-t vyro-border pt-3">
            <span className="text-sm text-amber-300">Vô hiệu hóa tạm thời tài khoản</span>
            <Button variant="secondary" size="sm" onClick={handleDeactivate}>
              Vô hiệu hóa
            </Button>
          </div>
          <div className="flex items-center justify-between border-t vyro-border pt-3">
            <span className="text-sm text-red-400">Yêu cầu xóa vĩnh viễn (ân hạn 30 ngày)</span>
            <Button variant="danger" size="sm" onClick={() => setDeleteModal(true)}>
              <Trash2 className="h-4 w-4" />
              Xóa tài khoản
            </Button>
          </div>
        </div>
      </div>

      <Modal
        open={deleteModal}
        onClose={() => setDeleteModal(false)}
        title="Xác nhận xóa tài khoản"
        description="Tài khoản sẽ bị vô hiệu hóa ngay lập tức và xóa vĩnh viễn sau 30 ngày."
      >
        <form onSubmit={handleDeleteRequest} className="space-y-4">
          <Input
            label="Nhập lại mật khẩu để xác nhận"
            type="password"
            value={deletePassword}
            onChange={(e) => setDeletePassword(e.target.value)}
            error={deleteErr ?? undefined}
            required
          />
          <div className="flex justify-end gap-2">
            <Button type="button" variant="ghost" onClick={() => setDeleteModal(false)}>
              Hủy
            </Button>
            <Button type="submit" variant="danger">
              Xác nhận xóa
            </Button>
          </div>
        </form>
      </Modal>
    </AppShell>
  );
}
