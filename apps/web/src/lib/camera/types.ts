export type CameraMode = "PHOTO" | "VIDEO" | "QUICK";

export type CameraAspectRatio = "9:16" | "1:1" | "4:3" | "16:9";

export type CameraResolutionPreset = "low" | "medium" | "high";

export type CameraState =
  | "IDLE_PERMISSION"
  | "INITIALIZING"
  | "READY"
  | "COUNTDOWN"
  | "RECORDING"
  | "PAUSED"
  | "CAPTURED"
  | "PROCESSING"
  | "UPLOADING"
  | "UPLOAD_FAILED"
  | "NO_CAMERA"
  | "UNSUPPORTED"
  | "ERROR";

export type CameraErrorCode =
  | "PERMISSION_DENIED"
  | "NO_CAMERA"
  | "NO_MICROPHONE"
  | "DEVICE_IN_USE"
  | "OVERCONSTRAINED"
  | "UNSUPPORTED_BROWSER"
  | "INSECURE_CONTEXT"
  | "RECORDER_UNSUPPORTED"
  | "UNKNOWN";

export interface CameraErrorInfo {
  code: CameraErrorCode;
  title: string;
  message: string;
  recoverable: boolean;
}

export interface CameraDeviceInfo {
  deviceId: string;
  label: string;
  kind: "videoinput" | "audioinput";
  facingHint?: "user" | "environment" | "unknown";
}

export interface CameraCapabilities {
  torchSupported: boolean;
  zoomSupported: boolean;
  zoomMin: number;
  zoomMax: number;
  zoomStep: number;
  facingMode: "user" | "environment" | "unknown";
  mediaRecorderSupported: boolean;
  pauseResumeSupported: boolean;
  webgl2Supported: boolean;
  offscreenCanvasSupported: boolean;
}

export interface CameraSettings {
  aspectRatio: CameraAspectRatio;
  resolution: CameraResolutionPreset;
  countdownSec: 0 | 3 | 5 | 10;
  gridEnabled: boolean;
  audioEnabled: boolean;
  mirrorFrontPreview: boolean;
  mirrorFrontOutput: boolean;
  photoFormat: "image/webp" | "image/jpeg";
  photoQuality: number;
  maxRecordingSec: 15 | 30 | 60 | 120 | 180;
  maxRecordingSizeMb: number;
}

export type FilterCategory = "color" | "lighting" | "creative";

export interface FilterEffectOverlay {
  grain?: number;
  glow?: number;
  vignette?: number;
  tintColor?: string;
  tintAlpha?: number;
  edgeBlur?: number;
}

export interface FilterPresetConfig {
  brightness?: number;
  contrast?: number;
  saturate?: number;
  sepia?: number;
  grayscale?: number;
  hueRotateDeg?: number;
  blurPx?: number;
  overlay?: FilterEffectOverlay;
}

export interface FilterPreset {
  id: string;
  name: string;
  category: FilterCategory;
  description: string;
  preview: string;
  intensity: number;
  supported_modes: CameraMode[];
  configuration: FilterPresetConfig;
  is_enabled: boolean;
}

export interface LightingAdjustments {
  brightness: number; // -30..+30
  contrast: number; // -30..+30
  saturation: number; // -40..+40
}

export interface CapturedSegment {
  id: string;
  blob: Blob;
  mimeType: string;
  durationMs: number;
}

export interface CapturedMediaItem {
  id: string;
  kind: "IMAGE" | "VIDEO";
  blob: Blob;
  objectUrl: string;
  mimeType: string;
  filename: string;
  sizeBytes: number;
  width: number;
  height: number;
  aspectRatio: CameraAspectRatio;
  durationMs?: number;
  filterId: string;
  filterIntensity: number;
  createdAt: number;
  segmentsCount?: number;
}

export interface CameraUploadResult {
  mediaId: string;
  status: "READY";
  previewUrl?: string;
  publicUrl?: string;
  thumbnailUrl?: string;
}

/**
 * Kiến trúc chuẩn bị cho Story Mode / Multi-clip tương lai (chưa bật UI publish trong Prompt 07).
 */
export interface FutureStoryDraftPlan {
  storyId: string;
  ttlHours: 24;
  clips: {
    clipId: string;
    durationMs: number;
    filterId: string;
    aspectRatio: CameraAspectRatio;
  }[];
}
