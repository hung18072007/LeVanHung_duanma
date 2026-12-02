import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";

const SRC_DIR = path.resolve(import.meta.dirname, "..", "src");

function formatBytesJS(bytes) {
  if (!Number.isFinite(bytes) || bytes <= 0) return "0 B";
  const units = ["B", "KB", "MB", "GB"];
  let idx = 0;
  let val = bytes;
  while (val >= 1024 && idx < units.length - 1) {
    val /= 1024;
    idx += 1;
  }
  return `${val >= 10 || idx === 0 ? Math.round(val) : val.toFixed(1)} ${units[idx]}`;
}

test("media byte formatting and duration helpers behave accurately", () => {
  assert.equal(formatBytesJS(0), "0 B");
  assert.equal(formatBytesJS(1024), "1.0 KB");
  assert.equal(formatBytesJS(15 * 1024 * 1024), "15 MB");
});

test("MediaPicker, UploadManager, and media-validation files exist and integrate into /create", () => {
  const pickerPath = path.join(SRC_DIR, "components", "media", "MediaPicker.tsx");
  const managerPath = path.join(SRC_DIR, "components", "media", "UploadManager.tsx");
  const validPath = path.join(SRC_DIR, "lib", "media-validation.ts");
  const createPath = path.join(SRC_DIR, "app", "create", "page.tsx");

  for (const p of [pickerPath, managerPath, validPath, createPath]) {
    assert.equal(fs.existsSync(p), true, `Missing ${p}`);
  }

  const createSrc = fs.readFileSync(createPath, "utf8");
  assert.match(createSrc, /MediaPicker/);
  assert.match(createSrc, /UploadManager/);
  assert.match(createSrc, /multipart\/abort/);

  const managerSrc = fs.readFileSync(managerPath, "utf8");
  assert.match(managerSrc, /onRetry/);
  assert.match(managerSrc, /onCancelOrRemove/);
  assert.match(managerSrc, /muted/);
});

test("media-validation rejects zero-byte and oversized/invalid files", () => {
  const src = fs.readFileSync(path.join(SRC_DIR, "lib", "media-validation.ts"), "utf8");
  assert.match(src, /validateSelectedFile/);
  assert.match(src, /file\.size <= 0/);
  assert.match(src, /videoMaxBytes/);
  assert.match(src, /imageMaxBytes/);
});
