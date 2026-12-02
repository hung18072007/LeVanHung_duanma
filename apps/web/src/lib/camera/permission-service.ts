import type { CameraErrorInfo } from "@/lib/camera/types";

export interface PermissionRequestOptions {
  video?: boolean | MediaTrackConstraints;
  audio?: boolean | MediaTrackConstraints;
}

export interface PermissionAcquisitionResult {
  stream: MediaStream | null;
  audioGranted: boolean;
  audioNotice: string | null;
  error: CameraErrorInfo | null;
}

export function isSecureCameraContext(): boolean {
  if (typeof window === "undefined") return false;
  if (window.isSecureContext) return true;
  const host = window.location.hostname;
  return host === "localhost" || host === "127.0.0.1";
}

export function isMediaDevicesSupported(): boolean {
  return (
    typeof navigator !== "undefined" &&
    Boolean(navigator.mediaDevices) &&
    typeof navigator.mediaDevices.getUserMedia === "function"
  );
}

export function classifyCameraError(err: unknown, context: "camera" | "microphone" = "camera"): CameraErrorInfo {
  const domErr = err as { name?: string; message?: string } | null;
  const name = domErr?.name ?? "UnknownError";

  if (name === "NotAllowedError" || name === "PermissionDeniedError") {
    return {
      code: "PERMISSION_DENIED",
      title: context === "microphone" ? "Chưa cấp quyền Microphone" : "Quyền truy cập Camera bị từ chối",
      message:
        "Trình duyệt đang chặn quyền Camera/Microphone. Vui lòng bật quyền trong biểu tượng ổ khóa trên thanh địa chỉ rồi bấm Thử lại.",
      recoverable: true,
    };
  }

  if (name === "NotFoundError" || name === "DevicesNotFoundError") {
    return {
      code: context === "microphone" ? "NO_MICROPHONE" : "NO_CAMERA",
      title: context === "microphone" ? "Không tìm thấy Microphone" : "Không phát hiện Camera",
      message:
        context === "microphone"
          ? "Thiết bị không có microphone khả dụng. Bạn vẫn có thể quay video không tiếng hoặc chụp ảnh."
          : "Không tìm thấy thiết bị camera nào trên máy. Bạn có thể chọn ảnh hoặc video có sẵn từ thiết bị.",
      recoverable: false,
    };
  }

  if (name === "NotReadableError" || name === "TrackStartError") {
    return {
      code: "DEVICE_IN_USE",
      title: "Camera đang được ứng dụng khác sử dụng",
      message:
        "Camera đang bận ở một tab trình duyệt hoặc ứng dụng họp khác (Zoom, Meet, OBS...). Hãy đóng ứng dụng kia và thử lại.",
      recoverable: true,
    };
  }

  if (name === "OverconstrainedError" || name === "ConstraintNotSatisfiedError") {
    return {
      code: "OVERCONSTRAINED",
      title: "Độ phân giải không tương thích",
      message: "Camera không hỗ trợ cấu hình độ phân giải đang chọn. Hệ thống sẽ hạ về cấu hình tương thích.",
      recoverable: true,
    };
  }

  if (name === "SecurityError") {
    return {
      code: "INSECURE_CONTEXT",
      title: "Cần kết nối bảo mật HTTPS",
      message: "Trình duyệt chỉ cho phép bật Camera trên HTTPS hoặc localhost.",
      recoverable: false,
    };
  }

  return {
    code: "UNKNOWN",
    title: "Không thể khởi động Camera",
    message: domErr?.message || "Đã xảy ra lỗi không xác định khi truy cập thiết bị quay.",
    recoverable: true,
  };
}

export const CameraPermissionService = {
  /**
   * Xin quyền camera một cách tường minh khi người dùng chủ động thao tác.
   * Nếu yêu cầu audio nhưng thiết bị không có mic hoặc từ chối mic, tự fallback sang quay chỉ video và báo rõ.
   */
  async requestCameraStream(options: PermissionRequestOptions): Promise<PermissionAcquisitionResult> {
    if (!isSecureCameraContext()) {
      return {
        stream: null,
        audioGranted: false,
        audioNotice: null,
        error: {
          code: "INSECURE_CONTEXT",
          title: "Cần HTTPS để mở Camera",
          message: "MediaDevices API yêu cầu HTTPS hoặc localhost/127.0.0.1.",
          recoverable: false,
        },
      };
    }

    if (!isMediaDevicesSupported()) {
      return {
        stream: null,
        audioGranted: false,
        audioNotice: null,
        error: {
          code: "UNSUPPORTED_BROWSER",
          title: "Trình duyệt không hỗ trợ Camera Web",
          message: "Trình duyệt hiện tại không cung cấp navigator.mediaDevices.getUserMedia.",
          recoverable: false,
        },
      };
    }

    const wantAudio = Boolean(options.audio);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: options.video ?? true,
        audio: options.audio ?? false,
      });
      return {
        stream,
        audioGranted: wantAudio && stream.getAudioTracks().length > 0,
        audioNotice: null,
        error: null,
      };
    } catch (err) {
      if (wantAudio) {
        const classified = classifyCameraError(err, "microphone");
        if (
          classified.code === "PERMISSION_DENIED" ||
          classified.code === "NO_MICROPHONE" ||
          classified.code === "OVERCONSTRAINED"
        ) {
          try {
            const videoOnlyStream = await navigator.mediaDevices.getUserMedia({
              video: options.video ?? true,
              audio: false,
            });
            return {
              stream: videoOnlyStream,
              audioGranted: false,
              audioNotice:
                "Không thể truy cập Microphone — đang tiếp tục ở chế độ chỉ hình (không âm thanh).",
              error: null,
            };
          } catch (videoErr) {
            return {
              stream: null,
              audioGranted: false,
              audioNotice: null,
              error: classifyCameraError(videoErr, "camera"),
            };
          }
        }
      }

      return {
        stream: null,
        audioGranted: false,
        audioNotice: null,
        error: classifyCameraError(err, "camera"),
      };
    }
  },
};
