"use client";

import { Maximize2, Pause, Play, SkipBack, SkipForward, ZoomIn, ZoomOut } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";

import { formatDurationMs } from "@/lib/media-validation";
import {
  computeAudioVolumeAt,
  resolveActiveOverlaysAt,
  resolveActiveVideoClipsAt,
} from "@/lib/video-editor/preview-engine";
import { ASPECT_RATIO_DIMENSIONS } from "@/lib/video-editor/timeline-engine";
import type { AspectRatioPreset, TimelineState } from "@/types/video-editor";

export interface PreviewCanvasProps {
  timeline: TimelineState;
  durationMs: number;
  playheadMs: number;
  playing: boolean;
  aspectRatio: AspectRatioPreset;
  onTogglePlay: () => void;
  onSeek: (ms: number) => void;
  onChangeAspectRatio: (ratio: AspectRatioPreset) => void;
  onSelectOverlay: (overlayId: string) => void;
}

export function PreviewCanvas({
  timeline,
  durationMs,
  playheadMs,
  playing,
  aspectRatio,
  onTogglePlay,
  onSeek,
  onChangeAspectRatio,
  onSelectOverlay,
}: PreviewCanvasProps) {
  const [previewZoom, setPreviewZoom] = useState(1);
  const videoElementsRef = useRef<Record<string, HTMLVideoElement | null>>({});
  const audioElementsRef = useRef<Record<string, HTMLAudioElement | null>>({});
  const lastFrameRef = useRef<number | null>(null);
  const playheadRef = useRef(playheadMs);
  playheadRef.current = playheadMs;

  // Vòng lặp đồng bộ thời gian thực qua requestAnimationFrame (chỉ cập nhật playhead khi đang Play)
  useEffect(() => {
    if (!playing) {
      lastFrameRef.current = null;
      return;
    }
    let rafId = 0;
    const tick = (now: number) => {
      if (lastFrameRef.current !== null) {
        const dt = now - lastFrameRef.current;
        const nextMs = playheadRef.current + dt;
        if (nextMs >= durationMs && durationMs > 0) {
          onSeek(0);
          onTogglePlay();
          return;
        }
        onSeek(nextMs);
      }
      lastFrameRef.current = now;
      rafId = requestAnimationFrame(tick);
    };
    rafId = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(rafId);
  }, [durationMs, onSeek, onTogglePlay, playing]);

  const activeFrames = useMemo(
    () => resolveActiveVideoClipsAt(timeline, playheadMs),
    [playheadMs, timeline]
  );
  const activeOverlays = useMemo(
    () => resolveActiveOverlaysAt(timeline, playheadMs),
    [playheadMs, timeline]
  );

  // Đồng bộ thẻ <video> cho các clip đang hoạt động trên khung hình
  useEffect(() => {
    for (const frame of activeFrames) {
      if (frame.clip.kind !== "VIDEO") continue;
      const vid = videoElementsRef.current[frame.clip.clipId];
      if (!vid) continue;
      vid.playbackRate = frame.clip.speed;
      vid.muted = frame.clip.muteOriginal;
      vid.volume = Math.max(0, Math.min(1, frame.clip.volume));
      const targetSec = frame.sourceTimeMs / 1000;
      if (Math.abs(vid.currentTime - targetSec) > (playing ? 0.3 : 0.08)) {
        try {
          vid.currentTime = targetSec;
        } catch {
          // Ignore unready seek
        }
      }
      if (playing && vid.paused) {
        void vid.play().catch(() => {});
      } else if (!playing && !vid.paused) {
        vid.pause();
      }
    }
    // Dừng các video clip không nằm ở playhead hiện tại
    const activeIds = new Set(activeFrames.map((f) => f.clip.clipId));
    for (const [clipId, vid] of Object.entries(videoElementsRef.current)) {
      if (vid && !activeIds.has(clipId) && !vid.paused) {
        vid.pause();
      }
    }
  }, [activeFrames, playing]);

  // Đồng bộ track audio
  useEffect(() => {
    for (const ac of timeline.audioClips) {
      const el = audioElementsRef.current[ac.clipId];
      if (!el) continue;
      const vol = computeAudioVolumeAt(ac, playheadMs);
      const inside =
        playheadMs >= ac.timelineStartMs &&
        playheadMs <= ac.timelineStartMs + ac.timelineDurationMs;
      el.volume = vol;
      el.muted = ac.muted || vol <= 0;
      if (inside) {
        const targetSec = (ac.sourceStartMs + (playheadMs - ac.timelineStartMs)) / 1000;
        if (Math.abs(el.currentTime - targetSec) > 0.3) {
          try {
            el.currentTime = targetSec;
          } catch {
            // Ignore
          }
        }
        if (playing && el.paused) void el.play().catch(() => {});
        if (!playing && !el.paused) el.pause();
      } else if (!el.paused) {
        el.pause();
      }
    }
  }, [playheadMs, playing, timeline.audioClips]);

  const boxDims =
    aspectRatio === "custom"
      ? { width: 1080, height: 1920 }
      : ASPECT_RATIO_DIMENSIONS[aspectRatio];
  const cssAspect = `${boxDims.width} / ${boxDims.height}`;

  return (
    <section className="flex flex-1 flex-col bg-[#09090F] overflow-hidden">
      {/* Hidden audio elements synced to playhead */}
      {timeline.audioClips.map((ac) =>
        ac.previewUrl ? (
          <audio
            key={ac.clipId}
            ref={(el) => {
              audioElementsRef.current[ac.clipId] = el;
            }}
            src={ac.previewUrl}
            preload="auto"
            className="hidden"
          />
        ) : null
      )}

      {/* Monitor Stage */}
      <div className="relative flex flex-1 items-center justify-center overflow-hidden p-3">
        <div
          className="relative overflow-hidden rounded-2xl border border-white/15 bg-black shadow-2xl transition-[transform]"
          style={{
            aspectRatio: cssAspect,
            height: boxDims.height >= boxDims.width ? "min(44dvh, 420px)" : "auto",
            width: boxDims.width > boxDims.height ? "min(90%, 540px)" : "auto",
            transform: `scale(${previewZoom})`,
          }}
        >
          {timeline.videoClips.length === 0 && (
            <div className="flex h-full w-full flex-col items-center justify-center p-4 text-center text-xs text-zinc-500">
              <p className="font-medium text-zinc-300">Khung xem trước ({aspectRatio})</p>
              <p className="mt-1">Thêm video hoặc ảnh từ thư viện bên trái vào Timeline.</p>
            </div>
          )}

          {/* Render từng video/image clip theo thứ tự */}
          {[...timeline.videoClips, ...timeline.overlayClips].map((clip) => {
            const active = activeFrames.find((f) => f.clip.clipId === clip.clipId);
            const isVisible = Boolean(active);
            const transformStyle = active
              ? `translate(${clip.transform.x * 50 + active.transitionTranslateX}%, ${
                  clip.transform.y * 50
                }%) scale(${clip.transform.scale * active.transitionScale}) rotate(${
                  clip.transform.rotation
                }deg) scaleX(${clip.transform.flipH ? -1 : 1}) scaleY(${
                  clip.transform.flipV ? -1 : 1
                })`
              : undefined;

            return clip.kind === "IMAGE" ? (
              isVisible ? (
                /* eslint-disable-next-line @next/next/no-img-element */
                <img
                  key={clip.clipId}
                  src={clip.previewUrl}
                  alt={clip.title}
                  className={`absolute inset-0 h-full w-full ${
                    clip.transform.fitMode === "fill" ? "object-cover" : "object-contain"
                  }`}
                  style={{
                    opacity: active?.transitionOpacity ?? 1,
                    filter: active?.cssFilter,
                    transform: transformStyle,
                    clipPath: active?.clipPathInsetRightPct
                      ? `inset(0 ${active.clipPathInsetRightPct}% 0 0)`
                      : undefined,
                  }}
                />
              ) : null
            ) : (
              <video
                key={clip.clipId}
                ref={(el) => {
                  videoElementsRef.current[clip.clipId] = el;
                }}
                src={clip.previewUrl || undefined}
                playsInline
                preload="auto"
                className={`absolute inset-0 h-full w-full ${
                  clip.transform.fitMode === "fill" ? "object-cover" : "object-contain"
                } ${isVisible ? "block" : "hidden"}`}
                style={{
                  opacity: active?.transitionOpacity ?? 1,
                  filter: active?.cssFilter,
                  transform: transformStyle,
                  clipPath: active?.clipPathInsetRightPct
                    ? `inset(0 ${active.clipPathInsetRightPct}% 0 0)`
                    : undefined,
                }}
              />
            );
          })}

          {/* Vignette adjustment preview if active clip has vignette */}
          {activeFrames[0] && activeFrames[0].clip.color.vignette > 0 && (
            <div
              className="pointer-events-none absolute inset-0"
              style={{
                background: `radial-gradient(circle, transparent 42%, rgba(0,0,0,${(
                  activeFrames[0].clip.color.vignette / 115
                ).toFixed(2)}) 100%)`,
              }}
            />
          )}

          {/* Text, Subtitle & Sticker Overlays */}
          {activeOverlays.map(({ overlay, opacity, scale, translateY }) => (
            <button
              key={overlay.overlayId}
              type="button"
              onClick={() => onSelectOverlay(overlay.overlayId)}
              style={{
                left: `${overlay.x * 100}%`,
                top: `${overlay.y * 100}%`,
                opacity,
                color: overlay.color,
                backgroundColor: overlay.bgColor,
                fontFamily: overlay.fontFamily,
                fontSize: `${Math.max(11, Math.round(overlay.fontSize * 0.42))}px`,
                fontWeight: overlay.fontWeight,
                letterSpacing: `${overlay.letterSpacing}px`,
                lineHeight: overlay.lineHeight,
                textAlign: overlay.textAlign,
                textShadow: overlay.shadow ? "0 2px 8px rgba(0,0,0,0.85)" : "none",
                WebkitTextStroke: overlay.outline ? "1px #09090F" : undefined,
                transform: `translate(-50%, calc(-50% + ${translateY}px)) scale(${scale}) rotate(${overlay.rotation}deg)`,
              }}
              className="absolute z-20 max-w-[88%] whitespace-pre-wrap rounded-md px-2 py-0.5 hover:ring-1 hover:ring-[#22D3EE]"
            >
              {overlay.content}
            </button>
          ))}
        </div>
      </div>

      {/* Playback & Canvas Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-white/10 bg-[#12121C] px-3 py-1.5 text-xs text-white">
        <div className="flex items-center gap-1.5">
          <select
            aria-label="Tỷ lệ khung hình canvas"
            value={aspectRatio}
            onChange={(e) => onChangeAspectRatio(e.target.value as AspectRatioPreset)}
            className="h-7 rounded-lg border border-white/15 bg-[#1B1B29] px-2 font-mono text-[11px] text-white"
          >
            <option value="9:16">9:16 Dọc</option>
            <option value="16:9">16:9 Ngang</option>
            <option value="1:1">1:1 Vuông</option>
            <option value="4:5">4:5 IG</option>
            <option value="3:4">3:4</option>
          </select>

          <button
            type="button"
            aria-label="Thu nhỏ khung xem"
            onClick={() => setPreviewZoom((z) => Math.max(0.6, Number((z - 0.1).toFixed(1))))}
            className="rounded p-1 hover:bg-white/10"
          >
            <ZoomOut className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            aria-label="Vừa khung màn hình"
            onClick={() => setPreviewZoom(1)}
            className="rounded px-1.5 py-0.5 font-mono text-[10px] hover:bg-white/10 inline-flex items-center gap-1"
          >
            <Maximize2 className="h-3 w-3" /> {Math.round(previewZoom * 100)}%
          </button>
          <button
            type="button"
            aria-label="Phóng to khung xem"
            onClick={() => setPreviewZoom((z) => Math.min(1.5, Number((z + 0.1).toFixed(1))))}
            className="rounded p-1 hover:bg-white/10"
          >
            <ZoomIn className="h-3.5 w-3.5" />
          </button>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            aria-label="Lùi 1 frame"
            onClick={() => onSeek(Math.max(0, playheadMs - 100))}
            className="rounded p-1.5 hover:bg-white/10"
          >
            <SkipBack className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            aria-label={playing ? "Tạm dừng" : "Phát thử"}
            onClick={onTogglePlay}
            className="flex h-8 w-8 items-center justify-center rounded-full bg-[#8B5CF6] text-white hover:bg-[#7c4dff]"
          >
            {playing ? <Pause className="h-4 w-4" /> : <Play className="h-4 w-4 fill-current" />}
          </button>
          <button
            type="button"
            aria-label="Tiến 1 frame"
            onClick={() => onSeek(Math.min(durationMs, playheadMs + 100))}
            className="rounded p-1.5 hover:bg-white/10"
          >
            <SkipForward className="h-3.5 w-3.5" />
          </button>
        </div>

        <div className="font-mono text-[11px] text-zinc-300">
          <span className="text-[#22D3EE]">{formatDurationMs(playheadMs)}</span>
          <span className="text-zinc-500"> / {formatDurationMs(durationMs)}</span>
        </div>
      </div>
    </section>
  );
}
