"use client";

import { RotateCcw, Sliders } from "lucide-react";
import { useMemo, useState } from "react";

import { FilterPreview } from "@/components/camera/FilterPreview";
import { FILTER_CATEGORY_LABELS } from "@/lib/camera/filter-catalog";
import type {
  CameraMode,
  FilterCategory,
  FilterPreset,
  LightingAdjustments,
} from "@/lib/camera/types";

export interface FilterCarouselProps {
  presets: FilterPreset[];
  activePreset: FilterPreset;
  intensity: number;
  lighting: LightingAdjustments;
  mode: CameraMode;
  onSelectPreset: (preset: FilterPreset) => void;
  onChangeIntensity: (value: number) => void;
  onChangeLighting: (next: LightingAdjustments) => void;
  onResetAll: () => void;
  disabled?: boolean;
}

export function FilterCarousel({
  presets,
  activePreset,
  intensity,
  lighting,
  mode,
  onSelectPreset,
  onChangeIntensity,
  onChangeLighting,
  onResetAll,
  disabled = false,
}: FilterCarouselProps) {
  const [category, setCategory] = useState<"all" | FilterCategory>("all");
  const [showFineTune, setShowFineTune] = useState(false);

  const visiblePresets = useMemo(() => {
    return presets.filter((p) => {
      if (!p.supported_modes.includes(mode)) return false;
      if (category === "all") return true;
      return p.category === category;
    });
  }, [category, mode, presets]);

  const hasCustomAdjustment =
    activePreset.id !== "original" ||
    lighting.brightness !== 0 ||
    lighting.contrast !== 0 ||
    lighting.saturation !== 0;

  return (
    <div className="mx-auto w-full max-w-2xl space-y-2 rounded-2xl border border-white/10 bg-[#12121C]/80 p-2.5 backdrop-blur-md">
      {/* Category bar + Lighting & Reset actions */}
      <div className="flex flex-wrap items-center justify-between gap-2 px-1">
        <div className="flex items-center gap-1 overflow-x-auto">
          {(["all", "color", "lighting", "creative"] as const).map((cat) => (
            <button
              key={cat}
              type="button"
              onClick={() => setCategory(cat)}
              className={`rounded-full px-2.5 py-0.5 text-[11px] font-medium transition-colors ${
                category === cat
                  ? "bg-[#8B5CF6] text-white"
                  : "bg-white/5 text-zinc-400 hover:text-white"
              }`}
            >
              {FILTER_CATEGORY_LABELS[cat]}
            </button>
          ))}
        </div>

        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => setShowFineTune((v) => !v)}
            aria-label="Tinh chỉnh ánh sáng"
            className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] ${
              showFineTune ? "bg-[#22D3EE] text-black font-medium" : "bg-white/10 text-zinc-200"
            }`}
          >
            <Sliders className="h-3 w-3" /> Ánh sáng
          </button>

          {hasCustomAdjustment && (
            <button
              type="button"
              disabled={disabled}
              onClick={onResetAll}
              className="inline-flex items-center gap-1 rounded-full bg-white/10 px-2.5 py-0.5 text-[11px] text-zinc-200 hover:bg-white/20"
            >
              <RotateCcw className="h-3 w-3" /> Gốc
            </button>
          )}
        </div>
      </div>

      {/* Filter thumbnails strip */}
      <div className="flex items-center gap-1.5 overflow-x-auto pb-1">
        {visiblePresets.map((preset) => (
          <FilterPreview
            key={preset.id}
            preset={preset}
            active={preset.id === activePreset.id}
            onSelect={onSelectPreset}
            disabled={disabled}
          />
        ))}
      </div>

      {/* Intensity Slider */}
      {activePreset.id !== "original" && (
        <div className="flex items-center gap-3 px-2 text-[11px] text-zinc-300">
          <span className="shrink-0">Cường độ {activePreset.name}</span>
          <input
            type="range"
            aria-label="Cường độ filter"
            min={0}
            max={100}
            value={intensity}
            disabled={disabled}
            onChange={(e) => onChangeIntensity(Number(e.target.value))}
            className="h-1.5 flex-1 accent-[#22D3EE]"
          />
          <span className="w-9 text-right font-mono text-[#22D3EE]">{intensity}%</span>
        </div>
      )}

      {/* Fine-tune Brightness / Contrast / Saturation */}
      {showFineTune && (
        <div className="grid grid-cols-1 gap-2 border-t border-white/10 pt-2 px-2 text-[11px] text-zinc-300 sm:grid-cols-3">
          <label className="flex flex-col gap-1">
            <span>Độ sáng ({lighting.brightness > 0 ? `+${lighting.brightness}` : lighting.brightness})</span>
            <input
              type="range"
              min={-30}
              max={30}
              value={lighting.brightness}
              onChange={(e) =>
                onChangeLighting({ ...lighting, brightness: Number(e.target.value) })
              }
              className="accent-[#8B5CF6]"
            />
          </label>
          <label className="flex flex-col gap-1">
            <span>Tương phản ({lighting.contrast > 0 ? `+${lighting.contrast}` : lighting.contrast})</span>
            <input
              type="range"
              min={-30}
              max={30}
              value={lighting.contrast}
              onChange={(e) =>
                onChangeLighting({ ...lighting, contrast: Number(e.target.value) })
              }
              className="accent-[#8B5CF6]"
            />
          </label>
          <label className="flex flex-col gap-1">
            <span>Bão hòa ({lighting.saturation > 0 ? `+${lighting.saturation}` : lighting.saturation})</span>
            <input
              type="range"
              min={-40}
              max={40}
              value={lighting.saturation}
              onChange={(e) =>
                onChangeLighting({ ...lighting, saturation: Number(e.target.value) })
              }
              className="accent-[#8B5CF6]"
            />
          </label>
        </div>
      )}
    </div>
  );
}
