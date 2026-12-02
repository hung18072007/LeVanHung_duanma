"use client";

export interface TimelineTrackProps {
  label: string;
  trackWidthPx: number;
  heightClass?: string;
  onDropAsset?: (assetId: string) => void;
  children: React.ReactNode;
}

export function TimelineTrack({
  label,
  trackWidthPx,
  heightClass = "h-12",
  onDropAsset,
  children,
}: TimelineTrackProps) {
  return (
    <div className="flex border-b border-white/10">
      <div className="sticky left-0 z-20 flex w-20 shrink-0 items-center border-r border-white/10 bg-[#12121C] px-2 font-mono text-[10px] font-semibold text-zinc-400">
        {label}
      </div>
      <div
        onDragOver={(e) => {
          if (onDropAsset) e.preventDefault();
        }}
        onDrop={(e) => {
          if (!onDropAsset) return;
          e.preventDefault();
          const id = e.dataTransfer.getData("application/vyro-asset");
          if (id) onDropAsset(id);
        }}
        className={`relative ${heightClass} bg-[#09090F]/70`}
        style={{ width: `${trackWidthPx}px` }}
      >
        {children}
      </div>
    </div>
  );
}
