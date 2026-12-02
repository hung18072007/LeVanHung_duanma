"use client";

import { formatDurationMs } from "@/lib/media-validation";

export interface RecordingTimerProps {
  elapsedMs: number;
  maxDurationSec: number;
  paused: boolean;
  estimatedBytes?: number;
}

export function RecordingTimer({
  elapsedMs,
  maxDurationSec,
  paused,
  estimatedBytes = 0,
}: RecordingTimerProps) {
  const maxMs = Math.max(1000, maxDurationSec * 1000);
  const pct = Math.min(100, (elapsedMs / maxMs) * 100);
  const mb = (estimatedBytes / (1024 * 1024)).toFixed(1);

  return (
    <div
      role="status"
      aria-live="polite"
      className="mx-auto flex w-full max-w-xs flex-col items-center gap-1.5"
    >
      <div className="inline-flex items-center gap-2 rounded-full border border-rose-500/40 bg-black/75 px-3 py-1 text-xs font-mono text-white backdrop-blur-md">
        <span
          className={`h-2 w-2 rounded-full ${
            paused ? "bg-amber-400" : "bg-rose-500 animate-pulse"
          }`}
        />
        <span>{formatDurationMs(elapsedMs)}</span>
        <span className="text-zinc-400">/ {formatDurationMs(maxMs)}</span>
        {estimatedBytes > 0 && <span className="text-[#22D3EE]">· {mb}MB</span>}
        {paused && <span className="text-amber-300">(Tạm dừng)</span>}
      </div>

      <div className="h-1.5 w-full overflow-hidden rounded-full bg-white/15">
        <div
          className="h-full bg-gradient-to-r from-[#8B5CF6] to-rose-500 transition-[width] duration-200"
          style={{ width: `${pct}%` }}
        />
      </div>
    </div>
  );
}
