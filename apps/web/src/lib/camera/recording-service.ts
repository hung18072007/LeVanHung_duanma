export type RecordingState = "IDLE" | "RECORDING" | "PAUSED" | "STOPPING";

export interface RecordingLimits {
  maxDurationSec: number;
  maxSizeBytes: number;
  videoBitsPerSecond: number;
  audioBitsPerSecond: number;
  fps: number;
}

export interface RecordedClipOutput {
  blob: Blob;
  mimeType: string;
  extension: "mp4" | "webm";
  durationMs: number;
  estimatedSizeBytes: number;
}

const PREFERRED_RECORDING_MIMES = [
  "video/mp4;codecs=avc1.42E01E,mp4a.40.2",
  "video/mp4",
  "video/webm;codecs=vp9,opus",
  "video/webm;codecs=vp8,opus",
  "video/webm;codecs=vp8",
  "video/webm",
] as const;

export function selectSupportedRecordingMime(
  isTypeSupportedFn: ((mime: string) => boolean) | undefined =
    typeof MediaRecorder !== "undefined" ? (m) => MediaRecorder.isTypeSupported(m) : undefined
): string | null {
  if (!isTypeSupportedFn) return null;
  for (const candidate of PREFERRED_RECORDING_MIMES) {
    try {
      if (isTypeSupportedFn(candidate)) return candidate;
    } catch {
      // Ignore browser quirks
    }
  }
  return "";
}

export function extensionForVideoMime(mimeType: string): "mp4" | "webm" {
  return mimeType.toLowerCase().includes("mp4") ? "mp4" : "webm";
}

export function canTransitionRecordingState(current: RecordingState, next: RecordingState): boolean {
  const allowed: Record<RecordingState, RecordingState[]> = {
    IDLE: ["RECORDING"],
    RECORDING: ["PAUSED", "STOPPING", "IDLE"],
    PAUSED: ["RECORDING", "STOPPING", "IDLE"],
    STOPPING: ["IDLE"],
  };
  return allowed[current].includes(next);
}

export class VideoRecordingService {
  private recorder: MediaRecorder | null = null;
  private chunks: Blob[] = [];
  private state: RecordingState = "IDLE";
  private totalSizeBytes = 0;
  private activeSegmentStartMs = 0;
  private accumulatedMs = 0;
  private mimeType = "video/webm";
  private durationTimer: ReturnType<typeof setInterval> | null = null;
  private canvasStream: MediaStream | null = null;

  getState(): RecordingState {
    return this.state;
  }

  getElapsedMs(): number {
    if (this.state === "RECORDING") {
      return this.accumulatedMs + (Date.now() - this.activeSegmentStartMs);
    }
    return this.accumulatedMs;
  }

  getEstimatedBytes(): number {
    return this.totalSizeBytes;
  }

  getActiveMimeType(): string {
    return this.mimeType;
  }

  start(params: {
    canvas: HTMLCanvasElement;
    sourceAudioTrack?: MediaStreamTrack | null;
    limits: RecordingLimits;
    onTick?: (elapsedMs: number, estimatedBytes: number) => void;
    onAutoStop?: (output: RecordedClipOutput, reason: "MAX_DURATION" | "MAX_SIZE") => void;
    onError?: (msg: string) => void;
  }): boolean {
    if (typeof MediaRecorder === "undefined") {
      params.onError?.("Trình duyệt không hỗ trợ MediaRecorder để quay video.");
      return false;
    }
    if (!canTransitionRecordingState(this.state, "RECORDING")) return false;

    const pickedMime = selectSupportedRecordingMime();
    if (pickedMime === null) {
      params.onError?.("Không tìm thấy bộ mã hóa video tương thích trên trình duyệt.");
      return false;
    }

    const canvasStream = params.canvas.captureStream(params.limits.fps);
    if (params.sourceAudioTrack && params.sourceAudioTrack.readyState === "live") {
      canvasStream.addTrack(params.sourceAudioTrack);
    }
    this.canvasStream = canvasStream;

    const recorderOptions: MediaRecorderOptions = {
      videoBitsPerSecond: params.limits.videoBitsPerSecond,
      audioBitsPerSecond: params.limits.audioBitsPerSecond,
    };
    if (pickedMime) {
      recorderOptions.mimeType = pickedMime;
    }

    let recorder: MediaRecorder;
    try {
      recorder = new MediaRecorder(canvasStream, recorderOptions);
    } catch {
      // Fallback không truyền bitrate/mimeType nếu trình duyệt từ chối option
      try {
        recorder = new MediaRecorder(canvasStream);
      } catch {
        this.cleanupTracks();
        params.onError?.("Không thể khởi tạo phiên quay MediaRecorder.");
        return false;
      }
    }

    this.chunks = [];
    this.totalSizeBytes = 0;
    this.accumulatedMs = 0;
    this.mimeType = recorder.mimeType || pickedMime || "video/webm";
    this.recorder = recorder;
    this.state = "RECORDING";
    this.activeSegmentStartMs = Date.now();

    let stopReason: "MAX_DURATION" | "MAX_SIZE" | null = null;

    recorder.ondataavailable = (ev) => {
      if (ev.data && ev.data.size > 0) {
        this.chunks.push(ev.data);
        this.totalSizeBytes += ev.data.size;
        if (this.totalSizeBytes >= params.limits.maxSizeBytes && this.state !== "STOPPING") {
          stopReason = "MAX_SIZE";
          void this.stop().then((out) => {
            if (out) params.onAutoStop?.(out, "MAX_SIZE");
          });
        }
      }
    };

    recorder.onerror = () => {
      this.clearTimers();
      this.cleanupTracks();
      this.state = "IDLE";
      params.onError?.("Lỗi bộ ghi hình khi đang quay video.");
    };

    try {
      // Timeslice 1000ms giúp theo dõi dung lượng tăng dần thay vì đợi hết video
      recorder.start(1000);
    } catch {
      this.cleanupTracks();
      this.state = "IDLE";
      params.onError?.("Không thể bắt đầu quay video.");
      return false;
    }

    this.durationTimer = setInterval(() => {
      const elapsed = this.getElapsedMs();
      params.onTick?.(elapsed, this.totalSizeBytes);
      if (elapsed >= params.limits.maxDurationSec * 1000 && !stopReason && this.state === "RECORDING") {
        stopReason = "MAX_DURATION";
        void this.stop().then((out) => {
          if (out) params.onAutoStop?.(out, "MAX_DURATION");
        });
      }
    }, 200);

    return true;
  }

  pause(): boolean {
    if (!this.recorder || this.state !== "RECORDING") return false;
    if (typeof this.recorder.pause !== "function") return false;
    try {
      this.recorder.pause();
      this.accumulatedMs += Date.now() - this.activeSegmentStartMs;
      this.state = "PAUSED";
      return true;
    } catch {
      return false;
    }
  }

  resume(): boolean {
    if (!this.recorder || this.state !== "PAUSED") return false;
    if (typeof this.recorder.resume !== "function") return false;
    try {
      this.recorder.resume();
      this.activeSegmentStartMs = Date.now();
      this.state = "RECORDING";
      return true;
    } catch {
      return false;
    }
  }

  stop(): Promise<RecordedClipOutput | null> {
    this.clearTimers();
    if (!this.recorder || this.state === "IDLE") {
      this.cleanupTracks();
      return Promise.resolve(null);
    }
    if (this.state === "RECORDING") {
      this.accumulatedMs += Date.now() - this.activeSegmentStartMs;
    }
    this.state = "STOPPING";
    const rec = this.recorder;
    const durationMs = Math.max(500, this.accumulatedMs);

    return new Promise((resolve) => {
      const finalize = () => {
        const cleanMime = (rec.mimeType || this.mimeType || "video/webm").split(";")[0];
        const blob = new Blob(this.chunks, { type: cleanMime });
        const sizeBytes = blob.size;
        this.chunks = [];
        this.recorder = null;
        this.state = "IDLE";
        this.cleanupTracks();
        if (blob.size === 0) {
          resolve(null);
          return;
        }
        resolve({
          blob,
          mimeType: cleanMime,
          extension: extensionForVideoMime(cleanMime),
          durationMs,
          estimatedSizeBytes: sizeBytes,
        });
      };

      rec.onstop = finalize;
      try {
        if (rec.state !== "inactive") {
          rec.stop();
        } else {
          finalize();
        }
      } catch {
        finalize();
      }
    });
  }

  abort(): void {
    this.clearTimers();
    try {
      if (this.recorder && this.recorder.state !== "inactive") {
        this.recorder.stop();
      }
    } catch {
      // Ignore abort stop error
    }
    this.chunks = [];
    this.recorder = null;
    this.state = "IDLE";
    this.cleanupTracks();
  }

  private clearTimers(): void {
    if (this.durationTimer) {
      clearInterval(this.durationTimer);
      this.durationTimer = null;
    }
  }

  private cleanupTracks(): void {
    if (this.canvasStream) {
      // Chỉ stop track sinh từ canvas, không stop track audio gốc từ CameraStreamService
      for (const track of this.canvasStream.getVideoTracks()) {
        try {
          track.stop();
        } catch {
          // Ignore
        }
      }
      this.canvasStream = null;
    }
  }
}
