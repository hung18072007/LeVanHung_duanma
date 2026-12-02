import { FilterCatalogService } from "@/lib/camera/filter-catalog";
import { CameraFilterService } from "@/lib/camera/filter-engine";
import { getClipEndMs, sourceTimeFromTimeline } from "@/lib/video-editor/timeline-engine";
import type {
  ColorAdjustments,
  EditorAudioClip,
  EditorOverlayItem,
  EditorVideoClip,
  TimelineState,
} from "@/types/video-editor";

export interface ActiveClipRenderFrame {
  clip: EditorVideoClip;
  sourceTimeMs: number;
  transitionOpacity: number;
  transitionTranslateX: number;
  transitionScale: number;
  clipPathInsetRightPct: number;
  cssFilter: string;
}

export interface ActiveOverlayRenderFrame {
  overlay: EditorOverlayItem;
  opacity: number;
  scale: number;
  translateY: number;
}

export function buildClipCssFilter(
  filterPresetId: string,
  filterIntensity: number,
  color: ColorAdjustments,
  effects: string[] = []
): string {
  const preset = FilterCatalogService.byId(filterPresetId || "original");
  const baseCss = CameraFilterService.buildCssFilter(preset, filterIntensity, {
    brightness: color.brightness,
    contrast: color.contrast - color.fade * 0.4,
    saturation: color.saturation,
  });

  const extras: string[] = baseCss !== "none" ? [baseCss] : [];
  if (color.temperature > 2) {
    extras.push(`sepia(${(color.temperature / 200).toFixed(3)})`);
  } else if (color.temperature < -2) {
    extras.push(`hue-rotate(${(color.temperature * 0.4).toFixed(1)}deg)`);
  }
  if (Math.abs(color.tint) > 2) {
    extras.push(`hue-rotate(${(color.tint * 0.8).toFixed(1)}deg)`);
  }
  if (color.highlights !== 0) {
    extras.push(`brightness(${(1 + color.highlights / 250).toFixed(3)})`);
  }
  if (color.shadows !== 0) {
    extras.push(`contrast(${(1 - color.shadows / 250).toFixed(3)})`);
  }
  if (effects.includes("blur")) {
    extras.push("blur(3px)");
  }
  return extras.length > 0 ? extras.join(" ") : "none";
}

function computeClipTransitionState(clip: EditorVideoClip, timelineMs: number) {
  let opacity = clip.transform.opacity;
  let translateX = 0;
  let scale = 1;
  let clipPathInsetRightPct = 0;

  const elapsed = timelineMs - clip.timelineStartMs;
  const remaining = getClipEndMs(clip) - timelineMs;
  const tDur = Math.max(100, clip.transitionDurationMs || 400);

  if (clip.transitionIn !== "none" && elapsed < tDur) {
    const p = Math.max(0, Math.min(1, elapsed / tDur));
    if (clip.transitionIn === "fade" || clip.transitionIn === "dissolve") opacity *= p;
    if (clip.transitionIn === "slide_left") translateX = (1 - p) * 100;
    if (clip.transitionIn === "slide_right") translateX = -(1 - p) * 100;
    if (clip.transitionIn === "zoom") scale = 0.72 + 0.28 * p;
    if (clip.transitionIn === "wipe") clipPathInsetRightPct = (1 - p) * 100;
  }

  if (clip.transitionOut !== "none" && remaining < tDur) {
    const p = Math.max(0, Math.min(1, remaining / tDur));
    if (clip.transitionOut === "fade" || clip.transitionOut === "dissolve") opacity *= p;
  }

  return { opacity, translateX, scale, clipPathInsetRightPct };
}

export function resolveActiveVideoClipsAt(
  timeline: TimelineState,
  timelineMs: number
): ActiveClipRenderFrame[] {
  const all = [...timeline.videoClips, ...timeline.overlayClips];
  const active: ActiveClipRenderFrame[] = [];
  for (const clip of all) {
    if (timelineMs >= clip.timelineStartMs && timelineMs <= getClipEndMs(clip)) {
      const tr = computeClipTransitionState(clip, timelineMs);
      const effectivePreset =
        clip.filterPreset && clip.filterPreset !== "original"
          ? clip.filterPreset
          : timeline.globalFilterPreset;
      active.push({
        clip,
        sourceTimeMs: sourceTimeFromTimeline(clip, timelineMs),
        transitionOpacity: tr.opacity,
        transitionTranslateX: tr.translateX,
        transitionScale: tr.scale,
        clipPathInsetRightPct: tr.clipPathInsetRightPct,
        cssFilter: buildClipCssFilter(
          effectivePreset,
          clip.filterIntensity,
          clip.color,
          clip.effects
        ),
      });
    }
  }
  return active;
}

export function resolveActiveOverlaysAt(
  timeline: TimelineState,
  timelineMs: number
): ActiveOverlayRenderFrame[] {
  const active: ActiveOverlayRenderFrame[] = [];
  for (const overlay of timeline.overlays) {
    if (timelineMs < overlay.startMs || timelineMs > overlay.endMs) continue;
    const elapsed = timelineMs - overlay.startMs;
    const remaining = overlay.endMs - timelineMs;
    const animDur = Math.max(1, overlay.animationDurationMs || 350);

    let opacity = overlay.opacity;
    let scale = overlay.scale;
    let translateY = 0;

    if (overlay.animation === "fade_in" && elapsed < animDur) {
      opacity *= elapsed / animDur;
    } else if (overlay.animation === "fade_out" && remaining < animDur) {
      opacity *= remaining / animDur;
    } else if (overlay.animation === "slide_in" && elapsed < animDur) {
      translateY = (1 - elapsed / animDur) * 24;
      opacity *= elapsed / animDur;
    } else if (overlay.animation === "slide_out" && remaining < animDur) {
      translateY = -(1 - remaining / animDur) * 24;
      opacity *= remaining / animDur;
    } else if (overlay.animation === "zoom_in" && elapsed < animDur) {
      scale *= 0.65 + 0.35 * (elapsed / animDur);
    } else if (overlay.animation === "zoom_out" && remaining < animDur) {
      scale *= 0.65 + 0.35 * (remaining / animDur);
    } else if (overlay.animation === "pop_up" && elapsed < animDur) {
      const t = elapsed / animDur;
      scale *= t < 0.7 ? 0.5 + (t / 0.7) * 0.62 : 1.12 - ((t - 0.7) / 0.3) * 0.12;
    }

    active.push({ overlay, opacity, scale, translateY });
  }
  return active;
}

export function computeAudioVolumeAt(clip: EditorAudioClip, timelineMs: number): number {
  if (clip.muted) return 0;
  if (timelineMs < clip.timelineStartMs || timelineMs > getClipEndMs(clip)) return 0;

  let factor = 1;
  const elapsed = timelineMs - clip.timelineStartMs;
  const remaining = getClipEndMs(clip) - timelineMs;

  if (clip.fadeInMs > 0 && elapsed < clip.fadeInMs) {
    factor *= Math.max(0, Math.min(1, elapsed / clip.fadeInMs));
  }
  if (clip.fadeOutMs > 0 && remaining < clip.fadeOutMs) {
    factor *= Math.max(0, Math.min(1, remaining / clip.fadeOutMs));
  }
  return Math.max(0, Math.min(1, clip.volume * factor));
}
