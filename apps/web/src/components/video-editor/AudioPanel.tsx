"use client";

import { Scissors, Trash2, Volume2, VolumeX } from "lucide-react";

import type { EditorAudioClip } from "@/types/video-editor";

export interface AudioPanelProps {
  clip: EditorAudioClip;
  onChange: (patch: Partial<EditorAudioClip>) => void;
  onSplit: () => void;
  onRemove: () => void;
}

export function AudioPanel({ clip, onChange, onSplit, onRemove }: AudioPanelProps) {
  return (
    <div className="space-y-4 text-xs text-white">
      <div className="flex items-center justify-between border-b border-white/10 pb-2">
        <div className="min-w-0">
          <p className="font-semibold text-[#22D3EE]">Thuộc tính Âm thanh</p>
          <p className="truncate text-[11px] text-zinc-400">{clip.title}</p>
        </div>
        <button
          type="button"
          onClick={onRemove}
          aria-label="Xóa âm thanh"
          className="rounded-lg bg-rose-500/15 p-1.5 text-rose-300 hover:bg-rose-500/30"
        >
          <Trash2 className="h-3.5 w-3.5" />
        </button>
      </div>

      <label className="block space-y-1">
        <div className="flex justify-between">
          <span>Âm lượng</span>
          <span className="font-mono text-[#22D3EE]">{Math.round(clip.volume * 100)}%</span>
        </div>
        <input
          type="range"
          min={0}
          max={1.5}
          step={0.05}
          value={clip.volume}
          onChange={(e) => onChange({ volume: Number(e.target.value) })}
          className="w-full accent-[#22D3EE]"
        />
      </label>

      <div className="grid grid-cols-2 gap-2">
        <label className="space-y-1">
          <span className="text-zinc-400">Fade In (ms)</span>
          <input
            type="number"
            min={0}
            max={5000}
            step={100}
            value={clip.fadeInMs}
            onChange={(e) => onChange({ fadeInMs: Math.max(0, Number(e.target.value)) })}
            className="w-full rounded-lg border border-white/15 bg-[#1B1B29] px-2 py-1 font-mono"
          />
        </label>
        <label className="space-y-1">
          <span className="text-zinc-400">Fade Out (ms)</span>
          <input
            type="number"
            min={0}
            max={5000}
            step={100}
            value={clip.fadeOutMs}
            onChange={(e) => onChange({ fadeOutMs: Math.max(0, Number(e.target.value)) })}
            className="w-full rounded-lg border border-white/15 bg-[#1B1B29] px-2 py-1 font-mono"
          />
        </label>
      </div>

      <div className="flex gap-2">
        <button
          type="button"
          onClick={() => onChange({ muted: !clip.muted })}
          className={`flex-1 inline-flex items-center justify-center gap-1 rounded-xl py-2 font-medium ${
            clip.muted ? "bg-rose-500/20 text-rose-300" : "bg-[#1B1B29] border border-white/15"
          }`}
        >
          {clip.muted ? <VolumeX className="h-3.5 w-3.5" /> : <Volume2 className="h-3.5 w-3.5" />}
          {clip.muted ? "Đang tắt tiếng" : "Tắt tiếng"}
        </button>
        <button
          type="button"
          onClick={onSplit}
          className="flex-1 inline-flex items-center justify-center gap-1 rounded-xl border border-white/15 bg-[#1B1B29] py-2 hover:bg-white/10"
        >
          <Scissors className="h-3.5 w-3.5 text-[#22D3EE]" /> Tách đôi
        </button>
      </div>
    </div>
  );
}
