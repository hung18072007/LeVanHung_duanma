import type {
  CameraAspectRatio,
  CameraResolutionPreset,
  CameraSettings,
} from "@/lib/camera/types";

const SETTINGS_STORAGE_KEY = "vyro_camera_settings_v1";

export const DEFAULT_CAMERA_SETTINGS: CameraSettings = {
  aspectRatio: "9:16",
  resolution: "medium",
  countdownSec: 0,
  gridEnabled: true,
  audioEnabled: true,
  mirrorFrontPreview: true,
  mirrorFrontOutput: true,
  photoFormat: "image/webp",
  photoQuality: 0.9,
  maxRecordingSec: 60,
  maxRecordingSizeMb: 100,
};

const VALID_ASPECTS: CameraAspectRatio[] = ["9:16", "1:1", "4:3", "16:9"];
const VALID_RES: CameraResolutionPreset[] = ["low", "medium", "high"];
const VALID_COUNTDOWN = [0, 3, 5, 10] as const;
const VALID_DURATIONS = [15, 30, 60, 120, 180] as const;

export function sanitizeCameraSettings(raw: Partial<CameraSettings> | null | undefined): CameraSettings {
  if (!raw) return { ...DEFAULT_CAMERA_SETTINGS };
  return {
    aspectRatio: VALID_ASPECTS.includes(raw.aspectRatio as CameraAspectRatio)
      ? (raw.aspectRatio as CameraAspectRatio)
      : DEFAULT_CAMERA_SETTINGS.aspectRatio,
    resolution: VALID_RES.includes(raw.resolution as CameraResolutionPreset)
      ? (raw.resolution as CameraResolutionPreset)
      : DEFAULT_CAMERA_SETTINGS.resolution,
    countdownSec: (VALID_COUNTDOWN as readonly number[]).includes(Number(raw.countdownSec))
      ? (Number(raw.countdownSec) as 0 | 3 | 5 | 10)
      : DEFAULT_CAMERA_SETTINGS.countdownSec,
    gridEnabled: typeof raw.gridEnabled === "boolean" ? raw.gridEnabled : DEFAULT_CAMERA_SETTINGS.gridEnabled,
    audioEnabled:
      typeof raw.audioEnabled === "boolean" ? raw.audioEnabled : DEFAULT_CAMERA_SETTINGS.audioEnabled,
    mirrorFrontPreview:
      typeof raw.mirrorFrontPreview === "boolean"
        ? raw.mirrorFrontPreview
        : DEFAULT_CAMERA_SETTINGS.mirrorFrontPreview,
    mirrorFrontOutput:
      typeof raw.mirrorFrontOutput === "boolean"
        ? raw.mirrorFrontOutput
        : DEFAULT_CAMERA_SETTINGS.mirrorFrontOutput,
    photoFormat:
      raw.photoFormat === "image/jpeg" || raw.photoFormat === "image/webp"
        ? raw.photoFormat
        : DEFAULT_CAMERA_SETTINGS.photoFormat,
    photoQuality:
      typeof raw.photoQuality === "number" && Number.isFinite(raw.photoQuality)
        ? Math.max(0.5, Math.min(0.95, raw.photoQuality))
        : DEFAULT_CAMERA_SETTINGS.photoQuality,
    maxRecordingSec: (VALID_DURATIONS as readonly number[]).includes(Number(raw.maxRecordingSec))
      ? (Number(raw.maxRecordingSec) as 15 | 30 | 60 | 120 | 180)
      : DEFAULT_CAMERA_SETTINGS.maxRecordingSec,
    maxRecordingSizeMb:
      typeof raw.maxRecordingSizeMb === "number" && Number.isFinite(raw.maxRecordingSizeMb)
        ? Math.max(10, Math.min(250, raw.maxRecordingSizeMb))
        : DEFAULT_CAMERA_SETTINGS.maxRecordingSizeMb,
  };
}

export const CameraSettingsService = {
  load(): CameraSettings {
    if (typeof window === "undefined") return { ...DEFAULT_CAMERA_SETTINGS };
    try {
      const raw = window.localStorage.getItem(SETTINGS_STORAGE_KEY);
      if (!raw) return { ...DEFAULT_CAMERA_SETTINGS };
      return sanitizeCameraSettings(JSON.parse(raw) as Partial<CameraSettings>);
    } catch {
      return { ...DEFAULT_CAMERA_SETTINGS };
    }
  },

  save(settings: CameraSettings): CameraSettings {
    const clean = sanitizeCameraSettings(settings);
    if (typeof window !== "undefined") {
      try {
        window.localStorage.setItem(SETTINGS_STORAGE_KEY, JSON.stringify(clean));
      } catch {
        // Ignore storage quota errors for non-critical settings
      }
    }
    return clean;
  },
};
