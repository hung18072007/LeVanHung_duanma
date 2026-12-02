"use client";

import {
  AlertCircle,
  ArrowDown,
  ArrowUp,
  CheckCircle2,
  Loader2,
  Pause,
  Play,
  RotateCcw,
  Trash2,
  XCircle,
} from "lucide-react";

import { formatBytes, formatDurationMs } from "@/lib/media-validation";

export interface UploadTaskItem {
  localId: string;
  file?: File;
  localName: string;
  sizeBytes?: number;
  mediaId?: string;
  kind: "VIDEO" | "IMAGE";
  progressPct: number;
  status: string;
  previewUrl?: string;
  durationMs?: number | null;
  error?: string | null;
}

export interface UploadManagerProps {
  items: UploadTaskItem[];
  paused: boolean;
  onTogglePause: () => void;
  onMove: (fromIdx: number, toIdx: number) => void;
  onRetry: (item: UploadTaskItem) => void;
  onCancelOrRemove: (item: UploadTaskItem) => void;
}

export function UploadManager({
  items,
  paused,
  onTogglePause,
  onMove,
  onRetry,
  onCancelOrRemove,
}: UploadManagerProps) {
  if (items.length === 0) return null;

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between">
        <span className="text-xs text-ink-secondary">
          Trình quản lý tải lên &amp; xem trước ({items.length})
        </span>
        <button
          type="button"
          onClick={onTogglePause}
          className="inline-flex items-center gap-1 text-xs text-brand-pulse hover:underline"
        >
          {paused ? <Play className="h-3.5 w-3.5" /> : <Pause className="h-3.5 w-3.5" />}
          {paused ? "Tiếp tục" : "Tạm dừng"}
        </button>
      </div>

      {items.map((u, idx) => {
        const durLabel = formatDurationMs(u.durationMs);
        const isFailed = u.status === "FAILED" || u.status === "REJECTED" || Boolean(u.error);
        const isUploading = u.status === "UPLOADING" || u.status === "QUEUED" || u.status === "PROCESSING";
        return (
          <div
            key={u.localId}
            className="rounded-2xl border vyro-border bg-elevated p-3 space-y-2.5"
          >
            <div className="flex items-start gap-3">
              {/* Visual Preview Thumbnail (no audio autoplay) */}
              {u.previewUrl && (
                <div className="relative h-14 w-14 shrink-0 rounded-xl bg-black overflow-hidden border vyro-border">
                  {u.kind === "VIDEO" && u.previewUrl.startsWith("blob:") ? (
                    <video
                      src={u.previewUrl}
                      muted
                      playsInline
                      preload="metadata"
                      className="h-full w-full object-cover"
                    />
                  ) : (
                    /* eslint-disable-next-line @next/next/no-img-element */
                    <img
                      src={u.previewUrl}
                      alt={u.localName}
                      className="h-full w-full object-cover"
                    />
                  )}
                  {durLabel && (
                    <span className="absolute bottom-0.5 right-0.5 rounded bg-black/75 px-1 font-mono text-[10px] text-white">
                      {durLabel}
                    </span>
                  )}
                </div>
              )}

              <div className="min-w-0 flex-1 space-y-1">
                <div className="flex items-center justify-between gap-2 text-xs">
                  <span className="truncate font-medium">
                    #{idx + 1} · {u.localName}
                  </span>
                  <span className="inline-flex items-center gap-1 font-mono shrink-0">
                    {u.status === "READY" ? (
                      <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
                    ) : isFailed ? (
                      <AlertCircle className="h-3.5 w-3.5 text-red-400" />
                    ) : (
                      <Loader2 className="h-3.5 w-3.5 animate-spin text-brand-pulse" />
                    )}
                    {u.status} ({u.progressPct}%)
                  </span>
                </div>

                <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-ink-secondary">
                  <span>{u.sizeBytes ? formatBytes(u.sizeBytes) : u.kind}</span>
                  <div className="flex items-center gap-1">
                    {idx > 0 && (
                      <button
                        type="button"
                        aria-label="Di chuyển lên"
                        onClick={() => onMove(idx, idx - 1)}
                        className="rounded p-1 hover:bg-surface"
                      >
                        <ArrowUp className="h-3.5 w-3.5" />
                      </button>
                    )}
                    {idx < items.length - 1 && (
                      <button
                        type="button"
                        aria-label="Di chuyển xuống"
                        onClick={() => onMove(idx, idx + 1)}
                        className="rounded p-1 hover:bg-surface"
                      >
                        <ArrowDown className="h-3.5 w-3.5" />
                      </button>
                    )}
                    {isFailed && u.file && (
                      <button
                        type="button"
                        aria-label="Thử lại"
                        onClick={() => onRetry(u)}
                        className="rounded p-1 text-brand-pulse hover:bg-surface"
                      >
                        <RotateCcw className="h-3.5 w-3.5" />
                      </button>
                    )}
                    <button
                      type="button"
                      aria-label={isUploading ? "Hủy upload" : "Xóa media"}
                      onClick={() => onCancelOrRemove(u)}
                      className="rounded p-1 text-red-400 hover:bg-red-500/10"
                    >
                      {isUploading ? (
                        <XCircle className="h-3.5 w-3.5" />
                      ) : (
                        <Trash2 className="h-3.5 w-3.5" />
                      )}
                    </button>
                  </div>
                </div>
              </div>
            </div>

            {u.error && <p className="text-xs text-red-400">{u.error}</p>}

            <div className="h-1.5 rounded-full bg-white/10 overflow-hidden">
              <div
                className={`h-full transition-all ${isFailed ? "bg-red-500" : "bg-brand-pulse"}`}
                style={{ width: `${u.progressPct}%` }}
              />
            </div>
          </div>
        );
      })}
    </div>
  );
}
