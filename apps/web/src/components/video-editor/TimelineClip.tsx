"use client";

import { useRef } from "react";

export interface TimelineClipProps {
  id: string;
  label: string;
  subLabel?: string;
  startMs: number;
  durationMs: number;
  pxPerSecond: number;
  selected: boolean;
  tone?: "video" | "overlay" | "audio" | "text";
  transitionBadge?: string;
  onSelect: () => void;
  onMoveEnd: (nextStartMs: number) => void;
  onTrimStartEnd?: (nextStartMs: number) => void;
  onTrimEndEnd?: (nextEndMs: number) => void;
}

const TONE_CLASS: Record<NonNullable<TimelineClipProps["tone"]>, string> = {
  video: "bg-[#8B5CF6]/25 border-[#8B5CF6]/60",
  overlay: "bg-indigo-500/25 border-indigo-400/60",
  audio: "bg-[#22D3EE]/20 border-[#22D3EE]/50",
  text: "bg-amber-500/20 border-amber-400/50",
};

export function TimelineClip({
  label,
  subLabel,
  startMs,
  durationMs,
  pxPerSecond,
  selected,
  tone = "video",
  transitionBadge,
  onSelect,
  onMoveEnd,
  onTrimStartEnd,
  onTrimEndEnd,
}: TimelineClipProps) {
  const dragOriginRef = useRef<{ clientX: number; initialStartMs: number; initialDurMs: number } | null>(
    null
  );

  const leftPx = (startMs / 1000) * pxPerSecond;
  const widthPx = Math.max(34, (durationMs / 1000) * pxPerSecond);

  const handleBodyPointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    e.stopPropagation();
    onSelect();
    const startX = e.clientX;
    dragOriginRef.current = {
      clientX: startX,
      initialStartMs: startMs,
      initialDurMs: durationMs,
    };

    const onMove = (mv: PointerEvent) => {
      if (!dragOriginRef.current) return;
      const dx = mv.clientX - dragOriginRef.current.clientX;
      const deltaMs = Math.round((dx / pxPerSecond) * 1000);
      const next = Math.max(0, dragOriginRef.current.initialStartMs + deltaMs);
      onMoveEnd(next);
    };

    const onUp = () => {
      dragOriginRef.current = null;
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onUp);
    };
    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp);
  };

  const handleTrimLeftPointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    if (!onTrimStartEnd) return;
    e.stopPropagation();
    onSelect();
    const originX = e.clientX;
    const origStart = startMs;

    const onMove = (mv: PointerEvent) => {
      const dx = mv.clientX - originX;
      const deltaMs = Math.round((dx / pxPerSecond) * 1000);
      onTrimStartEnd(origStart + deltaMs);
    };
    const onUp = () => {
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onUp);
    };
    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp);
  };

  const handleTrimRightPointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    if (!onTrimEndEnd) return;
    e.stopPropagation();
    onSelect();
    const originX = e.clientX;
    const origEnd = startMs + durationMs;

    const onMove = (mv: PointerEvent) => {
      const dx = mv.clientX - originX;
      const deltaMs = Math.round((dx / pxPerSecond) * 1000);
      onTrimEndEnd(origEnd + deltaMs);
    };
    const onUp = () => {
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onUp);
    };
    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp);
  };

  return (
    <div
      role="button"
      tabIndex={0}
      onPointerDown={handleBodyPointerDown}
      onKeyDown={(e) => {
        if (e.key === "Enter" || e.key === " ") onSelect();
      }}
      style={{ left: `${leftPx}px`, width: `${widthPx}px` }}
      className={`group absolute top-1 bottom-1 flex cursor-grab select-none items-center overflow-hidden rounded-lg border px-2 text-left transition-colors active:cursor-grabbing ${
        TONE_CLASS[tone]
      } ${selected ? "ring-2 ring-[#22D3EE] z-20" : "hover:brightness-110"}`}
    >
      {/* Left Trim Handle */}
      {onTrimStartEnd && (
        <div
          role="slider"
          aria-label={`Trim đầu ${label}`}
          aria-valuenow={startMs}
          onPointerDown={handleTrimLeftPointerDown}
          className="absolute bottom-0 left-0 top-0 w-2 cursor-ew-resize bg-white/10 hover:bg-[#22D3EE]"
        />
      )}

      <div className="min-w-0 flex-1 pl-1 pr-1">
        <div className="flex items-center gap-1">
          <p className="truncate text-[11px] font-medium text-white">{label}</p>
          {transitionBadge && transitionBadge !== "none" && (
            <span className="shrink-0 rounded bg-black/50 px-1 text-[8px] font-mono text-[#22D3EE]">
              {transitionBadge}
            </span>
          )}
        </div>
        {subLabel && (
          <p className="truncate font-mono text-[9px] text-zinc-300">{subLabel}</p>
        )}
        {tone === "audio" && (
          <div className="mt-0.5 flex h-2 items-end gap-[2px] opacity-60">
            {[4, 8, 6, 10, 5, 9, 7, 4, 8, 6].map((h, i) => (
              <span
                key={i}
                className="w-0.5 flex-1 rounded-full bg-[#22D3EE]"
                style={{ height: `${h}px` }}
              />
            ))}
          </div>
        )}
      </div>

      {/* Right Trim Handle */}
      {onTrimEndEnd && (
        <div
          role="slider"
          aria-label={`Trim cuối ${label}`}
          aria-valuenow={startMs + durationMs}
          onPointerDown={handleTrimRightPointerDown}
          className="absolute bottom-0 right-0 top-0 w-2 cursor-ew-resize bg-white/10 hover:bg-[#22D3EE]"
        />
      )}
    </div>
  );
}
