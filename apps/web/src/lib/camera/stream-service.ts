import { CameraDeviceService } from "@/lib/camera/device-service";
import { CameraPermissionService } from "@/lib/camera/permission-service";
import type {
  CameraCapabilities,
  CameraErrorInfo,
  CameraResolutionPreset,
} from "@/lib/camera/types";

const RESOLUTION_DIMENSIONS: Record<
  CameraResolutionPreset,
  { width: number; height: number; frameRate: number }
> = {
  low: { width: 640, height: 480, frameRate: 24 },
  medium: { width: 1280, height: 720, frameRate: 30 },
  high: { width: 1920, height: 1080, frameRate: 30 },
};

export interface StartStreamParams {
  facingMode: "user" | "environment";
  deviceId?: string | null;
  resolution: CameraResolutionPreset;
  withAudio: boolean;
}

export interface StartStreamResult {
  stream: MediaStream | null;
  capabilities: CameraCapabilities;
  audioGranted: boolean;
  audioNotice: string | null;
  error: CameraErrorInfo | null;
}

export class CameraStreamService {
  private activeStream: MediaStream | null = null;

  getStream(): MediaStream | null {
    return this.activeStream;
  }

  stopStream(): void {
    if (!this.activeStream) return;
    for (const track of this.activeStream.getTracks()) {
      try {
        track.stop();
      } catch {
        // Ignore already stopped tracks
      }
    }
    this.activeStream = null;
  }

  async startStream(params: StartStreamParams): Promise<StartStreamResult> {
    this.stopStream();
    const dims = RESOLUTION_DIMENSIONS[params.resolution];

    const buildVideoConstraints = (useExactDevice: boolean): MediaTrackConstraints => {
      const base: MediaTrackConstraints = {
        width: { ideal: dims.width },
        height: { ideal: dims.height },
        frameRate: { ideal: dims.frameRate, max: 30 },
      };
      if (useExactDevice && params.deviceId) {
        base.deviceId = { exact: params.deviceId };
      } else {
        base.facingMode = { ideal: params.facingMode };
      }
      return base;
    };

    const audioConstraint: boolean | MediaTrackConstraints = params.withAudio
      ? { echoCancellation: true, noiseSuppression: true, autoGainControl: true }
      : false;

    let res = await CameraPermissionService.requestCameraStream({
      video: buildVideoConstraints(Boolean(params.deviceId)),
      audio: audioConstraint,
    });

    // Fallback nếu deviceId cụ thể hoặc constraint bị OVERCONSTRAINED
    if (!res.stream && res.error?.code === "OVERCONSTRAINED") {
      res = await CameraPermissionService.requestCameraStream({
        video: { facingMode: { ideal: params.facingMode } },
        audio: audioConstraint,
      });
    }

    if (res.stream) {
      this.activeStream = res.stream;
    }

    return {
      stream: res.stream,
      capabilities: CameraDeviceService.inspectCapabilities(res.stream),
      audioGranted: res.audioGranted,
      audioNotice: res.audioNotice,
      error: res.error,
    };
  }

  async setTorch(enabled: boolean): Promise<boolean> {
    const track = this.activeStream?.getVideoTracks()[0];
    if (!track) return false;
    const caps = track.getCapabilities?.() as Record<string, unknown> | undefined;
    if (!caps || !caps.torch) return false;
    try {
      await track.applyConstraints({
        advanced: [{ torch: enabled } as MediaTrackConstraintSet],
      });
      return true;
    } catch {
      return false;
    }
  }

  async setHardwareZoom(zoomLevel: number): Promise<boolean> {
    const track = this.activeStream?.getVideoTracks()[0];
    if (!track) return false;
    const caps = track.getCapabilities?.() as
      | { zoom?: { min?: number; max?: number } }
      | undefined;
    if (!caps?.zoom || typeof caps.zoom.min !== "number" || typeof caps.zoom.max !== "number") {
      return false;
    }
    const clamped = Math.min(caps.zoom.max, Math.max(caps.zoom.min, zoomLevel));
    try {
      await track.applyConstraints({
        advanced: [{ zoom: clamped } as MediaTrackConstraintSet],
      });
      return true;
    } catch {
      return false;
    }
  }
}
