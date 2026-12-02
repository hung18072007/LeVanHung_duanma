"use client";

import { X } from "lucide-react";

import type { CameraCapabilities, CameraSettings } from "@/lib/camera/types";

export interface CameraSettingsPanelProps {
  open: boolean;
  settings: CameraSettings;
  capabilities: CameraCapabilities;
  onChange: (next: CameraSettings) => void;
  onClose: () => void;
}

export function CameraSettingsPanel({
  open,
  settings,
  capabilities,
  onChange,
  onClose,
}: CameraSettingsPanelProps) {
  if (!open) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Cài đặt Camera Studio"
      className="fixed inset-0 z-50 flex items-end justify-center bg-black/70 p-0 sm:items-center sm:p-4 backdrop-blur-sm"
    >
      <div className="w-full max-w-lg rounded-t-3xl sm:rounded-3xl border border-white/15 bg-[#12121C] p-5 text-white shadow-2xl space-y-4 max-h-[88dvh] overflow-y-auto">
        <div className="flex items-center justify-between border-b border-white/10 pb-3">
          <div>
            <h2 className="font-display text-base font-bold">Cài đặt Camera Studio</h2>
            <p className="text-xs text-zinc-400">
              Cấu hình độ phân giải, định dạng đầu ra và giới hạn ghi hình
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Đóng cài đặt"
            className="rounded-full bg-white/10 p-2 hover:bg-white/20"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="space-y-4 text-sm">
          <div>
            <p className="mb-1.5 text-xs font-medium text-zinc-300">Độ phân giải Camera</p>
            <div className="grid grid-cols-3 gap-2">
              {(
                [
                  ["low", "Thấp (480p)"],
                  ["medium", "Chuẩn (720p)"],
                  ["high", "Cao (1080p)"],
                ] as const
              ).map(([val, label]) => (
                <button
                  key={val}
                  type="button"
                  onClick={() => onChange({ ...settings, resolution: val })}
                  className={`rounded-xl border px-3 py-2 text-xs font-medium ${
                    settings.resolution === val
                      ? "border-[#8B5CF6] bg-[#8B5CF6]/20 text-white"
                      : "border-white/10 bg-[#1B1B29] text-zinc-300"
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <label className="space-y-1 text-xs">
              <span className="text-zinc-300">Định dạng ảnh chụp</span>
              <select
                value={settings.photoFormat}
                onChange={(e) =>
                  onChange({
                    ...settings,
                    photoFormat: e.target.value as "image/webp" | "image/jpeg",
                  })
                }
                className="w-full rounded-xl border border-white/10 bg-[#1B1B29] px-3 py-2 text-xs text-white"
              >
                <option value="image/webp">WebP (Nhẹ, tối ưu web)</option>
                <option value="image/jpeg">JPEG (Tương thích tối đa)</option>
              </select>
            </label>

            <label className="space-y-1 text-xs">
              <span className="text-zinc-300">Thời lượng quay tối đa</span>
              <select
                value={settings.maxRecordingSec}
                onChange={(e) =>
                  onChange({
                    ...settings,
                    maxRecordingSec: Number(e.target.value) as 15 | 30 | 60 | 120 | 180,
                  })
                }
                className="w-full rounded-xl border border-white/10 bg-[#1B1B29] px-3 py-2 text-xs text-white"
              >
                <option value={15}>15 giây</option>
                <option value={30}>30 giây</option>
                <option value={60}>60 giây</option>
                <option value={120}>120 giây</option>
                <option value={180}>180 giây</option>
              </select>
            </label>
          </div>

          <div className="space-y-2.5 rounded-2xl border border-white/10 bg-[#1B1B29]/70 p-3.5 text-xs">
            <label className="flex items-center justify-between gap-2">
              <span>Thu âm từ Microphone khi quay Video</span>
              <input
                type="checkbox"
                checked={settings.audioEnabled}
                onChange={(e) => onChange({ ...settings, audioEnabled: e.target.checked })}
                className="h-4 w-4 accent-[#8B5CF6]"
              />
            </label>
            <label className="flex items-center justify-between gap-2">
              <span>Lật gương khi xem trước Camera trước</span>
              <input
                type="checkbox"
                checked={settings.mirrorFrontPreview}
                onChange={(e) => onChange({ ...settings, mirrorFrontPreview: e.target.checked })}
                className="h-4 w-4 accent-[#8B5CF6]"
              />
            </label>
            <label className="flex items-center justify-between gap-2">
              <span>Giữ hướng gương khi lưu ảnh/video Camera trước</span>
              <input
                type="checkbox"
                checked={settings.mirrorFrontOutput}
                onChange={(e) => onChange({ ...settings, mirrorFrontOutput: e.target.checked })}
                className="h-4 w-4 accent-[#8B5CF6]"
              />
            </label>
          </div>

          <div className="rounded-2xl border border-white/10 bg-black/40 p-3 font-mono text-[11px] text-zinc-400 space-y-1">
            <p className="text-zinc-200 font-semibold">Khả năng trình duyệt & thiết bị</p>
            <p>MediaRecorder: {capabilities.mediaRecorderSupported ? "Hỗ trợ" : "Không hỗ trợ"}</p>
            <p>Pause/Resume: {capabilities.pauseResumeSupported ? "Hỗ trợ" : "Không hỗ trợ"}</p>
            <p>Hardware Zoom: {capabilities.zoomSupported ? `${capabilities.zoomMin}x–${capabilities.zoomMax}x` : "Không khả dụng"}</p>
            <p>Torch Flash: {capabilities.torchSupported ? "Hỗ trợ" : "Không khả dụng"}</p>
            <p>WebGL2 / OffscreenCanvas: {capabilities.webgl2Supported ? "WebGL2" : "Canvas 2D"} / {capabilities.offscreenCanvasSupported ? "Có" : "Không"}</p>
          </div>
        </div>
      </div>
    </div>
  );
}
