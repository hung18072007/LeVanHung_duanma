"use client";

import { Film, ImageIcon, Trash2, X } from "lucide-react";
import { useState } from "react";

import type { CapturedMediaItem } from "@/lib/camera/types";
import { formatBytes, formatDurationMs } from "@/lib/media-validation";

export interface CaptureGalleryProps {
  items: CapturedMediaItem[];
  onSelect: (item: CapturedMediaItem) => void;
  onDelete: (id: string) => void;
  onClearAll: () => void;
}

export function CaptureGallery({
  items,
  onSelect,
  onDelete,
  onClearAll,
}: CaptureGalleryProps) {
  const [drawerOpen, setDrawerOpen] = useState(false);

  const latest = items[0];

  return (
    <>
      <button
        type="button"
        onClick={() => items.length > 0 && setDrawerOpen(true)}
        disabled={items.length === 0}
        aria-label="Mở thư viện vừa chụp/quay"
        className="relative flex h-11 w-11 items-center justify-center overflow-hidden rounded-xl border border-white/20 bg-black/60 text-white backdrop-blur-md transition-transform hover:scale-105 disabled:opacity-40"
      >
        {latest ? (
          latest.kind === "IMAGE" ? (
            /* eslint-disable-next-line @next/next/no-img-element */
            <img src={latest.objectUrl} alt="Ảnh vừa chụp" className="h-full w-full object-cover" />
          ) : (
            <Film className="h-5 w-5 text-[#22D3EE]" />
          )
        ) : (
          <ImageIcon className="h-5 w-5 text-zinc-400" />
        )}
        {items.length > 0 && (
          <span className="absolute -right-1 -top-1 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-[#8B5CF6] px-1 text-[10px] font-bold text-white">
            {items.length}
          </span>
        )}
      </button>

      {drawerOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Thư viện tạm phiên quay"
          className="fixed inset-0 z-50 flex items-end justify-center bg-black/75 sm:items-center sm:p-4 backdrop-blur-sm"
        >
          <div className="w-full max-w-lg rounded-t-3xl sm:rounded-3xl border border-white/15 bg-[#12121C] p-5 text-white space-y-4 max-h-[82dvh] overflow-y-auto">
            <div className="flex items-center justify-between border-b border-white/10 pb-3">
              <div>
                <h3 className="font-display text-base font-bold">Nội dung vừa ghi hình ({items.length})</h3>
                <p className="text-xs text-zinc-400">Chỉ lưu tạm trên trình duyệt cho tới khi bạn xác nhận tải lên.</p>
              </div>
              <div className="flex items-center gap-2">
                {items.length > 0 && (
                  <button
                    type="button"
                    onClick={() => {
                      onClearAll();
                      setDrawerOpen(false);
                    }}
                    className="inline-flex items-center gap-1 rounded-full bg-rose-500/20 px-2.5 py-1 text-xs text-rose-300 hover:bg-rose-500/30"
                  >
                    <Trash2 className="h-3.5 w-3.5" /> Xóa hết
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => setDrawerOpen(false)}
                  aria-label="Đóng thư viện"
                  className="rounded-full bg-white/10 p-2 hover:bg-white/20"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
              {items.map((item) => (
                <div
                  key={item.id}
                  className="group relative overflow-hidden rounded-2xl border border-white/10 bg-[#1B1B29]"
                >
                  <button
                    type="button"
                    onClick={() => {
                      onSelect(item);
                      setDrawerOpen(false);
                    }}
                    className="block w-full text-left"
                  >
                    <div className="aspect-[3/4] w-full bg-black">
                      {item.kind === "IMAGE" ? (
                        /* eslint-disable-next-line @next/next/no-img-element */
                        <img
                          src={item.objectUrl}
                          alt={item.filename}
                          className="h-full w-full object-cover"
                        />
                      ) : (
                        <video
                          src={item.objectUrl}
                          muted
                          playsInline
                          className="h-full w-full object-cover"
                        />
                      )}
                    </div>
                    <div className="p-2 text-[11px] text-zinc-300 space-y-0.5">
                      <p className="truncate font-medium">
                        {item.kind === "VIDEO" && item.durationMs
                          ? `Video · ${formatDurationMs(item.durationMs)}`
                          : `Ảnh · ${item.aspectRatio}`}
                      </p>
                      <p className="font-mono text-[10px] text-zinc-400">
                        {formatBytes(item.sizeBytes)}
                      </p>
                    </div>
                  </button>

                  <button
                    type="button"
                    aria-label={`Xóa ${item.filename}`}
                    onClick={() => onDelete(item.id)}
                    className="absolute right-1.5 top-1.5 rounded-full bg-black/70 p-1.5 text-zinc-300 hover:bg-rose-500 hover:text-white"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </>
  );
}
