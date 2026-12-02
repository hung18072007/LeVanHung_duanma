"use client";

import {
  ArrowRight,
  CheckCircle2,
  Clapperboard,
  Download,
  RotateCcw,
  Save,
  Trash2,
  UploadCloud,
  X,
} from "lucide-react";

import { Button } from "@/components/ui/Button";
import type { CameraUploadProgress } from "@/lib/camera/upload-adapter";
import type { CameraUploadResult, CapturedMediaItem } from "@/lib/camera/types";
import { formatBytes, formatDurationMs } from "@/lib/media-validation";

export interface MediaPreviewModalProps {
  item: CapturedMediaItem | null;
  uploadProgress: CameraUploadProgress | null;
  uploadResult: CameraUploadResult | null;
  savedLocally: boolean;
  localSaveMsg: string | null;
  onRetake: () => void;
  onDelete: () => void;
  onDownload: () => void;
  onSaveDraft: () => void;
  onConfirmUpload: () => void;
  onCancelUpload: () => void;
  onContinueToCreate: () => void;
  onOpenInVideoEditor?: () => void;
}

export function MediaPreviewModal({
  item,
  uploadProgress,
  uploadResult,
  savedLocally,
  localSaveMsg,
  onRetake,
  onDelete,
  onDownload,
  onSaveDraft,
  onConfirmUpload,
  onCancelUpload,
  onContinueToCreate,
  onOpenInVideoEditor,
}: MediaPreviewModalProps) {
  if (!item) return null;

  const isUploading =
    uploadProgress !== null &&
    ["INITIATING", "UPLOADING", "COMPLETING", "PROCESSING"].includes(uploadProgress.stage);
  const isReady = Boolean(uploadResult?.mediaId && uploadResult.status === "READY");
  const isFailed = uploadProgress?.stage === "FAILED";

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Xem trước nội dung vừa ghi hình"
      className="fixed inset-0 z-40 flex flex-col bg-[#09090F] text-white"
    >
      {/* Top Preview Bar */}
      <div className="flex items-center justify-between border-b border-white/10 bg-[#12121C] px-4 py-3">
        <div>
          <p className="font-display text-sm font-semibold">
            {item.kind === "IMAGE" ? "Xem trước ảnh chụp" : "Xem trước video vừa quay"}
          </p>
          <p className="font-mono text-[11px] text-zinc-400">
            {item.width}×{item.height} · {item.aspectRatio} · {formatBytes(item.sizeBytes)}
            {item.durationMs ? ` · ${formatDurationMs(item.durationMs)}` : ""} · Filter: {item.filterId}
          </p>
        </div>

        <button
          type="button"
          disabled={isUploading}
          onClick={onRetake}
          aria-label="Đóng xem trước và quay chụp lại"
          className="rounded-full bg-white/10 p-2 hover:bg-white/20 disabled:opacity-40"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      {/* Media Viewport */}
      <div className="relative flex flex-1 items-center justify-center overflow-hidden bg-black p-4">
        {item.kind === "IMAGE" ? (
          /* eslint-disable-next-line @next/next/no-img-element */
          <img
            src={item.objectUrl}
            alt="Ảnh xem trước"
            className="max-h-full max-w-full rounded-2xl object-contain shadow-2xl"
          />
        ) : (
          <video
            src={item.objectUrl}
            controls
            autoPlay
            playsInline
            loop
            className="max-h-full max-w-full rounded-2xl shadow-2xl"
          />
        )}
      </div>

      {/* Upload Status & Actions Footer */}
      <div className="border-t border-white/10 bg-[#12121C] px-4 py-4 space-y-3 safe-bottom">
        {(isUploading || isReady || isFailed) && uploadProgress && (
          <div className="mx-auto max-w-xl rounded-2xl border border-white/10 bg-[#1B1B29] p-3 space-y-2">
            <div className="flex items-center justify-between text-xs">
              <span
                className={
                  isFailed
                    ? "text-rose-300 font-medium"
                    : isReady
                    ? "text-emerald-300 font-medium flex items-center gap-1.5"
                    : "text-[#22D3EE] font-medium"
                }
              >
                {isReady && <CheckCircle2 className="h-4 w-4" />}
                {uploadProgress.message}
              </span>
              <span className="font-mono text-zinc-400">{uploadProgress.progressPct}%</span>
            </div>
            <div className="h-1.5 w-full overflow-hidden rounded-full bg-white/10">
              <div
                className={`h-full transition-[width] duration-200 ${
                  isFailed ? "bg-rose-500" : isReady ? "bg-emerald-400" : "bg-[#8B5CF6]"
                }`}
                style={{ width: `${uploadProgress.progressPct}%` }}
              />
            </div>
          </div>
        )}

        {localSaveMsg && (
          <p className="text-center text-xs text-[#22D3EE]">{localSaveMsg}</p>
        )}

        <div className="mx-auto flex max-w-2xl flex-wrap items-center justify-center gap-2.5">
          <Button variant="secondary" size="sm" disabled={isUploading} onClick={onRetake}>
            <RotateCcw className="h-4 w-4" /> Chụp / Quay lại
          </Button>

          <Button variant="secondary" size="sm" disabled={isUploading} onClick={onDownload}>
            <Download className="h-4 w-4" /> Tải xuống
          </Button>

          <Button
            variant="secondary"
            size="sm"
            disabled={isUploading || savedLocally}
            onClick={onSaveDraft}
          >
            <Save className="h-4 w-4" /> {savedLocally ? "Đã lưu nháp" : "Lưu tạm"}
          </Button>

          <Button variant="ghost" size="sm" disabled={isUploading} onClick={onDelete}>
            <Trash2 className="h-4 w-4 text-rose-400" /> Xóa
          </Button>

          {isUploading ? (
            <Button variant="danger" size="sm" onClick={onCancelUpload}>
              Hủy tải lên
            </Button>
          ) : isReady ? (
            <>
              {onOpenInVideoEditor && item.kind === "VIDEO" && (
                <Button variant="secondary" size="sm" onClick={onOpenInVideoEditor}>
                  <Clapperboard className="h-4 w-4 text-[#22D3EE]" /> Mở Video Editor
                </Button>
              )}
              <Button size="sm" onClick={onContinueToCreate}>
                Đăng bài trên Create Post <ArrowRight className="h-4 w-4" />
              </Button>
            </>
          ) : (
            <Button size="sm" onClick={onConfirmUpload}>
              <UploadCloud className="h-4 w-4" />
              {isFailed ? "Thử tải lại" : "Xác nhận & Tải lên Media"}
            </Button>
          )}
        </div>
      </div>
    </div>
  );
}
