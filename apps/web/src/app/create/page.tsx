"use client";

import {
  ArrowDown,
  ArrowUp,
  Camera,
  CheckCircle2,
  Clapperboard,
  FileText,
  Film,
  ImagePlus,
  Layers,
  Loader2,
  Pause,
  Play,
  Save,
  SlidersHorizontal,
  Sparkles,
  Trash2,
  Upload,
} from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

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
import { consumeCreateHandoff } from "@/lib/studio-drafts";

interface UploadedMediaItem {
  localName: string;
  mediaId: string;
  kind: "VIDEO" | "IMAGE";
  progressPct: number;
  status: string;
  previewUrl?: string;
}

export default function CreatePostPage() {
  const router = useRouter();
  const { user, loading: authLoading } = useAuth();
  const [limits, setLimits] = useState<PublicMediaLimits | null>(null);
  const [postType, setPostType] = useState<"VIDEO" | "IMAGE" | "TEXT" | "MIXED">("VIDEO");
  const [caption, setCaption] = useState("");
  const [visibility, setVisibility] = useState<"PUBLIC" | "FOLLOWERS" | "PRIVATE">("PUBLIC");
  const [allowComments, setAllowComments] = useState(true);
  const [isSponsored, setIsSponsored] = useState(false);
  const [uploads, setUploads] = useState<UploadedMediaItem[]>([]);
  const [drafts, setDrafts] = useState<PostOut[]>([]);
  const [paused, setPaused] = useState(false);
  const pausedRef = useRef(false);
  const [publishing, setPublishing] = useState(false);
  const [aiSuggesting, setAiSuggesting] = useState(false);
  const [aiCaptions, setAiCaptions] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void fetchPublicMediaLimits().then(setLimits);
    const handoff = consumeCreateHandoff();
    if (handoff?.mediaId) {
      setPostType(handoff.kind);
      setUploads([
        {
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

  const uploadSingleFile = async (file: File, kind: "VIDEO" | "IMAGE") => {
    setError(null);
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
      setError(initRes.error?.message || `Không thể khởi tạo upload cho ${file.name}.`);
      return;
    }

    const { media_id, chunk_size_bytes, upload_urls } = initRes.data;
    setUploads((prev) => [
      ...prev,
      { localName: file.name, mediaId: media_id, kind, progressPct: 5, status: "UPLOADING" },
    ]);

    const { access } = getStoredTokens();
    const completedParts: { part_number: number; etag: string }[] = [];

    for (const part of upload_urls) {
      while (pausedRef.current) {
        await new Promise((r) => setTimeout(r, 300));
      }
      const start = (part.part_number - 1) * chunk_size_bytes;
      const end = Math.min(file.size, start + chunk_size_bytes);
      const chunk = file.slice(start, end);

      const isLocalChunk = part.url.includes("/media/uploads/");
      const putRes = await fetch(part.url, {
        method: "PUT",
        headers: isLocalChunk && access ? { Authorization: `Bearer ${access}` } : {},
        body: chunk,
      });
      if (!putRes.ok) {
        setError(`Upload chunk #${part.part_number} thất bại. Bạn có thể thử tải lại.`);
        return;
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
        prev.map((u) => (u.mediaId === media_id ? { ...u, progressPct: pct } : u))
      );
    }

    const completeRes = await apiFetch(`/media/uploads/${media_id}/complete`, {
      method: "POST",
      body: JSON.stringify({ parts: completedParts }),
    });
    if (!completeRes.success) {
      setError(completeRes.error?.message || "Hoàn tất upload thất bại.");
      return;
    }

    // Poll trạng thái xử lý FFmpeg / EXIF strip cho tới READY hoặc FAILED
    for (let attempt = 0; attempt < 60; attempt++) {
      const stRes = await apiFetch<MediaStatusOut>(`/media/${media_id}/status`);
      if (stRes.success && stRes.data) {
        const st = stRes.data;
        setUploads((prev) =>
          prev.map((u) =>
            u.mediaId === media_id
              ? {
                  ...u,
                  status: st.status,
                  progressPct: st.progress_pct,
                  previewUrl: st.thumbnail_url || st.public_url || undefined,
                }
              : u
          )
        );
        if (st.status === "READY") return;
        if (st.status === "FAILED") {
          setError(st.failure_reason || "Tệp media không hợp lệ.");
          return;
        }
      }
      await new Promise((r) => setTimeout(r, 800));
    }
  };

  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(e.target.files ?? []);
    if (files.length === 0) return;
    if (postType === "VIDEO") {
      setUploads([]);
      await uploadSingleFile(files[0], "VIDEO");
    } else if (postType === "IMAGE") {
      const maxImg = limits?.image_max_per_post ?? 10;
      const sliced = files.slice(0, maxImg - uploads.length);
      for (const f of sliced) {
        await uploadSingleFile(f, "IMAGE");
      }
    } else if (postType === "MIXED") {
      const sliced = files.slice(0, 10 - uploads.length);
      for (const f of sliced) {
        const kind: "VIDEO" | "IMAGE" = f.type.startsWith("video/") ? "VIDEO" : "IMAGE";
        await uploadSingleFile(f, kind);
      }
    }
  };

  const submitPost = async (targetStatus: "PUBLISHED" | "DRAFT") => {
    if (publishing) return;
    setError(null);
    const readyItems = uploads.filter((u) => u.status === "READY");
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
              : readyItems.map((item, idx) => ({ media_id: item.mediaId, sort_order: idx })),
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
            <Link href="/studio/camera">
              <Button variant="secondary" size="sm">
                <Camera className="h-4 w-4 text-brand-coral" /> Camera
              </Button>
            </Link>
            <Link href="/studio/photo">
              <Button variant="secondary" size="sm">
                <SlidersHorizontal className="h-4 w-4 text-brand-pulse" /> Sửa Ảnh
              </Button>
            </Link>
            <Link href="/studio/video">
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
              <label className="flex flex-col items-center justify-center rounded-2xl border-2 border-dashed vyro-border p-8 text-center cursor-pointer hover:border-brand-indigo/60">
                <Upload className="h-8 w-8 text-brand-pulse" />
                <span className="mt-3 text-sm font-medium">
                  {postType === "VIDEO"
                    ? "Chọn Video (MP4, MOV, WebM)"
                    : postType === "MIXED"
                    ? "Chọn Ảnh & Video kết hợp (Tối đa 10)"
                    : "Chọn 1–10 Ảnh (JPG, PNG, WEBP)"}
                </span>
                <span className="mt-1 font-mono text-xs text-ink-secondary">
                  {postType === "VIDEO"
                    ? `Tối đa ${limits?.video_max_size_mb ?? 250}MB • ${limits?.video_max_duration_sec ?? 180}s • ${limits?.video_max_height ?? 1080}p`
                    : `Tối đa ${limits?.image_max_size_mb ?? 20}MB/ảnh • ${limits?.image_max_per_post ?? 10} tệp`}
                </span>
                <input
                  type="file"
                  accept={
                    postType === "VIDEO"
                      ? "video/mp4,video/quicktime,video/webm"
                      : postType === "MIXED"
                      ? "image/jpeg,image/png,image/webp,video/mp4,video/quicktime,video/webm"
                      : "image/jpeg,image/png,image/webp"
                  }
                  multiple={postType === "IMAGE" || postType === "MIXED"}
                  onChange={handleFileChange}
                  className="hidden"
                />
              </label>

              {uploads.length > 0 && (
                <div className="space-y-3">
                  <div className="flex items-center justify-between">
                    <span className="text-xs text-ink-secondary">Tiến trình Chunk Upload &amp; Sắp xếp</span>
                    <button
                      type="button"
                      onClick={togglePause}
                      className="inline-flex items-center gap-1 text-xs text-brand-pulse"
                    >
                      {paused ? <Play className="h-3.5 w-3.5" /> : <Pause className="h-3.5 w-3.5" />}
                      {paused ? "Tiếp tục" : "Tạm dừng"}
                    </button>
                  </div>
                  {uploads.map((u, idx) => (
                    <div key={u.mediaId} className="rounded-xl border vyro-border bg-elevated p-3 space-y-2">
                      <div className="flex items-center justify-between gap-2 text-xs">
                        <span className="truncate font-medium">
                          #{idx + 1} · {u.localName}
                        </span>
                        <div className="flex items-center gap-1 shrink-0">
                          {idx > 0 && (
                            <button
                              type="button"
                              aria-label="Di chuyển lên"
                              onClick={() => setUploads((prev) => moveArrayItem(prev, idx, idx - 1))}
                              className="rounded p-1 hover:bg-surface"
                            >
                              <ArrowUp className="h-3.5 w-3.5" />
                            </button>
                          )}
                          {idx < uploads.length - 1 && (
                            <button
                              type="button"
                              aria-label="Di chuyển xuống"
                              onClick={() => setUploads((prev) => moveArrayItem(prev, idx, idx + 1))}
                              className="rounded p-1 hover:bg-surface"
                            >
                              <ArrowDown className="h-3.5 w-3.5" />
                            </button>
                          )}
                          <button
                            type="button"
                            aria-label="Xóa media"
                            onClick={() =>
                              setUploads((prev) => prev.filter((item) => item.mediaId !== u.mediaId))
                            }
                            className="rounded p-1 text-red-400 hover:bg-red-500/10"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                          <span className="inline-flex items-center gap-1 font-mono ml-1">
                            {u.status === "READY" ? (
                              <CheckCircle2 className="h-3.5 w-3.5 text-green-400" />
                            ) : (
                              <Loader2 className="h-3.5 w-3.5 animate-spin text-brand-pulse" />
                            )}
                            {u.progressPct}%
                          </span>
                        </div>
                      </div>
                      <div className="h-1.5 rounded-full bg-white/10 overflow-hidden">
                        <div
                          className="h-full bg-brand-pulse transition-all"
                          style={{ width: `${u.progressPct}%` }}
                        />
                      </div>
                    </div>
                  ))}
                </div>
              )}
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
                      reply?: string;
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
              <Button
                type="button"
                variant="ghost"
                onClick={() => router.back()}
              >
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
                disabled={
                  postType !== "TEXT" && !uploads.some((u) => u.status === "READY")
                }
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
