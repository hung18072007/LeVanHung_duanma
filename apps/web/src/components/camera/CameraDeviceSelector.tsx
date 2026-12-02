"use client";

import { RefreshCw, Video } from "lucide-react";

import type { CameraCapabilities, CameraDeviceInfo } from "@/lib/camera/types";

export interface CameraDeviceSelectorProps {
  devices: CameraDeviceInfo[];
  activeDeviceId: string | null;
  facingMode: "user" | "environment";
  capabilities: CameraCapabilities;
  zoom: number;
  onSelectDevice: (deviceId: string) => void;
  onFlipCamera: () => void;
  onZoomChange: (zoom: number) => void;
  disabled?: boolean;
}

export function CameraDeviceSelector({
  devices,
  activeDeviceId,
  facingMode,
  capabilities,
  zoom,
  onSelectDevice,
  onFlipCamera,
  onZoomChange,
  disabled = false,
}: CameraDeviceSelectorProps) {
  return (
    <div className="flex flex-col items-end gap-2">
      {/* Hardware optical/sensor zoom: chỉ hiển thị khi thiết bị thực sự hỗ trợ zoom */}
      {capabilities.zoomSupported && (
        <div className="flex flex-col items-center gap-1.5 rounded-2xl border border-white/15 bg-[#12121C]/80 px-2 py-2.5 backdrop-blur-md">
          <span className="font-mono text-[10px] text-[#22D3EE]">{zoom.toFixed(1)}x</span>
          <input
            type="range"
            aria-label="Zoom phần cứng"
            min={capabilities.zoomMin}
            max={capabilities.zoomMax}
            step={capabilities.zoomStep}
            value={zoom}
            disabled={disabled}
            onChange={(e) => onZoomChange(Number(e.target.value))}
            className="h-24 accent-[#22D3EE] [writing-mode:vertical-lr] rotate-180"
          />
        </div>
      )}

      <div className="flex items-center gap-1.5">
        {devices.length > 1 && (
          <div className="relative">
            <select
              aria-label="Chọn thiết bị camera"
              value={activeDeviceId ?? ""}
              disabled={disabled}
              onChange={(e) => {
                if (e.target.value) onSelectDevice(e.target.value);
              }}
              className="h-9 max-w-[140px] appearance-none rounded-full border border-white/15 bg-black/60 pl-7 pr-3 text-[11px] text-white backdrop-blur-md focus:border-[#8B5CF6] focus:outline-none"
            >
              {devices.map((d) => (
                <option key={d.deviceId} value={d.deviceId} className="bg-[#12121C] text-white">
                  {d.label}
                </option>
              ))}
            </select>
            <Video className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-zinc-400" />
          </div>
        )}

        <button
          type="button"
          disabled={disabled}
          onClick={onFlipCamera}
          aria-label={`Đổi camera (hiện tại: ${facingMode === "user" ? "Trước" : "Sau"})`}
          title={facingMode === "user" ? "Chuyển sang Camera sau" : "Chuyển sang Camera trước"}
          className="flex h-10 w-10 items-center justify-center rounded-full border border-white/15 bg-[#12121C]/80 text-white backdrop-blur-md transition-transform hover:bg-white/15 active:scale-95 disabled:opacity-50"
        >
          <RefreshCw className="h-4 w-4" />
        </button>
      </div>
    </div>
  );
}
