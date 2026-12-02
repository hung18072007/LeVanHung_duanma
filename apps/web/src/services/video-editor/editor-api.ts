import { apiFetch, getStoredTokens, type MediaStatusOut } from "@/lib/api-client";
import { CameraSessionManager } from "@/lib/camera/session-manager";
import { uploadStudioBlobToPipeline } from "@/lib/studio-drafts";
import { serializeTimelineToApi } from "@/lib/video-editor/timeline-engine";
import type {
  AspectRatioPreset,
  MediaLibraryAsset,
  TimelineState,
  VideoExportOut,
  VideoProjectAssetOut,
  VideoProjectOut,
} from "@/types/video-editor";

export const VideoEditorApi = {
  async listProjects(): Promise<VideoProjectOut[]> {
    const res = await apiFetch<VideoProjectOut[]>("/video-projects");
    return res.success && res.data ? res.data : [];
  },

  async createProject(payload: {
    title: string;
    aspect_ratio: AspectRatioPreset;
    canvas_width: number;
    canvas_height: number;
    fps: 24 | 30 | 60;
    timeline_json?: Record<string, unknown>;
  }): Promise<VideoProjectOut> {
    const res = await apiFetch<VideoProjectOut>("/video-projects", {
      method: "POST",
      body: JSON.stringify({ project_type: "VIDEO", ...payload }),
    });
    if (!res.success || !res.data) {
      throw new Error(res.error?.message || "Không thể tạo dự án video.");
    }
    return res.data;
  },

  async getProject(projectId: string): Promise<VideoProjectOut> {
    const res = await apiFetch<VideoProjectOut>(`/video-projects/${projectId}`);
    if (!res.success || !res.data) {
      throw new Error(res.error?.message || "Không tìm thấy dự án video.");
    }
    return res.data;
  },

  async updateProject(
    projectId: string,
    patch: {
      title?: string;
      aspect_ratio?: AspectRatioPreset;
      canvas_width?: number;
      canvas_height?: number;
      fps?: 24 | 30 | 60;
      timeline?: TimelineState;
    }
  ): Promise<VideoProjectOut> {
    const body: Record<string, unknown> = {};
    if (patch.title !== undefined) body.title = patch.title;
    if (patch.aspect_ratio !== undefined) body.aspect_ratio = patch.aspect_ratio;
    if (patch.canvas_width !== undefined) body.canvas_width = patch.canvas_width;
    if (patch.canvas_height !== undefined) body.canvas_height = patch.canvas_height;
    if (patch.fps !== undefined) body.fps = patch.fps;
    if (patch.timeline !== undefined) body.timeline_json = serializeTimelineToApi(patch.timeline);

    const res = await apiFetch<VideoProjectOut>(`/video-projects/${projectId}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    });
    if (!res.success || !res.data) {
      throw new Error(res.error?.message || "Không thể lưu dự án.");
    }
    return res.data;
  },

  async saveTimeline(projectId: string, timeline: TimelineState): Promise<VideoProjectOut> {
    const res = await apiFetch<VideoProjectOut>(`/video-projects/${projectId}/timeline`, {
      method: "PUT",
      body: JSON.stringify(serializeTimelineToApi(timeline)),
    });
    if (!res.success || !res.data) {
      throw new Error(res.error?.message || "Không thể lưu timeline.");
    }
    return res.data;
  },

  async duplicateProject(projectId: string): Promise<VideoProjectOut> {
    const res = await apiFetch<VideoProjectOut>(`/video-projects/${projectId}/duplicate`, {
      method: "POST",
    });
    if (!res.success || !res.data) {
      throw new Error(res.error?.message || "Không thể nhân bản dự án.");
    }
    return res.data;
  },

  async deleteProject(projectId: string): Promise<void> {
    const res = await apiFetch(`/video-projects/${projectId}`, { method: "DELETE" });
    if (!res.success) {
      throw new Error(res.error?.message || "Không thể xóa dự án.");
    }
  },

  async listProjectAssets(projectId: string): Promise<VideoProjectAssetOut[]> {
    const res = await apiFetch<VideoProjectAssetOut[]>(`/video-projects/${projectId}/assets`);
    return res.success && res.data ? res.data : [];
  },

  async attachAsset(
    projectId: string,
    payload: {
      media_id: string;
      asset_type: "VIDEO" | "IMAGE" | "AUDIO";
      title: string;
      metadata_json?: Record<string, unknown>;
    }
  ): Promise<VideoProjectAssetOut> {
    const res = await apiFetch<VideoProjectAssetOut>(`/video-projects/${projectId}/assets`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
    if (!res.success || !res.data) {
      throw new Error(res.error?.message || "Không thể gắn media vào dự án.");
    }
    return res.data;
  },

  async removeProjectAsset(projectId: string, assetId: string): Promise<void> {
    await apiFetch(`/video-projects/${projectId}/assets/${assetId}`, { method: "DELETE" });
  },

  async fetchUserMediaLibrary(): Promise<MediaLibraryAsset[]> {
    const [serverRes, cameraCaptures] = await Promise.all([
      apiFetch<MediaStatusOut[]>("/users/me/media?status=READY&limit=40"),
      CameraSessionManager.listSavedCaptures(),
    ]);

    const items: MediaLibraryAsset[] = [];
    if (serverRes.success && serverRes.data) {
      for (const m of serverRes.data) {
        const preview = m.mp4_fallback_url || m.public_url || m.thumbnail_url || "";
        if (!preview) continue;
        items.push({
          assetId: m.media_id,
          mediaId: m.media_id,
          kind: m.media_kind === "IMAGE" ? "IMAGE" : "VIDEO",
          title: `VYRO Media ${m.media_id.slice(-6)}`,
          previewUrl: preview,
          thumbnailUrl: m.thumbnail_url,
          durationMs: m.duration_ms || 5000,
          width: m.width || 1080,
          height: m.height || 1920,
          sizeBytes: m.size_bytes || 0,
          mimeType: m.media_kind === "IMAGE" ? "image/webp" : "video/mp4",
          status: "READY",
          origin: "VYRO_MEDIA",
        });
      }
    }

    for (const cam of cameraCaptures) {
      items.push({
        assetId: `cam_${cam.id}`,
        mediaId: null,
        kind: cam.kind,
        title: cam.filename,
        previewUrl: URL.createObjectURL(cam.blob),
        durationMs: cam.durationMs || 5000,
        width: cam.width,
        height: cam.height,
        sizeBytes: cam.sizeBytes,
        mimeType: cam.mimeType,
        status: "LOCAL_CAMERA",
        origin: "CAMERA_STUDIO",
      });
    }
    return items;
  },

  async uploadFileToMediaPipeline(
    file: File | Blob,
    filename: string,
    kind: "VIDEO" | "IMAGE",
    onProgress?: (pct: number, status: string) => void
  ): Promise<{ mediaId: string; previewUrl?: string }> {
    const res = await uploadStudioBlobToPipeline(file, filename, kind, onProgress);
    if ("error" in res) throw new Error(res.error);
    return res;
  },

  async startServerExport(
    projectId: string,
    payload: {
      resolution: "720p" | "1080p";
      fps: 30 | 60;
      quality: "standard" | "high";
      aspect_ratio: AspectRatioPreset;
      filename: string;
    }
  ): Promise<VideoExportOut> {
    const res = await apiFetch<VideoExportOut>(`/video-projects/${projectId}/exports`, {
      method: "POST",
      body: JSON.stringify({ ...payload, output_format: "mp4" }),
    });
    if (!res.success || !res.data) {
      throw new Error(res.error?.message || "Không thể khởi tạo tác vụ xuất MP4.");
    }
    return res.data;
  },

  async getExportStatus(exportId: string): Promise<VideoExportOut> {
    const res = await apiFetch<VideoExportOut>(`/video-exports/${exportId}`);
    if (!res.success || !res.data) {
      throw new Error(res.error?.message || "Không lấy được tiến độ xuất video.");
    }
    return res.data;
  },

  async cancelExport(exportId: string): Promise<VideoExportOut> {
    const res = await apiFetch<VideoExportOut>(`/video-exports/${exportId}/cancel`, {
      method: "POST",
    });
    if (!res.success || !res.data) {
      throw new Error(res.error?.message || "Không thể hủy tác vụ xuất.");
    }
    return res.data;
  },

  async downloadExportFile(exportId: string, filename: string): Promise<void> {
    const { access } = getStoredTokens();
    const baseUrl = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000/api/v1";
    const resp = await fetch(`${baseUrl}/video-exports/${exportId}/download`, {
      headers: access ? { Authorization: `Bearer ${access}` } : {},
    });
    if (!resp.ok) {
      throw new Error(`Tải xuống thất bại (HTTP ${resp.status}).`);
    }
    const blob = await resp.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  },
};
