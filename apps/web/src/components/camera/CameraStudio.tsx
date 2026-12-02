"use client";

import { motion } from "framer-motion";
import { Zap } from "lucide-react";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { CameraDeviceSelector } from "@/components/camera/CameraDeviceSelector";
import { CameraErrorBoundary } from "@/components/camera/CameraErrorBoundary";
import { CameraModeSelector } from "@/components/camera/CameraModeSelector";
import { CameraPreview } from "@/components/camera/CameraPreview";
import { CameraSettingsPanel } from "@/components/camera/CameraSettingsPanel";
import { CameraToolbar } from "@/components/camera/CameraToolbar";
import { CaptureButton } from "@/components/camera/CaptureButton";
import { CaptureGallery } from "@/components/camera/CaptureGallery";
import { FilterCarousel } from "@/components/camera/FilterCarousel";
import { MediaPreviewModal } from "@/components/camera/MediaPreviewModal";
import { RecordingTimer } from "@/components/camera/RecordingTimer";
import { CameraCaptureService, renderFrameToCanvas } from "@/lib/camera/capture-service";
import { CameraDeviceService } from "@/lib/camera/device-service";
import { FilterCatalogService } from "@/lib/camera/filter-catalog";
import { CameraFilterService, DEFAULT_LIGHTING } from "@/lib/camera/filter-engine";
import { VideoRecordingService, type RecordedClipOutput } from "@/lib/camera/recording-service";
import {
  CameraSessionManager,
  canTransitionCameraState,
  revokeCapturedMediaUrls,
} from "@/lib/camera/session-manager";
import { CameraSettingsService, DEFAULT_CAMERA_SETTINGS } from "@/lib/camera/settings-service";
import { CameraStreamService } from "@/lib/camera/stream-service";
import type {
  CameraCapabilities,
  CameraDeviceInfo,
  CameraErrorInfo,
  CameraMode,
  CameraSettings,
  CameraState,
  CameraUploadResult,
  CapturedMediaItem,
  FilterPreset,
  LightingAdjustments,
} from "@/lib/camera/types";
import { CameraUploadAdapter, type CameraUploadProgress } from "@/lib/camera/upload-adapter";
import { setCreateHandoff } from "@/lib/studio-drafts";

const INITIAL_CAPABILITIES: CameraCapabilities = {
  torchSupported: false,
  zoomSupported: false,
  zoomMin: 1,
  zoomMax: 1,
  zoomStep: 0.1,
  facingMode: "unknown",
  mediaRecorderSupported: true,
  pauseResumeSupported: false,
  webgl2Supported: false,
  offscreenCanvasSupported: false,
};

function CameraStudioInner() {
  const router = useRouter();
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const streamServiceRef = useRef(new CameraStreamService());
  const recorderRef = useRef(new VideoRecordingService());
  const uploadAdapterRef = useRef(new CameraUploadAdapter());
  const rafRef = useRef<number | null>(null);
  const countdownTimerRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const [cameraState, setCameraState] = useState<CameraState>("IDLE_PERMISSION");
  const [mode, setMode] = useState<CameraMode>("PHOTO");
  const [facingMode, setFacingMode] = useState<"user" | "environment">("user");
  const [activeDeviceId, setActiveDeviceId] = useState<string | null>(null);
  const [devices, setDevices] = useState<CameraDeviceInfo[]>([]);
  const [capabilities, setCapabilities] = useState<CameraCapabilities>(INITIAL_CAPABILITIES);
  const [settings, setSettings] = useState<CameraSettings>(DEFAULT_CAMERA_SETTINGS);
  const [settingsOpen, setSettingsOpen] = useState(false);

  const [flashOn, setFlashOn] = useState(false);
  const [screenFlash, setScreenFlash] = useState(false);
  const [zoom, setZoom] = useState(1);
  const [countdown, setCountdown] = useState<number | null>(null);
  const [errorInfo, setErrorInfo] = useState<CameraErrorInfo | null>(null);
  const [audioNotice, setAudioNotice] = useState<string | null>(null);

  const presets = useMemo(() => FilterCatalogService.getAll(), []);
  const [activePreset, setActivePreset] = useState<FilterPreset>(presets[0]);
  const [intensity, setIntensity] = useState<number>(presets[0].intensity);
  const [lighting, setLighting] = useState<LightingAdjustments>(DEFAULT_LIGHTING);

  const [elapsedMs, setElapsedMs] = useState(0);
  const [estimatedBytes, setEstimatedBytes] = useState(0);

  const [gallery, setGallery] = useState<CapturedMediaItem[]>([]);
  const galleryRef = useRef<CapturedMediaItem[]>([]);
  const [previewItem, setPreviewItem] = useState<CapturedMediaItem | null>(null);
  const [uploadProgress, setUploadProgress] = useState<CameraUploadProgress | null>(null);
  const [uploadResult, setUploadResult] = useState<CameraUploadResult | null>(null);
  const [savedLocally, setSavedLocally] = useState(false);
  const [localSaveMsg, setLocalSaveMsg] = useState<string | null>(null);

  useEffect(() => {
    galleryRef.current = gallery;
  }, [gallery]);

  useEffect(() => {
    setSettings(CameraSettingsService.load());
    // Khôi phục ảnh/video nháp đã lưu trên trình duyệt nếu có
    void CameraSessionManager.listSavedCaptures().then((rows) => {
      if (rows.length === 0) return;
      const hydrated: CapturedMediaItem[] = rows.map((r) => ({
        id: r.id,
        kind: r.kind,
        blob: r.blob,
        objectUrl: URL.createObjectURL(r.blob),
        mimeType: r.mimeType,
        filename: r.filename,
        sizeBytes: r.sizeBytes,
        width: r.width,
        height: r.height,
        aspectRatio:
          r.aspectRatio === "1:1" || r.aspectRatio === "4:3" || r.aspectRatio === "16:9"
            ? r.aspectRatio
            : "9:16",
        durationMs: r.durationMs,
        filterId: r.filterId,
        filterIntensity: 100,
        createdAt: r.createdAt,
      }));
      setGallery(hydrated);
    });
  }, []);

  const stopAllHardware = useCallback(() => {
    if (rafRef.current) {
      cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    if (countdownTimerRef.current) {
      clearInterval(countdownTimerRef.current);
      countdownTimerRef.current = null;
    }
    recorderRef.current.abort();
    streamServiceRef.current.stopStream();
    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }
  }, []);

  useEffect(() => {
    const handlePageHide = () => stopAllHardware();
    window.addEventListener("pagehide", handlePageHide);
    return () => {
      window.removeEventListener("pagehide", handlePageHide);
      stopAllHardware();
      revokeCapturedMediaUrls(galleryRef.current);
    };
  }, [stopAllHardware]);

  const transitionTo = useCallback((next: CameraState) => {
    setCameraState((prev) => (canTransitionCameraState(prev, next) ? next : next));
  }, []);

  const startCameraStream = useCallback(
    async (opts?: {
      targetMode?: CameraMode;
      targetFacing?: "user" | "environment";
      targetDeviceId?: string | null;
      targetSettings?: CameraSettings;
    }) => {
      const m = opts?.targetMode ?? mode;
      const f = opts?.targetFacing ?? facingMode;
      const devId = opts?.targetDeviceId !== undefined ? opts.targetDeviceId : activeDeviceId;
      const cfg = opts?.targetSettings ?? settings;

      transitionTo("INITIALIZING");
      setErrorInfo(null);
      setAudioNotice(null);

      // Chế độ PHOTO không xin quyền microphone; chỉ VIDEO và QUICK có bật mic mới xin audio
      const needAudio = (m === "VIDEO" || m === "QUICK") && cfg.audioEnabled;

      const res = await streamServiceRef.current.startStream({
        facingMode: f,
        deviceId: devId,
        resolution: cfg.resolution,
        withAudio: needAudio,
      });

      if (res.error || !res.stream) {
        setCapabilities(res.capabilities);
        setErrorInfo(res.error);
        if (res.error?.code === "NO_CAMERA") transitionTo("NO_CAMERA");
        else if (
          res.error?.code === "UNSUPPORTED_BROWSER" ||
          res.error?.code === "INSECURE_CONTEXT"
        ) {
          transitionTo("UNSUPPORTED");
        } else {
          transitionTo("ERROR");
        }
        return;
      }

      if (videoRef.current) {
        videoRef.current.srcObject = res.stream;
        await videoRef.current.play().catch(() => {});
      }

      const deviceList = await CameraDeviceService.listDevices();
      setDevices(deviceList.videoInputs);

      const currentTrack = res.stream.getVideoTracks()[0];
      const trackDeviceId = currentTrack?.getSettings?.().deviceId;
      if (trackDeviceId) setActiveDeviceId(trackDeviceId);

      setCapabilities(res.capabilities);
      setZoom(res.capabilities.zoomMin);
      setFlashOn(false);
      setAudioNotice(res.audioNotice);
      transitionTo("READY");
    },
    [activeDeviceId, facingMode, mode, settings, transitionTo]
  );

  // Realtime Canvas 2D Render Loop (chỉ chạy khi stream active và không có modal che)
  const effectiveCssFilter = useMemo(
    () => CameraFilterService.buildCssFilter(activePreset, intensity, lighting),
    [activePreset, intensity, lighting]
  );
  const effectiveOverlay = useMemo(
    () => CameraFilterService.resolveOverlay(activePreset, intensity),
    [activePreset, intensity]
  );

  const isPreviewLive =
    cameraState === "READY" ||
    cameraState === "COUNTDOWN" ||
    cameraState === "RECORDING" ||
    cameraState === "PAUSED";

  useEffect(() => {
    if (!isPreviewLive || previewItem) {
      if (rafRef.current) {
        cancelAnimationFrame(rafRef.current);
        rafRef.current = null;
      }
      return;
    }

    const renderLoop = () => {
      const video = videoRef.current;
      const canvas = canvasRef.current;
      if (video && canvas && video.readyState >= 2 && video.videoWidth > 0) {
        renderFrameToCanvas({
          video,
          canvas,
          aspectRatio: settings.aspectRatio,
          resolution: settings.resolution,
          cssFilter: effectiveCssFilter,
          overlay: effectiveOverlay,
          mirror: facingMode === "user" && settings.mirrorFrontPreview,
        });
      }
      rafRef.current = requestAnimationFrame(renderLoop);
    };

    rafRef.current = requestAnimationFrame(renderLoop);
    return () => {
      if (rafRef.current) {
        cancelAnimationFrame(rafRef.current);
        rafRef.current = null;
      }
    };
  }, [
    effectiveCssFilter,
    effectiveOverlay,
    facingMode,
    isPreviewLive,
    previewItem,
    settings.aspectRatio,
    settings.mirrorFrontPreview,
    settings.resolution,
  ]);

  const pushCapturedItem = useCallback((item: CapturedMediaItem) => {
    setGallery((prev) => [item, ...prev.slice(0, 19)]);
    setPreviewItem(item);
    setUploadProgress(null);
    setUploadResult(null);
    setSavedLocally(false);
    setLocalSaveMsg(null);
    setCameraState("CAPTURED");
  }, []);

  const finalizeVideoOutput = useCallback(
    (output: RecordedClipOutput) => {
      const canvas = canvasRef.current;
      const id = `video_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`;
      const item: CapturedMediaItem = {
        id,
        kind: "VIDEO",
        blob: output.blob,
        objectUrl: URL.createObjectURL(output.blob),
        mimeType: output.mimeType,
        filename: `vyro_camera_${Date.now()}.${output.extension}`,
        sizeBytes: output.estimatedSizeBytes,
        width: canvas?.width || 720,
        height: canvas?.height || 1280,
        aspectRatio: settings.aspectRatio,
        durationMs: output.durationMs,
        filterId: activePreset.id,
        filterIntensity: intensity,
        createdAt: Date.now(),
      };
      pushCapturedItem(item);
    },
    [activePreset.id, intensity, pushCapturedItem, settings.aspectRatio]
  );

  const performPhotoCapture = useCallback(async () => {
    const video = videoRef.current;
    if (!video) return;
    if (flashOn && facingMode === "user") {
      setScreenFlash(true);
      setTimeout(() => setScreenFlash(false), 220);
    }
    transitionTo("PROCESSING");
    try {
      const item = await CameraCaptureService.capturePhoto({
        video,
        aspectRatio: settings.aspectRatio,
        resolution: settings.resolution,
        cssFilter: effectiveCssFilter,
        overlay: effectiveOverlay,
        mirrorOutput: facingMode === "user" && settings.mirrorFrontOutput,
        preferredFormat: settings.photoFormat,
        quality: settings.photoQuality,
        filterId: activePreset.id,
        filterIntensity: intensity,
      });
      pushCapturedItem(item);
    } catch (err) {
      setErrorInfo({
        code: "UNKNOWN",
        title: "Chụp ảnh thất bại",
        message: err instanceof Error ? err.message : "Không thể ghi nhận ảnh từ camera.",
        recoverable: true,
      });
      transitionTo("READY");
    }
  }, [
    activePreset.id,
    effectiveCssFilter,
    effectiveOverlay,
    facingMode,
    flashOn,
    intensity,
    pushCapturedItem,
    settings,
    transitionTo,
  ]);

  const startRecordingSession = useCallback(
    (quickLimitSec?: number) => {
      const canvas = canvasRef.current;
      const stream = streamServiceRef.current.getStream();
      if (!canvas || !stream) return;

      const maxSec = quickLimitSec ?? settings.maxRecordingSec;
      const audioTrack = settings.audioEnabled ? stream.getAudioTracks()[0] ?? null : null;

      setElapsedMs(0);
      setEstimatedBytes(0);

      const started = recorderRef.current.start({
        canvas,
        sourceAudioTrack: audioTrack,
        limits: {
          maxDurationSec: maxSec,
          maxSizeBytes: settings.maxRecordingSizeMb * 1024 * 1024,
          videoBitsPerSecond: settings.resolution === "high" ? 4_000_000 : 2_200_000,
          audioBitsPerSecond: 128_000,
          fps: 30,
        },
        onTick: (ms, bytes) => {
          setElapsedMs(ms);
          setEstimatedBytes(bytes);
        },
        onAutoStop: (output) => {
          finalizeVideoOutput(output);
        },
        onError: (msg) => {
          setErrorInfo({
            code: "RECORDER_UNSUPPORTED",
            title: "Lỗi quay video",
            message: msg,
            recoverable: true,
          });
          transitionTo("READY");
        },
      });
      if (started) {
        transitionTo("RECORDING");
      }
    },
    [finalizeVideoOutput, settings, transitionTo]
  );

  const stopRecordingSession = useCallback(async () => {
    transitionTo("PROCESSING");
    const out = await recorderRef.current.stop();
    if (out) {
      finalizeVideoOutput(out);
    } else {
      transitionTo("READY");
    }
  }, [finalizeVideoOutput, transitionTo]);

  const runWithCountdown = useCallback(
    (action: () => void) => {
      if (settings.countdownSec <= 0) {
        action();
        return;
      }
      transitionTo("COUNTDOWN");
      let left = settings.countdownSec;
      setCountdown(left);
      countdownTimerRef.current = setInterval(() => {
        left -= 1;
        if (left <= 0) {
          if (countdownTimerRef.current) clearInterval(countdownTimerRef.current);
          countdownTimerRef.current = null;
          setCountdown(null);
          action();
        } else {
          setCountdown(left);
        }
      }, 1000);
    },
    [settings.countdownSec, transitionTo]
  );

  const handlePrimaryCapture = () => {
    if (cameraState === "RECORDING" || cameraState === "PAUSED") {
      void stopRecordingSession();
      return;
    }
    if (cameraState !== "READY") return;

    if (mode === "PHOTO") {
      runWithCountdown(() => void performPhotoCapture());
      return;
    }
    if (mode === "VIDEO") {
      runWithCountdown(() => startRecordingSession());
      return;
    }
    // QUICK mode: nút chính quay nhanh tối đa 15s (kèm nút phụ chụp nhanh 1 chạm)
    runWithCountdown(() => startRecordingSession(15));
  };

  const handleTogglePause = () => {
    if (cameraState === "RECORDING") {
      if (recorderRef.current.pause()) transitionTo("PAUSED");
    } else if (cameraState === "PAUSED") {
      if (recorderRef.current.resume()) transitionTo("RECORDING");
    }
  };

  const handleModeChange = (nextMode: CameraMode) => {
    if (cameraState === "RECORDING" || cameraState === "PAUSED") return;
    setMode(nextMode);
    // Nếu camera đã mở và đổi yêu cầu mic (PHOTO <-> VIDEO/QUICK), khởi động lại stream tương ứng
    if (streamServiceRef.current.getStream()) {
      const hadAudio = streamServiceRef.current.getStream()!.getAudioTracks().length > 0;
      const shouldHaveAudio = (nextMode === "VIDEO" || nextMode === "QUICK") && settings.audioEnabled;
      if (hadAudio !== shouldHaveAudio) {
        void startCameraStream({ targetMode: nextMode });
      }
    }
  };

  const handleFlipCamera = () => {
    const nextFacing = facingMode === "user" ? "environment" : "user";
    setFacingMode(nextFacing);
    setActiveDeviceId(null);
    if (streamServiceRef.current.getStream()) {
      void startCameraStream({ targetFacing: nextFacing, targetDeviceId: null });
    }
  };

  const handleSelectDevice = (deviceId: string) => {
    setActiveDeviceId(deviceId);
    const chosen = devices.find((d) => d.deviceId === deviceId);
    const nextFacing =
      chosen?.facingHint === "user" || chosen?.facingHint === "environment"
        ? chosen.facingHint
        : facingMode;
    setFacingMode(nextFacing);
    if (streamServiceRef.current.getStream()) {
      void startCameraStream({ targetDeviceId: deviceId, targetFacing: nextFacing });
    }
  };

  const handleSettingsChange = (next: CameraSettings) => {
    const saved = CameraSettingsService.save(next);
    const needRestart =
      saved.resolution !== settings.resolution || saved.audioEnabled !== settings.audioEnabled;
    setSettings(saved);
    if (needRestart && streamServiceRef.current.getStream()) {
      void startCameraStream({ targetSettings: saved });
    }
  };

  const handleToggleFlash = async () => {
    const next = !flashOn;
    const ok = await streamServiceRef.current.setTorch(next);
    if (ok || facingMode === "user") setFlashOn(next);
  };

  const handleZoomChange = async (val: number) => {
    setZoom(val);
    await streamServiceRef.current.setHardwareZoom(val);
  };

  const handleDeleteGalleryItem = async (id: string) => {
    setGallery((prev) => {
      const removed = prev.filter((x) => x.id === id);
      revokeCapturedMediaUrls(removed);
      return prev.filter((x) => x.id !== id);
    });
    await CameraSessionManager.deleteSavedCapture(id);
    if (previewItem?.id === id) {
      setPreviewItem(null);
      transitionTo(streamServiceRef.current.getStream() ? "READY" : "IDLE_PERMISSION");
    }
  };

  const handleClearAllGallery = async () => {
    revokeCapturedMediaUrls(gallery);
    setGallery([]);
    await CameraSessionManager.clearAllSavedCaptures();
  };

  const handleSaveDraft = async () => {
    if (!previewItem) return;
    const res = await CameraSessionManager.saveCaptureWithQuota(previewItem);
    if (res.saved) {
      setSavedLocally(true);
      setLocalSaveMsg("Đã lưu tạm trên thiết bị (có giới hạn bộ nhớ 120MB).");
    } else {
      setLocalSaveMsg(res.error || "Không thể lưu bản nháp.");
    }
  };

  const handleDownloadPreview = () => {
    if (!previewItem) return;
    const a = document.createElement("a");
    a.href = previewItem.objectUrl;
    a.download = previewItem.filename;
    a.click();
  };

  const handleConfirmUpload = async () => {
    if (!previewItem) return;
    transitionTo("UPLOADING");
    try {
      const result = await uploadAdapterRef.current.uploadCapturedMedia(previewItem, (p) => {
        setUploadProgress(p);
      });
      setUploadResult(result);
      transitionTo("CAPTURED");
    } catch {
      transitionTo("UPLOAD_FAILED");
    }
  };

  const handleCancelUpload = async () => {
    await uploadAdapterRef.current.cancel();
    transitionTo("CAPTURED");
  };

  const handleContinueToCreate = () => {
    if (!previewItem || !uploadResult || uploadResult.status !== "READY") return;
    stopAllHardware();
    setCreateHandoff({
      mediaId: uploadResult.mediaId,
      kind: previewItem.kind,
      name: previewItem.filename,
      previewUrl: uploadResult.previewUrl || previewItem.objectUrl,
    });
    router.push("/create");
  };

  const handleOpenInVideoEditor = () => {
    if (!previewItem || !uploadResult || uploadResult.status !== "READY") return;
    stopAllHardware();
    setCreateHandoff({
      mediaId: uploadResult.mediaId,
      kind: previewItem.kind,
      name: previewItem.filename,
      previewUrl: uploadResult.publicUrl || uploadResult.previewUrl || previewItem.objectUrl,
    });
    router.push("/studio/video-editor");
  };

  const closePreviewToCamera = () => {
    setPreviewItem(null);
    setUploadProgress(null);
    setUploadResult(null);
    transitionTo(streamServiceRef.current.getStream() ? "READY" : "IDLE_PERMISSION");
  };

  const recording = cameraState === "RECORDING" || cameraState === "PAUSED";

  return (
    <div className="relative flex h-dvh w-full flex-col overflow-hidden bg-[#09090F] text-white">
      <CameraToolbar
        torchSupported={capabilities.torchSupported}
        flashOn={flashOn}
        onToggleFlash={() => void handleToggleFlash()}
        countdownSec={settings.countdownSec}
        onCycleCountdown={(c) => handleSettingsChange({ ...settings, countdownSec: c })}
        aspectRatio={settings.aspectRatio}
        onCycleAspect={(a) => handleSettingsChange({ ...settings, aspectRatio: a })}
        gridEnabled={settings.gridEnabled}
        onToggleGrid={() =>
          handleSettingsChange({ ...settings, gridEnabled: !settings.gridEnabled })
        }
        onOpenSettings={() => setSettingsOpen(true)}
        disabled={recording || cameraState === "COUNTDOWN"}
        audioNotice={audioNotice}
      />

      <CameraPreview
        videoRef={videoRef}
        canvasRef={canvasRef}
        cameraState={cameraState}
        aspectRatio={settings.aspectRatio}
        gridEnabled={settings.gridEnabled}
        countdown={countdown}
        screenFlash={screenFlash}
        errorInfo={errorInfo}
        onRequestStartCamera={() => void startCameraStream()}
      />

      {/* Side Camera Switch & Hardware Zoom */}
      {isPreviewLive && (
        <div className="fixed right-3 top-1/2 z-30 -translate-y-1/2">
          <CameraDeviceSelector
            devices={devices}
            activeDeviceId={activeDeviceId}
            facingMode={facingMode}
            capabilities={capabilities}
            zoom={zoom}
            onSelectDevice={handleSelectDevice}
            onFlipCamera={handleFlipCamera}
            onZoomChange={(v) => void handleZoomChange(v)}
            disabled={recording || cameraState === "COUNTDOWN"}
          />
        </div>
      )}

      {/* Bottom Controls Dock */}
      {!previewItem && (
        <motion.footer
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.2 }}
          className="fixed inset-x-0 bottom-0 z-30 bg-gradient-to-t from-black/95 via-black/75 to-transparent px-3 pt-4 pb-4 space-y-2.5 safe-bottom"
        >
          {recording && (
            <RecordingTimer
              elapsedMs={elapsedMs}
              maxDurationSec={mode === "QUICK" ? 15 : settings.maxRecordingSec}
              paused={cameraState === "PAUSED"}
              estimatedBytes={estimatedBytes}
            />
          )}

          {isPreviewLive && !recording && (
            <FilterCarousel
              presets={presets}
              activePreset={activePreset}
              intensity={intensity}
              lighting={lighting}
              mode={mode}
              onSelectPreset={(preset) => {
                setActivePreset(preset);
                setIntensity(preset.intensity);
              }}
              onChangeIntensity={setIntensity}
              onChangeLighting={setLighting}
              onResetAll={() => {
                setActivePreset(presets[0]);
                setIntensity(presets[0].intensity);
                setLighting(DEFAULT_LIGHTING);
              }}
              disabled={cameraState === "COUNTDOWN"}
            />
          )}

          <div className="mx-auto flex max-w-md items-center justify-between gap-3 px-2">
            <CaptureGallery
              items={gallery}
              onSelect={(item) => {
                setPreviewItem(item);
                setUploadProgress(null);
                setUploadResult(null);
                setCameraState("CAPTURED");
              }}
              onDelete={(id) => void handleDeleteGalleryItem(id)}
              onClearAll={() => void handleClearAllGallery()}
            />

            <div className="flex flex-col items-center gap-2">
              <div className="flex items-center gap-3">
                <CaptureButton
                  mode={mode}
                  recording={recording}
                  paused={cameraState === "PAUSED"}
                  pauseSupported={capabilities.pauseResumeSupported}
                  disabled={!isPreviewLive || cameraState === "COUNTDOWN"}
                  onCaptureOrToggleRecord={handlePrimaryCapture}
                  onTogglePause={handleTogglePause}
                />

                {mode === "QUICK" && isPreviewLive && !recording && (
                  <button
                    type="button"
                    disabled={cameraState === "COUNTDOWN"}
                    onClick={() => runWithCountdown(() => void performPhotoCapture())}
                    aria-label="Chụp ảnh nhanh 1 chạm"
                    title="Chụp ảnh nhanh"
                    className="flex h-11 w-11 items-center justify-center rounded-full border border-white/25 bg-black/70 text-[#22D3EE] hover:bg-white/15"
                  >
                    <Zap className="h-4 w-4" />
                  </button>
                )}
              </div>

              <CameraModeSelector
                mode={mode}
                onChangeMode={handleModeChange}
                disabled={recording || cameraState === "COUNTDOWN"}
              />
            </div>

            <div className="w-11" />
          </div>
        </motion.footer>
      )}

      <CameraSettingsPanel
        open={settingsOpen}
        settings={settings}
        capabilities={capabilities}
        onChange={handleSettingsChange}
        onClose={() => setSettingsOpen(false)}
      />

      <MediaPreviewModal
        item={previewItem}
        uploadProgress={uploadProgress}
        uploadResult={uploadResult}
        savedLocally={savedLocally}
        localSaveMsg={localSaveMsg}
        onRetake={closePreviewToCamera}
        onDelete={() => {
          if (previewItem) void handleDeleteGalleryItem(previewItem.id);
        }}
        onDownload={handleDownloadPreview}
        onSaveDraft={() => void handleSaveDraft()}
        onConfirmUpload={() => void handleConfirmUpload()}
        onCancelUpload={() => void handleCancelUpload()}
        onContinueToCreate={handleContinueToCreate}
        onOpenInVideoEditor={handleOpenInVideoEditor}
      />
    </div>
  );
}

export function CameraStudio() {
  return (
    <CameraErrorBoundary>
      <CameraStudioInner />
    </CameraErrorBoundary>
  );
}
