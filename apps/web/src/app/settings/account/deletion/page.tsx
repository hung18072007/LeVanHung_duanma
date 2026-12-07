"use client";

import { AlertTriangle, CheckCircle2, RotateCcw, Trash2 } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { LoadingState } from "@/components/feedback/States";
import { SettingsNav } from "@/components/settings/SettingsNav";
import { AppShell } from "@/components/shell/AppShell";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { useAuth } from "@/lib/auth-store";
import {
  cancelAccountDeletion,
  getDeletionStatus,
  requestAccountDeletion,
  type AccountDeletionStatusOut,
} from "@/lib/privacy-security-api";

export default function SettingsAccountDeletionPage() {
  const { user, loading: authLoading } = useAuth();
  const [status, setStatus] = useState<AccountDeletionStatusOut | null>(null);
  const [password, setPassword] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadStatus = useCallback(async () => {
    const res = await getDeletionStatus();
    if (res.success) setStatus(res.data);
  }, []);

  useEffect(() => {
    if (!user) return;
    void loadStatus();
  }, [user, loadStatus]);

  const handleRequestDeletion = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setMessage(null);
    setBusy(true);
    try {
      const res = await requestAccountDeletion({
        password: password || undefined,
        confirmation: confirmation.trim(),
        reason: reason.trim() || undefined,
      });
      if (!res.success || !res.data) {
        setError(res.error?.message || "Không thể khởi tạo yêu cầu xóa tài khoản.");
        return;
      }
      setStatus(res.data);
      setPassword("");
      setConfirmation("");
      setMessage("Đã ghi nhận yêu cầu xóa tài khoản. Bạn có 30 ngày ân hạn để hủy nếu đổi ý.");
    } finally {
      setBusy(false);
    }
  };

  const handleCancelDeletion = async () => {
    setError(null);
    setMessage(null);
    setBusy(true);
    try {
      const res = await cancelAccountDeletion();
      if (!res.success || !res.data) {
        setError(res.error?.message || "Không thể hủy yêu cầu xóa tài khoản.");
        return;
      }
      setStatus(res.data);
      setMessage("Đã hủy yêu cầu xóa tài khoản thành công.");
    } finally {
      setBusy(false);
    }
  };

  if (authLoading) {
    return (
      <AppShell activeNav="settings">
        <div className="mx-auto max-w-3xl px-4 py-8">
          <LoadingState label="Đang kiểm tra trạng thái xóa tài khoản..." />
        </div>
      </AppShell>
    );
  }

  if (!user) {
    return (
      <AppShell activeNav="settings">
        <div className="mx-auto max-w-md p-8 text-center">
          <Link href="/login">
            <Button>Đăng nhập để quản lý xóa tài khoản</Button>
          </Link>
        </div>
      </AppShell>
    );
  }

  const isPending =
    status !== null &&
    (status.status === "GRACE_PERIOD" || status.status === "DELETE_REQUESTED");

  return (
    <AppShell activeNav="settings">
      <div className="mx-auto max-w-3xl px-4 py-6 space-y-6">
        <h1 className="font-display text-2xl font-bold flex items-center gap-2 text-red-300">
          <Trash2 className="h-6 w-6" />
          Xóa tài khoản vĩnh viễn
        </h1>

        <SettingsNav activeTab="account" />

        {message && (
          <div className="rounded-2xl border border-emerald-500/40 bg-emerald-500/10 p-3 text-xs text-emerald-300 flex items-center gap-2">
            <CheckCircle2 className="h-4 w-4 shrink-0" />
            <span>{message}</span>
          </div>
        )}
        {error && (
          <div className="rounded-2xl border border-red-500/40 bg-red-500/10 p-3 text-xs text-red-300">
            {error}
          </div>
        )}

        <div className="rounded-3xl border border-amber-500/30 bg-amber-500/10 p-5 text-xs space-y-2">
          <p className="font-semibold text-amber-200 flex items-center gap-1.5">
            <AlertTriangle className="h-4 w-4" />
            Những dữ liệu sẽ bị xóa / ẩn danh sau thời gian ân hạn 30 ngày
          </p>
          <ul className="list-disc pl-5 space-y-1 text-amber-100/80">
            <li>Thông tin định danh, mật khẩu, MFA, OAuth và toàn bộ phiên đăng nhập.</li>
            <li>Bài viết, video/ảnh trong kho lưu trữ, bình luận, tương tác và lịch sử tìm kiếm.</li>
            <li>Toàn bộ luồng chat AI Studio, AI Memory và AI Agent tasks.</li>
            <li>
              Nhật ký kiểm toán an toàn cộng đồng &amp; tuân thủ pháp lý được giữ ở dạng bất biến
              theo chính sách lưu giữ.
            </li>
          </ul>
          <p className="pt-1">
            Bạn nên{" "}
            <Link href="/settings/account/data" className="text-brand-pulse underline">
              xuất bản sao dữ liệu cá nhân
            </Link>{" "}
            trước khi tiếp tục.
          </p>
        </div>

        {status && (
          <section className="rounded-3xl border vyro-border bg-surface p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="font-semibold text-sm text-ink-primary">Trạng thái yêu cầu hiện tại</h2>
              <Badge
                variant={
                  status.status === "COMPLETED"
                    ? "coral"
                    : status.status === "CANCELLED"
                      ? "success"
                      : "warning"
                }
              >
                {status.status}
              </Badge>
            </div>
            <div className="text-xs text-ink-secondary space-y-1">
              <p>Ngày tạo yêu cầu: {new Date(status.created_at).toLocaleString("vi-VN")}</p>
              <p>
                Kết thúc thời gian ân hạn:{" "}
                <strong className="text-ink-primary">
                  {new Date(status.grace_period_ends_at).toLocaleString("vi-VN")}
                </strong>
              </p>
              {status.reason && <p>Lý do: {status.reason}</p>}
            </div>

            {isPending && (
              <Button variant="secondary" onClick={() => void handleCancelDeletion()} loading={busy}>
                <RotateCcw className="h-4 w-4" />
                Hủy yêu cầu xóa tài khoản
              </Button>
            )}

            {status.jobs.length > 0 && (
              <div className="space-y-2 pt-2">
                <p className="text-xs font-semibold text-ink-primary">
                  Kết quả dọn dữ liệu từng phân hệ:
                </p>
                {status.jobs.map((job) => (
                  <div
                    key={job.id}
                    className="flex items-center justify-between rounded-xl border vyro-border bg-elevated/40 px-3 py-2 text-xs"
                  >
                    <div>
                      <span className="font-semibold text-ink-primary">{job.subsystem}</span>
                      {job.detail && <p className="text-ink-secondary">{job.detail}</p>}
                    </div>
                    <Badge variant="success">
                      {job.status} ({job.records_affected})
                    </Badge>
                  </div>
                ))}
              </div>
            )}
          </section>
        )}

        {!isPending && (
          <form
            onSubmit={handleRequestDeletion}
            className="rounded-3xl border border-red-500/40 bg-surface p-5 space-y-4"
          >
            <h2 className="font-semibold text-sm text-red-300">
              Gửi yêu cầu xóa tài khoản (Cần xác thực lại)
            </h2>
            <Input
              label="Mật khẩu hiện tại"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
            <Input
              label='Nhập chính xác cụm từ: "XOA TAI KHOAN"'
              placeholder="XOA TAI KHOAN"
              value={confirmation}
              onChange={(e) => setConfirmation(e.target.value)}
              required
            />
            <Input
              label="Lý do rời khỏi VYRO (tùy chọn)"
              placeholder="Không còn nhu cầu sử dụng..."
              value={reason}
              onChange={(e) => setReason(e.target.value)}
            />
            <Button type="submit" variant="danger" loading={busy}>
              <Trash2 className="h-4 w-4" />
              Xác nhận gửi yêu cầu xóa vĩnh viễn
            </Button>
          </form>
        )}
      </div>
    </AppShell>
  );
}
