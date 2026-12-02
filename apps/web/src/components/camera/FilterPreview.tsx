"use client";

import type { FilterPreset } from "@/lib/camera/types";

export interface FilterPreviewProps {
  preset: FilterPreset;
  active: boolean;
  onSelect: (preset: FilterPreset) => void;
  disabled?: boolean;
}

export function FilterPreview({
  preset,
  active,
  onSelect,
  disabled = false,
}: FilterPreviewProps) {
  return (
    <button
      type="button"
      disabled={disabled}
      onClick={() => onSelect(preset)}
      title={preset.description}
      aria-pressed={active}
      className={`group flex shrink-0 flex-col items-center gap-1 rounded-xl px-1.5 py-1 transition-colors ${
        active ? "bg-white/10" : "hover:bg-white/5"
      } disabled:opacity-50`}
    >
      <span
        className={`h-10 w-10 rounded-full border-2 transition-transform ${
          active
            ? "scale-105 border-[#22D3EE] shadow-[0_0_0_2px_rgba(139,92,246,0.35)]"
            : "border-white/20 group-hover:border-white/50"
        }`}
        style={{ background: preset.preview }}
      />
      <span
        className={`max-w-[66px] truncate text-[10px] ${
          active ? "font-semibold text-[#22D3EE]" : "text-zinc-300"
        }`}
      >
        {preset.name}
      </span>
    </button>
  );
}
