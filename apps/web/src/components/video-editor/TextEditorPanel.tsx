"use client";

import { Trash2 } from "lucide-react";

import type {
  EditorOverlayItem,
  TextAnimationId,
  TextPresetId,
} from "@/types/video-editor";

export interface TextEditorPanelProps {
  overlay: EditorOverlayItem;
  onChange: (patch: Partial<EditorOverlayItem>) => void;
  onRemove: () => void;
}

const ANIMATIONS: { id: TextAnimationId; label: string }[] = [
  { id: "none", label: "Không hiệu ứng" },
  { id: "fade_in", label: "Fade In" },
  { id: "fade_out", label: "Fade Out" },
  { id: "slide_in", label: "Slide In" },
  { id: "slide_out", label: "Slide Out" },
  { id: "zoom_in", label: "Zoom In" },
  { id: "zoom_out", label: "Zoom Out" },
  { id: "pop_up", label: "Pop Up" },
];

export function TextEditorPanel({ overlay, onChange, onRemove }: TextEditorPanelProps) {
  return (
    <div className="space-y-3 text-xs text-white">
      <div className="flex items-center justify-between border-b border-white/10 pb-2">
        <p className="font-semibold text-amber-300">
          {overlay.kind === "STICKER"
            ? "Sticker Overlay"
            : overlay.kind === "SUBTITLE"
            ? "Phụ đề (Subtitle)"
            : "Văn bản (Text Overlay)"}
        </p>
        <button
          type="button"
          onClick={onRemove}
          aria-label="Xóa overlay"
          className="rounded-lg bg-rose-500/15 p-1.5 text-rose-300 hover:bg-rose-500/30"
        >
          <Trash2 className="h-3.5 w-3.5" />
        </button>
      </div>

      <label className="block space-y-1">
        <span className="text-zinc-400">Nội dung</span>
        <textarea
          rows={2}
          value={overlay.content}
          onChange={(e) => onChange({ content: e.target.value })}
          className="w-full rounded-xl border border-white/15 bg-[#1B1B29] p-2 text-xs text-white"
        />
      </label>

      {overlay.kind !== "STICKER" && (
        <>
          <div className="grid grid-cols-2 gap-2">
            <label className="space-y-1">
              <span className="text-zinc-400">Preset</span>
              <select
                value={overlay.preset}
                onChange={(e) => onChange({ preset: e.target.value as TextPresetId })}
                className="w-full rounded-lg border border-white/15 bg-[#1B1B29] px-2 py-1"
              >
                <option value="modern">Modern</option>
                <option value="minimal">Minimal</option>
                <option value="bold">Bold</option>
                <option value="neon">Neon</option>
                <option value="subtitle">Subtitle</option>
                <option value="cinematic">Cinematic</option>
                <option value="social">Social Media</option>
              </select>
            </label>
            <label className="space-y-1">
              <span className="text-zinc-400">Font</span>
              <select
                value={overlay.fontFamily}
                onChange={(e) => onChange({ fontFamily: e.target.value })}
                className="w-full rounded-lg border border-white/15 bg-[#1B1B29] px-2 py-1"
              >
                <option value="sans-serif">Sans-serif</option>
                <option value="serif">Serif</option>
                <option value="monospace">Monospace</option>
              </select>
            </label>
          </div>

          <div className="grid grid-cols-2 gap-2">
            <label className="space-y-1">
              <span className="text-zinc-400">Cỡ chữ ({overlay.fontSize}px)</span>
              <input
                type="range"
                min={14}
                max={96}
                value={overlay.fontSize}
                onChange={(e) => onChange({ fontSize: Number(e.target.value) })}
                className="w-full accent-[#8B5CF6]"
              />
            </label>
            <label className="space-y-1">
              <span className="text-zinc-400">Đậm ({overlay.fontWeight})</span>
              <select
                value={overlay.fontWeight}
                onChange={(e) => onChange({ fontWeight: Number(e.target.value) })}
                className="w-full rounded-lg border border-white/15 bg-[#1B1B29] px-2 py-1"
              >
                <option value={400}>Thường</option>
                <option value={600}>Vừa</option>
                <option value={700}>Đậm</option>
                <option value={900}>Rất đậm</option>
              </select>
            </label>
          </div>

          <div className="grid grid-cols-2 gap-2">
            <label className="flex items-center justify-between rounded-lg border border-white/10 bg-[#1B1B29] px-2 py-1.5">
              <span>Màu chữ</span>
              <input
                type="color"
                value={overlay.color}
                onChange={(e) => onChange({ color: e.target.value })}
                className="h-5 w-7 bg-transparent"
              />
            </label>
            <label className="flex items-center justify-between rounded-lg border border-white/10 bg-[#1B1B29] px-2 py-1.5">
              <span>Nền</span>
              <select
                value={overlay.bgColor}
                onChange={(e) => onChange({ bgColor: e.target.value })}
                className="bg-transparent text-right text-[11px]"
              >
                <option value="transparent" className="bg-[#12121C]">Trong suốt</option>
                <option value="rgba(9,9,15,0.72)" className="bg-[#12121C]">Đen mờ</option>
                <option value="#8B5CF6" className="bg-[#12121C]">VYRO Tím</option>
              </select>
            </label>
          </div>

          <div className="grid grid-cols-3 gap-1">
            {(["left", "center", "right"] as const).map((al) => (
              <button
                key={al}
                type="button"
                onClick={() => onChange({ textAlign: al })}
                className={`rounded-lg py-1 capitalize ${
                  overlay.textAlign === al ? "bg-[#8B5CF6] text-white" : "bg-[#1B1B29] text-zinc-400"
                }`}
              >
                {al}
              </button>
            ))}
          </div>

          <div className="grid grid-cols-2 gap-2">
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={overlay.shadow}
                onChange={(e) => onChange({ shadow: e.target.checked })}
                className="accent-[#8B5CF6]"
              />
              <span>Đổ bóng (Shadow)</span>
            </label>
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={overlay.outline}
                onChange={(e) => onChange({ outline: e.target.checked })}
                className="accent-[#8B5CF6]"
              />
              <span>Viền (Outline)</span>
            </label>
          </div>
        </>
      )}

      <div className="grid grid-cols-2 gap-2">
        <label className="space-y-1">
          <span className="text-zinc-400">Vị trí X ({Math.round(overlay.x * 100)}%)</span>
          <input
            type="range"
            min={0.05}
            max={0.95}
            step={0.01}
            value={overlay.x}
            onChange={(e) => onChange({ x: Number(e.target.value) })}
            className="w-full accent-[#22D3EE]"
          />
        </label>
        <label className="space-y-1">
          <span className="text-zinc-400">Vị trí Y ({Math.round(overlay.y * 100)}%)</span>
          <input
            type="range"
            min={0.05}
            max={0.95}
            step={0.01}
            value={overlay.y}
            onChange={(e) => onChange({ y: Number(e.target.value) })}
            className="w-full accent-[#22D3EE]"
          />
        </label>
      </div>

      <div className="grid grid-cols-2 gap-2">
        <label className="space-y-1">
          <span className="text-zinc-400">Animation</span>
          <select
            value={overlay.animation}
            onChange={(e) => onChange({ animation: e.target.value as TextAnimationId })}
            className="w-full rounded-lg border border-white/15 bg-[#1B1B29] px-2 py-1"
          >
            {ANIMATIONS.map((a) => (
              <option key={a.id} value={a.id}>
                {a.label}
              </option>
            ))}
          </select>
        </label>
        <label className="space-y-1">
          <span className="text-zinc-400">Thời gian anim (ms)</span>
          <input
            type="number"
            min={100}
            max={2000}
            step={50}
            value={overlay.animationDurationMs}
            onChange={(e) => onChange({ animationDurationMs: Number(e.target.value) })}
            className="w-full rounded-lg border border-white/15 bg-[#1B1B29] px-2 py-1 font-mono"
          />
        </label>
      </div>
    </div>
  );
}
