"use client";

import Link from "next/link";

import { ProfileView } from "@/components/profile/ProfileView";
import { AppShell } from "@/components/shell/AppShell";
import { Button } from "@/components/ui/Button";
import { useAuth } from "@/lib/auth-store";

export default function MyProfilePage() {
  const { user, loading } = useAuth();

  if (loading) {
    return (
      <AppShell activeNav="profile">
        <div className="p-8 text-sm text-ink-secondary">Đang tải hồ sơ...</div>
      </AppShell>
    );
  }

  if (!user) {
    return (
      <AppShell activeNav="profile">
        <div className="mx-auto max-w-md p-8 text-center">
          <p className="font-display text-xl font-semibold">Bạn chưa đăng nhập</p>
          <Link href="/login" className="mt-4 inline-block">
            <Button>Đăng nhập</Button>
          </Link>
        </div>
      </AppShell>
    );
  }

  return <ProfileView username={user.username} />;
}
