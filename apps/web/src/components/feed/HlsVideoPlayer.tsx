"use client";

import { AnimatePresence, motion } from "framer-motion";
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
  onDoubleTap?: (e: React.MouseEvent<HTMLDivElement>) => void;
  onWatchReport?: (watchedMs: number, durationMs: number | null) => void;
  fit?: "contain" | "cover";
  className?: string;
}

function formatSec(sec: number): string {
  if (!Number.isFinite(sec) || sec < 0) return "0:00";
  const s = Math.floor(sec);
  const m = Math.floor(s / 60);
  const rem = s % 60;
  return `${m}:${rem < 10 ? "0" : ""}${rem}`;
}

export function HlsVideoPlayer({
  hlsUrl,
  mp4Url,
  posterUrl,
  autoPlay = false,
  muted = true,
  onToggleMute,
  onDoubleTap,
  onWatchReport,
  fit = "contain",
  className = "",
}: HlsVideoPlayerProps) {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const clickTimerRef = useRef<number | null>(null);
  const [playing, setPlaying] = useState(false);
  const [progress, setProgress] = useState(0);
  const [currentSec, setCurrentSec] = useState(0);
  const [durationSec, setDurationSec] = useState(0);
  const [scrubbing, setScrubbing] = useState(false);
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

  useEffect(() => {
    return () => {
      if (clickTimerRef.current) window.clearTimeout(clickTimerRef.current);
    };
  }, []);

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

  const handleStageClick = (e: React.MouseEvent<HTMLDivElement>) => {
    if (!onDoubleTap) {
      togglePlay();
      return;
    }
    if (clickTimerRef.current) {
      window.clearTimeout(clickTimerRef.current);
      clickTimerRef.current = null;
      onDoubleTap(e);
      return;
    }
    clickTimerRef.current = window.setTimeout(() => {
      clickTimerRef.current = null;
      togglePlay();
    }, 220);
  };

  const handleSeek = (e: React.MouseEvent<HTMLDivElement>) => {
    e.stopPropagation();
    const video = videoRef.current;
    if (!video || !Number.isFinite(video.duration) || video.duration <= 0) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const ratio = Math.min(1, Math.max(0, (e.clientX - rect.left) / rect.width));
    video.currentTime = ratio * video.duration;
    setProgress(ratio * 100);
    setCurrentSec(video.currentTime);
  };

  return (
    <div
      onClick={handleStageClick}
      className={`group/player relative h-full w-full bg-black overflow-hidden select-none cursor-pointer ${className}`}
    >
      <video
        ref={videoRef}
        poster={posterUrl ?? undefined}
        playsInline
        loop
        muted={muted}
        onLoadedMetadata={() => {
          const v = videoRef.current;
          if (v && Number.isFinite(v.duration)) setDurationSec(v.duration);
        }}
        onTimeUpdate={() => {
          const v = videoRef.current;
          if (!v || !v.duration || scrubbing) return;
          setCurrentSec(v.currentTime);
          setDurationSec(v.duration);
          setProgress((v.currentTime / v.duration) * 100);
        }}
        className={`h-full w-full ${fit === "cover" ? "object-cover" : "object-contain"}`}
      />

      <AnimatePresence>
        {!playing && (
          <motion.button
            type="button"
            initial={{ opacity: 0, scale: 0.75 }}
            animate={{ opacity: 1, scale: 1 }}
            exit={{ opacity: 0, scale: 1.15 }}
            transition={{ type: "spring", stiffness: 360, damping: 24 }}
            onClick={(e) => {
              e.stopPropagation();
              togglePlay();
            }}
            aria-label="Phát video"
            className="absolute inset-0 m-auto flex h-16 w-16 items-center justify-center rounded-full border border-white/25 bg-black/55 text-white backdrop-blur-md shadow-2xl hover:bg-black/75"
          >
            <Play className="h-7 w-7 fill-white translate-x-0.5" />
          </motion.button>
        )}
      </AnimatePresence>

      {/* Top Glass HUD Controls */}
      <div className="absolute top-3 left-3 right-3 flex items-center justify-between gap-2 z-20 pointer-events-none">
        <div className="flex items-center gap-2 pointer-events-auto">
          {playing && !muted && (
            <span
              aria-hidden="true"
              className="inline-flex items-end gap-0.5 h-6 px-2 py-1 rounded-full bg-black/50 backdrop-blur-md border border-white/15"
            >
              <span className="w-0.5 h-3 bg-brand-pulse rounded-full vyro-eq-1 origin-bottom" />
              <span className="w-0.5 h-3.5 bg-brand-indigo rounded-full vyro-eq-2 origin-bottom" />
              <span className="w-0.5 h-2.5 bg-brand-coral rounded-full vyro-eq-3 origin-bottom" />
            </span>
          )}
          {durationSec > 0 && (
            <span className="rounded-full bg-black/50 px-2.5 py-1 font-mono text-[11px] text-white/90 backdrop-blur-md border border-white/10">
              {formatSec(currentSec)} / {formatSec(durationSec)}
            </span>
          )}
        </div>

        <div className="flex items-center gap-2 pointer-events-auto">
          {onToggleMute && (
            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation();
                onToggleMute();
              }}
              aria-label={muted ? "Bật tiếng" : "Tắt tiếng"}
              className="flex h-9 w-9 items-center justify-center rounded-full border border-white/15 bg-black/55 text-white backdrop-blur-md hover:bg-black/75 transition-transform active:scale-90"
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
            className="flex h-9 w-9 items-center justify-center rounded-full border border-white/15 bg-black/55 text-white backdrop-blur-md hover:bg-black/75 transition-transform active:scale-90"
          >
            {playing ? <Pause className="h-4 w-4" /> : <Play className="h-4 w-4" />}
          </button>
        </div>
      </div>

      {/* Interactive Scrubbing Seek Bar */}
      <div
        role="slider"
        tabIndex={0}
        aria-label="Thanh tua video"
        aria-valuemin={0}
        aria-valuemax={Math.round(durationSec) || 100}
        aria-valuenow={Math.round(currentSec)}
        onMouseEnter={() => setScrubbing(true)}
        onMouseLeave={() => setScrubbing(false)}
        onClick={handleSeek}
        className="absolute bottom-0 inset-x-0 z-20 h-4 flex items-end cursor-pointer group/seek"
      >
        <div className="relative w-full h-1 group-hover/seek:h-2 transition-all duration-150 bg-white/20 backdrop-blur-sm">
          <div
            className="relative h-full bg-gradient-to-r from-brand-indigo via-brand-pulse to-brand-coral transition-[width] duration-100"
            style={{ width: `${progress}%` }}
          >
            <span className="opacity-0 group-hover/seek:opacity-100 absolute right-0 top-1/2 -translate-y-1/2 translate-x-1/2 h-3 w-3 rounded-full bg-white shadow-md shadow-brand-pulse/60 transition-opacity" />
          </div>
        </div>
      </div>
    </div>
  );
}
