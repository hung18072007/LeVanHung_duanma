import type { CameraCapabilities, CameraDeviceInfo } from "@/lib/camera/types";

function inferFacingHint(label: string): "user" | "environment" | "unknown" {
  const lower = label.toLowerCase();
  if (/(front|user|facetime|selfie|trước)/i.test(lower)) return "user";
  if (/(back|rear|environment|world|sau|wide|ultra)/i.test(lower)) return "environment";
  return "unknown";
}

export const CameraDeviceService = {
  async listDevices(): Promise<{
    videoInputs: CameraDeviceInfo[];
    audioInputs: CameraDeviceInfo[];
  }> {
    if (typeof navigator === "undefined" || !navigator.mediaDevices?.enumerateDevices) {
      return { videoInputs: [], audioInputs: [] };
    }
    const devices = await navigator.mediaDevices.enumerateDevices();
    const videoInputs: CameraDeviceInfo[] = [];
    const audioInputs: CameraDeviceInfo[] = [];

    let vIdx = 1;
    let aIdx = 1;
    for (const d of devices) {
      if (d.kind === "videoinput") {
        const label = d.label?.trim() || `Camera ${vIdx}`;
        videoInputs.push({
          deviceId: d.deviceId,
          label,
          kind: "videoinput",
          facingHint: inferFacingHint(label),
        });
        vIdx += 1;
      } else if (d.kind === "audioinput") {
        const label = d.label?.trim() || `Microphone ${aIdx}`;
        audioInputs.push({
          deviceId: d.deviceId,
          label,
          kind: "audioinput",
        });
        aIdx += 1;
      }
    }
    return { videoInputs, audioInputs };
  },

  inspectCapabilities(stream: MediaStream | null): CameraCapabilities {
    const track = stream?.getVideoTracks()[0];
    const settings = track?.getSettings?.() as Record<string, unknown> | undefined;
    const rawCaps = (track?.getCapabilities?.() ?? {}) as Record<string, unknown>;

    const zoomCap = rawCaps.zoom as { min?: number; max?: number; step?: number } | undefined;
    const zoomSupported =
      Boolean(zoomCap) &&
      typeof zoomCap?.min === "number" &&
      typeof zoomCap?.max === "number" &&
      zoomCap.max > zoomCap.min;

    const facingRaw = settings?.facingMode;
    const facingMode =
      facingRaw === "user" || facingRaw === "environment" ? facingRaw : "unknown";

    let webgl2Supported = false;
    if (typeof document !== "undefined") {
      try {
        const c = document.createElement("canvas");
        webgl2Supported = Boolean(c.getContext("webgl2"));
      } catch {
        webgl2Supported = false;
      }
    }

    return {
      torchSupported: Boolean(rawCaps.torch),
      zoomSupported,
      zoomMin: zoomSupported && zoomCap?.min ? zoomCap.min : 1,
      zoomMax: zoomSupported && zoomCap?.max ? zoomCap.max : 1,
      zoomStep: zoomSupported && zoomCap?.step ? zoomCap.step : 0.1,
      facingMode,
      mediaRecorderSupported: typeof MediaRecorder !== "undefined",
      pauseResumeSupported:
        typeof MediaRecorder !== "undefined" &&
        typeof MediaRecorder.prototype?.pause === "function" &&
        typeof MediaRecorder.prototype?.resume === "function",
      webgl2Supported,
      offscreenCanvasSupported: typeof OffscreenCanvas !== "undefined",
    };
  },
};
