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
    DOMException,
    setTimeout,
    clearTimeout,
    setInterval,
    clearInterval,
  };
  vm.runInNewContext(outputText, sandbox, { filename: fullPath });
  return mod.exports;
}

test("Timeline Engine handles add, move, snap, trim, split, reorder, replace & duration accurately", () => {
  const tl = loadTsModule("lib/video-editor/timeline-engine.ts");
  let state = tl.EMPTY_TIMELINE_STATE;

  // Add 2 video clips
  const a1 = tl.addClipToTimeline(state, {
    kind: "VIDEO",
    title: "Clip A",
    sourceMediaId: "m1",
    previewUrl: "/a.mp4",
    durationMs: 6000,
  });
  state = a1.timeline;
  const a2 = tl.addClipToTimeline(state, {
    kind: "VIDEO",
    title: "Clip B",
    sourceMediaId: "m2",
    previewUrl: "/b.mp4",
    durationMs: 4000,
  });
  state = a2.timeline;
  assert.equal(tl.calculateTimelineDurationMs(state), 10000);
  assert.equal(state.videoClips[1].timelineStartMs, 6000);

  // Split Clip A at 2500ms without altering original sourceDurationMs
  const splitRes = tl.splitClipAtPlayhead(state, a1.clipId, 2500);
  state = splitRes.timeline;
  assert.equal(state.videoClips.length, 3);
  assert.equal(state.videoClips[0].timelineDurationMs, 2500);
  assert.equal(state.videoClips[1].timelineStartMs, 2500);
  assert.equal(state.videoClips[1].sourceStartMs, 2500);
  assert.equal(state.videoClips[1].sourceDurationMs, 6000);

  // Source time calculation with speed 2x
  state = tl.updateClipSpeed(state, a1.clipId, 2);
  assert.equal(state.videoClips[0].timelineDurationMs, 1250);
  assert.equal(tl.sourceTimeFromTimeline(state.videoClips[0], 500), 1000);

  // Trim start & end
  state = tl.trimClipStart(state, a1.clipId, 400);
  assert.equal(state.videoClips[0].timelineStartMs, 400);
  state = tl.trimClipEnd(state, a1.clipId, 1100);
  assert.equal(state.videoClips[0].timelineDurationMs, 700);

  // Magnetic snap near 2500ms anchor
  const snapped = tl.computeMagneticSnapMs(2410, state, a2.clipId, 0, 150);
  assert.equal(snapped, 2500);

  // Reorder & replace media
  state = tl.reorderClipsOnTrack(state, "video-main", 0, 1);
  assert.equal(state.videoClips[0].timelineStartMs, 0);
  state = tl.replaceClipMedia(state, a2.clipId, {
    sourceMediaId: "m3",
    previewUrl: "/c.mp4",
    title: "Clip C",
    kind: "VIDEO",
    sourceDurationMs: 5000,
  });
  assert.equal(state.videoClips.find((c) => c.clipId === a2.clipId).title, "Clip C");
});

test("Timeline HistoryStack Undo/Redo preserves full clip & overlay state without data loss", () => {
  const tl = loadTsModule("lib/video-editor/timeline-engine.ts");
  let hist = tl.createHistory(tl.EMPTY_TIMELINE_STATE);

  const c1 = tl.addClipToTimeline(hist.present, {
    kind: "IMAGE",
    title: "Slide 1",
    sourceMediaId: null,
    previewUrl: "/s1.webp",
    durationMs: 3000,
  });
  hist = tl.pushHistory(hist, c1.timeline);

  const ov1 = tl.addOverlayItem(hist.present, { kind: "TEXT", content: "Hello" });
  hist = tl.pushHistory(hist, ov1.timeline);
  assert.equal(hist.present.videoClips.length, 1);
  assert.equal(hist.present.overlays.length, 1);

  hist = tl.undoHistory(hist);
  assert.equal(hist.present.videoClips.length, 1);
  assert.equal(hist.present.overlays.length, 0);

  hist = tl.redoHistory(hist);
  assert.equal(hist.present.overlays.length, 1);
  assert.equal(hist.present.overlays[0].content, "Hello");

  const apiPayload = tl.serializeTimelineToApi(hist.present);
  const rehydrated = tl.deserializeTimelineFromApi(apiPayload, {});
  assert.equal(rehydrated.videoClips.length, 1);
  assert.equal(rehydrated.overlays[0].content, "Hello");
});

test("parseSrtSubtitles parses valid SRT blocks into timed SUBTITLE overlays", () => {
  const tl = loadTsModule("lib/video-editor/timeline-engine.ts");
  const srt = `1
00:00:00,500 --> 00:00:02,000
Chào mừng tới VYRO

2
00:00:02,500 --> 00:00:05,250
Dựng video chuyên nghiệp`;
  const subs = tl.parseSrtSubtitles(srt);
  assert.equal(subs.length, 2);
  assert.equal(subs[0].startMs, 500);
  assert.equal(subs[0].endMs, 2000);
  assert.equal(subs[1].content, "Dựng video chuyên nghiệp");
});

test("Preview Engine resolves active clips, animations, filters & audio fade envelopes", () => {
  const tl = loadTsModule("lib/video-editor/timeline-engine.ts");
  const pv = loadTsModule("lib/video-editor/preview-engine.ts");

  let state = tl.addClipToTimeline(tl.EMPTY_TIMELINE_STATE, {
    kind: "VIDEO",
    title: "V1",
    sourceMediaId: null,
    previewUrl: "/v1.mp4",
    durationMs: 5000,
  }).timeline;
  state = tl.addOverlayItem(state, {
    kind: "TEXT",
    content: "Fade",
    startMs: 1000,
    endMs: 4000,
    animation: "fade_in",
    animationDurationMs: 500,
  }).timeline;
  state = tl.addAudioClip(state, {
    title: "BGM",
    sourceMediaId: null,
    previewUrl: "/bgm.mp3",
    durationMs: 5000,
  }).timeline;
  state = tl.updateAudioClip(state, state.audioClips[0].clipId, {
    volume: 0.8,
    fadeInMs: 1000,
  });

  const activeVid = pv.resolveActiveVideoClipsAt(state, 1250);
  assert.equal(activeVid.length, 1);
  const activeOv = pv.resolveActiveOverlaysAt(state, 1250);
  assert.equal(activeOv.length, 1);
  assert.ok(Math.abs(activeOv[0].opacity - 0.5) < 0.05);

  const volHalf = pv.computeAudioVolumeAt(state.audioClips[0], 500);
  assert.ok(Math.abs(volHalf - 0.4) < 0.05);
});

test("Video Editor components, routes, and Camera Studio handoff exist cleanly", () => {
  const requiredFiles = [
    "app/studio/video-editor/page.tsx",
    "app/studio/video/page.tsx",
    "types/video-editor.ts",
    "hooks/video-editor/useVideoEditor.ts",
    "services/video-editor/editor-api.ts",
    "lib/video-editor/timeline-engine.ts",
    "lib/video-editor/preview-engine.ts",
    "lib/video-editor/browser-export.ts",
    "components/video-editor/EditorWorkspace.tsx",
    "components/video-editor/EditorTopBar.tsx",
    "components/video-editor/MediaLibrary.tsx",
    "components/video-editor/PreviewCanvas.tsx",
    "components/video-editor/Timeline.tsx",
    "components/video-editor/TimelineTrack.tsx",
    "components/video-editor/TimelineClip.tsx",
    "components/video-editor/Playhead.tsx",
    "components/video-editor/PropertiesPanel.tsx",
    "components/video-editor/TextEditorPanel.tsx",
    "components/video-editor/AudioPanel.tsx",
    "components/video-editor/EffectsPanel.tsx",
    "components/video-editor/ExportDialog.tsx",
    "components/video-editor/ExportProgress.tsx",
  ];
  for (const rel of requiredFiles) {
    assert.equal(fs.existsSync(path.join(SRC_DIR, rel)), true, `Missing ${rel}`);
  }

  const camSrc = fs.readFileSync(
    path.join(SRC_DIR, "components", "camera", "CameraStudio.tsx"),
    "utf8"
  );
  assert.match(camSrc, /\/studio\/video-editor/);
});
