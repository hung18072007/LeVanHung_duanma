"use client";

import { AlertTriangle, ArrowRight, CheckCircle2, Download, Loader2, XCircle } from "lucide-react";

import { Button } from "@/components/ui/Button";
import type { VideoExportOut } from "@/types/video-editor";

export interface ExportProgressProps {
  exportJob: VideoExportOut | null;
  browserProgress: { pct: number; text: string; blobUrl?: string; filename?: string; mediaId?: string } | null;
  onCancelServerExport: () => void;
  onDownloadServerExport: () => void;
  onPublishToCreate: (mediaId: string, filename: string, previewUrl?: string | null) => void;
}

export function ExportProgress({
  exportJob,
  browserProgress,
  onCancelServerExport,
  onDownloadServerExport,
  onPublishToCreate,
}: ExportProgressProps) {
  if (!exportJob && !browserProgress) return null;

  if (exportJob) {
    const isRunning = ["QUEUED", "VALIDATING", "PROCESSING", "UPLOADING"].includes(exportJob.status);
    const isDone = exportJob.status === "COMPLETED";
    const isError = exportJob.status === "FAILED" || exportJob.status === "CANCELED";

    return (
      <div className="rounded-2xl border border-white/10 bg-[#1B1B29] p-4 space-y-3 text-xs">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2 font-medium">
            {isRunning && <Loader2 className="h-4 w-4 animate-spin text-[#22D3EE]" />}
            {isDone && <CheckCircle2 className="h-4 w-4 text-emerald-400" />}
            {exportJob.status === "FAILED" && <AlertTriangle className="h-4 w-4 text-rose-400" />}
            {exportJob.status === "CANCELED" && <XCircle className="h-4 w-4 text-zinc-400" />}
            <span>
              Server Export: {exportJob.status} ({exportJob.resolution} · {exportJob.fps} FPS)
            </span>
          </div>
          <span className="font-mono text-[#22D3EE]">{exportJob.progress}%</span>
        </div>

        <div className="h-2 w-full overflow-hidden rounded-full bg-white/10">
          <div
            className={`h-full transition-[width] duration-200 ${
              isError ? "bg-rose-500" : isDone ? "bg-emerald-400" : "bg-[#8B5CF6]"
            }`}
            style={{ width: `${exportJob.progress}%` }}
          />
        </div>

        {exportJob.error_message && (
          <p className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-2.5 text-[11px] text-rose-200">
            {exportJob.error_message}
          </p>
        )}

        <div className="flex flex-wrap gap-2">
          {isRunning && (
            <Button size="sm" variant="danger" onClick={onCancelServerExport}>
              Hủy tác vụ
            </Button>
          )}
          {isDone && (
            <>
              <Button size="sm" variant="secondary" onClick={onDownloadServerExport}>
                <Download className="h-3.5 w-3.5" /> Tải MP4
              </Button>
              {exportJob.output_media_id && (
                <Button
                  size="sm"
                  onClick={() =>
                    onPublishToCreate(
                      exportJob.output_media_id!,
                      exportJob.filename,
                      exportJob.thumbnail_url
                    )
                  }
                >
                  Đăng bài lên VYRO <ArrowRight className="h-3.5 w-3.5" />
                </Button>
              )}
            </>
          )}
        </div>
      </div>
    );
  }

  if (browserProgress) {
    return (
      <div className="rounded-2xl border border-[#22D3EE]/30 bg-[#1B1B29] p-4 space-y-3 text-xs">
        <div className="flex items-center justify-between">
          <span className="font-medium text-[#22D3EE]">{browserProgress.text}</span>
          <span className="font-mono">{browserProgress.pct}%</span>
        </div>
        <div className="h-2 w-full overflow-hidden rounded-full bg-white/10">
          <div
            className="h-full bg-[#22D3EE] transition-[width] duration-200"
            style={{ width: `${browserProgress.pct}%` }}
          />
        </div>
        {browserProgress.blobUrl && (
          <div className="flex flex-wrap gap-2">
            <a
              href={browserProgress.blobUrl}
              download={browserProgress.filename || "vyro_browser_export.webm"}
              className="inline-flex items-center gap-1.5 rounded-xl border border-white/15 bg-white/10 px-3 py-1.5 font-medium hover:bg-white/20"
            >
              <Download className="h-3.5 w-3.5" /> Tải tệp từ trình duyệt
            </a>
            {browserProgress.mediaId && (
              <Button
                size="sm"
                onClick={() =>
                  onPublishToCreate(
                    browserProgress.mediaId!,
                    browserProgress.filename || "vyro_browser_export.webm",
                    browserProgress.blobUrl
                  )
                }
              >
                Đăng bài lên VYRO <ArrowRight className="h-3.5 w-3.5" />
              </Button>
            )}
          </div>
        )}
      </div>
    );
  }

  return null;
}
