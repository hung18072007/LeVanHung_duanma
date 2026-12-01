"use client";

import Hls from "hls.js";
import { Pause, Play, Volume2, VolumeX } from "lucide-react";
import { useEffect, useRef, useState } from "react";

export interface HlsVideoPlayerProps {
  hlsUrl?: string | null;
  mp4Url?: string | null;
  posterUrl?: string | null;
  autoPlay?: boolean;
  muted?: boolean;
  onToggleMute?: () => void;
  onWatchReport?: (watchedMs: number, durationMs: number | null) => void;
  className?: string;
}

export function HlsVideoPlayer({
  hlsUrl,
  mp4Url,
  posterUrl,
  autoPlay = false,
  muted = true,
  onToggleMute,
  onWatchReport,
  className = "",
}: HlsVideoPlayerProps) {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const [playing, setPlaying] = useState(false);
  const [progress, setProgress] = useState(0);
  const watchStartRef = useRef<number | null>(null);

  useEffect(() => {
    const video = videoRef.current;
    if (!video) return;

    let hls: Hls | null = null;
    if (hlsUrl && Hls.isSupported()) {
      hls = new Hls({ maxBufferLength: 10, maxMaxBufferLength: 20 });
      hls.loadSource(hlsUrl);
      hls.attachMedia(video);
    } else if (hlsUrl && video.canPlayType("application/vnd.apple.mpegurl")) {
      video.src = hlsUrl;
    } else if (mp4Url) {
      video.src = mp4Url;
    }

    return () => {
      if (hls) hls.destroy();
    };
  }, [hlsUrl, mp4Url]);

  useEffect(() => {
    const video = videoRef.current;
    if (!video) return;
    video.muted = muted;
  }, [muted]);

  useEffect(() => {
    const video = videoRef.current;
    if (!video) return;

    if (autoPlay) {
      watchStartRef.current = Date.now();
      video
        .play()
        .then(() => setPlaying(true))
        .catch(() => setPlaying(false));
    } else {
      if (watchStartRef.current && onWatchReport) {
        const elapsed = Date.now() - watchStartRef.current;
        const durMs = Number.isFinite(video.duration) ? Math.round(video.duration * 1000) : null;
        if (elapsed >= 800) {
          onWatchReport(elapsed, durMs);
        }
      }
      watchStartRef.current = null;
      video.pause();
      setPlaying(false);
    }
  }, [autoPlay, onWatchReport]);

  const togglePlay = () => {
    const video = videoRef.current;
    if (!video) return;
    if (video.paused) {
      video.play().then(() => setPlaying(true)).catch(() => {});
    } else {
      video.pause();
      setPlaying(false);
    }
  };

  return (
    <div className={`relative h-full w-full bg-black overflow-hidden select-none ${className}`}>
      <video
        ref={videoRef}
        poster={posterUrl ?? undefined}
        playsInline
        loop
        muted={muted}
        onClick={togglePlay}
        onTimeUpdate={() => {
          const v = videoRef.current;
          if (v && v.duration) setProgress((v.currentTime / v.duration) * 100);
        }}
        className="h-full w-full object-contain cursor-pointer"
      />

      {!playing && (
        <button
          type="button"
          onClick={togglePlay}
          aria-label="Phát video"
          className="absolute inset-0 m-auto flex h-14 w-14 items-center justify-center rounded-full bg-black/50 text-white backdrop-blur-sm hover:bg-black/70"
        >
          <Play className="h-7 w-7 fill-white translate-x-0.5" />
        </button>
      )}

      <div className="absolute top-3 right-3 flex items-center gap-2 z-10">
        {onToggleMute && (
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation();
              onToggleMute();
            }}
            aria-label={muted ? "Bật tiếng" : "Tắt tiếng"}
            className="flex h-9 w-9 items-center justify-center rounded-full bg-black/55 text-white backdrop-blur-md hover:bg-black/75"
          >
            {muted ? <VolumeX className="h-4 w-4" /> : <Volume2 className="h-4 w-4" />}
          </button>
        )}
        <button
          type="button"
          onClick={(e) => {
            e.stopPropagation();
            togglePlay();
          }}
          aria-label={playing ? "Tạm dừng" : "Phát"}
          className="flex h-9 w-9 items-center justify-center rounded-full bg-black/55 text-white backdrop-blur-md hover:bg-black/75"
        >
          {playing ? <Pause className="h-4 w-4" /> : <Play className="h-4 w-4" />}
        </button>
      </div>

      {/* Thanh tiến trình mỏng dưới đáy */}
      <div className="absolute bottom-0 inset-x-0 h-1 bg-white/15">
        <div
          className="h-full bg-brand-pulse transition-[width] duration-150"
          style={{ width: `${progress}%` }}
        />
      </div>
    </div>
  );
}
