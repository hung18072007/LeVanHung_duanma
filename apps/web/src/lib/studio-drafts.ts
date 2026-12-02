import { apiFetch, getStoredTokens, type MediaStatusOut } from "@/lib/api-client";

export interface LocalStudioDraft {
  id: string;
  kind: "CAMERA_PHOTO" | "CAMERA_VIDEO" | "PHOTO" | "VIDEO";
  title: string;
  blob?: Blob;
  stateJson?: Record<string, unknown>;
  updatedAt: number;
}

const DB_NAME = "vyro_studio_db";
const STORE_NAME = "drafts";

function openStudioDb(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB_NAME, 1);
    req.onupgradeneeded = () => {
      const db = req.result;
      if (!db.objectStoreNames.contains(STORE_NAME)) {
        db.createObjectStore(STORE_NAME, { keyPath: "id" });
      }
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

export async function saveLocalDraft(draft: LocalStudioDraft): Promise<void> {
  const db = await openStudioDb();
  await new Promise<void>((resolve, reject) => {
    const tx = db.transaction(STORE_NAME, "readwrite");
    tx.objectStore(STORE_NAME).put(draft);
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
  });
}

export async function listLocalDrafts(): Promise<LocalStudioDraft[]> {
  const db = await openStudioDb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE_NAME, "readonly");
    const req = tx.objectStore(STORE_NAME).getAll();
    req.onsuccess = () => {
      const items = (req.result as LocalStudioDraft[]).sort((a, b) => b.updatedAt - a.updatedAt);
      resolve(items);
    };
    req.onerror = () => reject(req.error);
  });
}

export async function uploadStudioBlobToPipeline(
  blob: Blob,
  filename: string,
  kind: "VIDEO" | "IMAGE",
  onProgress?: (pct: number, status: string) => void
): Promise<{ mediaId: string; previewUrl?: string } | { error: string }> {
  const initRes = await apiFetch<{
    media_id: string;
    chunk_size_bytes: number;
    upload_urls: { part_number: number; url: string }[];
  }>("/media/uploads/init", {
    method: "POST",
    body: JSON.stringify({
      media_kind: kind,
      filename,
      declared_mime: blob.type || (kind === "VIDEO" ? "video/webm" : "image/webp"),
      size_bytes: blob.size,
    }),
  });

  if (!initRes.success || !initRes.data) {
    return { error: initRes.error?.message || "Không thể khởi tạo upload media." };
  }

  const { media_id, chunk_size_bytes, upload_urls } = initRes.data;
  const { access } = getStoredTokens();
  const completedParts: { part_number: number; etag: string }[] = [];

  for (const part of upload_urls) {
    const start = (part.part_number - 1) * chunk_size_bytes;
    const end = Math.min(blob.size, start + chunk_size_bytes);
    const chunk = blob.slice(start, end);
    const isLocalChunk = part.url.includes("/media/uploads/");

    const putRes = await fetch(part.url, {
      method: "PUT",
      headers: isLocalChunk && access ? { Authorization: `Bearer ${access}` } : {},
      body: chunk,
    });
    if (!putRes.ok) {
      return { error: `Lỗi tải chunk #${part.part_number}` };
    }
    let etag = putRes.headers.get("ETag") || `"part-${part.part_number}"`;
    if (isLocalChunk) {
      const json = (await putRes.json()) as { data?: { etag?: string } };
      if (json.data?.etag) etag = json.data.etag;
    }
    completedParts.push({ part_number: part.part_number, etag });
    onProgress?.(Math.round((completedParts.length / upload_urls.length) * 60), "UPLOADING");
  }

  const completeRes = await apiFetch(`/media/uploads/${media_id}/complete`, {
    method: "POST",
    body: JSON.stringify({ parts: completedParts }),
  });
  if (!completeRes.success) {
    return { error: completeRes.error?.message || "Lỗi hoàn tất upload." };
  }

  for (let i = 0; i < 60; i++) {
    const stRes = await apiFetch<MediaStatusOut>(`/media/${media_id}/status`);
    if (stRes.success && stRes.data) {
      onProgress?.(stRes.data.progress_pct, stRes.data.status);
      if (stRes.data.status === "READY") {
        return {
          mediaId: media_id,
          previewUrl: stRes.data.thumbnail_url || stRes.data.public_url || undefined,
        };
      }
      if (stRes.data.status === "FAILED" || stRes.data.status === "REJECTED") {
        return { error: stRes.data.failure_reason || "Xử lý media thất bại." };
      }
    }
    await new Promise((r) => setTimeout(r, 700));
  }
  return { error: "Hết thời gian chờ xử lý media." };
}

export function setCreateHandoff(payload: {
  mediaId?: string;
  kind: "VIDEO" | "IMAGE";
  name: string;
  previewUrl?: string;
}) {
  if (typeof window !== "undefined") {
    window.sessionStorage.setItem("vyro_studio_handoff", JSON.stringify(payload));
  }
}

export function consumeCreateHandoff(): {
  mediaId?: string;
  kind: "VIDEO" | "IMAGE";
  name: string;
  previewUrl?: string;
} | null {
  if (typeof window === "undefined") return null;
  const raw = window.sessionStorage.getItem("vyro_studio_handoff");
  if (!raw) return null;
  window.sessionStorage.removeItem("vyro_studio_handoff");
  try {
    return JSON.parse(raw);
  } catch {
    return null;
  }
}
