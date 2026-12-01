"use client";

import {
  ArrowLeft,
  Camera,
  Check,
  FlipHorizontal,
  Grid3X3,
  Save,
  Sparkles,
  Timer,
  Trash2,
  Video,
  Zap,
} from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/Button";
import {
  saveLocalDraft,
  setCreateHandoff,
  uploadStudioBlobToPipeline,
} from "@/lib/studio-drafts";

const FILTERS = [
  { id: "none", label: "Gốc", css: "none" },
  { id: "obsidian", label: "Obsidian", css: "contrast(1.14) saturate(0.88) brightness(0.96)" },
  { id: "warm", label: "Nắng ấm", css: "sepia(0.18) saturate(1.22) brightness(1.04)" },
  { id: "cyber", label: "Cyber", css: "contrast(1.2) saturate(1.35) hue-rotate(-8deg)" },
  { id: "bw", label: "Đơn sắc", css: "grayscale(1) contrast(1.15)" },
] as const;

const ASPECTS = ["9:16", "3:4", "1:1", "16:9"] as const;

export default function CameraStudioPage() {
  const router = useRouter();
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const animRef = useRef<number | null>(null);

  const [facingMode, setFacingMode] = useState<"user" | "environment">("user");
  const [mode, setMode] = useState<"PHOTO" | "VIDEO">("VIDEO");
  const [flashOn, setFlashOn] = useState(false);
  const [screenFlash, setScreenFlash] = useState(false);
  const [zoom, setZoom] = useState(1);
  const [timerSec, setTimerSec] = useState<0 | 3 | 10>(0);
  const [countdown, setCountdown] = useState<number | null>(null);
  const [gridOn, setGridOn] = useState(true);
  const [aspect, setAspect] = useState<(typeof ASPECTS)[number]>("9:16");
  const [filterId, setFilterId] = useState<string>("none");
  const [beautyOn, setBeautyOn] = useState(false);
  const [arSupported, setArSupported] = useState(false);
  const [arOn, setArOn] = useState(false);

  const [cameraError, setCameraError] = useState<string | null>(null);
  const [recording, setRecording] = useState(false);
  const [segments, setSegments] = useState<{ blob: Blob; durationMs: number }[]>([]);
  const segStartRef = useRef<number>(0);

  const [capturedPhoto, setCapturedPhoto] = useState<{ blob: Blob; url: string } | null>(null);
  const [previewVideoUrl, setPreviewVideoUrl] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  useEffect(() => {
    // Progressive AR capability check (WebGL2 + WebAssembly)
    try {
      const testCanvas = document.createElement("canvas");
      const hasGl2 = Boolean(testCanvas.getContext("webgl2"));
      const hasWasm = typeof WebAssembly === "object";
      setArSupported(hasGl2 && hasWasm);
    } catch {
      setArSupported(false);
    }
  }, []);

  const stopCamera = useCallback(() => {
    if (animRef.current) cancelAnimationFrame(animRef.current);
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
  }, []);

  const startCamera = useCallback(async () => {
    stopCamera();
    setCameraError(null);
    if (!navigator.mediaDevices?.getUserMedia) {
      setCameraError("Trình duyệt hoặc kết nối không hỗ trợ Camera WebRTC.");
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode, width: { ideal: 1080 }, height: { ideal: 1920 } },
        audio: mode === "VIDEO",
      });
      streamRef.current = stream;
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        await videoRef.current.play().catch(() => {});
      }
    } catch {
      setCameraError("Chưa được cấp quyền Camera hoặc thiết bị không có Camera.");
    }
  }, [facingMode, mode, stopCamera]);

  useEffect(() => {
    void startCamera();
    return () => stopCamera();
  }, [startCamera, stopCamera]);

  // Áp dụng Torch flash nếu phần cứng hỗ trợ
  useEffect(() => {
    const track = streamRef.current?.getVideoTracks()[0];
    if (!track) return;
    const caps = track.getCapabilities?.() as Record<string, unknown> | undefined;
    if (caps && "torch" in caps) {
      void track.applyConstraints({
        advanced: [{ torch: flashOn } as MediaTrackConstraintSet],
      }).catch(() => {});
    }
  }, [flashOn]);

  const activeCssFilter = `${FILTERS.find((f) => f.id === filterId)?.css ?? "none"} ${
    beautyOn ? "brightness(1.06) contrast(0.95) saturate(1.05)" : ""
  }`.trim();

  const drawFrameToCanvas = useCallback(() => {
    const video = videoRef.current;
    const canvas = canvasRef.current;
    if (!video || !canvas || video.readyState < 2) {
      animRef.current = requestAnimationFrame(drawFrameToCanvas);
      return;
    }
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    canvas.width = 720;
    canvas.height = aspect === "9:16" ? 1280 : aspect === "3:4" ? 960 : aspect === "1:1" ? 720 : 405;
    ctx.save();
    ctx.filter = activeCssFilter || "none";

    // Digital zoom crop + mirror cho camera trước
    const sw = video.videoWidth / zoom;
    const sh = video.videoHeight / zoom;
    const sx = (video.videoWidth - sw) / 2;
    const sy = (video.videoHeight - sh) / 2;
    if (facingMode === "user") {
      ctx.translate(canvas.width, 0);
      ctx.scale(-1, 1);
    }
    ctx.drawImage(video, sx, sy, sw, sh, 0, 0, canvas.width, canvas.height);
    ctx.restore();

    if (arOn) {
      ctx.save();
      ctx.strokeStyle = "#00E5C3";
      ctx.lineWidth = 4;
      ctx.strokeRect(28, 28, canvas.width - 56, canvas.height - 56);
      ctx.fillStyle = "#00E5C3";
      ctx.font = "bold 22px sans-serif";
      ctx.fillText("VYRO AR LIVE", 44, 68);
      ctx.restore();
    }

    animRef.current = requestAnimationFrame(drawFrameToCanvas);
  }, [activeCssFilter, arOn, aspect, facingMode, zoom]);

  useEffect(() => {
    animRef.current = requestAnimationFrame(drawFrameToCanvas);
    return () => {
      if (animRef.current) cancelAnimationFrame(animRef.current);
    };
  }, [drawFrameToCanvas]);

  const executeCaptureAction = () => {
    if (mode === "PHOTO") {
      if (flashOn && facingMode === "user") {
        setScreenFlash(true);
        setTimeout(() => setScreenFlash(false), 260);
      }
      const canvas = canvasRef.current;
      if (!canvas) return;
      canvas.toBlob(
        (blob) => {
          if (!blob) return;
          setCapturedPhoto({ blob, url: URL.createObjectURL(blob) });
        },
        "image/webp",
        0.92
      );
      return;
    }

    if (!recording) {
      const canvas = canvasRef.current;
      if (!canvas) return;
      const canvasStream = canvas.captureStream(30);
      const audioTrack = streamRef.current?.getAudioTracks()[0];
      if (audioTrack) canvasStream.addTrack(audioTrack);

      const chunks: BlobPart[] = [];
      const recorder = new MediaRecorder(canvasStream, { mimeType: "video/webm" });
      recorder.ondataavailable = (ev) => {
        if (ev.data.size > 0) chunks.push(ev.data);
      };
      recorder.onstop = () => {
        const blob = new Blob(chunks, { type: "video/webm" });
        const dur = Date.now() - segStartRef.current;
        setSegments((prev) => [...prev, { blob, durationMs: dur }]);
      };
      segStartRef.current = Date.now();
      recorder.start();
      recorderRef.current = recorder;
      setRecording(true);
    } else {
      recorderRef.current?.stop();
      setRecording(false);
    }
  };

  const handleCaptureClick = () => {
    if (timerSec > 0 && !recording) {
      setCountdown(timerSec);
      let remaining: number = timerSec;
      const iv = setInterval(() => {
        remaining -= 1;
        if (remaining <= 0) {
          clearInterval(iv);
          setCountdown(null);
          executeCaptureAction();
        } else {
          setCountdown(remaining);
        }
      }, 1000);
    } else {
      executeCaptureAction();
    }
  };

  const mergedVideoBlob = () =>
    new Blob(
      segments.map((s) => s.blob),
      { type: "video/webm" }
    );

  const handleSaveDraft = async () => {
    const blob = capturedPhoto ? capturedPhoto.blob : mergedVideoBlob();
    await saveLocalDraft({
      id: `cam_${Date.now()}`,
      kind: capturedPhoto ? "CAMERA_PHOTO" : "CAMERA_VIDEO",
      title: `Camera ${new Date().toLocaleTimeString("vi-VN")}`,
      blob,
      stateJson: { aspect, filterId, beautyOn },
      updatedAt: Date.now(),
    });
    setStatusMsg("Đã lưu bản nháp vào thiết bị.");
    setTimeout(() => setStatusMsg(null), 2500);
  };

  const handleContinueToCreate = async () => {
    setUploading(true);
    const isPhoto = Boolean(capturedPhoto);
    const blob = capturedPhoto ? capturedPhoto.blob : mergedVideoBlob();
    const res = await uploadStudioBlobToPipeline(
      blob,
      isPhoto ? "camera_capture.webp" : "camera_clip.webm",
      isPhoto ? "IMAGE" : "VIDEO",
      (pct, st) => setStatusMsg(`${st} (${pct}%)`)
    );
    setUploading(false);
    if ("error" in res) {
      setStatusMsg(res.error);
      return;
    }
    setCreateHandoff({
      mediaId: res.mediaId,
      kind: isPhoto ? "IMAGE" : "VIDEO",
      name: isPhoto ? "camera_capture.webp" : "camera_clip.webm",
      previewUrl: res.previewUrl,
    });
    router.push("/create");
  };

  const totalSec = Math.round(segments.reduce((acc, s) => acc + s.durationMs, 0) / 1000);

  return (
    <div className="relative h-dvh w-full bg-black text-white overflow-hidden flex flex-col items-center justify-center">
      {screenFlash && <div className="fixed inset-0 z-50 bg-white/90 pointer-events-none" />}

      {/* Video nguồn ẩn, hiển thị qua Canvas đã áp filter */}
      <video ref={videoRef} playsInline muted className="hidden" />
      <canvas
        ref={canvasRef}
        className={`max-h-full max-w-full object-contain ${
          capturedPhoto || previewVideoUrl ? "hidden" : "block"
        }`}
      />

      {capturedPhoto && (
        /* eslint-disable-next-line @next/next/no-img-element */
        <img
          src={capturedPhoto.url}
          alt="Preview"
          className="max-h-full max-w-full object-contain"
        />
      )}

      {previewVideoUrl && (
        <video src={previewVideoUrl} controls autoPlay loop className="max-h-full max-w-full" />
      )}

      {/* Grid 3x3 overlay */}
      {gridOn && !capturedPhoto && !previewVideoUrl && !cameraError && (
        <div className="pointer-events-none fixed inset-0 grid grid-cols-3 grid-rows-3 opacity-20">
          {Array.from({ length: 9 }).map((_, idx) => (
            <div key={idx} className="border border-white/40" />
          ))}
        </div>
      )}

      {/* Countdown */}
      {countdown !== null && (
        <div className="fixed inset-0 z-40 flex items-center justify-center bg-black/40 font-display text-7xl font-bold text-brand-pulse">
          {countdown}
        </div>
      )}

      {/* Top Controls */}
      <div className="fixed top-0 inset-x-0 z-30 flex items-center justify-between px-4 py-3 bg-gradient-to-b from-black/75 to-transparent">
        <Link
          href="/create"
          className="flex h-10 w-10 items-center justify-center rounded-full bg-black/50 backdrop-blur-md"
        >
          <ArrowLeft className="h-5 w-5" />
        </Link>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setFlashOn((f) => !f)}
            aria-label="Flash"
            className={`rounded-full p-2.5 ${flashOn ? "bg-brand-pulse text-black" : "bg-black/50"}`}
          >
            <Zap className="h-4 w-4" />
          </button>
          <button
            type="button"
            onClick={() => setTimerSec((t) => (t === 0 ? 3 : t === 3 ? 10 : 0))}
            className="inline-flex items-center gap-1 rounded-full bg-black/50 px-3 py-2 text-xs font-mono"
          >
            <Timer className="h-4 w-4" /> {timerSec === 0 ? "Off" : `${timerSec}s`}
          </button>
          <button
            type="button"
            onClick={() =>
              setAspect((a) => ASPECTS[(ASPECTS.indexOf(a) + 1) % ASPECTS.length])
            }
            className="rounded-full bg-black/50 px-3 py-2 text-xs font-mono"
          >
            {aspect}
          </button>
          <button
            type="button"
            onClick={() => setGridOn((g) => !g)}
            aria-label="Lưới 3x3"
            className={`rounded-full p-2.5 ${gridOn ? "bg-brand-indigo" : "bg-black/50"}`}
          >
            <Grid3X3 className="h-4 w-4" />
          </button>
          <button
            type="button"
            onClick={() => setFacingMode((m) => (m === "user" ? "environment" : "user"))}
            aria-label="Đổi Camera"
            className="rounded-full bg-black/50 p-2.5"
          >
            <FlipHorizontal className="h-4 w-4" />
          </button>
        </div>
      </div>

      {/* Right Sidebar Controls: Zoom, Beauty, AR */}
      {!cameraError && !capturedPhoto && !previewVideoUrl && (
        <div className="fixed right-3 top-1/2 -translate-y-1/2 z-30 flex flex-col items-center gap-3 rounded-2xl bg-black/50 p-2.5 backdrop-blur-md">
          <span className="font-mono text-[11px]">{zoom.toFixed(1)}x</span>
          <input
            type="range"
            min="1"
            max="3"
            step="0.2"
            value={zoom}
            onChange={(e) => setZoom(Number(e.target.value))}
            aria-label="Zoom"
            className="h-24 accent-brand-pulse [writing-mode:vertical-lr] rotate-180"
          />
          <button
            type="button"
            onClick={() => setBeautyOn((b) => !b)}
            className={`rounded-xl px-2 py-1.5 text-[11px] font-medium ${
              beautyOn ? "bg-brand-coral text-white" : "bg-white/10"
            }`}
          >
            Đẹp
          </button>
          {arSupported && (
            <button
              type="button"
              onClick={() => setArOn((a) => !a)}
              className={`rounded-xl px-2 py-1.5 text-[11px] font-medium inline-flex items-center gap-1 ${
                arOn ? "bg-brand-pulse text-black" : "bg-white/10"
              }`}
            >
              <Sparkles className="h-3 w-3" /> AR
            </button>
          )}
        </div>
      )}

      {/* Camera Error Fallback */}
      {cameraError && (
        <div className="z-30 max-w-sm rounded-3xl border border-white/15 bg-surface p-6 text-center space-y-4">
          <p className="text-sm text-red-300">{cameraError}</p>
          <Link href="/create" className="block">
            <Button className="w-full">Chọn file từ máy thay thế</Button>
          </Link>
        </div>
      )}

      {/* Status Toast */}
      {statusMsg && (
        <div className="fixed top-16 z-40 rounded-full bg-elevated px-4 py-1.5 text-xs text-brand-pulse border vyro-border">
          {statusMsg}
        </div>
      )}

      {/* Bottom Controls */}
      <div className="fixed bottom-0 inset-x-0 z-30 bg-gradient-to-t from-black/90 via-black/60 to-transparent px-4 pb-6 pt-8 space-y-4">
        {!capturedPhoto && !previewVideoUrl ? (
          <>
            {/* Filter Strip */}
            <div className="flex items-center justify-center gap-2 overflow-x-auto">
              {FILTERS.map((f) => (
                <button
                  key={f.id}
                  type="button"
                  onClick={() => setFilterId(f.id)}
                  className={`rounded-full px-3 py-1 text-xs ${
                    filterId === f.id ? "bg-brand-pulse text-black font-semibold" : "bg-white/10"
                  }`}
                >
                  {f.label}
                </button>
              ))}
            </div>

            {/* Segment Progress Bar */}
            {mode === "VIDEO" && segments.length > 0 && (
              <div className="mx-auto max-w-sm flex items-center gap-2 text-xs font-mono">
                <div className="flex-1 h-2 rounded-full bg-white/15 overflow-hidden flex gap-0.5">
                  {segments.map((s, idx) => (
                    <div
                      key={idx}
                      className="h-full bg-brand-coral"
                      style={{ width: `${Math.min(100, (s.durationMs / 180000) * 100)}%` }}
                    />
                  ))}
                </div>
                <span>{totalSec}s / 180s</span>
              </div>
            )}

            <div className="flex items-center justify-around max-w-md mx-auto">
              <div className="flex gap-1.5 rounded-full bg-white/10 p-1 text-xs">
                <button
                  type="button"
                  onClick={() => setMode("PHOTO")}
                  className={`rounded-full px-3 py-1.5 inline-flex items-center gap-1 ${
                    mode === "PHOTO" ? "bg-white text-black font-semibold" : ""
                  }`}
                >
                  <Camera className="h-3.5 w-3.5" /> Ảnh
                </button>
                <button
                  type="button"
                  onClick={() => setMode("VIDEO")}
                  className={`rounded-full px-3 py-1.5 inline-flex items-center gap-1 ${
                    mode === "VIDEO" ? "bg-white text-black font-semibold" : ""
                  }`}
                >
                  <Video className="h-3.5 w-3.5" /> Video
                </button>
              </div>

              <button
                type="button"
                onClick={handleCaptureClick}
                aria-label="Chụp hoặc Quay"
                className={`h-16 w-16 rounded-full border-4 border-white flex items-center justify-center transition-transform active:scale-95 ${
                  recording ? "bg-red-500 animate-pulse" : "bg-brand-coral"
                }`}
              >
                <span className={recording ? "h-5 w-5 rounded bg-white" : "h-12 w-12 rounded-full"} />
              </button>

              {segments.length > 0 ? (
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    aria-label="Xóa đoạn vừa quay"
                    onClick={() => setSegments((s) => s.slice(0, -1))}
                    className="rounded-full bg-white/15 p-2.5"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                  <button
                    type="button"
                    onClick={() => setPreviewVideoUrl(URL.createObjectURL(mergedVideoBlob()))}
                    className="rounded-full bg-brand-pulse p-2.5 text-black"
                  >
                    <Check className="h-4 w-4" />
                  </button>
                </div>
              ) : (
                <div className="w-16" />
              )}
            </div>
          </>
        ) : (
          <div className="flex flex-wrap items-center justify-center gap-3">
            <Button
              variant="secondary"
              onClick={() => {
                setCapturedPhoto(null);
                setPreviewVideoUrl(null);
              }}
            >
              Quay / Chụp lại
            </Button>
            <Button variant="secondary" onClick={handleSaveDraft}>
              <Save className="h-4 w-4" /> Lưu nháp
            </Button>
            <Button loading={uploading} onClick={handleContinueToCreate}>
              Tiếp tục đăng bài
            </Button>
          </div>
        )}
      </div>
    </div>
  );
}
