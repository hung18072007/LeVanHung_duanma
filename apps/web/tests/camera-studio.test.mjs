import assert from "node:assert/strict";
import fs from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";
import test from "node:test";
import vm from "node:vm";

const require = createRequire(import.meta.url);
const ts = require("typescript");

const WEB_ROOT = path.resolve(import.meta.dirname, "..");
const SRC_DIR = path.join(WEB_ROOT, "src");

function loadTsModule(relPath, mocks = {}) {
  const fullPath = path.join(SRC_DIR, relPath);
  const source = fs.readFileSync(fullPath, "utf8");
  const { outputText } = ts.transpileModule(source, {
    compilerOptions: {
      module: ts.ModuleKind.CommonJS,
      target: ts.ScriptTarget.ES2022,
      esModuleInterop: true,
    },
  });

  const mod = { exports: {} };
  const customRequire = (id) => {
    if (mocks[id]) return mocks[id];
    if (id.startsWith("@/")) {
      return loadTsModule(`${id.slice(2)}.ts`, mocks);
    }
    return require(id);
  };

  const sandbox = {
    module: mod,
    exports: mod.exports,
    require: customRequire,
    console,
    Date,
    Math,
    Number,
    Set,
    URL,
    Blob,
    AbortController,
    Headers,
    fetch: (...args) => globalThis.fetch(...args),
    DOMException,
    setTimeout,
    clearTimeout,
    setInterval,
    clearInterval,
  };
  vm.runInNewContext(outputText, sandbox, { filename: fullPath });
  return mod.exports;
}

test("FilterCatalogService loads Color, Lighting, Creative presets and parses custom JSON", () => {
  const catalog = loadTsModule("lib/camera/filter-catalog.ts");
  const all = catalog.FilterCatalogService.getAll();
  assert.ok(all.length >= 18);

  const ids = new Set(all.map((f) => f.id));
  for (const required of [
    "original",
    "warm",
    "cool",
    "vintage",
    "cinema",
    "retro",
    "soft",
    "bright",
    "contrast",
    "bw",
    "soft_light",
    "natural_light",
    "warm_skin",
    "dreamy",
    "film_grain",
    "glow",
    "soft_blur_bg",
    "vignette",
    "color_tint",
  ]) {
    assert.equal(ids.has(required), true, `Missing preset ${required}`);
  }

  const parsed = catalog.FilterCatalogService.parseCustomPresetJson(
    JSON.stringify({
      id: "neon_custom",
      name: "Neon Custom",
      category: "creative",
      intensity: 150,
      configuration: { contrast: 1.2 },
    })
  );
  assert.ok(parsed);
  assert.equal(parsed.intensity, 100);
  assert.equal(catalog.FilterCatalogService.parseCustomPresetJson("{bad_json"), null);
});

test("CameraFilterService clamps intensity and interpolates CSS + overlay settings", () => {
  const catalog = loadTsModule("lib/camera/filter-catalog.ts");
  const engine = loadTsModule("lib/camera/filter-engine.ts");
  const warm = catalog.FilterCatalogService.byId("warm");

  assert.equal(engine.clampIntensity(-10), 0);
  assert.equal(engine.clampIntensity(140), 100);

  const cssZero = engine.CameraFilterService.buildCssFilter(warm, 0);
  assert.equal(cssZero, "none");

  const cssHalf = engine.CameraFilterService.buildCssFilter(warm, 50, {
    brightness: 10,
    contrast: 0,
    saturation: 0,
  });
  assert.match(cssHalf, /sepia\(0\.100\)/);
  assert.match(cssHalf, /brightness\(1\.120\)/);

  const cinema = catalog.FilterCatalogService.byId("cinema");
  const overlayHalf = engine.CameraFilterService.resolveOverlay(cinema, 50);
  assert.ok(Math.abs(overlayHalf.vignette - 0.175) < 0.001);
});

test("CameraCaptureService center-crop math preserves aspect ratios without distortion", () => {
  const capture = loadTsModule("lib/camera/capture-service.ts");

  const portrait = capture.computeAspectCrop(1920, 1080, "9:16", "medium");
  assert.equal(portrait.outWidth, 608);
  assert.equal(portrait.outHeight, 1080);
  assert.ok(portrait.sx > 0);
  assert.equal(portrait.sy, 0);

  const square = capture.computeAspectCrop(1920, 1080, "1:1", "low");
  assert.equal(square.outWidth, 640);
  assert.equal(square.outHeight, 640);
});

test("VideoRecordingService MIME selection and state transitions behave deterministically", () => {
  const rec = loadTsModule("lib/camera/recording-service.ts");

  const safariMime = rec.selectSupportedRecordingMime((m) => m === "video/mp4");
  assert.equal(safariMime, "video/mp4");
  assert.equal(rec.extensionForVideoMime(safariMime), "mp4");

  const chromeMime = rec.selectSupportedRecordingMime((m) => m === "video/webm;codecs=vp9,opus");
  assert.equal(chromeMime, "video/webm;codecs=vp9,opus");
  assert.equal(rec.extensionForVideoMime(chromeMime), "webm");

  assert.equal(rec.selectSupportedRecordingMime(() => false), "");
  assert.equal(rec.canTransitionRecordingState("IDLE", "RECORDING"), true);
  assert.equal(rec.canTransitionRecordingState("IDLE", "PAUSED"), false);
  assert.equal(rec.canTransitionRecordingState("RECORDING", "PAUSED"), true);
  assert.equal(rec.canTransitionRecordingState("PAUSED", "RECORDING"), true);
});

test("CameraSessionManager validates state machine and revokes object URLs safely", () => {
  const mgr = loadTsModule("lib/camera/session-manager.ts");
  assert.equal(mgr.canTransitionCameraState("IDLE_PERMISSION", "INITIALIZING"), true);
  assert.equal(mgr.canTransitionCameraState("IDLE_PERMISSION", "RECORDING"), false);
  assert.equal(mgr.canTransitionCameraState("CAPTURED", "UPLOADING"), true);

  const revoked = [];
  const origRevoke = URL.revokeObjectURL;
  URL.revokeObjectURL = (u) => revoked.push(u);
  try {
    mgr.revokeCapturedMediaUrls([
      { objectUrl: "blob:http://localhost/1" },
      { objectUrl: "https://cdn.vyro.social/img.webp" },
    ]);
  } finally {
    URL.revokeObjectURL = origRevoke;
  }
  assert.deepEqual(revoked, ["blob:http://localhost/1"]);
});

test("CameraPermissionService classifies browser errors accurately", () => {
  const perm = loadTsModule("lib/camera/permission-service.ts");
  assert.equal(perm.classifyCameraError({ name: "NotAllowedError" }).code, "PERMISSION_DENIED");
  assert.equal(perm.classifyCameraError({ name: "NotFoundError" }, "camera").code, "NO_CAMERA");
  assert.equal(
    perm.classifyCameraError({ name: "NotFoundError" }, "microphone").code,
    "NO_MICROPHONE"
  );
  assert.equal(perm.classifyCameraError({ name: "NotReadableError" }).code, "DEVICE_IN_USE");
  assert.equal(perm.classifyCameraError({ name: "SecurityError" }).code, "INSECURE_CONTEXT");
});

test("CameraSettingsService sanitizes invalid values safely", () => {
  const settings = loadTsModule("lib/camera/settings-service.ts");
  const clean = settings.sanitizeCameraSettings({
    aspectRatio: "99:1",
    resolution: "ultra-8k",
    countdownSec: 999,
    photoQuality: 5,
    maxRecordingSec: 500,
    maxRecordingSizeMb: -20,
  });
  assert.equal(clean.aspectRatio, "9:16");
  assert.equal(clean.resolution, "medium");
  assert.equal(clean.countdownSec, 0);
  assert.equal(clean.photoQuality, 0.95);
  assert.equal(clean.maxRecordingSec, 60);
  assert.equal(clean.maxRecordingSizeMb, 10);
});

test("CameraUploadAdapter integrates with Media API and stops on REJECTED/READY", async () => {
  const calls = [];
  let statusChecks = 0;
  const mockApiClient = {
    getStoredTokens: () => ({ access: "token_123", refresh: "r" }),
    apiFetch: async (url, init) => {
      calls.push({ url, method: init?.method ?? "GET" });
      if (url === "/media/upload/initiate") {
        return {
          success: true,
          data: {
            media_id: "media_cam_1",
            chunk_size_bytes: 1024 * 1024,
            upload_urls: [{ part_number: 1, url: "http://127.0.0.1:8000/api/v1/media/uploads/media_cam_1/chunks/1" }],
          },
        };
      }
      if (url.endsWith("/complete")) {
        return { success: true, data: { status: "QUEUED" } };
      }
      if (url.endsWith("/status")) {
        statusChecks += 1;
        return {
          success: true,
          data: {
            media_id: "media_cam_1",
            status: "READY",
            progress_pct: 100,
            thumbnail_url: "/thumb.webp",
            public_url: "/out.webp",
          },
        };
      }
      return { success: true };
    },
  };

  const origFetch = globalThis.fetch;
  globalThis.fetch = async () => ({
    ok: true,
    status: 200,
    headers: new Headers(),
    json: async () => ({ data: { etag: "etag-1" } }),
  });

  try {
    const adapterMod = loadTsModule("lib/camera/upload-adapter.ts", {
      "@/lib/api-client": mockApiClient,
    });
    const adapter = new adapterMod.CameraUploadAdapter();
    const stages = [];
    const res = await adapter.uploadCapturedMedia(
      {
        id: "cap_1",
        kind: "IMAGE",
        blob: new Blob(["abc"], { type: "image/webp" }),
        objectUrl: "blob:1",
        mimeType: "image/webp",
        filename: "cam.webp",
        sizeBytes: 3,
        width: 720,
        height: 1280,
        aspectRatio: "9:16",
        filterId: "warm",
        filterIntensity: 80,
        createdAt: Date.now(),
      },
      (p) => stages.push(p.stage)
    );
    assert.equal(res.mediaId, "media_cam_1");
    assert.equal(res.status, "READY");
    assert.equal(statusChecks, 1);
    assert.ok(stages.includes("INITIATING"));
    assert.ok(stages.includes("UPLOADING"));
    assert.ok(stages.includes("READY"));
    assert.ok(calls.some((c) => c.url === "/media/upload/initiate"));
  } finally {
    globalThis.fetch = origFetch;
  }
});

test("Camera Studio components and /camera routes exist cleanly without auto-starting camera", () => {
  const requiredFiles = [
    "app/camera/page.tsx",
    "app/studio/camera/page.tsx",
    "components/camera/CameraStudio.tsx",
    "components/camera/CameraPreview.tsx",
    "components/camera/CameraToolbar.tsx",
    "components/camera/CameraModeSelector.tsx",
    "components/camera/CameraDeviceSelector.tsx",
    "components/camera/CaptureButton.tsx",
    "components/camera/RecordingTimer.tsx",
    "components/camera/FilterCarousel.tsx",
    "components/camera/FilterPreview.tsx",
    "components/camera/CameraSettingsPanel.tsx",
    "components/camera/MediaPreviewModal.tsx",
    "components/camera/CaptureGallery.tsx",
    "components/camera/CameraErrorBoundary.tsx",
  ];
  for (const rel of requiredFiles) {
    const p = path.join(SRC_DIR, rel);
    assert.equal(fs.existsSync(p), true, `Missing ${rel}`);
  }

  const studioSrc = fs.readFileSync(
    path.join(SRC_DIR, "components", "camera", "CameraStudio.tsx"),
    "utf8"
  );
  // Camera bắt đầu ở IDLE_PERMISSION, không tự mở camera khi mount
  assert.match(studioSrc, /useState<CameraState>\("IDLE_PERMISSION"\)/);
  assert.match(studioSrc, /stopAllHardware/);
  assert.match(studioSrc, /revokeCapturedMediaUrls/);
});
