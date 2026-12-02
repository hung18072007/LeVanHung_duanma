"use client";

import { Pause, Play, Square } from "lucide-react";

import type { CameraMode } from "@/lib/camera/types";

export interface CaptureButtonProps {
  mode: CameraMode;
  recording: boolean;
  paused: boolean;
  pauseSupported: boolean;
  disabled?: boolean;
  onCaptureOrToggleRecord: () => void;
  onTogglePause?: () => void;
}

export function CaptureButton({
  mode,
  recording,
  paused,
  pauseSupported,
  disabled = false,
  onCaptureOrToggleRecord,
  onTogglePause,
}: CaptureButtonProps) {
  const isPhoto = mode === "PHOTO";

  return (
    <div className="flex items-center gap-3">
      {recording && pauseSupported && onTogglePause && (
        <button
          type="button"
          onClick={onTogglePause}
          aria-label={paused ? "Tiếp tục quay" : "Tạm dừng quay"}
          className="flex h-11 w-11 items-center justify-center rounded-full border border-white/20 bg-black/70 text-white backdrop-blur-md hover:bg-white/15"
        >
          {paused ? <Play className="h-4 w-4 fill-current" /> : <Pause className="h-4 w-4" />}
        </button>
      )}

      <button
        type="button"
        disabled={disabled}
        onClick={onCaptureOrToggleRecord}
        aria-label={
          isPhoto
            ? "Chụp ảnh"
            : recording
            ? "Dừng quay video"
            : mode === "QUICK"
            ? "Chụp & Quay nhanh"
            : "Bắt đầu quay video"
        }
        className={`relative flex h-16 w-16 items-center justify-center rounded-full border-4 transition-transform active:scale-95 disabled:opacity-40 ${
          recording
            ? "border-rose-400 bg-rose-500/20"
            : isPhoto
            ? "border-white bg-white/15 hover:bg-white/25"
            : mode === "QUICK"
            ? "border-[#22D3EE] bg-[#22D3EE]/20 hover:bg-[#22D3EE]/30"
            : "border-[#8B5CF6] bg-[#8B5CF6]/20 hover:bg-[#8B5CF6]/30"
        }`}
      >
        {recording ? (
          <Square className="h-6 w-6 fill-rose-500 text-rose-500" />
        ) : (
          <span
            className={`h-11 w-11 rounded-full ${
              isPhoto
                ? "bg-white"
                : mode === "QUICK"
                ? "bg-gradient-to-tr from-[#8B5CF6] to-[#22D3EE]"
                : "bg-rose-500"
            }`}
          />
        )}
      </button>
    </div>
  );
}
