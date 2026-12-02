import type { CameraState, CapturedMediaItem } from "@/lib/camera/types";

const CAMERA_IDB_NAME = "vyro_camera_captures_v1";
const CAMERA_IDB_STORE = "captures";
export const MAX_LOCAL_CAPTURES = 12;
export const MAX_LOCAL_STORAGE_BYTES = 120 * 1024 * 1024; // 120 MB cap

export interface StoredLocalCapture {
  id: string;
  kind: "IMAGE" | "VIDEO";
  filename: string;
  mimeType: string;
  sizeBytes: number;
  width: number;
  height: number;
  aspectRatio: string;
  durationMs?: number;
  filterId: string;
  blob: Blob;
  createdAt: number;
}

const VALID_CAMERA_TRANSITIONS: Record<CameraState, CameraState[]> = {
  IDLE_PERMISSION: ["INITIALIZING", "NO_CAMERA", "UNSUPPORTED", "ERROR"],
  INITIALIZING: ["READY", "NO_CAMERA", "UNSUPPORTED", "ERROR", "IDLE_PERMISSION"],
  READY: ["COUNTDOWN", "RECORDING", "CAPTURED", "PROCESSING", "INITIALIZING", "IDLE_PERMISSION", "ERROR"],
  COUNTDOWN: ["READY", "RECORDING", "CAPTURED", "PROCESSING", "ERROR", "IDLE_PERMISSION"],
  RECORDING: ["PAUSED", "PROCESSING", "CAPTURED", "READY", "ERROR", "IDLE_PERMISSION"],
  PAUSED: ["RECORDING", "PROCESSING", "CAPTURED", "READY", "ERROR", "IDLE_PERMISSION"],
  CAPTURED: ["READY", "UPLOADING", "PROCESSING", "IDLE_PERMISSION"],
  PROCESSING: ["CAPTURED", "READY", "ERROR", "IDLE_PERMISSION"],
  UPLOADING: ["CAPTURED", "UPLOAD_FAILED", "READY", "IDLE_PERMISSION"],
  UPLOAD_FAILED: ["UPLOADING", "CAPTURED", "READY", "IDLE_PERMISSION"],
  NO_CAMERA: ["INITIALIZING", "IDLE_PERMISSION"],
  UNSUPPORTED: ["IDLE_PERMISSION"],
  ERROR: ["INITIALIZING", "IDLE_PERMISSION"],
};

export function canTransitionCameraState(from: CameraState, to: CameraState): boolean {
  if (from === to) return true;
  return VALID_CAMERA_TRANSITIONS[from]?.includes(to) ?? false;
}

export function revokeCapturedMediaUrls(items: CapturedMediaItem[]): void {
  for (const item of items) {
    if (item.objectUrl.startsWith("blob:")) {
      try {
        URL.revokeObjectURL(item.objectUrl);
      } catch {
        // Ignore already revoked URLs
      }
    }
  }
}

function openCaptureDb(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    if (typeof indexedDB === "undefined") {
      reject(new Error("IndexedDB không khả dụng trên trình duyệt này."));
      return;
    }
    const req = indexedDB.open(CAMERA_IDB_NAME, 1);
    req.onupgradeneeded = () => {
      const db = req.result;
      if (!db.objectStoreNames.contains(CAMERA_IDB_STORE)) {
        db.createObjectStore(CAMERA_IDB_STORE, { keyPath: "id" });
      }
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

export const CameraSessionManager = {
  async listSavedCaptures(): Promise<StoredLocalCapture[]> {
    try {
      const db = await openCaptureDb();
      return await new Promise<StoredLocalCapture[]>((resolve, reject) => {
        const tx = db.transaction(CAMERA_IDB_STORE, "readonly");
        const req = tx.objectStore(CAMERA_IDB_STORE).getAll();
        req.onsuccess = () => {
          const items = (req.result as StoredLocalCapture[]).sort((a, b) => b.createdAt - a.createdAt);
          resolve(items);
        };
        req.onerror = () => reject(req.error);
      });
    } catch {
      return [];
    }
  },

  async saveCaptureWithQuota(item: CapturedMediaItem): Promise<{ saved: boolean; error?: string }> {
    if (item.sizeBytes > MAX_LOCAL_STORAGE_BYTES) {
      return { saved: false, error: "Tệp vượt quá giới hạn bộ nhớ tạm (120MB)." };
    }
    try {
      const db = await openCaptureDb();
      const existing = await this.listSavedCaptures();
      const ordered = existing.filter((x) => x.id !== item.id);

      // Dọn bản cũ nhất nếu vượt quá số lượng hoặc dung lượng trần
      let totalBytes = item.sizeBytes + ordered.reduce((acc, x) => acc + x.sizeBytes, 0);
      const idsToPrune: string[] = [];
      while (ordered.length >= MAX_LOCAL_CAPTURES || totalBytes > MAX_LOCAL_STORAGE_BYTES) {
        const oldest = ordered.pop();
        if (!oldest) break;
        totalBytes -= oldest.sizeBytes;
        idsToPrune.push(oldest.id);
      }

      const record: StoredLocalCapture = {
        id: item.id,
        kind: item.kind,
        filename: item.filename,
        mimeType: item.mimeType,
        sizeBytes: item.sizeBytes,
        width: item.width,
        height: item.height,
        aspectRatio: item.aspectRatio,
        durationMs: item.durationMs,
        filterId: item.filterId,
        blob: item.blob,
        createdAt: item.createdAt,
      };

      await new Promise<void>((resolve, reject) => {
        const tx = db.transaction(CAMERA_IDB_STORE, "readwrite");
        const store = tx.objectStore(CAMERA_IDB_STORE);
        for (const oldId of idsToPrune) {
          store.delete(oldId);
        }
        store.put(record);
        tx.oncomplete = () => resolve();
        tx.onerror = () => reject(tx.error);
      });
      return { saved: true };
    } catch {
      return {
        saved: false,
        error: "Không đủ dung lượng trình duyệt để lưu bản nháp tạm.",
      };
    }
  },

  async deleteSavedCapture(id: string): Promise<void> {
    try {
      const db = await openCaptureDb();
      await new Promise<void>((resolve, reject) => {
        const tx = db.transaction(CAMERA_IDB_STORE, "readwrite");
        tx.objectStore(CAMERA_IDB_STORE).delete(id);
        tx.oncomplete = () => resolve();
        tx.onerror = () => reject(tx.error);
      });
    } catch {
      // Ignore cleanup errors
    }
  },

  async clearAllSavedCaptures(): Promise<void> {
    try {
      const db = await openCaptureDb();
      await new Promise<void>((resolve, reject) => {
        const tx = db.transaction(CAMERA_IDB_STORE, "readwrite");
        tx.objectStore(CAMERA_IDB_STORE).clear();
        tx.oncomplete = () => resolve();
        tx.onerror = () => reject(tx.error);
      });
    } catch {
      // Ignore cleanup errors
    }
  },
};
