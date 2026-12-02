"use client";

import { Camera, Clapperboard, Sparkles, Zap } from "lucide-react";

import type { CameraMode } from "@/lib/camera/types";

export interface CameraModeSelectorProps {
  mode: CameraMode;
  onChangeMode: (mode: CameraMode) => void;
  disabled?: boolean;
}

const MODES: { id: CameraMode; label: string; Icon: typeof Camera }[] = [
  { id: "PHOTO", label: "Ảnh", Icon: Camera },
  { id: "VIDEO", label: "Video", Icon: Clapperboard },
  { id: "QUICK", label: "Nhanh", Icon: Zap },
];

export function CameraModeSelector({
  mode,
  onChangeMode,
  disabled = false,
}: CameraModeSelectorProps) {
  return (
    <div
      role="tablist"
      aria-label="Chế độ Camera"
      className="inline-flex items-center gap-1 rounded-full border border-white/15 bg-[#12121C]/85 p-1 backdrop-blur-md"
    >
      {MODES.map(({ id, label, Icon }) => {
        const active = mode === id;
        return (
          <button
            key={id}
            role="tab"
            type="button"
            aria-selected={active}
            disabled={disabled}
            onClick={() => onChangeMode(id)}
            className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-medium transition-colors ${
              active
                ? "bg-white text-black shadow-sm"
                : "text-zinc-300 hover:bg-white/10 hover:text-white"
            } disabled:opacity-50`}
          >
            <Icon className="h-3.5 w-3.5" />
            <span>{label}</span>
          </button>
        );
      })}
      <span
        title="Story 24h & Multi-clip đang chuẩn bị ở giai đoạn tiếp theo"
        className="hidden sm:inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-[10px] text-zinc-500 border border-dashed border-white/10"
      >
        <Sparkles className="h-3 w-3" /> Story (Soon)
      </span>
    </div>
  );
}
