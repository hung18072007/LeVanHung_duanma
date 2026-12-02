"use client";

import { Upload } from "lucide-react";

import type { PublicMediaLimits } from "@/lib/api-client";
import { validateSelectedFile } from "@/lib/media-validation";

export interface MediaPickerProps {
  postType: "VIDEO" | "IMAGE" | "MIXED";
  limits: PublicMediaLimits | null;
  currentCount: number;
  disabled?: boolean;
  onSelectFiles: (files: { file: File; kind: "VIDEO" | "IMAGE" }[]) => void;
  onValidationError: (msg: string) => void;
}

export function MediaPicker({
  postType,
  limits,
  currentCount,
  disabled = false,
  onSelectFiles,
  onValidationError,
}: MediaPickerProps) {
  const maxFiles = postType === "VIDEO" ? 1 : (limits?.image_max_per_post ?? 10);

  const handleChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const rawFiles = Array.from(e.target.files ?? []);
    e.target.value = "";
    if (rawFiles.length === 0) return;

    const remainingSlots = postType === "VIDEO" ? 1 : Math.max(0, maxFiles - currentCount);
    if (remainingSlots <= 0) {
      onValidationError(`Đã đạt tối đa ${maxFiles} tệp media cho bài viết.`);
      return;
    }

    const accepted: { file: File; kind: "VIDEO" | "IMAGE" }[] = [];
    for (const file of rawFiles.slice(0, remainingSlots)) {
      const check = validateSelectedFile(file, postType, limits);
      if (!check.valid) {
        onValidationError(check.error || "Tệp không hợp lệ.");
        continue;
      }
      accepted.push({ file, kind: check.mediaKind });
    }
    if (accepted.length > 0) {
      onSelectFiles(accepted);
    }
  };

  return (
    <label
      className={`flex flex-col items-center justify-center rounded-2xl border-2 border-dashed vyro-border p-7 text-center transition-colors ${
        disabled ? "opacity-50 cursor-not-allowed" : "cursor-pointer hover:border-brand-indigo/60"
      }`}
    >
      <Upload className="h-8 w-8 text-brand-pulse" />
      <span className="mt-3 text-sm font-medium">
        {postType === "VIDEO"
          ? "Chọn Video (MP4, MOV, WebM)"
          : postType === "MIXED"
          ? "Chọn Ảnh & Video kết hợp (Tối đa 10)"
          : `Chọn 1–${maxFiles} Ảnh (JPG, PNG, WEBP)`}
      </span>
      <span className="mt-1 font-mono text-xs text-ink-secondary">
        {postType === "VIDEO"
          ? `Tối đa ${limits?.video_max_size_mb ?? 250}MB · ${limits?.video_max_duration_sec ?? 180}s · ${limits?.video_max_height ?? 1080}p`
          : `Tối đa ${limits?.image_max_size_mb ?? 20}MB/ảnh · Còn ${Math.max(0, maxFiles - currentCount)}/${maxFiles} slot`}
      </span>
      <input
        type="file"
        disabled={disabled}
        accept={
          postType === "VIDEO"
            ? "video/mp4,video/quicktime,video/webm"
            : postType === "MIXED"
            ? "image/jpeg,image/png,image/webp,video/mp4,video/quicktime,video/webm"
            : "image/jpeg,image/png,image/webp"
        }
        multiple={postType === "IMAGE" || postType === "MIXED"}
        onChange={handleChange}
        className="hidden"
      />
    </label>
  );
}
