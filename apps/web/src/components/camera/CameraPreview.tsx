"use client";

import { AlertCircle, Camera, FolderUp, Loader2, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { Button } from "@/components/ui/Button";
import type {
  CameraAspectRatio,
  CameraErrorInfo,
  CameraState,
} from "@/lib/camera/types";

export interface CameraPreviewProps {
  videoRef: React.RefObject<HTMLVideoElement | null>;
  canvasRef: React.RefObject<HTMLCanvasElement | null>;
  cameraState: CameraState;
  aspectRatio: CameraAspectRatio;
  gridEnabled: boolean;
  countdown: number | null;
  screenFlash: boolean;
  errorInfo: CameraErrorInfo | null;
  onRequestStartCamera: () => void;
}

const ASPECT_BOX_CLASS: Record<CameraAspectRatio, string> = {
  "9:16": "aspect-[9/16] max-h-[calc(100dvh-160px)]",
  "1:1": "aspect-square max-h-[calc(100dvh-180px)]",
  "4:3": "aspect-[4/3] max-h-[calc(100dvh-180px)]",
  "16:9": "aspect-video max-h-[calc(100dvh-180px)] w-full max-w-4xl",
};

export function CameraPreview({
  videoRef,
  canvasRef,
  cameraState,
  aspectRatio,
  gridEnabled,
  countdown,
  screenFlash,
  errorInfo,
  onRequestStartCamera,
}: CameraPreviewProps) {
  const [focusPoint, setFocusPoint] = useState<{ x: number; y: number } | null>(null);

  const handleTapFocus = (e: React.MouseEvent<HTMLDivElement>) => {
    if (cameraState !== "READY") return;
    const rect = e.currentTarget.getBoundingClientRect();
    setFocusPoint({ x: e.clientX - rect.left, y: e.clientY - rect.top });
    setTimeout(() => setFocusPoint(null), 900);
  };

  const isStreamActive =
    cameraState === "READY" ||
    cameraState === "COUNTDOWN" ||
    cameraState === "RECORDING" ||
    cameraState === "PAUSED" ||
    cameraState === "PROCESSING" ||
    cameraState === "CAPTURED";

  return (
    <div className="relative flex flex-1 items-center justify-center overflow-hidden bg-[#09090F] px-2">
      {screenFlash && (
        <div className="pointer-events-none fixed inset-0 z-40 bg-white/85" />
      )}

      {/* Thẻ video ẩn làm nguồn stream thật */}
      <video ref={videoRef} playsInline muted className="hidden" />

      {/* Khung Canvas realtime với tỷ lệ khung hình chuẩn */}
      <div
        onClick={handleTapFocus}
        className={`relative flex items-center justify-center overflow-hidden rounded-3xl border border-white/10 bg-[#12121C] shadow-2xl ${
          ASPECT_BOX_CLASS[aspectRatio]
        } ${isStreamActive ? "w-auto" : "w-full max-w-md min-h-[420px]"}`}
      >
        <canvas
          ref={canvasRef}
          className={`h-full w-full object-contain ${isStreamActive ? "block" : "hidden"}`}
        />

        {/* Lưới 3x3 */}
        {isStreamActive && gridEnabled && (
          <div className="pointer-events-none absolute inset-0 grid grid-cols-3 grid-rows-3 opacity-25">
            {Array.from({ length: 9 }).map((_, idx) => (
              <div key={idx} className="border border-white/35" />
            ))}
          </div>
        )}

        {/* Tap Focus Indicator */}
        {focusPoint && (
          <div
            className="pointer-events-none absolute h-14 w-14 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-[#22D3EE]"
            style={{ left: focusPoint.x, top: focusPoint.y }}
          />
        )}

        {/* Countdown Overlay */}
        {countdown !== null && (
          <div className="absolute inset-0 z-20 flex items-center justify-center bg-black/45">
            <span className="font-display text-7xl font-bold text-[#22D3EE] drop-shadow">
              {countdown}
            </span>
          </div>
        )}

        {/* Explicit Permission State: Không tự động mở camera trước khi user bấm */}
        {cameraState === "IDLE_PERMISSION" && (
          <div className="flex flex-col items-center justify-center p-6 text-center space-y-4">
            <div className="flex h-16 w-16 items-center justify-center rounded-2xl border border-[#8B5CF6]/40 bg-[#8B5CF6]/15 text-[#8B5CF6]">
              <Camera className="h-8 w-8" />
            </div>
            <div className="space-y-1.5">
              <h1 className="font-display text-xl font-bold text-white">VYRO Camera Studio</h1>
              <p className="max-w-xs text-xs leading-relaxed text-zinc-400">
                Camera chỉ bật khi bạn cho phép. Ảnh và video chỉ được tải lên khi bạn xem trước và xác nhận.
              </p>
            </div>
            <div className="flex items-center gap-2 rounded-xl border border-white/10 bg-[#1B1B29] px-3 py-2 text-[11px] text-zinc-300">
              <ShieldCheck className="h-4 w-4 shrink-0 text-[#22D3EE]" />
              <span>Chế độ Ảnh chỉ xin quyền Camera · Chế độ Video mới xin Microphone.</span>
            </div>
            <div className="flex flex-wrap items-center justify-center gap-2 pt-1">
              <Button onClick={onRequestStartCamera}>
                <Camera className="h-4 w-4" /> Mở Camera ngay
              </Button>
              <Link href="/create">
                <Button variant="secondary">
                  <FolderUp className="h-4 w-4" /> Chọn file từ máy
                </Button>
              </Link>
            </div>
          </div>
        )}

        {/* Loading / Initializing State */}
        {cameraState === "INITIALIZING" && (
          <div className="flex flex-col items-center gap-3 p-6 text-center">
            <Loader2 className="h-9 w-9 animate-spin text-[#22D3EE]" />
            <p className="text-sm font-medium text-white">Đang khởi động cảm biến camera...</p>
            <p className="text-xs text-zinc-400">Vui lòng chấp nhận hộp thoại quyền trên trình duyệt nếu được hỏi.</p>
          </div>
        )}

        {/* Error / No Camera / Unsupported Browser Fallback */}
        {(cameraState === "ERROR" ||
          cameraState === "NO_CAMERA" ||
          cameraState === "UNSUPPORTED") &&
          errorInfo && (
            <div className="flex max-w-sm flex-col items-center p-6 text-center space-y-4">
              <div className="flex h-14 w-14 items-center justify-center rounded-2xl border border-rose-500/30 bg-rose-500/15 text-rose-400">
                <AlertCircle className="h-7 w-7" />
              </div>
              <div className="space-y-1.5">
                <h2 className="font-display text-base font-bold text-white">{errorInfo.title}</h2>
                <p className="text-xs leading-relaxed text-zinc-300">{errorInfo.message}</p>
              </div>
              <div className="flex flex-wrap justify-center gap-2.5">
                {errorInfo.recoverable && (
                  <Button onClick={onRequestStartCamera}>Thử lại</Button>
                )}
                <Link href="/create">
                  <Button variant="secondary">
                    <FolderUp className="h-4 w-4" /> Tải tệp có sẵn ở Create Post
                  </Button>
                </Link>
              </div>
            </div>
          )}
      </div>
    </div>
  );
}
