"use client";

import { Bot, Download, FileArchive, Trash2 } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { LoadingState } from "@/components/feedback/States";
import { SettingsNav } from "@/components/settings/SettingsNav";
import { AppShell } from "@/components/shell/AppShell";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { useAuth } from "@/lib/auth-store";
import {
  createDataExport,
  deleteAllAiData,
  deleteDataExport,
  downloadExportArchive,
  getAiPrivacySummary,
  listDataExports,
  type AIPrivacySummaryOut,
  type DataExportOut,
} from "@/lib/privacy-security-api";

const SECTION_LABELS: Array<{ id: string; label: string }> = [
  { id: "profile", label: "Hồ sơ & Cài đặt riêng tư" },
  { id: "posts", label: "Bài đăng & Video" },
  { id: "comments", label: "Bình luận" },
  { id: "likes", label: "Lượt thích" },
  { id: "bookmarks", label: "Đã lưu" },
  { id: "follows", label: "Người theo dõi / Đang theo dõi" },
  { id: "search_history", label: "Lịch sử tìm kiếm" },
  { id: "conversations_metadata", label: "Metadata hội thoại (không gồm tin người khác)" },
  { id: "ai_data", label: "Hội thoại & Bộ nhớ AI" },
  { id: "media_references", label: "Danh mục Media của bạn" },
  { id: "security_events", label: "Nhật ký bảo mật" },
];

export default function SettingsAccountDataPage() {
  const { user, loading: authLoading } = useAuth();
  const [selected, setSelected] = useState<string[]>(SECTION_LABELS.map((s) => s.id));
  const [exports, setExports] = useState<DataExportOut[]>([]);
  const [aiSummary, setAiSummary] = useState<AIPrivacySummaryOut | null>(null);
  const [busyExport, setBusyExport] = useState(false);
  const [busyAiPurge, setBusyAiPurge] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    const [exRes, aiRes] = await Promise.all([listDataExports(), getAiPrivacySummary()]);
    if (exRes.success && exRes.data) setExports(exRes.data);
    if (aiRes.success && aiRes.data) setAiSummary(aiRes.data);
  }, []);

  useEffect(() => {
    if (!user) return;
    void loadData();
  }, [user, loadData]);

  const toggleSection = (id: string) => {
    setSelected((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    );
  };

  const handleRequestExport = async () => {
    if (selected.length === 0) {
      setError("Vui lòng chọn ít nhất 1 nhóm dữ liệu để xuất.");
      return;
    }
    setError(null);
    setMessage(null);
    setBusyExport(true);
    try {
      const res = await createDataExport(selected);
      if (!res.success || !res.data) {
        setError(res.error?.message || "Không thể tạo gói dữ liệu.");
        return;
      }
      setExports((prev) => [res.data!, ...prev]);
      setMessage("Đã tạo gói xuất dữ liệu cá nhân thành công (liên kết có hiệu lực 24 giờ).");
    } finally {
      setBusyExport(false);
    }
  };

  const handleDownload = async (item: DataExportOut) => {
    if (!item.download_url) return;
    setError(null);
    try {
      await downloadExportArchive(item.download_url, item.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Tải tệp thất bại.");
    }
  };

  const handleDeleteExport = async (exportId: string) => {
    const res = await deleteDataExport(exportId);
    if (res.success) {
      setExports((prev) => prev.filter((item) => item.id !== exportId));
      setMessage("Đã xóa tệp xuất dữ liệu khỏi kho lưu trữ riêng tư.");
    }
  };

  const handleDeleteAiData = async () => {
    setError(null);
    setMessage(null);
    setBusyAiPurge(true);
    try {
      const res = await deleteAllAiData();
      if (!res.success || !res.data) {
        setError(res.error?.message || "Không thể xóa dữ liệu AI.");
        return;
      }
      setMessage(`Đã xóa sạch ${res.data.deleted_records} bản ghi hội thoại, bộ nhớ và ngữ cảnh AI.`);
      await loadData();
    } finally {
      setBusyAiPurge(false);
    }
  };

  if (authLoading) {
    return (
      <AppShell activeNav="settings">
        <div className="mx-auto max-w-3xl px-4 py-8">
          <LoadingState label="Đang tải dữ liệu cá nhân..." />
        </div>
      </AppShell>
    );
  }

  if (!user) {
    return (
      <AppShell activeNav="settings">
        <div className="mx-auto max-w-md p-8 text-center">
          <Link href="/login">
            <Button>Đăng nhập để xuất dữ liệu</Button>
          </Link>
        </div>
      </AppShell>
    );
  }

  return (
    <AppShell activeNav="settings">
      <div className="mx-auto max-w-3xl px-4 py-6 space-y-6">
        <h1 className="font-display text-2xl font-bold flex items-center gap-2">
          <FileArchive className="h-6 w-6 text-brand-pulse" />
          Xuất Dữ Liệu Cá Nhân &amp; Kiểm Soát AI
        </h1>

        <SettingsNav activeTab="account" />

        {message && (
          <div className="rounded-2xl border border-emerald-500/40 bg-emerald-500/10 p-3 text-xs text-emerald-300">
            {message}
          </div>
        )}
        {error && (
          <div className="rounded-2xl border border-red-500/40 bg-red-500/10 p-3 text-xs text-red-300">
            {error}
          </div>
        )}

        {/* Export Builder */}
        <section className="rounded-3xl border vyro-border bg-surface p-5 space-y-4">
          <div>
            <h2 className="font-semibold text-sm text-ink-primary">
              Tạo bản sao dữ liệu cá nhân (JSON Archive)
            </h2>
            <p className="mt-1 text-xs text-ink-secondary">
              Hệ thống chỉ xuất dữ liệu thuộc quyền sở hữu của bạn, được lưu trong Private Storage
              và tải qua liên kết ký HMAC có thời hạn 24 giờ.
            </p>
          </div>
          <div className="grid gap-2 sm:grid-cols-2 text-xs">
            {SECTION_LABELS.map((sec) => (
              <label
                key={sec.id}
                className="flex items-center gap-2.5 rounded-xl border vyro-border bg-elevated/40 px-3 py-2 cursor-pointer"
              >
                <input
                  type="checkbox"
                  checked={selected.includes(sec.id)}
                  onChange={() => toggleSection(sec.id)}
                  className="h-4 w-4 accent-brand-indigo rounded"
                />
                <span>{sec.label}</span>
              </label>
            ))}
          </div>
          <Button onClick={() => void handleRequestExport()} loading={busyExport}>
            <Download className="h-4 w-4" />
            Tạo gói xuất dữ liệu ngay
          </Button>
        </section>

        {/* Export List */}
        <section className="rounded-3xl border vyro-border bg-surface p-5 space-y-3">
          <h2 className="font-semibold text-sm text-ink-primary">Lịch sử gói dữ liệu đã tạo</h2>
          {exports.length === 0 ? (
            <p className="text-xs text-ink-secondary">Bạn chưa tạo gói xuất dữ liệu nào.</p>
          ) : (
            <div className="space-y-2.5">
              {exports.map((ex) => (
                <div
                  key={ex.id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border vyro-border bg-elevated/40 p-3 text-xs"
                >
                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      <Badge variant={ex.status === "READY" ? "success" : "warning"}>{ex.status}</Badge>
                      <span className="font-medium text-ink-primary">
                        {ex.file_size_bytes ? `${(ex.file_size_bytes / 1024).toFixed(1)} KB` : "—"}
                      </span>
                    </div>
                    <p className="text-ink-secondary">
                      Tạo lúc: {new Date(ex.created_at).toLocaleString("vi-VN")}
                      {ex.expires_at
                        ? ` · Hết hạn: ${new Date(ex.expires_at).toLocaleString("vi-VN")}`
                        : ""}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    {ex.download_url && (
                      <Button size="sm" onClick={() => void handleDownload(ex)}>
                        <Download className="h-3.5 w-3.5" />
                        Tải JSON
                      </Button>
                    )}
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => void handleDeleteExport(ex.id)}
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                      Xóa
                    </Button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>

        {/* AI Data Controls */}
        <section className="rounded-3xl border border-brand-indigo/30 bg-brand-indigo/5 p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="font-semibold text-sm flex items-center gap-2 text-ink-primary">
              <Bot className="h-4 w-4 text-brand-indigo" />
              Kiểm soát dữ liệu AI Studio &amp; AI Agents
            </h2>
            <Link href="/settings/privacy" className="text-xs text-brand-pulse hover:underline">
              Chỉnh công tắc AI Memory →
            </Link>
          </div>
          {aiSummary && (
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs">
              <div className="rounded-xl border vyro-border bg-surface p-3">
                <p className="text-ink-secondary">Luồng AI Chat</p>
                <p className="mt-1 text-base font-bold text-ink-primary">{aiSummary.threads_count}</p>
              </div>
              <div className="rounded-xl border vyro-border bg-surface p-3">
                <p className="text-ink-secondary">Tin nhắn AI</p>
                <p className="mt-1 text-base font-bold text-ink-primary">{aiSummary.messages_count}</p>
              </div>
              <div className="rounded-xl border vyro-border bg-surface p-3">
                <p className="text-ink-secondary">AI Memory</p>
                <p className="mt-1 text-base font-bold text-ink-primary">{aiSummary.memories_count}</p>
              </div>
              <div className="rounded-xl border vyro-border bg-surface p-3">
                <p className="text-ink-secondary">AI Agent Tasks</p>
                <p className="mt-1 text-base font-bold text-ink-primary">
                  {aiSummary.agent_tasks_count}
                </p>
              </div>
            </div>
          )}
          <Button variant="danger" size="sm" onClick={() => void handleDeleteAiData()} loading={busyAiPurge}>
            <Trash2 className="h-4 w-4" />
            Xóa toàn bộ lịch sử AI, Memory &amp; Lịch sử tìm kiếm
          </Button>
        </section>
      </div>
    </AppShell>
  );
}
