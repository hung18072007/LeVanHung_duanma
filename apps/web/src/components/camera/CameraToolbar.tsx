"use client";

import { ArrowLeft, Grid3X3, Settings, Timer, Zap, ZapOff } from "lucide-react";
import Link from "next/link";

import type { CameraAspectRatio } from "@/lib/camera/types";

const ASPECT_OPTIONS: CameraAspectRatio[] = ["9:16", "1:1", "4:3", "16:9"];
const TIMER_OPTIONS: (0 | 3 | 5 | 10)[] = [0, 3, 5, 10];

export interface CameraToolbarProps {
  torchSupported: boolean;
  flashOn: boolean;
  onToggleFlash: () => void;
  countdownSec: 0 | 3 | 5 | 10;
  onCycleCountdown: (next: 0 | 3 | 5 | 10) => void;
  aspectRatio: CameraAspectRatio;
  onCycleAspect: (next: CameraAspectRatio) => void;
  gridEnabled: boolean;
  onToggleGrid: () => void;
  onOpenSettings: () => void;
  disabled?: boolean;
  audioNotice?: string | null;
}

export function CameraToolbar({
  torchSupported,
  flashOn,
  onToggleFlash,
  countdownSec,
  onCycleCountdown,
  aspectRatio,
  onCycleAspect,
  gridEnabled,
  onToggleGrid,
  onOpenSettings,
  disabled = false,
  audioNotice,
}: CameraToolbarProps) {
  const nextTimer =
    TIMER_OPTIONS[(TIMER_OPTIONS.indexOf(countdownSec) + 1) % TIMER_OPTIONS.length];
  const nextAspect =
    ASPECT_OPTIONS[(ASPECT_OPTIONS.indexOf(aspectRatio) + 1) % ASPECT_OPTIONS.length];

  return (
    <header className="fixed inset-x-0 top-0 z-30 bg-gradient-to-b from-black/80 via-black/40 to-transparent px-3 pt-3 pb-6 sm:px-5">
      <div className="mx-auto flex max-w-5xl items-center justify-between gap-2">
        <div className="flex items-center gap-2.5">
          <Link
            href="/create"
            aria-label="Quay lại Create Post"
            className="flex h-10 w-10 items-center justify-center rounded-full border border-white/15 bg-black/50 text-white backdrop-blur-md hover:bg-white/10"
          >
            <ArrowLeft className="h-5 w-5" />
          </Link>
          <div className="hidden sm:block">
            <p className="font-display text-sm font-semibold tracking-wide text-white">
              VYRO Camera
            </p>
            <p className="text-[11px] text-zinc-400">Studio Capture</p>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-end gap-1.5 sm:gap-2">
          {torchSupported && (
            <button
              type="button"
              disabled={disabled}
              onClick={onToggleFlash}
              aria-label={flashOn ? "Tắt đèn Flash" : "Bật đèn Flash"}
              className={`inline-flex h-9 items-center gap-1 rounded-full border px-3 text-xs font-medium transition-colors ${
                flashOn
                  ? "border-[#22D3EE] bg-[#22D3EE] text-black"
                  : "border-white/15 bg-black/50 text-white hover:bg-white/10"
              }`}
            >
              {flashOn ? <Zap className="h-3.5 w-3.5" /> : <ZapOff className="h-3.5 w-3.5" />}
              <span className="hidden sm:inline">Flash</span>
            </button>
          )}

          <button
            type="button"
            disabled={disabled}
            onClick={() => onCycleCountdown(nextTimer)}
            aria-label="Hẹn giờ chụp quay"
            className={`inline-flex h-9 items-center gap-1 rounded-full border px-3 font-mono text-xs transition-colors ${
              countdownSec > 0
                ? "border-[#8B5CF6] bg-[#8B5CF6]/90 text-white"
                : "border-white/15 bg-black/50 text-white hover:bg-white/10"
            }`}
          >
            <Timer className="h-3.5 w-3.5" />
            {countdownSec === 0 ? "Off" : `${countdownSec}s`}
          </button>

          <button
            type="button"
            disabled={disabled}
            onClick={() => onCycleAspect(nextAspect)}
            aria-label="Đổi tỷ lệ khung hình"
            className="inline-flex h-9 items-center rounded-full border border-white/15 bg-black/50 px-3 font-mono text-xs text-white hover:bg-white/10 disabled:opacity-50"
          >
            {aspectRatio}
          </button>

          <button
            type="button"
            onClick={onToggleGrid}
            aria-label="Bật tắt lưới bố cục 3x3"
            className={`flex h-9 w-9 items-center justify-center rounded-full border transition-colors ${
              gridEnabled
                ? "border-[#8B5CF6] bg-[#8B5CF6] text-white"
                : "border-white/15 bg-black/50 text-white hover:bg-white/10"
            }`}
          >
            <Grid3X3 className="h-4 w-4" />
          </button>

          <button
            type="button"
            onClick={onOpenSettings}
            aria-label="Mở cài đặt Camera"
            className="flex h-9 w-9 items-center justify-center rounded-full border border-white/15 bg-black/50 text-white hover:bg-white/10"
          >
            <Settings className="h-4 w-4" />
          </button>
        </div>
      </div>

      {audioNotice && (
        <div className="mx-auto mt-2 max-w-md rounded-full border border-amber-400/30 bg-amber-500/15 px-3 py-1 text-center text-[11px] text-amber-200 backdrop-blur-md">
          {audioNotice}
        </div>
      )}
    </header>
  );
}
