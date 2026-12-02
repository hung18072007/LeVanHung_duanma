import type {
  AspectRatioPreset,
  ClipTransform,
  ColorAdjustments,
  CropRectNormalized,
  EditorAudioClip,
  EditorOverlayItem,
  EditorVideoClip,
  TimelineState,
} from "@/types/video-editor";

export const ASPECT_RATIO_DIMENSIONS: Record<
  Exclude<AspectRatioPreset, "custom">,
  { width: number; height: number; label: string }
> = {
  "9:16": { width: 1080, height: 1920, label: "9:16 Dọc (Reels/Shorts)" },
  "16:9": { width: 1920, height: 1080, label: "16:9 Ngang (YouTube)" },
  "1:1": { width: 1080, height: 1080, label: "1:1 Vuông" },
  "4:5": { width: 1080, height: 1350, label: "4:5 Chân dung IG" },
  "3:4": { width: 1080, height: 1440, label: "3:4 Cổ điển" },
};

export const DEFAULT_COLOR_ADJUSTMENTS: ColorAdjustments = {
  brightness: 0,
  contrast: 0,
  saturation: 0,
  temperature: 0,
  tint: 0,
  highlights: 0,
  shadows: 0,
  fade: 0,
  vignette: 0,
};

export const DEFAULT_CLIP_TRANSFORM: ClipTransform = {
  x: 0,
  y: 0,
  scale: 1,
  rotation: 0,
  opacity: 1,
  flipH: false,
  flipV: false,
  fitMode: "fit",
  crop: { x: 0, y: 0, width: 1, height: 1 },
};

export const EMPTY_TIMELINE_STATE: TimelineState = {
  videoClips: [],
  overlayClips: [],
  audioClips: [],
  overlays: [],
  globalFilterPreset: "original",
};

export const MAX_TIMELINE_MS = 180_000;
const MIN_CLIP_DURATION_MS = 300;

export function getClipEndMs(clip: { timelineStartMs: number; timelineDurationMs: number }): number {
  return clip.timelineStartMs + clip.timelineDurationMs;
}

export function calculateTimelineDurationMs(timeline: TimelineState): number {
  const allEnds = [
    ...timeline.videoClips.map(getClipEndMs),
    ...timeline.overlayClips.map(getClipEndMs),
    ...timeline.audioClips.map(getClipEndMs),
    ...timeline.overlays.map((o) => o.endMs),
    0,
  ];
  return Math.max(...allEnds);
}

/**
 * Quy đổi vị trí thời gian trên timeline thành vị trí tương ứng bên trong source media gốc.
 */
export function sourceTimeFromTimeline(
  clip: Pick<EditorVideoClip, "timelineStartMs" | "timelineDurationMs" | "sourceStartMs" | "sourceEndMs" | "speed">,
  timelineMs: number
): number {
  const localMs = Math.max(0, Math.min(clip.timelineDurationMs, timelineMs - clip.timelineStartMs));
  const rawSourceMs = clip.sourceStartMs + Math.round(localMs * clip.speed);
  return Math.max(clip.sourceStartMs, Math.min(clip.sourceEndMs, rawSourceMs));
}

/**
 * Tìm điểm snap (bám nam châm) gần các mép clip hoặc playhead trong bán kính ngưỡng ms.
 */
export function computeMagneticSnapMs(
  candidateMs: number,
  timeline: TimelineState,
  excludeClipId: string | null,
  playheadMs: number,
  thresholdMs = 180
): number {
  const anchors: number[] = [0, playheadMs];
  for (const c of [...timeline.videoClips, ...timeline.overlayClips]) {
    if (c.clipId === excludeClipId) continue;
    anchors.push(c.timelineStartMs, getClipEndMs(c));
  }
  for (const a of timeline.audioClips) {
    if (a.clipId === excludeClipId) continue;
    anchors.push(a.timelineStartMs, getClipEndMs(a));
  }

  let best = candidateMs;
  let bestDist = thresholdMs + 1;
  for (const anchor of anchors) {
    const dist = Math.abs(candidateMs - anchor);
    if (dist <= thresholdMs && dist < bestDist) {
      bestDist = dist;
      best = anchor;
    }
  }
  return Math.max(0, best);
}

export function addClipToTimeline(
  timeline: TimelineState,
  input: {
    kind: "VIDEO" | "IMAGE";
    title: string;
    sourceMediaId: string | null;
    previewUrl: string;
    durationMs: number;
    trackId?: "video-main" | "video-overlay";
    startAtMs?: number;
  }
): { timeline: TimelineState; clipId: string } {
  const trackId = input.trackId ?? "video-main";
  const targetList = trackId === "video-main" ? timeline.videoClips : timeline.overlayClips;
  const appendStart =
    input.startAtMs ??
    targetList.reduce((acc, c) => Math.max(acc, getClipEndMs(c)), 0);

  const safeDur = Math.max(MIN_CLIP_DURATION_MS, Math.min(MAX_TIMELINE_MS, input.durationMs));
  const clampedDur = Math.min(safeDur, Math.max(MIN_CLIP_DURATION_MS, MAX_TIMELINE_MS - appendStart));
  const clipId = `vclip_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`;

  const newClip: EditorVideoClip = {
    clipId,
    trackId,
    kind: input.kind,
    title: input.title,
    sourceMediaId: input.sourceMediaId,
    previewUrl: input.previewUrl,
    timelineStartMs: Math.max(0, appendStart),
    timelineDurationMs: clampedDur,
    sourceStartMs: 0,
    sourceEndMs: clampedDur,
    sourceDurationMs: safeDur,
    speed: 1,
    volume: 1,
    muteOriginal: input.kind === "IMAGE",
    transform: { ...DEFAULT_CLIP_TRANSFORM, crop: { ...DEFAULT_CLIP_TRANSFORM.crop } },
    color: { ...DEFAULT_COLOR_ADJUSTMENTS },
    filterPreset: "original",
    filterIntensity: 100,
    effects: [],
    transitionIn: "none",
    transitionOut: "none",
    transitionDurationMs: 400,
  };

  return {
    clipId,
    timeline:
      trackId === "video-main"
        ? { ...timeline, videoClips: [...timeline.videoClips, newClip] }
        : { ...timeline, overlayClips: [...timeline.overlayClips, newClip] },
  };
}

function updateVideoTrackList(
  timeline: TimelineState,
  clipId: string,
  updater: (list: EditorVideoClip[]) => EditorVideoClip[]
): TimelineState {
  if (timeline.videoClips.some((c) => c.clipId === clipId)) {
    return { ...timeline, videoClips: updater(timeline.videoClips) };
  }
  if (timeline.overlayClips.some((c) => c.clipId === clipId)) {
    return { ...timeline, overlayClips: updater(timeline.overlayClips) };
  }
  return timeline;
}

export function removeClipFromTimeline(timeline: TimelineState, clipId: string): TimelineState {
  return updateVideoTrackList(timeline, clipId, (list) =>
    list.filter((c) => c.clipId !== clipId)
  );
}

export function moveClipOnTimeline(
  timeline: TimelineState,
  clipId: string,
  nextStartMs: number
): TimelineState {
  const clampedStart = Math.max(0, Math.min(MAX_TIMELINE_MS - MIN_CLIP_DURATION_MS, Math.round(nextStartMs)));
  return updateVideoTrackList(timeline, clipId, (list) =>
    list
      .map((c) =>
        c.clipId === clipId
          ? {
              ...c,
              timelineStartMs: clampedStart,
              timelineDurationMs: Math.min(
                c.timelineDurationMs,
                Math.max(MIN_CLIP_DURATION_MS, MAX_TIMELINE_MS - clampedStart)
              ),
            }
          : c
      )
      .sort((a, b) => a.timelineStartMs - b.timelineStartMs)
  );
}

export function trimClipStart(
  timeline: TimelineState,
  clipId: string,
  newTimelineStartMs: number
): TimelineState {
  return updateVideoTrackList(timeline, clipId, (list) =>
    list.map((c) => {
      if (c.clipId !== clipId) return c;
      const oldEnd = getClipEndMs(c);
      const maxStart = oldEnd - MIN_CLIP_DURATION_MS;
      const desiredStart = Math.max(0, Math.min(maxStart, Math.round(newTimelineStartMs)));
      const deltaTimeline = desiredStart - c.timelineStartMs;
      const nextSourceStart =
        c.kind === "IMAGE"
          ? 0
          : Math.max(0, Math.min(c.sourceEndMs - Math.round(MIN_CLIP_DURATION_MS * c.speed), c.sourceStartMs + Math.round(deltaTimeline * c.speed)));
      const actualDelta =
        c.kind === "IMAGE"
          ? deltaTimeline
          : Math.round((nextSourceStart - c.sourceStartMs) / c.speed);
      const nextStart = c.timelineStartMs + actualDelta;
      const nextDur = Math.max(MIN_CLIP_DURATION_MS, oldEnd - nextStart);
      return {
        ...c,
        timelineStartMs: nextStart,
        timelineDurationMs: nextDur,
        sourceStartMs: nextSourceStart,
      };
    })
  );
}

export function trimClipEnd(
  timeline: TimelineState,
  clipId: string,
  newTimelineEndMs: number
): TimelineState {
  return updateVideoTrackList(timeline, clipId, (list) =>
    list.map((c) => {
      if (c.clipId !== clipId) return c;
      const minEnd = c.timelineStartMs + MIN_CLIP_DURATION_MS;
      const maxSourceDurationMs =
        c.kind === "IMAGE"
          ? MAX_TIMELINE_MS
          : Math.round((c.sourceDurationMs - c.sourceStartMs) / c.speed);
      const maxEnd = Math.min(MAX_TIMELINE_MS, c.timelineStartMs + maxSourceDurationMs);
      const nextEnd = Math.max(minEnd, Math.min(maxEnd, Math.round(newTimelineEndMs)));
      const nextDur = nextEnd - c.timelineStartMs;
      const nextSourceEnd =
        c.kind === "IMAGE"
          ? nextDur
          : Math.min(c.sourceDurationMs, c.sourceStartMs + Math.round(nextDur * c.speed));
      return {
        ...c,
        timelineDurationMs: nextDur,
        sourceEndMs: nextSourceEnd,
      };
    })
  );
}

/**
 * Chia đôi clip tại playheadMs mà không thay đổi source media gốc.
 */
export function splitClipAtPlayhead(
  timeline: TimelineState,
  clipId: string,
  playheadMs: number
): { timeline: TimelineState; rightClipId: string | null } {
  let rightClipId: string | null = null;
  const next = updateVideoTrackList(timeline, clipId, (list) => {
    const out: EditorVideoClip[] = [];
    for (const c of list) {
      if (c.clipId !== clipId) {
        out.push(c);
        continue;
      }
      const clipEnd = getClipEndMs(c);
      if (
        playheadMs <= c.timelineStartMs + MIN_CLIP_DURATION_MS ||
        playheadMs >= clipEnd - MIN_CLIP_DURATION_MS
      ) {
        out.push(c);
        continue;
      }

      const leftDur = playheadMs - c.timelineStartMs;
      const rightDur = clipEnd - playheadMs;
      const splitSourceMs =
        c.kind === "IMAGE"
          ? 0
          : Math.min(c.sourceEndMs, c.sourceStartMs + Math.round(leftDur * c.speed));

      const leftClip: EditorVideoClip = {
        ...c,
        timelineDurationMs: leftDur,
        sourceEndMs: c.kind === "IMAGE" ? leftDur : splitSourceMs,
      };
      rightClipId = `${c.clipId}_s${Date.now().toString(36).slice(-3)}`;
      const rightClip: EditorVideoClip = {
        ...c,
        clipId: rightClipId,
        timelineStartMs: playheadMs,
        timelineDurationMs: rightDur,
        sourceStartMs: splitSourceMs,
        sourceEndMs: c.kind === "IMAGE" ? rightDur : c.sourceEndMs,
        transform: { ...c.transform, crop: { ...c.transform.crop } },
        color: { ...c.color },
        effects: [...c.effects],
      };
      out.push(leftClip, rightClip);
    }
    return out;
  });
  return { timeline: next, rightClipId };
}

export function duplicateClipOnTimeline(
  timeline: TimelineState,
  clipId: string
): { timeline: TimelineState; clonedId: string | null } {
  let clonedId: string | null = null;
  const next = updateVideoTrackList(timeline, clipId, (list) => {
    const target = list.find((c) => c.clipId === clipId);
    if (!target) return list;
    const end = getClipEndMs(target);
    if (end + MIN_CLIP_DURATION_MS > MAX_TIMELINE_MS) return list;
    clonedId = `${target.clipId}_dup_${Math.random().toString(36).slice(2, 5)}`;
    const clone: EditorVideoClip = {
      ...target,
      clipId: clonedId,
      timelineStartMs: end,
      timelineDurationMs: Math.min(target.timelineDurationMs, MAX_TIMELINE_MS - end),
      transform: { ...target.transform, crop: { ...target.transform.crop } },
      color: { ...target.color },
      effects: [...target.effects],
    };
    return [...list, clone].sort((a, b) => a.timelineStartMs - b.timelineStartMs);
  });
  return { timeline: next, clonedId };
}

export function reorderClipsOnTrack(
  timeline: TimelineState,
  trackId: "video-main" | "video-overlay",
  fromIndex: number,
  toIndex: number
): TimelineState {
  const source = trackId === "video-main" ? timeline.videoClips : timeline.overlayClips;
  if (
    fromIndex < 0 ||
    toIndex < 0 ||
    fromIndex >= source.length ||
    toIndex >= source.length ||
    fromIndex === toIndex
  ) {
    return timeline;
  }
  const ordered = [...source];
  const [moved] = ordered.splice(fromIndex, 1);
  ordered.splice(toIndex, 0, moved);

  let cursor = 0;
  const packed = ordered.map((c) => {
    const updated = { ...c, timelineStartMs: cursor };
    cursor += c.timelineDurationMs;
    return updated;
  });

  return trackId === "video-main"
    ? { ...timeline, videoClips: packed }
    : { ...timeline, overlayClips: packed };
}

export function replaceClipMedia(
  timeline: TimelineState,
  clipId: string,
  replacement: {
    sourceMediaId: string | null;
    previewUrl: string;
    title: string;
    kind: "VIDEO" | "IMAGE";
    sourceDurationMs: number;
  }
): TimelineState {
  return updateVideoTrackList(timeline, clipId, (list) =>
    list.map((c) => {
      if (c.clipId !== clipId) return c;
      const dur = Math.min(c.timelineDurationMs, Math.max(MIN_CLIP_DURATION_MS, replacement.sourceDurationMs));
      return {
        ...c,
        sourceMediaId: replacement.sourceMediaId,
        previewUrl: replacement.previewUrl,
        title: replacement.title,
        kind: replacement.kind,
        sourceStartMs: 0,
        sourceEndMs: dur,
        sourceDurationMs: replacement.sourceDurationMs,
        timelineDurationMs: dur,
      };
    })
  );
}

export function updateClipSpeed(
  timeline: TimelineState,
  clipId: string,
  nextSpeed: number
): TimelineState {
  const safeSpeed = Math.max(0.25, Math.min(4.0, nextSpeed));
  return updateVideoTrackList(timeline, clipId, (list) =>
    list.map((c) => {
      if (c.clipId !== clipId) return c;
      const sourceSpan = Math.max(MIN_CLIP_DURATION_MS, c.sourceEndMs - c.sourceStartMs);
      const nextDuration = Math.max(
        MIN_CLIP_DURATION_MS,
        Math.min(MAX_TIMELINE_MS - c.timelineStartMs, Math.round(sourceSpan / safeSpeed))
      );
      return {
        ...c,
        speed: safeSpeed,
        timelineDurationMs: nextDuration,
      };
    })
  );
}

export function updateClipProperties(
  timeline: TimelineState,
  clipId: string,
  updater: (clip: EditorVideoClip) => EditorVideoClip
): TimelineState {
  return updateVideoTrackList(timeline, clipId, (list) =>
    list.map((c) => (c.clipId === clipId ? updater(c) : c))
  );
}

export function addAudioClip(
  timeline: TimelineState,
  input: {
    title: string;
    sourceMediaId: string | null;
    previewUrl: string;
    durationMs: number;
    startAtMs?: number;
  }
): { timeline: TimelineState; clipId: string } {
  const start = input.startAtMs ?? 0;
  const dur = Math.max(MIN_CLIP_DURATION_MS, Math.min(MAX_TIMELINE_MS - start, input.durationMs));
  const clipId = `aclip_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`;
  const nextClip: EditorAudioClip = {
    clipId,
    trackId: "audio-main",
    title: input.title,
    sourceMediaId: input.sourceMediaId,
    previewUrl: input.previewUrl,
    timelineStartMs: start,
    timelineDurationMs: dur,
    sourceStartMs: 0,
    sourceEndMs: dur,
    sourceDurationMs: Math.max(dur, input.durationMs),
    volume: 0.8,
    fadeInMs: 0,
    fadeOutMs: 0,
    muted: false,
  };
  return {
    clipId,
    timeline: { ...timeline, audioClips: [...timeline.audioClips, nextClip] },
  };
}

export function splitAudioClipAtPlayhead(
  timeline: TimelineState,
  clipId: string,
  playheadMs: number
): TimelineState {
  const out: EditorAudioClip[] = [];
  for (const a of timeline.audioClips) {
    if (a.clipId !== clipId) {
      out.push(a);
      continue;
    }
    const end = getClipEndMs(a);
    if (playheadMs <= a.timelineStartMs + MIN_CLIP_DURATION_MS || playheadMs >= end - MIN_CLIP_DURATION_MS) {
      out.push(a);
      continue;
    }
    const leftDur = playheadMs - a.timelineStartMs;
    const splitSrc = a.sourceStartMs + leftDur;
    out.push(
      { ...a, timelineDurationMs: leftDur, sourceEndMs: splitSrc },
      {
        ...a,
        clipId: `${a.clipId}_s${Date.now().toString(36).slice(-3)}`,
        timelineStartMs: playheadMs,
        timelineDurationMs: end - playheadMs,
        sourceStartMs: splitSrc,
      }
    );
  }
  return { ...timeline, audioClips: out };
}

export function updateAudioClip(
  timeline: TimelineState,
  clipId: string,
  patch: Partial<EditorAudioClip>
): TimelineState {
  return {
    ...timeline,
    audioClips: timeline.audioClips.map((a) => (a.clipId === clipId ? { ...a, ...patch } : a)),
  };
}

export function removeAudioClip(timeline: TimelineState, clipId: string): TimelineState {
  return {
    ...timeline,
    audioClips: timeline.audioClips.filter((a) => a.clipId !== clipId),
  };
}

export function addOverlayItem(
  timeline: TimelineState,
  partial: Partial<EditorOverlayItem> & Pick<EditorOverlayItem, "kind" | "content">
): { timeline: TimelineState; overlayId: string } {
  const overlayId = `ov_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`;
  const startMs = Math.max(0, partial.startMs ?? 0);
  const endMs = Math.min(MAX_TIMELINE_MS, Math.max(startMs + 500, partial.endMs ?? startMs + 3000));
  const item: EditorOverlayItem = {
    overlayId,
    trackId: partial.kind === "EFFECT" ? "overlay-effects" : "overlay-text",
    kind: partial.kind,
    content: partial.content,
    startMs,
    endMs,
    x: partial.x ?? 0.5,
    y: partial.y ?? (partial.kind === "SUBTITLE" ? 0.84 : 0.5),
    scale: partial.scale ?? 1,
    rotation: partial.rotation ?? 0,
    opacity: partial.opacity ?? 1,
    color: partial.color ?? "#FFFFFF",
    bgColor: partial.bgColor ?? (partial.kind === "SUBTITLE" ? "rgba(0,0,0,0.6)" : "transparent"),
    fontFamily: partial.fontFamily ?? "sans-serif",
    fontSize: partial.fontSize ?? (partial.kind === "STICKER" ? 54 : 32),
    fontWeight: partial.fontWeight ?? 700,
    textAlign: partial.textAlign ?? "center",
    letterSpacing: partial.letterSpacing ?? 0,
    lineHeight: partial.lineHeight ?? 1.25,
    shadow: partial.shadow ?? true,
    outline: partial.outline ?? false,
    preset: partial.preset ?? "modern",
    animation: partial.animation ?? "none",
    animationDurationMs: partial.animationDurationMs ?? 350,
  };
  return {
    overlayId,
    timeline: { ...timeline, overlays: [...timeline.overlays, item] },
  };
}

export function updateOverlayItem(
  timeline: TimelineState,
  overlayId: string,
  patch: Partial<EditorOverlayItem>
): TimelineState {
  return {
    ...timeline,
    overlays: timeline.overlays.map((o) => (o.overlayId === overlayId ? { ...o, ...patch } : o)),
  };
}

export function removeOverlayItem(timeline: TimelineState, overlayId: string): TimelineState {
  return {
    ...timeline,
    overlays: timeline.overlays.filter((o) => o.overlayId !== overlayId),
  };
}

function parseSrtTimestampMs(raw: string): number | null {
  const m = raw.trim().match(/^(\d{2}):(\d{2}):(\d{2})[,.](\d{3})$/);
  if (!m) return null;
  const [, hh, mm, ss, ms] = m;
  return (
    Number(hh) * 3_600_000 + Number(mm) * 60_000 + Number(ss) * 1000 + Number(ms)
  );
}

/**
 * Parse file phụ đề .SRT chuẩn thành danh sách EditorOverlayItem (SUBTITLE).
 */
export function parseSrtSubtitles(srtText: string): EditorOverlayItem[] {
  const blocks = srtText.trim().split(/\r?\n\r?\n+/);
  const items: EditorOverlayItem[] = [];
  for (let i = 0; i < blocks.length; i++) {
    const lines = blocks[i].split(/\r?\n/).map((l) => l.trim()).filter(Boolean);
    const timeLine = lines.find((l) => l.includes("-->"));
    if (!timeLine) continue;
    const [startRaw, endRaw] = timeLine.split("-->");
    const startMs = parseSrtTimestampMs(startRaw);
    const endMs = parseSrtTimestampMs(endRaw);
    if (startMs === null || endMs === null || endMs <= startMs) continue;
    const textLines = lines.slice(lines.indexOf(timeLine) + 1);
    const content = textLines.join(" ").trim();
    if (!content) continue;
    items.push({
      overlayId: `sub_${Date.now()}_${i}`,
      trackId: "overlay-text",
      kind: "SUBTITLE",
      content,
      startMs: Math.min(MAX_TIMELINE_MS, startMs),
      endMs: Math.min(MAX_TIMELINE_MS, endMs),
      x: 0.5,
      y: 0.85,
      scale: 1,
      rotation: 0,
      opacity: 1,
      color: "#FFFFFF",
      bgColor: "rgba(9,9,15,0.72)",
      fontFamily: "sans-serif",
      fontSize: 26,
      fontWeight: 600,
      textAlign: "center",
      letterSpacing: 0,
      lineHeight: 1.3,
      shadow: true,
      outline: false,
      preset: "subtitle",
      animation: "fade_in",
      animationDurationMs: 200,
    });
  }
  return items;
}

export interface HistoryStack<T> {
  past: T[];
  present: T;
  future: T[];
}

export function createHistory<T>(initial: T): HistoryStack<T> {
  return { past: [], present: initial, future: [] };
}

export function pushHistory<T>(stack: HistoryStack<T>, next: T, maxSize = 50): HistoryStack<T> {
  const past = [...stack.past.slice(-(maxSize - 1)), stack.present];
  return { past, present: next, future: [] };
}

export function undoHistory<T>(stack: HistoryStack<T>): HistoryStack<T> {
  if (stack.past.length === 0) return stack;
  const previous = stack.past[stack.past.length - 1];
  return {
    past: stack.past.slice(0, -1),
    present: previous,
    future: [stack.present, ...stack.future],
  };
}

export function redoHistory<T>(stack: HistoryStack<T>): HistoryStack<T> {
  if (stack.future.length === 0) return stack;
  const next = stack.future[0];
  return {
    past: [...stack.past, stack.present],
    present: next,
    future: stack.future.slice(1),
  };
}

function serializeClip(c: EditorVideoClip, idx: number): Record<string, unknown> {
  return {
    clip_id: c.clipId,
    source_media_id: c.sourceMediaId,
    track_id: c.trackId,
    kind: c.kind,
    title: c.title,
    start_ms: c.timelineStartMs,
    end_ms: getClipEndMs(c),
    trim_in_ms: c.sourceStartMs,
    trim_out_ms: c.sourceEndMs,
    source_duration_ms: c.sourceDurationMs,
    speed: c.speed,
    volume: c.volume,
    mute_original: c.muteOriginal,
    x: c.transform.x,
    y: c.transform.y,
    scale: c.transform.scale,
    rotation: c.transform.rotation,
    opacity: c.transform.opacity,
    flip_h: c.transform.flipH,
    flip_v: c.transform.flipV,
    fit_mode: c.transform.fitMode,
    crop_json: c.transform.crop,
    color_adjustments: c.color,
    filter_preset: c.filterPreset,
    filter_intensity: c.filterIntensity,
    effects: c.effects,
    transition: c.transitionIn === "slide_left" ? "slide_left" : c.transitionIn,
    transition_out: c.transitionOut,
    transition_duration_ms: c.transitionDurationMs,
    z_index: idx,
  };
}

export function serializeTimelineToApi(timeline: TimelineState): Record<string, unknown> {
  return {
    tracks_video: timeline.videoClips.map((c, idx) => serializeClip(c, idx)),
    tracks_overlay: timeline.overlayClips.map((c, idx) => serializeClip(c, idx + 1)),
    tracks_audio: timeline.audioClips.map((a) => ({
      clip_id: a.clipId,
      source_media_id: a.sourceMediaId,
      track_id: a.trackId,
      title: a.title,
      start_ms: a.timelineStartMs,
      end_ms: getClipEndMs(a),
      trim_in_ms: a.sourceStartMs,
      trim_out_ms: a.sourceEndMs,
      volume: a.volume,
      fade_in_ms: a.fadeInMs,
      fade_out_ms: a.fadeOutMs,
      muted: a.muted,
      is_detached: Boolean(a.isDetached),
    })),
    overlays: timeline.overlays.map((o) => ({
      overlay_id: o.overlayId,
      track_id: o.trackId,
      kind: o.kind,
      content: o.content,
      start_ms: o.startMs,
      end_ms: o.endMs,
      x: o.x,
      y: o.y,
      scale: o.scale,
      rotation: o.rotation,
      opacity: o.opacity,
      color: o.color,
      bg_color: o.bgColor,
      font_family: o.fontFamily,
      font_size: o.fontSize,
      font_weight: o.fontWeight,
      text_align: o.textAlign,
      letter_spacing: o.letterSpacing,
      line_height: o.lineHeight,
      shadow: o.shadow,
      outline: o.outline,
      preset: o.preset,
      animation: o.animation,
      animation_duration_ms: o.animationDurationMs,
    })),
    filter_preset: timeline.globalFilterPreset,
  };
}

function hydrateClip(
  raw: Record<string, unknown>,
  defaultTrack: "video-main" | "video-overlay",
  mediaUrlMap: Record<string, string>
): EditorVideoClip {
  const startMs = Number(raw.start_ms ?? 0);
  const endMs = Math.max(startMs + MIN_CLIP_DURATION_MS, Number(raw.end_ms ?? startMs + 3000));
  const mediaId = raw.source_media_id ? String(raw.source_media_id) : null;
  const trimIn = Number(raw.trim_in_ms ?? 0);
  const trimOut = Number(raw.trim_out_ms ?? trimIn + (endMs - startMs));
  const rawColor = (raw.color_adjustments as Partial<ColorAdjustments> | undefined) ?? {};
  return {
    clipId: String(raw.clip_id ?? `clip_${Math.random().toString(36).slice(2, 7)}`),
    trackId: defaultTrack,
    kind: raw.kind === "IMAGE" ? "IMAGE" : "VIDEO",
    title: String(raw.title ?? "Clip"),
    sourceMediaId: mediaId,
    previewUrl: (mediaId && mediaUrlMap[mediaId]) || "",
    timelineStartMs: startMs,
    timelineDurationMs: endMs - startMs,
    sourceStartMs: trimIn,
    sourceEndMs: trimOut,
    sourceDurationMs: Math.max(trimOut, Number(raw.source_duration_ms ?? trimOut)),
    speed: Number(raw.speed ?? 1),
    volume: Number(raw.volume ?? 1),
    muteOriginal: Boolean(raw.mute_original ?? false),
    transform: {
      x: Number(raw.x ?? 0),
      y: Number(raw.y ?? 0),
      scale: Number(raw.scale ?? 1),
      rotation: Number(raw.rotation ?? 0),
      opacity: Number(raw.opacity ?? 1),
      flipH: Boolean(raw.flip_h ?? false),
      flipV: Boolean(raw.flip_v ?? false),
      fitMode: raw.fit_mode === "fill" ? "fill" : "fit",
      crop: (raw.crop_json as CropRectNormalized | undefined) ?? {
        x: 0,
        y: 0,
        width: 1,
        height: 1,
      },
    },
    color: { ...DEFAULT_COLOR_ADJUSTMENTS, ...rawColor },
    filterPreset: String(raw.filter_preset ?? "original"),
    filterIntensity: Number(raw.filter_intensity ?? 100),
    effects: Array.isArray(raw.effects) ? raw.effects.map(String) : [],
    transitionIn: (raw.transition as EditorVideoClip["transitionIn"]) ?? "none",
    transitionOut: (raw.transition_out as EditorVideoClip["transitionOut"]) ?? "none",
    transitionDurationMs: Number(raw.transition_duration_ms ?? 400),
  };
}

export function deserializeTimelineFromApi(
  raw: Record<string, unknown> | null | undefined,
  mediaUrlMap: Record<string, string> = {}
): TimelineState {
  if (!raw) return { ...EMPTY_TIMELINE_STATE };
  const rawVideo = Array.isArray(raw.tracks_video)
    ? (raw.tracks_video as Record<string, unknown>[])
    : [];
  const rawOverlayClips = Array.isArray(raw.tracks_overlay)
    ? (raw.tracks_overlay as Record<string, unknown>[])
    : [];
  const rawAudio = Array.isArray(raw.tracks_audio)
    ? (raw.tracks_audio as Record<string, unknown>[])
    : [];
  const rawOverlays = Array.isArray(raw.overlays)
    ? (raw.overlays as Record<string, unknown>[])
    : [];

  return {
    videoClips: rawVideo.map((c) => hydrateClip(c, "video-main", mediaUrlMap)),
    overlayClips: rawOverlayClips.map((c) => hydrateClip(c, "video-overlay", mediaUrlMap)),
    audioClips: rawAudio.map((a) => {
      const startMs = Number(a.start_ms ?? 0);
      const endMs = Math.max(startMs + 300, Number(a.end_ms ?? startMs + 5000));
      const mediaId = a.source_media_id ? String(a.source_media_id) : null;
      return {
        clipId: String(a.clip_id ?? `aud_${Math.random().toString(36).slice(2, 6)}`),
        trackId: "audio-main",
        title: String(a.title ?? "Audio"),
        sourceMediaId: mediaId,
        previewUrl: (mediaId && mediaUrlMap[mediaId]) || "",
        timelineStartMs: startMs,
        timelineDurationMs: endMs - startMs,
        sourceStartMs: Number(a.trim_in_ms ?? 0),
        sourceEndMs: Number(a.trim_out_ms ?? endMs - startMs),
        sourceDurationMs: Math.max(endMs - startMs, Number(a.trim_out_ms ?? endMs - startMs)),
        volume: Number(a.volume ?? 0.8),
        fadeInMs: Number(a.fade_in_ms ?? 0),
        fadeOutMs: Number(a.fade_out_ms ?? 0),
        muted: Boolean(a.muted ?? false),
        isDetached: Boolean(a.is_detached ?? false),
      };
    }),
    overlays: rawOverlays.map((o) => ({
      overlayId: String(o.overlay_id ?? `ov_${Math.random().toString(36).slice(2, 6)}`),
      trackId: o.kind === "EFFECT" ? "overlay-effects" : "overlay-text",
      kind: (o.kind as EditorOverlayItem["kind"]) ?? "TEXT",
      content: String(o.content ?? ""),
      startMs: Number(o.start_ms ?? 0),
      endMs: Number(o.end_ms ?? 3000),
      x: Number(o.x ?? 0.5),
      y: Number(o.y ?? 0.5),
      scale: Number(o.scale ?? 1),
      rotation: Number(o.rotation ?? 0),
      opacity: Number(o.opacity ?? 1),
      color: String(o.color ?? "#FFFFFF"),
      bgColor: String(o.bg_color ?? "transparent"),
      fontFamily: String(o.font_family ?? "sans-serif"),
      fontSize: Number(o.font_size ?? 28),
      fontWeight: Number(o.font_weight ?? 700),
      textAlign: (o.text_align as "left" | "center" | "right") ?? "center",
      letterSpacing: Number(o.letter_spacing ?? 0),
      lineHeight: Number(o.line_height ?? 1.25),
      shadow: o.shadow !== false,
      outline: Boolean(o.outline ?? false),
      preset: (o.preset as EditorOverlayItem["preset"]) ?? "modern",
      animation: (o.animation as EditorOverlayItem["animation"]) ?? "none",
      animationDurationMs: Number(o.animation_duration_ms ?? 350),
    })),
    globalFilterPreset: String(raw.filter_preset ?? "original"),
  };
}
