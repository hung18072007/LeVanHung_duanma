import { selectSupportedRecordingMime } from "@/lib/camera/recording-service";
import { buildClipCssFilter, resolveActiveOverlaysAt } from "@/lib/video-editor/preview-engine";
import { calculateTimelineDurationMs } from "@/lib/video-editor/timeline-engine";
import type { TimelineState } from "@/types/video-editor";

export interface BrowserExportResult {
  blob: Blob;
  mimeType: string;
  extension: "mp4" | "webm";
  durationMs: number;
}

/**
 * Fallback export thử nghiệm ngay trên trình duyệt bằng Canvas 2D + MediaRecorder
 * khi môi trường local chưa cài đặt FFmpeg Worker. Tách biệt hoàn toàn khỏi Server MP4 Export.
 */
export async function exportTimelineInBrowser(params: {
  timeline: TimelineState;
  width: number;
  height: number;
  onProgress: (pct: number, statusText: string) => void;
  abortSignal?: AbortSignal;
}): Promise<BrowserExportResult> {
  const { timeline, width, height, onProgress, abortSignal } = params;
  if (typeof MediaRecorder === "undefined") {
    throw new Error("Trình duyệt không hỗ trợ MediaRecorder để xuất video thử nghiệm.");
  }
  if (timeline.videoClips.length === 0) {
    throw new Error("Timeline chưa có clip video hoặc ảnh nào.");
  }

  const mimeType = selectSupportedRecordingMime();
  if (mimeType === null) {
    throw new Error("Không tìm thấy codec MediaRecorder phù hợp trên trình duyệt.");
  }

  const canvas = document.createElement("canvas");
  canvas.width = Math.min(1080, Math.max(360, width));
  canvas.height = Math.min(1920, Math.max(360, height));
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("Không khởi tạo được Canvas 2D.");

  const stream = canvas.captureStream(30);
  const chunks: Blob[] = [];
  const recorder = mimeType
    ? new MediaRecorder(stream, { mimeType, videoBitsPerSecond: 3_000_000 })
    : new MediaRecorder(stream);

  recorder.ondataavailable = (ev) => {
    if (ev.data && ev.data.size > 0) chunks.push(ev.data);
  };

  const stopPromise = new Promise<Blob>((resolve) => {
    recorder.onstop = () => {
      const finalMime = (recorder.mimeType || mimeType || "video/webm").split(";")[0];
      resolve(new Blob(chunks, { type: finalMime }));
    };
  });

  recorder.start(500);
  const totalDuration = Math.max(500, calculateTimelineDurationMs(timeline));
  const hiddenVideo = document.createElement("video");
  hiddenVideo.playsInline = true;
  hiddenVideo.muted = true;
  hiddenVideo.crossOrigin = "anonymous";

  const hiddenImage = new Image();
  hiddenImage.crossOrigin = "anonymous";

  try {
    let processedMs = 0;
    for (const clip of timeline.videoClips) {
      if (abortSignal?.aborted) throw new Error("EXPORT_CANCELLED");

      if (clip.kind === "IMAGE") {
        await new Promise<void>((res, rej) => {
          hiddenImage.onload = () => res();
          hiddenImage.onerror = () => rej(new Error(`Không tải được ảnh ${clip.title}`));
          hiddenImage.src = clip.previewUrl;
        });

        const startPerf = performance.now();
        await new Promise<void>((res) => {
          const tick = () => {
            if (abortSignal?.aborted) {
              res();
              return;
            }
            const elapsed = performance.now() - startPerf;
            const globalMs = clip.timelineStartMs + elapsed;
            ctx.fillStyle = "#000000";
            ctx.fillRect(0, 0, canvas.width, canvas.height);
            ctx.save();
            ctx.filter = buildClipCssFilter(
              clip.filterPreset,
              clip.filterIntensity,
              clip.color,
              clip.effects
            );
            ctx.globalAlpha = clip.transform.opacity;
            ctx.drawImage(hiddenImage, 0, 0, canvas.width, canvas.height);
            ctx.restore();
            drawOverlaysOnCanvas(ctx, canvas.width, canvas.height, timeline, globalMs);

            onProgress(
              Math.min(92, Math.round(((processedMs + elapsed) / totalDuration) * 92)),
              `Đang render ảnh ${clip.title}...`
            );
            if (elapsed >= clip.timelineDurationMs) {
              res();
              return;
            }
            requestAnimationFrame(tick);
          };
          requestAnimationFrame(tick);
        });
      } else {
        await new Promise<void>((res, rej) => {
          hiddenVideo.onloadeddata = () => res();
          hiddenVideo.onerror = () => rej(new Error(`Không tải được video ${clip.title}`));
          hiddenVideo.src = clip.previewUrl;
        });
        hiddenVideo.playbackRate = clip.speed;
        hiddenVideo.currentTime = clip.sourceStartMs / 1000;
        await hiddenVideo.play().catch(() => {});

        const startPerf = performance.now();
        await new Promise<void>((res) => {
          const tick = () => {
            if (abortSignal?.aborted) {
              hiddenVideo.pause();
              res();
              return;
            }
            const elapsed = performance.now() - startPerf;
            const globalMs = clip.timelineStartMs + elapsed;
            ctx.fillStyle = "#000000";
            ctx.fillRect(0, 0, canvas.width, canvas.height);
            ctx.save();
            ctx.filter = buildClipCssFilter(
              clip.filterPreset,
              clip.filterIntensity,
              clip.color,
              clip.effects
            );
            ctx.globalAlpha = clip.transform.opacity;
            ctx.drawImage(hiddenVideo, 0, 0, canvas.width, canvas.height);
            ctx.restore();
            drawOverlaysOnCanvas(ctx, canvas.width, canvas.height, timeline, globalMs);

            onProgress(
              Math.min(92, Math.round(((processedMs + elapsed) / totalDuration) * 92)),
              `Đang render clip ${clip.title}...`
            );
            if (elapsed >= clip.timelineDurationMs || hiddenVideo.ended) {
              hiddenVideo.pause();
              res();
              return;
            }
            requestAnimationFrame(tick);
          };
          requestAnimationFrame(tick);
        });
      }
      processedMs += clip.timelineDurationMs;
    }
  } finally {
    if (recorder.state !== "inactive") recorder.stop();
    stream.getTracks().forEach((t) => t.stop());
  }

  const blob = await stopPromise;
  onProgress(100, "Đã hoàn tất render thử nghiệm trên trình duyệt!");
  const actualMime = blob.type || mimeType || "video/webm";
  return {
    blob,
    mimeType: actualMime,
    extension: actualMime.includes("mp4") ? "mp4" : "webm",
    durationMs: totalDuration,
  };
}

function drawOverlaysOnCanvas(
  ctx: CanvasRenderingContext2D,
  width: number,
  height: number,
  timeline: TimelineState,
  globalMs: number
): void {
  const overlays = resolveActiveOverlaysAt(timeline, globalMs);
  for (const { overlay, opacity, scale } of overlays) {
    ctx.save();
    ctx.globalAlpha = opacity;
    ctx.font = `${overlay.fontWeight} ${Math.round(overlay.fontSize * scale)}px ${overlay.fontFamily}`;
    ctx.textAlign = overlay.textAlign;
    ctx.textBaseline = "middle";
    const px = overlay.x * width;
    const py = overlay.y * height;
    if (overlay.shadow) {
      ctx.shadowColor = "rgba(0,0,0,0.8)";
      ctx.shadowBlur = 8;
    }
    if (overlay.bgColor && overlay.bgColor !== "transparent") {
      const m = ctx.measureText(overlay.content);
      ctx.fillStyle = overlay.bgColor;
      ctx.fillRect(px - m.width / 2 - 12, py - overlay.fontSize * 0.7, m.width + 24, overlay.fontSize * 1.4);
    }
    ctx.fillStyle = overlay.color;
    if (overlay.outline) {
      ctx.lineWidth = 3;
      ctx.strokeStyle = "#09090F";
      ctx.strokeText(overlay.content, px, py);
    }
    ctx.fillText(overlay.content, px, py);
    ctx.restore();
  }
}
