"use client";

import { FilterCatalogService } from "@/lib/camera/filter-catalog";
import type { EditorVideoClip, TransitionType } from "@/types/video-editor";

export interface EffectsPanelProps {
  clip: EditorVideoClip;
  onUpdate: (updater: (c: EditorVideoClip) => EditorVideoClip) => void;
}

export function EffectsPanel({ clip, onUpdate }: EffectsPanelProps) {
  const filters = FilterCatalogService.getAll();

  return (
    <div className="space-y-3 border-t border-white/10 pt-3 text-xs">
      <p className="font-semibold text-[#22D3EE]">Bộ lọc &amp; Chuyển cảnh</p>

      <div className="grid grid-cols-2 gap-2">
        <label className="space-y-1">
          <span className="text-zinc-400">Filter preset</span>
          <select
            value={clip.filterPreset}
            onChange={(e) => onUpdate((c) => ({ ...c, filterPreset: e.target.value }))}
            className="w-full rounded-lg border border-white/15 bg-[#1B1B29] px-2 py-1"
          >
            {filters.map((f) => (
              <option key={f.id} value={f.id}>
                {f.name}
              </option>
            ))}
          </select>
        </label>

        <label className="space-y-1">
          <span className="text-zinc-400">Cường độ ({clip.filterIntensity}%)</span>
          <input
            type="range"
            min={0}
            max={100}
            value={clip.filterIntensity}
            onChange={(e) => onUpdate((c) => ({ ...c, filterIntensity: Number(e.target.value) }))}
            className="w-full accent-[#22D3EE]"
          />
        </label>
      </div>

      <div className="grid grid-cols-2 gap-2">
        <label className="space-y-1">
          <span className="text-zinc-400">Transition In</span>
          <select
            value={clip.transitionIn}
            onChange={(e) =>
              onUpdate((c) => ({ ...c, transitionIn: e.target.value as TransitionType }))
            }
            className="w-full rounded-lg border border-white/15 bg-[#1B1B29] px-2 py-1"
          >
            <option value="none">None</option>
            <option value="fade">Fade (MP4)</option>
            <option value="dissolve">Dissolve (MP4)</option>
            <option value="slide_left">Slide Left (Preview)</option>
            <option value="slide_right">Slide Right (Preview)</option>
            <option value="zoom">Zoom (Preview)</option>
            <option value="wipe">Wipe (Preview)</option>
          </select>
        </label>

        <label className="space-y-1">
          <span className="text-zinc-400">Thời lượng (ms)</span>
          <input
            type="number"
            min={100}
            max={2000}
            step={100}
            value={clip.transitionDurationMs}
            onChange={(e) =>
              onUpdate((c) => ({ ...c, transitionDurationMs: Number(e.target.value) }))
            }
            className="w-full rounded-lg border border-white/15 bg-[#1B1B29] px-2 py-1 font-mono"
          />
        </label>
      </div>
    </div>
  );
}
