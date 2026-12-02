export type AspectRatioPreset = "9:16" | "16:9" | "1:1" | "4:5" | "3:4" | "custom";

export type VideoEditorToolTab =
  | "media"
  | "audio"
  | "text"
  | "stickers"
  | "effects"
  | "transitions"
  | "filters";

export const SPEED_OPTIONS = [0.25, 0.5, 0.75, 1, 1.25, 1.5, 2, 3, 4] as const;
export type SpeedOption = (typeof SPEED_OPTIONS)[number];

export type TransitionType =
  | "none"
  | "fade"
  | "dissolve"
  | "slide_left"
  | "slide_right"
  | "zoom"
  | "wipe";

export type TextPresetId =
  | "modern"
  | "minimal"
  | "bold"
  | "neon"
  | "subtitle"
  | "cinematic"
  | "social";

export type TextAnimationId =
  | "none"
  | "fade_in"
  | "fade_out"
  | "slide_in"
  | "slide_out"
  | "zoom_in"
  | "zoom_out"
  | "pop_up";

export interface ColorAdjustments {
  brightness: number; // -50..50
  contrast: number; // -50..50
  saturation: number; // -50..50
  temperature: number; // -50..50
  tint: number; // -50..50
  highlights: number; // -50..50
  shadows: number; // -50..50
  fade: number; // 0..50
  vignette: number; // 0..100
}

export interface CropRectNormalized {
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface ClipTransform {
  x: number; // normalized -1..1
  y: number; // normalized -1..1
  scale: number; // 0.1..5
  rotation: number; // -360..360 deg
  opacity: number; // 0..1
  flipH: boolean;
  flipV: boolean;
  fitMode: "fit" | "fill";
  crop: CropRectNormalized;
}

export interface EditorVideoClip {
  clipId: string;
  trackId: "video-main" | "video-overlay";
  kind: "VIDEO" | "IMAGE";
  title: string;
  sourceMediaId: string | null;
  previewUrl: string;
  timelineStartMs: number;
  timelineDurationMs: number;
  sourceStartMs: number;
  sourceEndMs: number;
  sourceDurationMs: number;
  speed: number;
  volume: number;
  muteOriginal: boolean;
  transform: ClipTransform;
  color: ColorAdjustments;
  filterPreset: string;
  filterIntensity: number;
  effects: string[];
  transitionIn: TransitionType;
  transitionOut: TransitionType;
  transitionDurationMs: number;
}

export interface EditorAudioClip {
  clipId: string;
  trackId: "audio-main";
  title: string;
  sourceMediaId: string | null;
  previewUrl: string;
  timelineStartMs: number;
  timelineDurationMs: number;
  sourceStartMs: number;
  sourceEndMs: number;
  sourceDurationMs: number;
  volume: number;
  fadeInMs: number;
  fadeOutMs: number;
  muted: boolean;
  isDetached?: boolean;
}

export interface EditorOverlayItem {
  overlayId: string;
  trackId: "overlay-text" | "overlay-effects";
  kind: "TEXT" | "STICKER" | "SUBTITLE" | "EFFECT";
  content: string;
  startMs: number;
  endMs: number;
  x: number; // 0..1
  y: number; // 0..1
  scale: number;
  rotation: number;
  opacity: number;
  color: string;
  bgColor: string;
  fontFamily: string;
  fontSize: number;
  fontWeight: number;
  textAlign: "left" | "center" | "right";
  letterSpacing: number;
  lineHeight: number;
  shadow: boolean;
  outline: boolean;
  preset: TextPresetId;
  animation: TextAnimationId;
  animationDurationMs: number;
}

export interface TimelineState {
  videoClips: EditorVideoClip[];
  overlayClips: EditorVideoClip[];
  audioClips: EditorAudioClip[];
  overlays: EditorOverlayItem[];
  globalFilterPreset: string;
}

export type SelectionTarget =
  | { type: "canvas" }
  | { type: "video"; clipId: string }
  | { type: "overlay_clip"; clipId: string }
  | { type: "audio"; clipId: string }
  | { type: "overlay"; overlayId: string };

export interface MediaLibraryAsset {
  assetId: string;
  mediaId: string | null;
  kind: "VIDEO" | "IMAGE" | "AUDIO";
  title: string;
  previewUrl: string;
  thumbnailUrl?: string | null;
  durationMs: number;
  width: number;
  height: number;
  sizeBytes: number;
  mimeType: string;
  status: "UPLOADING" | "PROCESSING" | "READY" | "FAILED" | "LOCAL_CAMERA";
  origin: "DEVICE" | "VYRO_MEDIA" | "CAMERA_STUDIO";
}

export interface VideoProjectOut {
  id: string;
  user_id: string;
  project_type: string;
  title: string;
  description?: string | null;
  canvas_width: number;
  canvas_height: number;
  fps: number;
  aspect_ratio: AspectRatioPreset;
  duration_ms: number;
  timeline_json: Record<string, unknown>;
  render_status: string;
  rendered_media_id?: string | null;
  created_at: string;
  updated_at: string;
}

export interface VideoProjectAssetOut {
  id: string;
  project_id: string;
  media_id: string;
  asset_type: "VIDEO" | "IMAGE" | "AUDIO";
  title: string;
  metadata_json: Record<string, unknown>;
  public_url?: string | null;
  thumbnail_url?: string | null;
  media_status?: string | null;
  created_at: string;
}

export interface VideoExportOut {
  id: string;
  project_id: string;
  user_id: string;
  status:
    | "QUEUED"
    | "VALIDATING"
    | "PROCESSING"
    | "UPLOADING"
    | "COMPLETED"
    | "FAILED"
    | "CANCELED";
  progress: number;
  output_media_id?: string | null;
  output_format: string;
  resolution: "720p" | "1080p";
  fps: 30 | 60;
  quality: "standard" | "high";
  aspect_ratio: AspectRatioPreset;
  filename: string;
  output_url?: string | null;
  thumbnail_url?: string | null;
  error_message?: string | null;
  ffmpeg_available: boolean;
  started_at?: string | null;
  completed_at?: string | null;
  created_at: string;
}
