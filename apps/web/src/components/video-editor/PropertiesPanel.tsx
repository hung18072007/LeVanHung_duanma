"use client";

import { RotateCcw } from "lucide-react";

import { AudioPanel } from "@/components/video-editor/AudioPanel";
import { EffectsPanel } from "@/components/video-editor/EffectsPanel";
import { TextEditorPanel } from "@/components/video-editor/TextEditorPanel";
import { DEFAULT_CLIP_TRANSFORM, DEFAULT_COLOR_ADJUSTMENTS } from "@/lib/video-editor/timeline-engine";
import {
  SPEED_OPTIONS,
  type AspectRatioPreset,
  type ColorAdjustments,
  type EditorAudioClip,
  type EditorOverlayItem,
  type EditorVideoClip,
  type SelectionTarget,
  type VideoProjectOut,
} from "@/types/video-editor";

export interface PropertiesPanelProps {
  project: VideoProjectOut | null;
  durationMs: number;
  selection: SelectionTarget;
  selectedClip: EditorVideoClip | null;
  selectedAudio: EditorAudioClip | null;
  selectedOverlay: EditorOverlayItem | null;
  onChangeAspectRatio: (r: AspectRatioPreset) => void;
  onChangeClipSpeed: (clipId: string, speed: number) => void;
  onUpdateClip: (clipId: string, updater: (c: EditorVideoClip) => EditorVideoClip) => void;
  onUpdateAudio: (clipId: string, patch: Partial<EditorAudioClip>) => void;
  onSplitAudio: () => void;
  onRemoveSelected: () => void;
  onUpdateOverlay: (overlayId: string, patch: Partial<EditorOverlayItem>) => void;
}

const COLOR_SLIDERS: { key: keyof ColorAdjustments; label: string; min: number; max: number }[] = [
  { key: "brightness", label: "Độ sáng", min: -50, max: 50 },
  { key: "contrast", label: "Tương phản", min: -50, max: 50 },
  { key: "saturation", label: "Bão hòa", min: -50, max: 50 },
  { key: "temperature", label: "Nhiệt màu", min: -50, max: 50 },
  { key: "tint", label: "Ám sắc", min: -50, max: 50 },
  { key: "highlights", label: "Vùng sáng", min: -50, max: 50 },
  { key: "shadows", label: "Vùng tối", min: -50, max: 50 },
  { key: "fade", label: "Fade", min: 0, max: 50 },
  { key: "vignette", label: "Vignette", min: 0, max: 100 },
];

export function PropertiesPanel({
  project,
  durationMs,
  selection,
  selectedClip,
  selectedAudio,
  selectedOverlay,
  onChangeAspectRatio,
  onChangeClipSpeed,
  onUpdateClip,
  onUpdateAudio,
  onSplitAudio,
  onRemoveSelected,
  onUpdateOverlay,
}: PropertiesPanelProps) {
  return (
    <aside
      aria-label="Bảng thuộc tính đối tượng"
      className="w-full shrink-0 overflow-y-auto border-l border-white/10 bg-[#12121C] p-3.5 text-white md:w-72"
    >
      {selectedOverlay ? (
        <TextEditorPanel
          overlay={selectedOverlay}
          onChange={(patch) => onUpdateOverlay(selectedOverlay.overlayId, patch)}
          onRemove={onRemoveSelected}
        />
      ) : selectedAudio ? (
        <AudioPanel
          clip={selectedAudio}
          onChange={(patch) => onUpdateAudio(selectedAudio.clipId, patch)}
          onSplit={onSplitAudio}
          onRemove={onRemoveSelected}
        />
      ) : selectedClip ? (
        <div className="space-y-4 text-xs">
          <div className="border-b border-white/10 pb-2">
            <p className="font-semibold text-[#8B5CF6]">
              {selectedClip.kind === "IMAGE" ? "Thuộc tính Hình ảnh" : "Thuộc tính Video Clip"}
            </p>
            <p className="truncate text-[11px] text-zinc-400">{selectedClip.title}</p>
          </div>

          {/* Speed Control */}
          <div className="space-y-1.5">
            <div className="flex justify-between">
              <span className="font-medium">Tốc độ phát</span>
              <span className="font-mono text-[#22D3EE]">{selectedClip.speed}x</span>
            </div>
            <div className="grid grid-cols-5 gap-1">
              {SPEED_OPTIONS.map((sp) => (
                <button
                  key={sp}
                  type="button"
                  onClick={() => onChangeClipSpeed(selectedClip.clipId, sp)}
                  className={`rounded-lg py-1 font-mono text-[10px] ${
                    selectedClip.speed === sp
                      ? "bg-[#22D3EE] text-black font-semibold"
                      : "bg-[#1B1B29] text-zinc-300 hover:bg-white/10"
                  }`}
                >
                  {sp}x
                </button>
              ))}
            </div>
          </div>

          {/* Volume */}
          {selectedClip.kind === "VIDEO" && (
            <div className="space-y-1.5">
              <div className="flex items-center justify-between">
                <span>Âm lượng gốc ({Math.round(selectedClip.volume * 100)}%)</span>
                <label className="inline-flex items-center gap-1 text-[11px] text-zinc-300">
                  <input
                    type="checkbox"
                    checked={selectedClip.muteOriginal}
                    onChange={(e) =>
                      onUpdateClip(selectedClip.clipId, (c) => ({
                        ...c,
                        muteOriginal: e.target.checked,
                      }))
                    }
                    className="accent-[#8B5CF6]"
                  />
                  Tắt tiếng
                </label>
              </div>
              <input
                type="range"
                min={0}
                max={1.5}
                step={0.05}
                disabled={selectedClip.muteOriginal}
                value={selectedClip.volume}
                onChange={(e) =>
                  onUpdateClip(selectedClip.clipId, (c) => ({
                    ...c,
                    volume: Number(e.target.value),
                  }))
                }
                className="w-full accent-[#8B5CF6]"
              />
            </div>
          )}

          {/* Transform Controls */}
          <div className="space-y-2 border-t border-white/10 pt-3">
            <div className="flex items-center justify-between">
              <span className="font-semibold">Biến đổi (Transform)</span>
              <button
                type="button"
                onClick={() =>
                  onUpdateClip(selectedClip.clipId, (c) => ({
                    ...c,
                    transform: { ...DEFAULT_CLIP_TRANSFORM, crop: { ...DEFAULT_CLIP_TRANSFORM.crop } },
                  }))
                }
                className="text-[10px] text-zinc-400 hover:text-white inline-flex items-center gap-1"
              >
                <RotateCcw className="h-3 w-3" /> Reset
              </button>
            </div>

            <div className="grid grid-cols-2 gap-2">
              <label className="space-y-0.5">
                <span className="text-zinc-400">Thu phóng ({selectedClip.transform.scale.toFixed(1)}x)</span>
                <input
                  type="range"
                  min={0.3}
                  max={3}
                  step={0.1}
                  value={selectedClip.transform.scale}
                  onChange={(e) =>
                    onUpdateClip(selectedClip.clipId, (c) => ({
                      ...c,
                      transform: { ...c.transform, scale: Number(e.target.value) },
                    }))
                  }
                  className="w-full accent-[#8B5CF6]"
                />
              </label>
              <label className="space-y-0.5">
                <span className="text-zinc-400">Xoay ({selectedClip.transform.rotation}°)</span>
                <input
                  type="range"
                  min={-180}
                  max={180}
                  value={selectedClip.transform.rotation}
                  onChange={(e) =>
                    onUpdateClip(selectedClip.clipId, (c) => ({
                      ...c,
                      transform: { ...c.transform, rotation: Number(e.target.value) },
                    }))
                  }
                  className="w-full accent-[#8B5CF6]"
                />
              </label>
            </div>

            <div className="grid grid-cols-2 gap-2">
              <label className="space-y-0.5">
                <span className="text-zinc-400">Độ mờ ({Math.round(selectedClip.transform.opacity * 100)}%)</span>
                <input
                  type="range"
                  min={0.1}
                  max={1}
                  step={0.05}
                  value={selectedClip.transform.opacity}
                  onChange={(e) =>
                    onUpdateClip(selectedClip.clipId, (c) => ({
                      ...c,
                      transform: { ...c.transform, opacity: Number(e.target.value) },
                    }))
                  }
                  className="w-full accent-[#22D3EE]"
                />
              </label>
              <div className="flex items-end gap-1">
                {(["fit", "fill"] as const).map((fm) => (
                  <button
                    key={fm}
                    type="button"
                    onClick={() =>
                      onUpdateClip(selectedClip.clipId, (c) => ({
                        ...c,
                        transform: { ...c.transform, fitMode: fm },
                      }))
                    }
                    className={`flex-1 rounded-lg py-1 uppercase text-[10px] ${
                      selectedClip.transform.fitMode === fm
                        ? "bg-[#8B5CF6] text-white"
                        : "bg-[#1B1B29] text-zinc-300"
                    }`}
                  >
                    {fm}
                  </button>
                ))}
              </div>
            </div>

            <div className="flex gap-2">
              <button
                type="button"
                onClick={() =>
                  onUpdateClip(selectedClip.clipId, (c) => ({
                    ...c,
                    transform: { ...c.transform, flipH: !c.transform.flipH },
                  }))
                }
                className={`flex-1 rounded-lg py-1 ${
                  selectedClip.transform.flipH ? "bg-[#22D3EE] text-black" : "bg-[#1B1B29]"
                }`}
              >
                Lật ngang
              </button>
              <button
                type="button"
                onClick={() =>
                  onUpdateClip(selectedClip.clipId, (c) => ({
                    ...c,
                    transform: { ...c.transform, flipV: !c.transform.flipV },
                  }))
                }
                className={`flex-1 rounded-lg py-1 ${
                  selectedClip.transform.flipV ? "bg-[#22D3EE] text-black" : "bg-[#1B1B29]"
                }`}
              >
                Lật dọc
              </button>
            </div>
          </div>

          {/* Color Adjustments */}
          <div className="space-y-2 border-t border-white/10 pt-3">
            <div className="flex items-center justify-between">
              <span className="font-semibold">Chỉnh màu (Color)</span>
              <button
                type="button"
                onClick={() =>
                  onUpdateClip(selectedClip.clipId, (c) => ({
                    ...c,
                    color: { ...DEFAULT_COLOR_ADJUSTMENTS },
                  }))
                }
                className="text-[10px] text-zinc-400 hover:text-white inline-flex items-center gap-1"
              >
                <RotateCcw className="h-3 w-3" /> Reset màu
              </button>
            </div>

            <div className="grid grid-cols-2 gap-x-2 gap-y-1.5">
              {COLOR_SLIDERS.map((s) => (
                <label key={s.key} className="space-y-0.5">
                  <div className="flex justify-between text-[10px] text-zinc-400">
                    <span>{s.label}</span>
                    <span>{selectedClip.color[s.key]}</span>
                  </div>
                  <input
                    type="range"
                    min={s.min}
                    max={s.max}
                    value={selectedClip.color[s.key]}
                    onChange={(e) =>
                      onUpdateClip(selectedClip.clipId, (c) => ({
                        ...c,
                        color: { ...c.color, [s.key]: Number(e.target.value) },
                      }))
                    }
                    className="w-full accent-[#8B5CF6]"
                  />
                </label>
              ))}
            </div>
          </div>

          <EffectsPanel
            clip={selectedClip}
            onUpdate={(upd) => onUpdateClip(selectedClip.clipId, upd)}
          />
        </div>
      ) : (
        <div className="space-y-4 text-xs">
          <div className="border-b border-white/10 pb-2">
            <p className="font-semibold text-white">Thuộc tính Canvas ({selection.type})</p>
            <p className="text-[11px] text-zinc-400">Chọn clip trên Timeline để chỉnh chi tiết.</p>
          </div>

          <label className="block space-y-1">
            <span className="text-zinc-400">Tỷ lệ khung hình</span>
            <select
              value={project?.aspect_ratio ?? "9:16"}
              onChange={(e) => onChangeAspectRatio(e.target.value as AspectRatioPreset)}
              className="w-full rounded-xl border border-white/15 bg-[#1B1B29] px-3 py-2 text-xs text-white"
            >
              <option value="9:16">9:16 — TikTok / Reels / Shorts</option>
              <option value="16:9">16:9 — YouTube / Ngang</option>
              <option value="1:1">1:1 — Vuông</option>
              <option value="4:5">4:5 — Chân dung Instagram</option>
              <option value="3:4">3:4 — Dọc cổ điển</option>
            </select>
          </label>

          <div className="rounded-2xl border border-white/10 bg-[#1B1B29]/70 p-3 font-mono text-[11px] text-zinc-300 space-y-1">
            <p>Độ phân giải Canvas: {project?.canvas_width ?? 1080}×{project?.canvas_height ?? 1920}</p>
            <p>Frame Rate: {project?.fps ?? 30} FPS</p>
            <p>Tổng thời lượng: {(durationMs / 1000).toFixed(1)}s / 180s</p>
          </div>

          <div className="rounded-2xl border border-white/10 bg-black/30 p-3 text-[11px] text-zinc-400 space-y-1">
            <p className="font-semibold text-zinc-200">Phím tắt nhanh</p>
            <p>Space: Phát / Tạm dừng</p>
            <p>S: Tách đôi clip tại Playhead</p>
            <p>Delete: Xóa đối tượng đang chọn</p>
            <p>Ctrl+Z / Ctrl+Y: Hoàn tác / Làm lại</p>
          </div>
        </div>
      )}
    </aside>
  );
}
