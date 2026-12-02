"use client";

import {
  Camera,
  Clapperboard,
  FileText,
  Film,
  ImagePlus,
  Layers,
  Save,
  SlidersHorizontal,
  Sparkles,
} from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { MediaPicker } from "@/components/media/MediaPicker";
import { UploadManager, type UploadTaskItem } from "@/components/media/UploadManager";
import { AppShell } from "@/components/shell/AppShell";
import { Button } from "@/components/ui/Button";
import {
  apiFetch,
  fetchPublicMediaLimits,
  getStoredTokens,
  type MediaStatusOut,
  type PostOut,
  type PublicMediaLimits,
} from "@/lib/api-client";
import { useAuth } from "@/lib/auth-store";
import { moveArrayItem } from "@/lib/social-helpers";
import { consumeCreatorTextHandoff } from "@/lib/ai-api";
import { consumeCreateHandoff } from "@/lib/studio-drafts";

export default function CreatePostPage() {
  const router = useRouter();
  const { user, loading: authLoading } = useAuth();
  const [limits, setLimits] = useState<PublicMediaLimits | null>(null);
  const [postType, setPostType] = useState<"VIDEO" | "IMAGE" | "TEXT" | "MIXED">("VIDEO");
  const [caption, setCaption] = useState("");
  const [visibility, setVisibility] = useState<"PUBLIC" | "FOLLOWERS" | "PRIVATE">("PUBLIC");
  const [allowComments, setAllowComments] = useState(true);
  const [isSponsored, setIsSponsored] = useState(false);
  const [uploads, setUploads] = useState<UploadTaskItem[]>([]);
  const [drafts, setDrafts] = useState<PostOut[]>([]);
  const [paused, setPaused] = useState(false);
  const pausedRef = useRef(false);
  const abortedIdsRef = useRef<Set<string>>(new Set());
  const [publishing, setPublishing] = useState(false);
  const [aiSuggesting, setAiSuggesting] = useState(false);
  const [aiCaptions, setAiCaptions] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void fetchPublicMediaLimits().then(setLimits);
    const textHandoff = consumeCreatorTextHandoff();
    if (textHandoff) {
      const parts: string[] = [];
      if (textHandoff.caption?.trim()) parts.push(textHandoff.caption.trim());
      if (textHandoff.hashtags && textHandoff.hashtags.length > 0) {
        parts.push(textHandoff.hashtags.join(" "));
      }
      if (parts.length > 0) {
        setCaption(parts.join("\n\n"));
        setPostType("TEXT");
      }
    }
    const handoff = consumeCreateHandoff();
    if (handoff?.mediaId) {
      setPostType(handoff.kind);
      setUploads([
        {
          localId: handoff.mediaId,
          localName: handoff.name,
          mediaId: handoff.mediaId,
          kind: handoff.kind,
          progressPct: 100,
          status: "READY",
          previewUrl: handoff.previewUrl,
        },
      ]);
    }
  }, []);

  useEffect(() => {
    if (!user) return;
    void apiFetch<PostOut[]>("/users/me/drafts?limit=10").then((res) => {
      if (res.success && res.data) setDrafts(res.data);
    });
  }, [user]);

  const togglePause = () => {
    pausedRef.current = !pausedRef.current;
    setPaused(pausedRef.current);
  };

  const uploadSingleFile = async (
    file: File,
    kind: "VIDEO" | "IMAGE",
    existingLocalId?: string
  ) => {
    setError(null);
    const localId = existingLocalId ?? `${file.name}-${Date.now()}-${Math.random()}`;
    const objectPreview = URL.createObjectURL(file);

    setUploads((prev) => {
      const rest = prev.filter((u) => u.localId !== localId);
      return [
        ...rest,
        {
          localId,
          file,
          localName: file.name,
          sizeBytes: file.size,
          kind,
          progressPct: 5,
          status: "UPLOADING",
          previewUrl: objectPreview,
          error: null,
        },
      ];
    });

    const initRes = await apiFetch<{
      media_id: string;
      chunk_size_bytes: number;
      total_parts: number;
      upload_urls: { part_number: number; url: string }[];
    }>("/media/uploads/init", {
      method: "POST",
      body: JSON.stringify({
        media_kind: kind,
        filename: file.name,
        declared_mime: file.type || (kind === "VIDEO" ? "video/mp4" : "image/jpeg"),
        size_bytes: file.size,
      }),
    });

    if (!initRes.success || !initRes.data) {
      const msg = initRes.error?.message || `Không thể khởi tạo upload cho ${file.name}.`;
      setUploads((prev) =>
        prev.map((u) => (u.localId === localId ? { ...u, status: "FAILED", error: msg } : u))
      );
      setError(msg);
      return;
    }

    const { media_id, chunk_size_bytes, upload_urls } = initRes.data;
    setUploads((prev) =>
      prev.map((u) => (u.localId === localId ? { ...u, mediaId: media_id } : u))
    );

    const { access } = getStoredTokens();
    const completedParts: { part_number: number; etag: string }[] = [];

    for (const part of upload_urls) {
      while (pausedRef.current) {
        if (abortedIdsRef.current.has(localId)) return;
        await new Promise((r) => setTimeout(r, 300));
      }
      if (abortedIdsRef.current.has(localId)) return;

      const start = (part.part_number - 1) * chunk_size_bytes;
      const end = Math.min(file.size, start + chunk_size_bytes);
      const chunk = file.slice(start, end);

      const isLocalChunk = part.url.includes("/media/uploads/");
      try {
        const putRes = await fetch(part.url, {
          method: "PUT",
          headers: isLocalChunk && access ? { Authorization: `Bearer ${access}` } : {},
          body: chunk,
        });
        if (!putRes.ok) {
          throw new Error(`HTTP ${putRes.status}`);
        }
        let etag = putRes.headers.get("ETag") || `"part-${part.part_number}"`;
        if (isLocalChunk) {
          const json = (await putRes.json()) as { data?: { etag?: string } };
          if (json.data?.etag) etag = json.data.etag;
        } else {
          await apiFetch(`/media/uploads/${media_id}/parts`, {
            method: "PATCH",
            body: JSON.stringify({ part_number: part.part_number, etag, size_bytes: chunk.size }),
          });
        }
        completedParts.push({ part_number: part.part_number, etag });
        const pct = Math.round((completedParts.length / upload_urls.length) * 60);
        setUploads((prev) =>
          prev.map((u) => (u.localId === localId ? { ...u, progressPct: pct } : u))
        );
      } catch {
        const errMsg = `Upload chunk #${part.part_number} thất bại. Bấm Thử lại để tiếp tục.`;
        setUploads((prev) =>
          prev.map((u) => (u.localId === localId ? { ...u, status: "FAILED", error: errMsg } : u))
        );
        setError(errMsg);
        return;
      }
    }

    const completeRes = await apiFetch(`/media/uploads/${media_id}/complete`, {
      method: "POST",
      body: JSON.stringify({ parts: completedParts }),
    });
    if (!completeRes.success) {
      const msg = completeRes.error?.message || "Hoàn tất upload thất bại.";
      setUploads((prev) =>
        prev.map((u) => (u.localId === localId ? { ...u, status: "FAILED", error: msg } : u))
      );
      setError(msg);
      return;
    }

    // Poll trạng thái kiểm tra bảo mật & xử lý media cho tới READY hoặc FAILED/REJECTED
    for (let attempt = 0; attempt < 60; attempt++) {
      if (abortedIdsRef.current.has(localId)) return;
      const stRes = await apiFetch<MediaStatusOut>(`/media/${media_id}/status`);
      if (stRes.success && stRes.data) {
        const st = stRes.data;
        setUploads((prev) =>
          prev.map((u) =>
            u.localId === localId
              ? {
                  ...u,
                  status: st.status,
                  progressPct: st.progress_pct,
                  previewUrl: st.thumbnail_url || st.public_url || u.previewUrl,
                  durationMs: st.duration_ms ?? u.durationMs,
                  error: st.failure_reason ?? null,
                }
              : u
          )
        );
        if (st.status === "READY") return;
        if (st.status === "FAILED" || st.status === "REJECTED") {
          setError(st.failure_reason || "Tệp media không hợp lệ.");
          return;
        }
      }
      await new Promise((r) => setTimeout(r, 800));
    }
  };

  const handleSelectFiles = async (selected: { file: File; kind: "VIDEO" | "IMAGE" }[]) => {
    if (postType === "VIDEO") {
      setUploads([]);
      await uploadSingleFile(selected[0].file, "VIDEO");
      return;
    }
    // Bounded parallel uploads (tối đa 2 tệp đồng thời)
    for (let i = 0; i < selected.length; i += 2) {
      const batch = selected.slice(i, i + 2);
      await Promise.all(batch.map((item) => uploadSingleFile(item.file, item.kind)));
    }
  };

  const handleCancelOrRemove = async (item: UploadTaskItem) => {
    abortedIdsRef.current.add(item.localId);
    if (item.mediaId && item.status !== "READY") {
      await apiFetch(`/media/${item.mediaId}/multipart/abort`, { method: "POST" });
    }
    setUploads((prev) => prev.filter((u) => u.localId !== item.localId));
  };

  const submitPost = async (targetStatus: "PUBLISHED" | "DRAFT") => {
    if (publishing) return;
    setError(null);
    const readyItems = uploads.filter((u) => u.status === "READY" && u.mediaId);
    if (postType === "TEXT" && !caption.trim()) {
      setError("Bài viết văn bản không được để trống.");
      return;
    }
    if ((postType === "VIDEO" || postType === "IMAGE") && readyItems.length === 0) {
      setError("Vui lòng hoàn tất tải lên media trước khi đăng.");
      return;
    }
    setPublishing(true);
    try {
      const res = await apiFetch<PostOut>("/posts", {
        method: "POST",
        body: JSON.stringify({
          post_type: postType,
          caption,
          visibility,
          status: targetStatus,
          allow_comments: allowComments,
          is_sponsored: isSponsored,
          media_items:
            postType === "TEXT"
              ? []
              : readyItems.map((item, idx) => ({ media_id: item.mediaId!, sort_order: idx })),
        }),
      });
      if (!res.success || !res.data) {
        setError(res.error?.message || "Không thể lưu/xuất bản bài viết.");
        return;
      }
      if (targetStatus === "DRAFT") {
        setDrafts((prev) => [res.data!, ...prev]);
        setCaption("");
        setUploads([]);
      } else {
        router.push(`/post/${res.data.id}`);
      }
    } catch {
      setError("Lỗi mạng. Nội dung của bạn vẫn được giữ nguyên để thử lại.");
    } finally {
      setPublishing(false);
    }
  };

  const handlePublish = async (e: React.FormEvent) => {
    e.preventDefault();
    await submitPost("PUBLISHED");
  };

  if (!authLoading && !user) {
    return (
      <AppShell activeNav="create">
        <div className="mx-auto max-w-md p-8 text-center">
          <p className="font-display text-xl font-semibold">Đăng nhập để tạo bài viết</p>
          <Link href="/login" className="mt-4 inline-block">
            <Button>Đăng nhập ngay</Button>
          </Link>
        </div>
      </AppShell>
    );
  }

  return (
    <AppShell activeNav="create">
      <div className="mx-auto max-w-4xl px-4 py-6 space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h1 className="font-display text-2xl font-bold">Tạo bài đăng mới</h1>
          <div className="flex flex-wrap items-center gap-2">
            <Link href="/camera">
              <Button variant="secondary" size="sm">
                <Camera className="h-4 w-4 text-brand-coral" /> Camera
              </Button>
            </Link>
            <Link href="/studio/photo">
              <Button variant="secondary" size="sm">
                <SlidersHorizontal className="h-4 w-4 text-brand-pulse" /> Sửa Ảnh
              </Button>
            </Link>
            <Link href="/studio/video-editor">
              <Button variant="secondary" size="sm">
                <Clapperboard className="h-4 w-4 text-brand-indigo" /> Dựng Video
              </Button>
            </Link>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {(
            [
              ["VIDEO", "Video ngắn", Film],
              ["IMAGE", "Hình ảnh", ImagePlus],
              ["MIXED", "Kết hợp", Layers],
              ["TEXT", "Văn bản", FileText],
            ] as const
          ).map(([t, label, Icon]) => (
            <button
              key={t}
              type="button"
              onClick={() => {
                setPostType(t);
                setUploads([]);
                setError(null);
              }}
              className={`inline-flex items-center gap-1.5 rounded-xl border vyro-border px-3.5 py-2 text-xs font-medium ${
                postType === t ? "bg-brand-indigo text-white" : "bg-surface text-ink-secondary"
              }`}
            >
              <Icon className="h-4 w-4" />
              {label}
            </button>
          ))}
        </div>

        <form onSubmit={handlePublish} className="grid gap-6 md:grid-cols-12">
          {postType !== "TEXT" && (
            <div className="md:col-span-6 rounded-3xl border vyro-border bg-surface p-5 space-y-4">
              <MediaPicker
                postType={postType}
                limits={limits}
                currentCount={uploads.length}
                onSelectFiles={(files) => void handleSelectFiles(files)}
                onValidationError={(msg) => setError(msg)}
              />

              <UploadManager
                items={uploads}
                paused={paused}
                onTogglePause={togglePause}
                onMove={(fromIdx, toIdx) => setUploads((prev) => moveArrayItem(prev, fromIdx, toIdx))}
                onRetry={(item) => {
                  if (item.file) void uploadSingleFile(item.file, item.kind, item.localId);
                }}
                onCancelOrRemove={(item) => void handleCancelOrRemove(item)}
              />
            </div>
          )}

          <div
            className={`${
              postType === "TEXT" ? "md:col-span-12" : "md:col-span-6"
            } rounded-3xl border vyro-border bg-surface p-5 space-y-4`}
          >
            <div>
              <div className="flex items-center justify-between gap-2">
                <label className="text-sm font-medium">Nội dung / Caption</label>
                <button
                  type="button"
                  disabled={aiSuggesting}
                  onClick={async () => {
                    setAiSuggesting(true);
                    const res = await apiFetch<{
                      structured_output?: { captions?: Record<string, string> };
                    }>("/ai/agents/caption/invoke", {
                      method: "POST",
                      body: JSON.stringify({
                        goal: caption.trim() || `Bài đăng ${postType} mới trên VYRO`,
                        propose_action: "NONE",
                      }),
                    });
                    setAiSuggesting(false);
                    if (res.success && res.data?.structured_output?.captions) {
                      setAiCaptions(Object.values(res.data.structured_output.captions));
                    }
                  }}
                  className="inline-flex items-center gap-1 rounded-lg border vyro-border bg-elevated px-2.5 py-1 text-xs text-brand-pulse hover:border-brand-indigo disabled:opacity-50"
                >
                  <Sparkles className="h-3.5 w-3.5" />
                  {aiSuggesting ? "Đang gợi ý..." : "AI Gợi ý Caption & Hashtag"}
                </button>
              </div>
              {aiCaptions.length > 0 && (
                <div className="mt-2 space-y-1.5 rounded-2xl border vyro-border bg-elevated/80 p-3">
                  <p className="text-[11px] font-mono text-ink-secondary">
                    Chọn 1 gợi ý từ AI Studio để chèn nhanh:
                  </p>
                  {aiCaptions.map((item) => (
                    <button
                      key={item}
                      type="button"
                      onClick={() => {
                        setCaption(item);
                        setAiCaptions([]);
                      }}
                      className="block w-full rounded-xl border vyro-border bg-surface px-3 py-2 text-left text-xs hover:border-brand-indigo"
                    >
                      {item}
                    </button>
                  ))}
                </div>
              )}
              <textarea
                rows={5}
                maxLength={2200}
                placeholder="Chia sẻ câu chuyện của bạn... Dùng #hashtag để lên xu hướng."
                value={caption}
                onChange={(e) => setCaption(e.target.value)}
                className="mt-1.5 w-full rounded-2xl border vyro-border bg-elevated p-3.5 text-sm text-ink-primary focus:border-brand-indigo focus:outline-none"
              />
              <p className="mt-1 text-right font-mono text-xs text-ink-secondary">
                {caption.length}/2200
              </p>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="text-xs text-ink-secondary">Quyền xem</label>
                <select
                  value={visibility}
                  onChange={(e) => setVisibility(e.target.value as typeof visibility)}
                  className="mt-1 h-10 w-full rounded-xl border vyro-border bg-elevated px-3 text-sm"
                >
                  <option value="PUBLIC">Công khai</option>
                  <option value="FOLLOWERS">Người theo dõi</option>
                  <option value="PRIVATE">Chỉ mình tôi</option>
                </select>
              </div>
              <label className="flex items-center gap-2.5 pt-5 text-sm cursor-pointer">
                <input
                  type="checkbox"
                  checked={allowComments}
                  onChange={(e) => setAllowComments(e.target.checked)}
                  className="h-4 w-4 accent-brand-indigo"
                />
                <span>Cho phép bình luận</span>
              </label>
            </div>

            <label className="flex items-center gap-2.5 text-xs text-ink-secondary cursor-pointer">
              <input
                type="checkbox"
                checked={isSponsored}
                onChange={(e) => setIsSponsored(e.target.checked)}
                className="h-4 w-4 accent-amber-400"
              />
              <span>Gắn nhãn nội dung Tài trợ / Quảng cáo</span>
            </label>

            {error && (
              <div className="rounded-xl border border-red-500/40 bg-red-500/10 px-3.5 py-2.5 text-xs text-red-300">
                {error}
              </div>
            )}

            <div className="flex flex-wrap gap-2">
              <Button type="button" variant="ghost" onClick={() => router.back()}>
                Hủy
              </Button>
              <Button
                type="button"
                variant="secondary"
                disabled={publishing}
                onClick={() => void submitPost("DRAFT")}
              >
                <Save className="h-4 w-4" /> Lưu nháp
              </Button>
              <Button
                type="submit"
                loading={publishing}
                disabled={postType !== "TEXT" && !uploads.some((u) => u.status === "READY")}
                className="flex-1"
              >
                Xuất bản bài đăng
              </Button>
            </div>
          </div>
        </form>

        {drafts.length > 0 && (
          <div className="rounded-3xl border vyro-border bg-surface p-5 space-y-3">
            <h2 className="font-display text-sm font-semibold">Bản nháp đã lưu ({drafts.length})</h2>
            <div className="space-y-2">
              {drafts.map((d) => (
                <div
                  key={d.id}
                  className="flex items-center justify-between gap-3 rounded-2xl border vyro-border bg-elevated px-4 py-3 text-xs"
                >
                  <p className="truncate text-ink-primary">{d.caption || "(Bản nháp media)"}</p>
                  <Button
                    size="sm"
                    variant="secondary"
                    onClick={async () => {
                      const pub = await apiFetch<PostOut>(`/posts/${d.id}`, {
                        method: "PATCH",
                        body: JSON.stringify({ status: "PUBLISHED" }),
                      });
                      if (pub.success && pub.data) {
                        router.push(`/post/${pub.data.id}`);
                      }
                    }}
                  >
                    Xuất bản ngay
                  </Button>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </AppShell>
  );
}
