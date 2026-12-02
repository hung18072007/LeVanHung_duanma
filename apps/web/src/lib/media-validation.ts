import type { PublicMediaLimits } from "@/lib/api-client";

export function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return "0 B";
  const units = ["B", "KB", "MB", "GB"];
  let idx = 0;
  let val = bytes;
  while (val >= 1024 && idx < units.length - 1) {
    val /= 1024;
    idx += 1;
  }
  return `${val >= 10 || idx === 0 ? Math.round(val) : val.toFixed(1)} ${units[idx]}`;
}

export function formatDurationMs(ms: number | null | undefined): string | null {
  if (!ms || ms <= 0) return null;
  const totalSec = Math.round(ms / 1000);
  const mins = Math.floor(totalSec / 60);
  const secs = totalSec % 60;
  return `${mins}:${secs.toString().padStart(2, "0")}`;
}

export interface FileValidationResult {
  valid: boolean;
  mediaKind: "VIDEO" | "IMAGE";
  error?: string;
}

export function validateSelectedFile(
  file: { name: string; type: string; size: number },
  postType: "VIDEO" | "IMAGE" | "MIXED",
  limits: PublicMediaLimits | null
): FileValidationResult {
  const isVideoMime = file.type.startsWith("video/") || /\.(mp4|mov|webm)$/i.test(file.name);
  const mediaKind: "VIDEO" | "IMAGE" = postType === "VIDEO" ? "VIDEO" : isVideoMime ? "VIDEO" : "IMAGE";

  if (file.size <= 0) {
    return { valid: false, mediaKind, error: `Tệp ${file.name} bị rỗng (0 bytes).` };
  }

  const allowedVideo = limits?.allowed_video_mimes ?? ["video/mp4", "video/quicktime", "video/webm"];
  const allowedImage = limits?.allowed_image_mimes ?? ["image/jpeg", "image/png", "image/webp"];
  const videoMaxBytes = (limits?.video_max_size_mb ?? 250) * 1024 * 1024;
  const imageMaxBytes = (limits?.image_max_size_mb ?? 20) * 1024 * 1024;

  if (mediaKind === "VIDEO") {
    if (postType === "IMAGE") {
      return { valid: false, mediaKind, error: `${file.name}: chế độ Hình ảnh không nhận tệp video.` };
    }
    if (file.type && !allowedVideo.includes(file.type)) {
      return {
        valid: false,
        mediaKind,
        error: `${file.name}: chỉ hỗ trợ video MP4, MOV hoặc WebM.`,
      };
    }
    if (file.size > videoMaxBytes) {
      return {
        valid: false,
        mediaKind,
        error: `${file.name} (${formatBytes(file.size)}) vượt quá giới hạn ${limits?.video_max_size_mb ?? 250}MB.`,
      };
    }
  } else {
    if (postType === "VIDEO") {
      return { valid: false, mediaKind, error: `${file.name}: chế độ Video không nhận tệp ảnh.` };
    }
    if (file.type && !allowedImage.includes(file.type)) {
      return {
        valid: false,
        mediaKind,
        error: `${file.name}: chỉ hỗ trợ ảnh JPG, PNG hoặc WEBP.`,
      };
    }
    if (file.size > imageMaxBytes) {
      return {
        valid: false,
        mediaKind,
        error: `${file.name} (${formatBytes(file.size)}) vượt quá giới hạn ${limits?.image_max_size_mb ?? 20}MB.`,
      };
    }
  }

  return { valid: true, mediaKind };
}
