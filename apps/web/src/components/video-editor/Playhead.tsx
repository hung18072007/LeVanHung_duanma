"use client";

export interface PlayheadProps {
  playheadMs: number;
  pxPerSecond: number;
}

export function Playhead({ playheadMs, pxPerSecond }: PlayheadProps) {
  const leftPx = (playheadMs / 1000) * pxPerSecond;
  return (
    <div
      aria-hidden="true"
      className="pointer-events-none absolute bottom-0 top-0 z-30 w-0.5 bg-[#22D3EE]"
      style={{ left: `${leftPx}px` }}
    >
      <div className="-ml-1.5 h-3 w-3.5 rounded-b-sm bg-[#22D3EE] shadow" />
    </div>
  );
}
