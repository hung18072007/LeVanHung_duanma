"use client";

import {
  ArrowLeftRight,
  CopyPlus,
  Scissors,
  Trash2,
  ZoomIn,
  ZoomOut,
} from "lucide-react";

import { Playhead } from "@/components/video-editor/Playhead";
import { TimelineClip } from "@/components/video-editor/TimelineClip";
import { TimelineTrack } from "@/components/video-editor/TimelineTrack";
import { formatDurationMs } from "@/lib/media-validation";
import { computeMagneticSnapMs } from "@/lib/video-editor/timeline-engine";
import type { SelectionTarget, TimelineState } from "@/types/video-editor";

export interface TimelineProps {
  timeline: TimelineState;
  durationMs: number;
  playheadMs: number;
  zoom: number;
  selection: SelectionTarget;
  onChangeZoom: (z: number) => void;
  onSeek: (ms: number) => void;
  onSelect: (target: SelectionTarget) => void;
  onSplit: () => void;
  onDuplicateSelected: () => void;
  onDeleteSelected: () => void;
  onSwapFirstTwo: () => void;
  onMoveClip: (clipId: string, nextStartMs: number) => void;
  onTrimStart: (clipId: string, nextStartMs: number) => void;
  onTrimEnd: (clipId: string, nextEndMs: number) => void;
  onMoveAudio: (clipId: string, nextStartMs: number) => void;
  onMoveOverlay: (overlayId: string, nextStartMs: number) => void;
  onTrimOverlayEnd: (overlayId: string, nextEndMs: number) => void;
  onDropAssetToTrack: (assetId: string, track: "video-main" | "video-overlay") => void;
}

export function Timeline({
  timeline,
  durationMs,
  playheadMs,
  zoom,
  selection,
  onChangeZoom,
  onSeek,
  onSelect,
  onSplit,
  onDuplicateSelected,
  onDeleteSelected,
  onSwapFirstTwo,
  onMoveClip,
  onTrimStart,
  onTrimEnd,
  onMoveAudio,
  onMoveOverlay,
  onTrimOverlayEnd,
  onDropAssetToTrack,
}: TimelineProps) {
  const pxPerSecond = 48 * zoom;
  const totalSec = Math.max(15, Math.ceil(durationMs / 1000) + 6);
  const trackWidthPx = Math.round(totalSec * pxPerSecond);

  const handleRulerPointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const updateSeek = (clientX: number) => {
      const x = Math.max(0, clientX - rect.left);
      const ms = Math.min(Math.max(durationMs, 15000), Math.round((x / pxPerSecond) * 1000));
      onSeek(ms);
    };
    updateSeek(e.clientX);
    const onMove = (mv: PointerEvent) => updateSeek(mv.clientX);
    const onUp = () => {
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onUp);
    };
    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp);
  };

  const hasSelection = selection.type !== "canvas";

  return (
    <section
      aria-label="Timeline chỉnh sửa video"
      className="flex flex-col border-t border-white/10 bg-[#12121C] text-white"
    >
      {/* Timeline Action Bar */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/10 px-3 py-1.5 text-xs">
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={onSplit}
            title="Chia clip tại Playhead (S)"
            className="inline-flex items-center gap-1 rounded-lg border border-white/10 bg-[#1B1B29] px-2.5 py-1 hover:bg-white/10"
          >
            <Scissors className="h-3.5 w-3.5 text-[#22D3EE]" /> Tách đôi (S)
          </button>

          <button
            type="button"
            disabled={selection.type !== "video" && selection.type !== "overlay_clip"}
            onClick={onDuplicateSelected}
            className="inline-flex items-center gap-1 rounded-lg border border-white/10 bg-[#1B1B29] px-2.5 py-1 hover:bg-white/10 disabled:opacity-40"
          >
            <CopyPlus className="h-3.5 w-3.5" /> Nhân bản Clip
          </button>

          {timeline.videoClips.length >= 2 && (
            <button
              type="button"
              onClick={onSwapFirstTwo}
              className="inline-flex items-center gap-1 rounded-lg border border-white/10 bg-[#1B1B29] px-2.5 py-1 hover:bg-white/10"
            >
              <ArrowLeftRight className="h-3.5 w-3.5" /> Đổi vị trí
            </button>
          )}

          <button
            type="button"
            disabled={!hasSelection}
            onClick={onDeleteSelected}
            aria-label="Xóa đối tượng đang chọn"
            className="inline-flex items-center gap-1 rounded-lg border border-rose-500/30 bg-rose-500/15 px-2.5 py-1 text-rose-300 hover:bg-rose-500/25 disabled:opacity-35"
          >
            <Trash2 className="h-3.5 w-3.5" /> Xóa
          </button>
        </div>

        <div className="flex items-center gap-1.5">
          <button
            type="button"
            aria-label="Thu nhỏ timeline"
            onClick={() => onChangeZoom(Math.max(0.5, Number((zoom - 0.25).toFixed(2))))}
            className="rounded p-1 hover:bg-white/10"
          >
            <ZoomOut className="h-3.5 w-3.5" />
          </button>
          <input
            type="range"
            aria-label="Mức phóng đại timeline"
            min={0.5}
            max={3}
            step={0.25}
            value={zoom}
            onChange={(e) => onChangeZoom(Number(e.target.value))}
            className="w-20 accent-[#8B5CF6]"
          />
          <button
            type="button"
            aria-label="Phóng to timeline"
            onClick={() => onChangeZoom(Math.min(3, Number((zoom + 0.25).toFixed(2))))}
            className="rounded p-1 hover:bg-white/10"
          >
            <ZoomIn className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      {/* Scrollable Multi-track Canvas */}
      <div className="relative max-h-56 overflow-x-auto overflow-y-auto">
        <div className="relative min-w-full" style={{ width: `${trackWidthPx + 80}px` }}>
          {/* Time Ruler */}
          <div className="flex border-b border-white/10 bg-[#09090F]">
            <div className="sticky left-0 z-20 w-20 shrink-0 border-r border-white/10 bg-[#12121C] px-2 py-1 font-mono text-[10px] text-zinc-400">
              {formatDurationMs(playheadMs)}
            </div>
            <div
              onPointerDown={handleRulerPointerDown}
              className="relative h-6 cursor-pointer select-none"
              style={{ width: `${trackWidthPx}px` }}
            >
              {Array.from({ length: totalSec + 1 }).map((_, sec) => (
                <div
                  key={sec}
                  className="absolute top-0 bottom-0 border-l border-white/15 pl-1 font-mono text-[9px] text-zinc-500"
                  style={{ left: `${sec * pxPerSecond}px` }}
                >
                  {sec % 5 === 0 ? `${sec}s` : ""}
                </div>
              ))}
              <Playhead playheadMs={playheadMs} pxPerSecond={pxPerSecond} />
            </div>
          </div>

          {/* Overlay / Text / Stickers Track */}
          <TimelineTrack label="CHỮ / OV" heightClass="h-10" trackWidthPx={trackWidthPx}>
            <Playhead playheadMs={playheadMs} pxPerSecond={pxPerSecond} />
            {timeline.overlays.map((o) => (
              <TimelineClip
                key={o.overlayId}
                id={o.overlayId}
                label={o.content}
                subLabel={o.kind}
                startMs={o.startMs}
                durationMs={o.endMs - o.startMs}
                pxPerSecond={pxPerSecond}
                selected={selection.type === "overlay" && selection.overlayId === o.overlayId}
                tone="text"
                onSelect={() => onSelect({ type: "overlay", overlayId: o.overlayId })}
                onMoveEnd={(nextStart) => onMoveOverlay(o.overlayId, nextStart)}
                onTrimEndEnd={(nextEnd) => onTrimOverlayEnd(o.overlayId, nextEnd)}
              />
            ))}
          </TimelineTrack>

          {/* Secondary Video / Image PIP Track */}
          {timeline.overlayClips.length > 0 && (
            <TimelineTrack
              label="PIP / LỚP"
              heightClass="h-11"
              trackWidthPx={trackWidthPx}
              onDropAsset={(id) => onDropAssetToTrack(id, "video-overlay")}
            >
              <Playhead playheadMs={playheadMs} pxPerSecond={pxPerSecond} />
              {timeline.overlayClips.map((c) => (
                <TimelineClip
                  key={c.clipId}
                  id={c.clipId}
                  label={c.title}
                  subLabel={`${(c.timelineDurationMs / 1000).toFixed(1)}s`}
                  startMs={c.timelineStartMs}
                  durationMs={c.timelineDurationMs}
                  pxPerSecond={pxPerSecond}
                  selected={selection.type === "overlay_clip" && selection.clipId === c.clipId}
                  tone="overlay"
                  transitionBadge={c.transitionIn}
                  onSelect={() => onSelect({ type: "overlay_clip", clipId: c.clipId })}
                  onMoveEnd={(next) =>
                    onMoveClip(
                      c.clipId,
                      computeMagneticSnapMs(next, timeline, c.clipId, playheadMs)
                    )
                  }
                  onTrimStartEnd={(ns) => onTrimStart(c.clipId, ns)}
                  onTrimEndEnd={(ne) => onTrimEnd(c.clipId, ne)}
                />
              ))}
            </TimelineTrack>
          )}

          {/* Main Video / Image Track */}
          <TimelineTrack
            label="VIDEO"
            heightClass="h-14"
            trackWidthPx={trackWidthPx}
            onDropAsset={(id) => onDropAssetToTrack(id, "video-main")}
          >
            <Playhead playheadMs={playheadMs} pxPerSecond={pxPerSecond} />
            {timeline.videoClips.map((c) => (
              <TimelineClip
                key={c.clipId}
                id={c.clipId}
                label={c.title}
                subLabel={`${(c.timelineDurationMs / 1000).toFixed(1)}s · ${c.speed}x`}
                startMs={c.timelineStartMs}
                durationMs={c.timelineDurationMs}
                pxPerSecond={pxPerSecond}
                selected={selection.type === "video" && selection.clipId === c.clipId}
                tone="video"
                transitionBadge={c.transitionIn}
                onSelect={() => onSelect({ type: "video", clipId: c.clipId })}
                onMoveEnd={(next) =>
                  onMoveClip(
                    c.clipId,
                    computeMagneticSnapMs(next, timeline, c.clipId, playheadMs)
                  )
                }
                onTrimStartEnd={(ns) => onTrimStart(c.clipId, ns)}
                onTrimEndEnd={(ne) => onTrimEnd(c.clipId, ne)}
              />
            ))}
          </TimelineTrack>

          {/* Audio Track */}
          <TimelineTrack label="AUDIO" heightClass="h-11" trackWidthPx={trackWidthPx}>
            <Playhead playheadMs={playheadMs} pxPerSecond={pxPerSecond} />
            {timeline.audioClips.map((a) => (
              <TimelineClip
                key={a.clipId}
                id={a.clipId}
                label={a.title}
                subLabel={`${Math.round(a.volume * 100)}%${a.muted ? " · Muted" : ""}`}
                startMs={a.timelineStartMs}
                durationMs={a.timelineDurationMs}
                pxPerSecond={pxPerSecond}
                selected={selection.type === "audio" && selection.clipId === a.clipId}
                tone="audio"
                onSelect={() => onSelect({ type: "audio", clipId: a.clipId })}
                onMoveEnd={(nextStart) => onMoveAudio(a.clipId, nextStart)}
              />
            ))}
          </TimelineTrack>
        </div>
      </div>
    </section>
  );
}
