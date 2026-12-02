import { CameraEffectService } from "@/lib/camera/filter-engine";
import type {
  CameraAspectRatio,
  CameraResolutionPreset,
  CapturedMediaItem,
  FilterEffectOverlay,
} from "@/lib/camera/types";

export interface CropRect {
  sx: number;
  sy: number;
  sw: number;
  sh: number;
  outWidth: number;
  outHeight: number;
}

const ASPECT_RATIO_FLOAT: Record<CameraAspectRatio, number> = {
  "9:16": 9 / 16,
  "1:1": 1,
  "4:3": 4 / 3,
  "16:9": 16 / 9,
};

const TARGET_LONG_EDGE: Record<CameraResolutionPreset, number> = {
  low: 640,
  medium: 1280,
  high: 1920,
};

/**
 * Tính toán vùng center-crop từ khung hình camera thực tế để giữ nguyên tỷ lệ khung hình
 * mục tiêu mà không làm méo hay kéo dãn hình ảnh.
 */
export function computeAspectCrop(
  sourceWidth: number,
  sourceHeight: number,
  aspectRatio: CameraAspectRatio,
  resolution: CameraResolutionPreset
): CropRect {
  const safeW = Math.max(1, sourceWidth);
  const safeH = Math.max(1, sourceHeight);
  const targetRatio = ASPECT_RATIO_FLOAT[aspectRatio];
  const srcRatio = safeW / safeH;

  let sx = 0;
  let sy = 0;
  let sw = safeW;
  let sh = safeH;

  if (srcRatio > targetRatio) {
    // Nguồn rộng hơn khung mục tiêu -> cắt cân hai bên
    sw = Math.round(safeH * targetRatio);
    sx = Math.round((safeW - sw) / 2);
  } else if (srcRatio < targetRatio) {
    // Nguồn cao hơn khung mục tiêu -> cắt cân trên dưới
    sh = Math.round(safeW / targetRatio);
    sy = Math.round((safeH - sh) / 2);
  }

  const maxEdge = TARGET_LONG_EDGE[resolution];
  let outWidth: number;
  let outHeight: number;
  if (targetRatio >= 1) {
    outWidth = Math.min(maxEdge, Math.max(360, sw));
    outHeight = Math.round(outWidth / targetRatio);
  } else {
    outHeight = Math.min(maxEdge, Math.max(360, sh));
    outWidth = Math.round(outHeight * targetRatio);
  }
  // Đảm bảo kích thước chẵn để tương thích encoder H.264/VP9/WebP
  outWidth = outWidth % 2 === 0 ? outWidth : outWidth - 1;
  outHeight = outHeight % 2 === 0 ? outHeight : outHeight - 1;

  return { sx, sy, sw, sh, outWidth, outHeight };
}

export function renderFrameToCanvas(params: {
  video: HTMLVideoElement;
  canvas: HTMLCanvasElement;
  aspectRatio: CameraAspectRatio;
  resolution: CameraResolutionPreset;
  cssFilter: string;
  overlay: FilterEffectOverlay;
  mirror: boolean;
}): CropRect {
  const { video, canvas, aspectRatio, resolution, cssFilter, overlay, mirror } = params;
  const crop = computeAspectCrop(video.videoWidth, video.videoHeight, aspectRatio, resolution);
  if (canvas.width !== crop.outWidth) canvas.width = crop.outWidth;
  if (canvas.height !== crop.outHeight) canvas.height = crop.outHeight;

  const ctx = canvas.getContext("2d");
  if (!ctx) return crop;

  ctx.save();
  ctx.filter = cssFilter || "none";
  if (mirror) {
    ctx.translate(crop.outWidth, 0);
    ctx.scale(-1, 1);
  }
  ctx.drawImage(video, crop.sx, crop.sy, crop.sw, crop.sh, 0, 0, crop.outWidth, crop.outHeight);
  ctx.restore();

  CameraEffectService.applyCanvasOverlays(ctx, crop.outWidth, crop.outHeight, overlay, video);
  return crop;
}

function canvasToBlobWithFallback(
  canvas: HTMLCanvasElement,
  preferredFormat: "image/webp" | "image/jpeg",
  quality: number
): Promise<{ blob: Blob; mimeType: "image/webp" | "image/jpeg" }> {
  return new Promise((resolve, reject) => {
    canvas.toBlob(
      (blob) => {
        if (blob && blob.size > 0) {
          const actualMime =
            blob.type === "image/jpeg" || blob.type === "image/webp" ? blob.type : preferredFormat;
          resolve({ blob, mimeType: actualMime });
          return;
        }
        if (preferredFormat === "image/webp") {
          canvas.toBlob(
            (jpgBlob) => {
              if (jpgBlob && jpgBlob.size > 0) {
                resolve({ blob: jpgBlob, mimeType: "image/jpeg" });
              } else {
                reject(new Error("Không thể tạo tệp ảnh từ canvas."));
              }
            },
            "image/jpeg",
            quality
          );
          return;
        }
        reject(new Error("Không thể tạo tệp ảnh từ canvas."));
      },
      preferredFormat,
      quality
    );
  });
}

export const CameraCaptureService = {
  async capturePhoto(params: {
    video: HTMLVideoElement;
    aspectRatio: CameraAspectRatio;
    resolution: CameraResolutionPreset;
    cssFilter: string;
    overlay: FilterEffectOverlay;
    mirrorOutput: boolean;
    preferredFormat: "image/webp" | "image/jpeg";
    quality: number;
    filterId: string;
    filterIntensity: number;
  }): Promise<CapturedMediaItem> {
    if (params.video.readyState < 2 || params.video.videoWidth === 0) {
      throw new Error("Luồng camera chưa sẵn sàng khung hình để chụp.");
    }

    const captureCanvas = document.createElement("canvas");
    const crop = renderFrameToCanvas({
      video: params.video,
      canvas: captureCanvas,
      aspectRatio: params.aspectRatio,
      resolution: params.resolution,
      cssFilter: params.cssFilter,
      overlay: params.overlay,
      mirror: params.mirrorOutput,
    });

    const { blob, mimeType } = await canvasToBlobWithFallback(
      captureCanvas,
      params.preferredFormat,
      params.quality
    );
    const ext = mimeType === "image/webp" ? "webp" : "jpg";
    const id = `photo_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`;

    return {
      id,
      kind: "IMAGE",
      blob,
      objectUrl: URL.createObjectURL(blob),
      mimeType,
      filename: `vyro_camera_${Date.now()}.${ext}`,
      sizeBytes: blob.size,
      width: crop.outWidth,
      height: crop.outHeight,
      aspectRatio: params.aspectRatio,
      filterId: params.filterId,
      filterIntensity: params.filterIntensity,
      createdAt: Date.now(),
    };
  },
};
