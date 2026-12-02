"use client";

import { AlertCircle, Cpu, Server, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/Button";
import { ExportProgress } from "@/components/video-editor/ExportProgress";
import { exportTimelineInBrowser } from "@/lib/video-editor/browser-export";
import { ASPECT_RATIO_DIMENSIONS } from "@/lib/video-editor/timeline-engine";
import { VideoEditorApi } from "@/services/video-editor/editor-api";
import type {
  AspectRatioPreset,
  TimelineState,
  VideoExportOut,
  VideoProjectOut,
} from "@/types/video-editor";

export interface ExportDialogProps {
  open: boolean;
  project: VideoProjectOut | null;
  timeline: TimelineState;
  onEnsureSaved: () => Promise<VideoProjectOut | null>;
  onClose: () => void;
  onHandoffToCreate: (mediaId: string, filename: string, previewUrl?: string | null) => void;
}

export function ExportDialog({
  open,
  project,
  timeline,
  onEnsureSaved,
  onClose,
  onHandoffToCreate,
}: ExportDialogProps) {
  const [resolution, setResolution] = useState<"720p" | "1080p">("1080p");
  const [fps, setFps] = useState<30 | 60>(30);
  const [quality, setQuality] = useState<"standard" | "high">("high");
  const [aspectRatio, setAspectRatio] = useState<AspectRatioPreset>(
    project?.aspect_ratio ?? "9:16"
  );
  const [filename, setFilename] = useState("vyro_video.mp4");

  const [exportJob, setExportJob] = useState<VideoExportOut | null>(null);
  const [browserProgress, setBrowserProgress] = useState<{
    pct: number;
    text: string;
    blobUrl?: string;
    filename?: string;
    mediaId?: string;
  } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);

  const pollTimerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const browserAbortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    if (project?.aspect_ratio) setAspectRatio(project.aspect_ratio);
  }, [project?.aspect_ratio]);

  useEffect(() => {
    return () => {
      if (pollTimerRef.current) clearInterval(pollTimerRef.current);
      browserAbortRef.current?.abort();
    };
  }, []);

  if (!open) return null;

  const hasNonFadeTransitions = timeline.videoClips.some((c) =>
    ["slide_left", "slide_right", "zoom", "wipe"].includes(c.transitionIn)
  );
  const hasLocalOnlyMedia = timeline.videoClips.some((c) => !c.sourceMediaId);

  const startServerMp4Export = async () => {
    if (!project) return;
    setError(null);
    setBrowserProgress(null);
    setStarting(true);
    try {
      const saved = await onEnsureSaved();
      const targetId = saved?.id || project.id;
      const job = await VideoEditorApi.startServerExport(targetId, {
        resolution,
        fps,
        quality,
        aspect_ratio: aspectRatio,
        filename,
      });
      setExportJob(job);

      if (pollTimerRef.current) clearInterval(pollTimerRef.current);
      pollTimerRef.current = setInterval(() => {
        void VideoEditorApi.getExportStatus(job.id).then((st) => {
          setExportJob(st);
          if (["COMPLETED", "FAILED", "CANCELED"].includes(st.status)) {
            if (pollTimerRef.current) clearInterval(pollTimerRef.current);
            pollTimerRef.current = null;
          }
        });
      }, 1000);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể bắt đầu xuất video trên máy chủ.");
    } finally {
      setStarting(false);
    }
  };

  const startBrowserExperimentalExport = async () => {
    setError(null);
    setExportJob(null);
    browserAbortRef.current = new AbortController();
    const dims =
      aspectRatio === "custom"
        ? { width: 1080, height: 1920 }
        : ASPECT_RATIO_DIMENSIONS[aspectRatio];

    try {
      const out = await exportTimelineInBrowser({
        timeline,
        width: resolution === "720p" ? Math.round(dims.width * (720 / 1080)) : dims.width,
        height: resolution === "720p" ? Math.round(dims.height * (720 / 1080)) : dims.height,
        onProgress: (pct, text) => setBrowserProgress({ pct, text }),
        abortSignal: browserAbortRef.current.signal,
      });
      const localUrl = URL.createObjectURL(out.blob);
      const outName = `${filename.replace(/\.mp4$/i, "")}.${out.extension}`;
      setBrowserProgress({
        pct: 95,
        text: "Đang tải tệp render trình duyệt lên Media Service...",
        blobUrl: localUrl,
        filename: outName,
      });

      const uploaded = await VideoEditorApi.uploadFileToMediaPipeline(
        out.blob,
        outName,
        "VIDEO",
        (pct, st) =>
          setBrowserProgress({
            pct: Math.max(95, pct),
            text: `Media Service: ${st} (${pct}%)`,
            blobUrl: localUrl,
            filename: outName,
          })
      );
      setBrowserProgress({
        pct: 100,
        text: "Đã xuất thử nghiệm trên trình duyệt & tải lên Media Service thành công!",
        blobUrl: localUrl,
        filename: outName,
        mediaId: uploaded.mediaId,
      });
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Không thể xuất video trên trình duyệt hoặc upload thất bại."
      );
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Xuất Video"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm"
    >
      <div className="w-full max-w-lg rounded-3xl border border-white/15 bg-[#12121C] p-5 text-white shadow-2xl space-y-4 max-h-[90dvh] overflow-y-auto">
        <div className="flex items-center justify-between border-b border-white/10 pb-3">
          <div>
            <h2 className="font-display text-base font-bold">Xuất Video (Export Studio)</h2>
            <p className="text-xs text-zinc-400">
              Server MP4 (H.264/AAC via FFmpeg Worker) hoặc Browser Fallback thử nghiệm
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Đóng hộp thoại Export"
            className="rounded-full bg-white/10 p-2 hover:bg-white/20"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {hasNonFadeTransitions && (
          <div className="flex items-start gap-2 rounded-xl border border-amber-500/30 bg-amber-500/10 p-3 text-[11px] text-amber-200">
            <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
            <span>
              Lưu ý: Các chuyển cảnh Slide/Zoom/Wipe hiện hiển thị trên Realtime Preview; Server FFmpeg Render hỗ trợ đầy đủ Fade &amp; Dissolve.
            </span>
          </div>
        )}

        {hasLocalOnlyMedia && (
          <div className="flex items-start gap-2 rounded-xl border border-amber-500/30 bg-amber-500/10 p-3 text-[11px] text-amber-200">
            <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
            <span>
              Một số clip chưa có `sourceMediaId` trên Server Storage. Server MP4 Export chỉ kết xuất các clip đã tải lên Media Service.
            </span>
          </div>
        )}

        <div className="grid grid-cols-2 gap-3 text-xs">
          <label className="space-y-1">
            <span className="text-zinc-400">Độ phân giải</span>
            <select
              value={resolution}
              onChange={(e) => setResolution(e.target.value as "720p" | "1080p")}
              className="w-full rounded-xl border border-white/15 bg-[#1B1B29] px-3 py-2"
            >
              <option value="720p">720p (HD)</option>
              <option value="1080p">1080p (Full HD)</option>
            </select>
          </label>
          <label className="space-y-1">
            <span className="text-zinc-400">Khung hình (FPS)</span>
            <select
              value={fps}
              onChange={(e) => setFps(Number(e.target.value) as 30 | 60)}
              className="w-full rounded-xl border border-white/15 bg-[#1B1B29] px-3 py-2"
            >
              <option value={30}>30 FPS</option>
              <option value={60}>60 FPS</option>
            </select>
          </label>
          <label className="space-y-1">
            <span className="text-zinc-400">Chất lượng</span>
            <select
              value={quality}
              onChange={(e) => setQuality(e.target.value as "standard" | "high")}
              className="w-full rounded-xl border border-white/15 bg-[#1B1B29] px-3 py-2"
            >
              <option value="standard">Tiêu chuẩn (Nhanh)</option>
              <option value="high">Cao (Nét nhất)</option>
            </select>
          </label>
          <label className="space-y-1">
            <span className="text-zinc-400">Tên tệp MP4</span>
            <input
              value={filename}
              onChange={(e) => setFilename(e.target.value)}
              className="w-full rounded-xl border border-white/15 bg-[#1B1B29] px-3 py-2"
            />
          </label>
        </div>

        {error && (
          <p className="rounded-xl border border-rose-500/30 bg-rose-500/15 p-3 text-xs text-rose-200">
            {error}
          </p>
        )}

        <ExportProgress
          exportJob={exportJob}
          browserProgress={browserProgress}
          onCancelServerExport={() => {
            if (exportJob) {
              void VideoEditorApi.cancelExport(exportJob.id).then(setExportJob);
            }
          }}
          onDownloadServerExport={() => {
            if (exportJob) {
              void VideoEditorApi.downloadExportFile(exportJob.id, exportJob.filename).catch((e) =>
                setError(e instanceof Error ? e.message : "Tải xuống thất bại.")
              );
            }
          }}
          onPublishToCreate={onHandoffToCreate}
        />

        <div className="flex flex-col gap-2 border-t border-white/10 pt-3 sm:flex-row">
          <Button
            className="flex-1"
            loading={starting}
            disabled={timeline.videoClips.length === 0}
            onClick={() => void startServerMp4Export()}
          >
            <Server className="h-4 w-4" /> Xuất MP4 trên Server (FFmpeg)
          </Button>
          <Button
            variant="secondary"
            className="flex-1"
            disabled={timeline.videoClips.length === 0}
            onClick={() => void startBrowserExperimentalExport()}
          >
            <Cpu className="h-4 w-4" /> Xuất thử trên trình duyệt
          </Button>
        </div>
      </div>
    </div>
  );
}
