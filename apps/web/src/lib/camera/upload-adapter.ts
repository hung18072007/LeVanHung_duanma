import { apiFetch, getStoredTokens, type MediaStatusOut } from "@/lib/api-client";
import type { CameraUploadResult, CapturedMediaItem } from "@/lib/camera/types";

export type CameraUploadStage =
  | "IDLE"
  | "INITIATING"
  | "UPLOADING"
  | "COMPLETING"
  | "PROCESSING"
  | "READY"
  | "FAILED"
  | "CANCELLED";

export interface CameraUploadProgress {
  stage: CameraUploadStage;
  progressPct: number;
  mediaId?: string;
  message: string;
}

const inFlightItemIds = new Set<string>();

export class CameraUploadAdapter {
  private abortController: AbortController | null = null;
  private activeMediaId: string | null = null;
  private cancelled = false;

  async uploadCapturedMedia(
    item: CapturedMediaItem,
    onProgress: (info: CameraUploadProgress) => void,
    visibility: "PUBLIC" | "PRIVATE" = "PUBLIC"
  ): Promise<CameraUploadResult> {
    if (inFlightItemIds.has(item.id)) {
      throw new Error("Tệp này đang được tải lên, vui lòng chờ hoàn tất.");
    }
    inFlightItemIds.add(item.id);
    this.cancelled = false;
    this.abortController = new AbortController();
    this.activeMediaId = null;

    try {
      const { access } = getStoredTokens();
      if (!access) {
        throw new Error("Bạn cần đăng nhập trước khi tải ảnh/video lên hệ thống.");
      }

      onProgress({ stage: "INITIATING", progressPct: 5, message: "Đang khởi tạo phiên upload..." });

      const initRes = await apiFetch<{
        media_id: string;
        chunk_size_bytes: number;
        upload_urls: { part_number: number; url: string }[];
      }>("/media/upload/initiate", {
        method: "POST",
        signal: this.abortController.signal,
        body: JSON.stringify({
          media_kind: item.kind,
          filename: item.filename,
          declared_mime: item.mimeType,
          size_bytes: item.sizeBytes,
          visibility,
        }),
      });

      if (!initRes.success || !initRes.data) {
        throw new Error(initRes.error?.message || "Không thể khởi tạo phiên upload media.");
      }

      const { media_id, chunk_size_bytes, upload_urls } = initRes.data;
      this.activeMediaId = media_id;

      const completedParts: { part_number: number; etag: string }[] = [];
      for (const part of upload_urls) {
        if (this.cancelled) {
          throw new Error("UPLOAD_CANCELLED");
        }
        const start = (part.part_number - 1) * chunk_size_bytes;
        const end = Math.min(item.blob.size, start + chunk_size_bytes);
        const chunk = item.blob.slice(start, end);
        const isLocalChunk = part.url.includes("/media/uploads/");

        const putRes = await fetch(part.url, {
          method: "PUT",
          headers: isLocalChunk && access ? { Authorization: `Bearer ${access}` } : {},
          body: chunk,
          signal: this.abortController.signal,
        });
        if (!putRes.ok) {
          throw new Error(`Tải chunk #${part.part_number} thất bại (HTTP ${putRes.status}).`);
        }

        let etag = putRes.headers.get("ETag") || `"part-${part.part_number}"`;
        if (isLocalChunk) {
          const json = (await putRes.json()) as { data?: { etag?: string } };
          if (json.data?.etag) etag = json.data.etag;
        } else {
          await apiFetch(`/media/uploads/${media_id}/parts`, {
            method: "PATCH",
            signal: this.abortController.signal,
            body: JSON.stringify({ part_number: part.part_number, etag, size_bytes: chunk.size }),
          });
        }

        completedParts.push({ part_number: part.part_number, etag });
        const pct = Math.max(10, Math.round((completedParts.length / upload_urls.length) * 60));
        onProgress({
          stage: "UPLOADING",
          progressPct: pct,
          mediaId: media_id,
          message: `Đang tải lên (${completedParts.length}/${upload_urls.length} phần)...`,
        });
      }

      if (this.cancelled) {
        throw new Error("UPLOAD_CANCELLED");
      }

      onProgress({
        stage: "COMPLETING",
        progressPct: 65,
        mediaId: media_id,
        message: "Đang ghép file và đưa vào kiểm duyệt bảo mật...",
      });

      const completeRes = await apiFetch(`/media/uploads/${media_id}/complete`, {
        method: "POST",
        signal: this.abortController.signal,
        body: JSON.stringify({ parts: completedParts }),
      });
      if (!completeRes.success) {
        throw new Error(completeRes.error?.message || "Không thể xác nhận hoàn tất upload.");
      }

      for (let attempt = 0; attempt < 90; attempt++) {
        if (this.cancelled) {
          throw new Error("UPLOAD_CANCELLED");
        }
        const stRes = await apiFetch<MediaStatusOut>(`/media/${media_id}/status`, {
          signal: this.abortController.signal,
        });
        if (stRes.success && stRes.data) {
          const st = stRes.data;
          onProgress({
            stage: "PROCESSING",
            progressPct: Math.max(68, st.progress_pct),
            mediaId: media_id,
            message:
              st.status === "PROCESSING"
                ? "Đang xử lý tối ưu ảnh/video..."
                : st.status === "QUEUED"
                ? "Đang kiểm tra tệp trong vùng cách ly..."
                : "Đang đồng bộ trạng thái media...",
          });

          if (st.status === "READY") {
            onProgress({
              stage: "READY",
              progressPct: 100,
              mediaId: media_id,
              message: "Media đã sẵn sàng để đăng bài!",
            });
            return {
              mediaId: media_id,
              status: "READY",
              previewUrl: st.thumbnail_url || st.public_url || undefined,
              publicUrl: st.public_url || undefined,
              thumbnailUrl: st.thumbnail_url || undefined,
            };
          }
          if (st.status === "FAILED" || st.status === "REJECTED") {
            throw new Error(
              st.failure_reason ||
                (st.status === "REJECTED"
                  ? "Tệp bị từ chối bởi bộ kiểm tra bảo mật Media Service."
                  : "Quá trình xử lý media thất bại.")
            );
          }
        }
        await new Promise((r) => setTimeout(r, 750));
      }

      throw new Error("Quá thời gian chờ xử lý media trên máy chủ.");
    } catch (err) {
      if (this.cancelled || (err instanceof DOMException && err.name === "AbortError")) {
        onProgress({ stage: "CANCELLED", progressPct: 0, message: "Đã hủy upload." });
        throw new Error("UPLOAD_CANCELLED");
      }
      const message = err instanceof Error ? err.message : "Tải media lên thất bại.";
      onProgress({
        stage: "FAILED",
        progressPct: 0,
        mediaId: this.activeMediaId ?? undefined,
        message,
      });
      throw new Error(message);
    } finally {
      inFlightItemIds.delete(item.id);
    }
  }

  async cancel(): Promise<void> {
    this.cancelled = true;
    this.abortController?.abort();
    if (this.activeMediaId) {
      try {
        await apiFetch(`/media/${this.activeMediaId}/multipart/abort`, { method: "POST" });
      } catch {
        // Ignore network failure during best-effort abort
      }
      this.activeMediaId = null;
    }
  }
}
