"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { consumeCreateHandoff } from "@/lib/studio-drafts";
import {
  addAudioClip,
  addClipToTimeline,
  addOverlayItem,
  ASPECT_RATIO_DIMENSIONS,
  calculateTimelineDurationMs,
  createHistory,
  deserializeTimelineFromApi,
  duplicateClipOnTimeline,
  EMPTY_TIMELINE_STATE,
  moveClipOnTimeline,
  parseSrtSubtitles,
  pushHistory,
  redoHistory,
  removeAudioClip,
  removeClipFromTimeline,
  removeOverlayItem,
  reorderClipsOnTrack,
  replaceClipMedia,
  splitAudioClipAtPlayhead,
  splitClipAtPlayhead,
  trimClipEnd,
  trimClipStart,
  undoHistory,
  updateAudioClip,
  updateClipProperties,
  updateClipSpeed,
  updateOverlayItem,
  type HistoryStack,
} from "@/lib/video-editor/timeline-engine";
import { VideoEditorApi } from "@/services/video-editor/editor-api";
import type {
  AspectRatioPreset,
  EditorAudioClip,
  EditorOverlayItem,
  EditorVideoClip,
  MediaLibraryAsset,
  SelectionTarget,
  TimelineState,
  VideoProjectOut,
} from "@/types/video-editor";

export type SaveStatus = "SAVED" | "SAVING" | "UNSAVED" | "ERROR";

const LOCAL_RECOVERY_PREFIX = "vyro_video_editor_recovery_";

export function useVideoEditor(isAuthenticated: boolean) {
  const [projects, setProjects] = useState<VideoProjectOut[]>([]);
  const [activeProject, setActiveProject] = useState<VideoProjectOut | null>(null);
  const [libraryAssets, setLibraryAssets] = useState<MediaLibraryAsset[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [history, setHistory] = useState<HistoryStack<TimelineState>>(() =>
    createHistory(EMPTY_TIMELINE_STATE)
  );
  const timeline = history.present;

  const [selection, setSelection] = useState<SelectionTarget>({ type: "canvas" });
  const [playheadMs, setPlayheadMs] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [saveStatus, setSaveStatus] = useState<SaveStatus>("SAVED");
  const [timelineZoom, setTimelineZoom] = useState(1);

  const createdBlobUrlsRef = useRef<string[]>([]);
  const autosaveTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const lastSavedJsonRef = useRef<string>("");

  const durationMs = useMemo(() => calculateTimelineDurationMs(timeline), [timeline]);

  useEffect(() => {
    const urlsRef = createdBlobUrlsRef;
    return () => {
      if (autosaveTimerRef.current) clearTimeout(autosaveTimerRef.current);
      for (const u of urlsRef.current) {
        if (u.startsWith("blob:")) {
          try {
            URL.revokeObjectURL(u);
          } catch {
            // Ignore
          }
        }
      }
    };
  }, []);

  const trackBlobUrl = useCallback((url: string) => {
    if (url.startsWith("blob:")) createdBlobUrlsRef.current.push(url);
  }, []);

  const hydrateProjectState = useCallback(async (project: VideoProjectOut) => {
    const projAssets = await VideoEditorApi.listProjectAssets(project.id);
    const urlMap: Record<string, string> = {};
    for (const a of projAssets) {
      if (a.public_url) urlMap[a.media_id] = a.public_url;
      else if (a.thumbnail_url) urlMap[a.media_id] = a.thumbnail_url;
    }

    // Kiểm tra xem có bản nháp recovery mới hơn trong sessionStorage khi user F5 giữa lúc chưa autosave xong
    let parsedTimeline = deserializeTimelineFromApi(project.timeline_json, urlMap);
    try {
      const recRaw = window.sessionStorage.getItem(`${LOCAL_RECOVERY_PREFIX}${project.id}`);
      if (recRaw) {
        const rec = JSON.parse(recRaw) as { savedAt: number; timeline: TimelineState };
        if (rec.savedAt > new Date(project.updated_at).getTime() && rec.timeline) {
          parsedTimeline = rec.timeline;
        }
      }
    } catch {
      // Ignore corrupt recovery cache
    }

    setActiveProject(project);
    setHistory(createHistory(parsedTimeline));
    lastSavedJsonRef.current = JSON.stringify(parsedTimeline);
    setSaveStatus("SAVED");
    setPlayheadMs(0);
    setPlaying(false);
    setSelection({ type: "canvas" });
  }, []);

  // Bootstrap projects + media library + Camera Studio handoff
  useEffect(() => {
    if (!isAuthenticated) {
      setLoading(false);
      return;
    }
    let mounted = true;
    const init = async () => {
      setLoading(true);
      setError(null);
      try {
        const [projList, mediaLib] = await Promise.all([
          VideoEditorApi.listProjects(),
          VideoEditorApi.fetchUserMediaLibrary(),
        ]);
        if (!mounted) return;
        setLibraryAssets(mediaLib);
        mediaLib.forEach((m) => trackBlobUrl(m.previewUrl));

        let current: VideoProjectOut;
        if (projList.length > 0) {
          setProjects(projList);
          current = projList[0];
        } else {
          current = await VideoEditorApi.createProject({
            title: "Dự án VYRO #1",
            aspect_ratio: "9:16",
            canvas_width: 1080,
            canvas_height: 1920,
            fps: 30,
          });
          if (!mounted) return;
          setProjects([current]);
        }

        await hydrateProjectState(current);

        // Nếu mở trực tiếp từ Camera Studio hoặc Create handoff
        const handoff = consumeCreateHandoff();
        if (handoff && handoff.previewUrl) {
          const mediaItem: MediaLibraryAsset = {
            assetId: handoff.mediaId || `handoff_${Date.now()}`,
            mediaId: handoff.mediaId || null,
            kind: handoff.kind,
            title: handoff.name,
            previewUrl: handoff.previewUrl,
            durationMs: handoff.kind === "IMAGE" ? 4000 : 10000,
            width: 1080,
            height: 1920,
            sizeBytes: 0,
            mimeType: handoff.kind === "IMAGE" ? "image/webp" : "video/mp4",
            status: "READY",
            origin: "CAMERA_STUDIO",
          };
          setLibraryAssets((prev) => [mediaItem, ...prev]);
          if (handoff.mediaId) {
            await VideoEditorApi.attachAsset(current.id, {
              media_id: handoff.mediaId,
              asset_type: handoff.kind,
              title: handoff.name,
            }).catch(() => {});
          }
          setHistory((prev) => {
            const added = addClipToTimeline(prev.present, {
              kind: handoff.kind,
              title: handoff.name,
              sourceMediaId: handoff.mediaId || null,
              previewUrl: handoff.previewUrl!,
              durationMs: mediaItem.durationMs,
            });
            return pushHistory(prev, added.timeline);
          });
        }
      } catch (err) {
        if (mounted) {
          setError(err instanceof Error ? err.message : "Không thể tải Video Editor.");
        }
      } finally {
        if (mounted) setLoading(false);
      }
    };
    void init();
    return () => {
      mounted = false;
    };
  }, [hydrateProjectState, isAuthenticated, trackBlobUrl]);

  const commitTimeline = useCallback(
    (updater: (prev: TimelineState) => TimelineState) => {
      setHistory((prev) => {
        const next = updater(prev.present);
        if (next === prev.present) return prev;
        return pushHistory(prev, next);
      });
    },
    []
  );

  // Debounced autosave (2.2s) + instant sessionStorage crash recovery
  const saveNow = useCallback(async (): Promise<VideoProjectOut | null> => {
    if (!activeProject) return null;
    setSaveStatus("SAVING");
    try {
      const saved = await VideoEditorApi.saveTimeline(activeProject.id, timeline);
      setActiveProject(saved);
      setProjects((prev) => prev.map((p) => (p.id === saved.id ? saved : p)));
      lastSavedJsonRef.current = JSON.stringify(timeline);
      try {
        window.sessionStorage.removeItem(`${LOCAL_RECOVERY_PREFIX}${activeProject.id}`);
      } catch {
        // Ignore
      }
      setSaveStatus("SAVED");
      return saved;
    } catch {
      setSaveStatus("ERROR");
      return null;
    }
  }, [activeProject, timeline]);

  useEffect(() => {
    if (!activeProject) return;
    const serialized = JSON.stringify(timeline);
    if (serialized === lastSavedJsonRef.current) return;

    setSaveStatus("UNSAVED");
    try {
      window.sessionStorage.setItem(
        `${LOCAL_RECOVERY_PREFIX}${activeProject.id}`,
        JSON.stringify({ savedAt: Date.now(), timeline })
      );
    } catch {
      // Ignore quota exceeded
    }

    if (autosaveTimerRef.current) clearTimeout(autosaveTimerRef.current);
    autosaveTimerRef.current = setTimeout(() => {
      void saveNow();
    }, 2200);

    return () => {
      if (autosaveTimerRef.current) clearTimeout(autosaveTimerRef.current);
    };
  }, [activeProject, saveNow, timeline]);

  const undo = useCallback(() => {
    setHistory((prev) => undoHistory(prev));
  }, []);

  const redo = useCallback(() => {
    setHistory((prev) => redoHistory(prev));
  }, []);

  const createNewProject = useCallback(
    async (title = `Dự án VYRO ${projects.length + 1}`) => {
      const created = await VideoEditorApi.createProject({
        title,
        aspect_ratio: "9:16",
        canvas_width: 1080,
        canvas_height: 1920,
        fps: 30,
      });
      setProjects((prev) => [created, ...prev]);
      await hydrateProjectState(created);
    },
    [hydrateProjectState, projects.length]
  );

  const openProject = useCallback(
    async (projectId: string) => {
      const proj = await VideoEditorApi.getProject(projectId);
      await hydrateProjectState(proj);
    },
    [hydrateProjectState]
  );

  const renameProject = useCallback(
    async (newTitle: string) => {
      if (!activeProject || !newTitle.trim()) return;
      const updated = await VideoEditorApi.updateProject(activeProject.id, {
        title: newTitle.trim(),
      });
      setActiveProject(updated);
      setProjects((prev) => prev.map((p) => (p.id === updated.id ? updated : p)));
    },
    [activeProject]
  );

  const duplicateCurrentProject = useCallback(async () => {
    if (!activeProject) return;
    const copy = await VideoEditorApi.duplicateProject(activeProject.id);
    setProjects((prev) => [copy, ...prev]);
    await hydrateProjectState(copy);
  }, [activeProject, hydrateProjectState]);

  const deleteProjectById = useCallback(
    async (projectId: string) => {
      await VideoEditorApi.deleteProject(projectId);
      const remaining = projects.filter((p) => p.id !== projectId);
      setProjects(remaining);
      if (activeProject?.id === projectId) {
        if (remaining.length > 0) {
          await hydrateProjectState(remaining[0]);
        } else {
          const fresh = await VideoEditorApi.createProject({
            title: "Dự án mới",
            aspect_ratio: "9:16",
            canvas_width: 1080,
            canvas_height: 1920,
            fps: 30,
          });
          setProjects([fresh]);
          await hydrateProjectState(fresh);
        }
      }
    },
    [activeProject?.id, hydrateProjectState, projects]
  );

  const changeAspectRatio = useCallback(
    async (ratio: AspectRatioPreset) => {
      if (!activeProject) return;
      const dims =
        ratio === "custom"
          ? { width: activeProject.canvas_width, height: activeProject.canvas_height }
          : ASPECT_RATIO_DIMENSIONS[ratio];
      const updated = await VideoEditorApi.updateProject(activeProject.id, {
        aspect_ratio: ratio,
        canvas_width: dims.width,
        canvas_height: dims.height,
      });
      setActiveProject(updated);
      setProjects((prev) => prev.map((p) => (p.id === updated.id ? updated : p)));
    },
    [activeProject]
  );

  const importDeviceFiles = useCallback(
    async (files: File[]) => {
      if (!activeProject) return;
      for (const file of files) {
        const isAudio = file.type.startsWith("audio/");
        const isImage = file.type.startsWith("image/");
        const kind: MediaLibraryAsset["kind"] = isAudio
          ? "AUDIO"
          : isImage
          ? "IMAGE"
          : "VIDEO";

        const blobUrl = URL.createObjectURL(file);
        trackBlobUrl(blobUrl);

        let measuredDur = isImage ? 4000 : 8000;
        let width = 1080;
        let height = 1920;

        if (kind === "VIDEO") {
          const dims = await probeVideoInBrowser(blobUrl);
          measuredDur = dims.durationMs;
          width = dims.width;
          height = dims.height;
        } else if (kind === "AUDIO") {
          measuredDur = await probeAudioDurationInBrowser(blobUrl);
        } else {
          const imgDims = await probeImageDimensionsInBrowser(blobUrl);
          width = imgDims.width;
          height = imgDims.height;
        }

        const tempId = `dev_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`;
        const entry: MediaLibraryAsset = {
          assetId: tempId,
          mediaId: null,
          kind,
          title: file.name,
          previewUrl: blobUrl,
          durationMs: measuredDur,
          width,
          height,
          sizeBytes: file.size,
          mimeType: file.type,
          status: kind === "AUDIO" ? "READY" : "UPLOADING",
          origin: "DEVICE",
        };
        setLibraryAssets((prev) => [entry, ...prev]);

        if (kind === "AUDIO") {
          // Audio phát cục bộ trên timeline WebAudio / HTMLAudioElement
          const addedAud = addAudioClip(timeline, {
            title: file.name,
            sourceMediaId: null,
            previewUrl: blobUrl,
            durationMs: measuredDur,
          });
          commitTimeline((prev) =>
            addAudioClip(prev, {
              title: file.name,
              sourceMediaId: null,
              previewUrl: blobUrl,
              durationMs: measuredDur,
            }).timeline
          );
          setSelection({ type: "audio", clipId: addedAud.clipId });
          continue;
        }

        // Upload Video / Image qua Prompt 06 Media API để server FFmpeg export dùng được
        try {
          const up = await VideoEditorApi.uploadFileToMediaPipeline(file, file.name, kind);
          await VideoEditorApi.attachAsset(activeProject.id, {
            media_id: up.mediaId,
            asset_type: kind,
            title: file.name,
            metadata_json: { duration_ms: measuredDur, width, height, size_bytes: file.size },
          });
          setLibraryAssets((prev) =>
            prev.map((a) =>
              a.assetId === tempId
                ? { ...a, mediaId: up.mediaId, status: "READY", thumbnailUrl: up.previewUrl }
                : a
            )
          );
          commitTimeline((prev) => {
            const added = addClipToTimeline(prev, {
              kind,
              title: file.name,
              sourceMediaId: up.mediaId,
              previewUrl: blobUrl,
              durationMs: measuredDur,
            });
            setSelection({ type: "video", clipId: added.clipId });
            return added.timeline;
          });
        } catch (err) {
          setLibraryAssets((prev) =>
            prev.map((a) => (a.assetId === tempId ? { ...a, status: "FAILED" } : a))
          );
          setError(err instanceof Error ? err.message : `Lỗi tải ${file.name}`);
        }
      }
    },
    [activeProject, commitTimeline, timeline, trackBlobUrl]
  );

  const addLibraryAssetToTimeline = useCallback(
    async (asset: MediaLibraryAsset, trackId: "video-main" | "video-overlay" = "video-main") => {
      if (asset.kind === "AUDIO") {
        commitTimeline((prev) => {
          const res = addAudioClip(prev, {
            title: asset.title,
            sourceMediaId: asset.mediaId,
            previewUrl: asset.previewUrl,
            durationMs: asset.durationMs,
          });
          setSelection({ type: "audio", clipId: res.clipId });
          return res.timeline;
        });
        return;
      }

      let mediaId = asset.mediaId;
      // Nếu là asset từ Camera Studio chưa tải lên Media Service, tải lên khi người dùng đưa vào timeline
      if (!mediaId && asset.origin === "CAMERA_STUDIO" && activeProject) {
        try {
          const blobResp = await fetch(asset.previewUrl);
          const blob = await blobResp.blob();
          const up = await VideoEditorApi.uploadFileToMediaPipeline(
            blob,
            asset.title,
            asset.kind === "IMAGE" ? "IMAGE" : "VIDEO"
          );
          mediaId = up.mediaId;
          await VideoEditorApi.attachAsset(activeProject.id, {
            media_id: mediaId,
            asset_type: asset.kind,
            title: asset.title,
          });
          setLibraryAssets((prev) =>
            prev.map((a) =>
              a.assetId === asset.assetId ? { ...a, mediaId, status: "READY" } : a
            )
          );
        } catch {
          // Cho phép chỉnh sửa local preview ngay cả khi chưa upload
        }
      }

      commitTimeline((prev) => {
        const added = addClipToTimeline(prev, {
          kind: asset.kind === "IMAGE" ? "IMAGE" : "VIDEO",
          title: asset.title,
          sourceMediaId: mediaId,
          previewUrl: asset.previewUrl,
          durationMs: asset.durationMs,
          trackId,
        });
        setSelection({
          type: trackId === "video-overlay" ? "overlay_clip" : "video",
          clipId: added.clipId,
        });
        return added.timeline;
      });
    },
    [activeProject, commitTimeline]
  );

  // Selected items lookup
  const selectedClip: EditorVideoClip | null = useMemo(() => {
    if (selection.type === "video") {
      return timeline.videoClips.find((c) => c.clipId === selection.clipId) ?? null;
    }
    if (selection.type === "overlay_clip") {
      return timeline.overlayClips.find((c) => c.clipId === selection.clipId) ?? null;
    }
    return null;
  }, [selection, timeline.overlayClips, timeline.videoClips]);

  const selectedAudio: EditorAudioClip | null = useMemo(() => {
    if (selection.type !== "audio") return null;
    return timeline.audioClips.find((a) => a.clipId === selection.clipId) ?? null;
  }, [selection, timeline.audioClips]);

  const selectedOverlay: EditorOverlayItem | null = useMemo(() => {
    if (selection.type !== "overlay") return null;
    return timeline.overlays.find((o) => o.overlayId === selection.overlayId) ?? null;
  }, [selection, timeline.overlays]);

  const deleteSelection = useCallback(() => {
    if (selection.type === "video" || selection.type === "overlay_clip") {
      commitTimeline((prev) => removeClipFromTimeline(prev, selection.clipId));
      setSelection({ type: "canvas" });
    } else if (selection.type === "audio") {
      commitTimeline((prev) => removeAudioClip(prev, selection.clipId));
      setSelection({ type: "canvas" });
    } else if (selection.type === "overlay") {
      commitTimeline((prev) => removeOverlayItem(prev, selection.overlayId));
      setSelection({ type: "canvas" });
    }
  }, [commitTimeline, selection]);

  const splitAtPlayhead = useCallback(() => {
    if (selection.type === "video" || selection.type === "overlay_clip") {
      commitTimeline((prev) => splitClipAtPlayhead(prev, selection.clipId, playheadMs).timeline);
    } else if (selection.type === "audio") {
      commitTimeline((prev) => splitAudioClipAtPlayhead(prev, selection.clipId, playheadMs));
    } else {
      // Nếu chưa chọn clip, tách clip đang đi qua playhead ở video-main
      const hit = timeline.videoClips.find(
        (c) => playheadMs > c.timelineStartMs + 300 && playheadMs < c.timelineStartMs + c.timelineDurationMs - 300
      );
      if (hit) {
        commitTimeline((prev) => splitClipAtPlayhead(prev, hit.clipId, playheadMs).timeline);
      }
    }
  }, [commitTimeline, playheadMs, selection, timeline.videoClips]);

  // Keyboard shortcuts
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      if (
        target &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.tagName === "SELECT" ||
          target.isContentEditable)
      ) {
        return;
      }

      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") {
        e.preventDefault();
        if (e.shiftKey) redo();
        else undo();
        return;
      }
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "y") {
        e.preventDefault();
        redo();
        return;
      }
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
        e.preventDefault();
        void saveNow();
        return;
      }
      if (e.code === "Space") {
        e.preventDefault();
        setPlaying((p) => !p);
        return;
      }
      if (e.key.toLowerCase() === "s") {
        splitAtPlayhead();
        return;
      }
      if (e.key === "Delete" || e.key === "Backspace") {
        deleteSelection();
        return;
      }
      if (e.key === "ArrowLeft") {
        setPlayheadMs((ms) => Math.max(0, ms - 100));
        return;
      }
      if (e.key === "ArrowRight") {
        setPlayheadMs((ms) => Math.min(durationMs, ms + 100));
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [deleteSelection, durationMs, redo, saveNow, splitAtPlayhead, undo]);

  return {
    projects,
    activeProject,
    libraryAssets,
    loading,
    error,
    setError,
    timeline,
    durationMs,
    canUndo: history.past.length > 0,
    canRedo: history.future.length > 0,
    undo,
    redo,
    saveStatus,
    saveNow,
    playheadMs,
    setPlayheadMs,
    playing,
    setPlaying,
    timelineZoom,
    setTimelineZoom,
    selection,
    setSelection,
    selectedClip,
    selectedAudio,
    selectedOverlay,
    createNewProject,
    openProject,
    renameProject,
    duplicateCurrentProject,
    deleteProjectById,
    changeAspectRatio,
    importDeviceFiles,
    addLibraryAssetToTimeline,
    commitTimeline,
    deleteSelection,
    splitAtPlayhead,
    // Convenience editing actions
    moveClip: (clipId: string, startMs: number) =>
      commitTimeline((p) => moveClipOnTimeline(p, clipId, startMs)),
    trimStart: (clipId: string, startMs: number) =>
      commitTimeline((p) => trimClipStart(p, clipId, startMs)),
    trimEnd: (clipId: string, endMs: number) =>
      commitTimeline((p) => trimClipEnd(p, clipId, endMs)),
    duplicateClip: (clipId: string) =>
      commitTimeline((p) => duplicateClipOnTimeline(p, clipId).timeline),
    reorderTrack: (trackId: "video-main" | "video-overlay", fromIdx: number, toIdx: number) =>
      commitTimeline((p) => reorderClipsOnTrack(p, trackId, fromIdx, toIdx)),
    replaceClip: (clipId: string, asset: MediaLibraryAsset) =>
      commitTimeline((p) =>
        replaceClipMedia(p, clipId, {
          sourceMediaId: asset.mediaId,
          previewUrl: asset.previewUrl,
          title: asset.title,
          kind: asset.kind === "IMAGE" ? "IMAGE" : "VIDEO",
          sourceDurationMs: asset.durationMs,
        })
      ),
    changeClipSpeed: (clipId: string, speed: number) =>
      commitTimeline((p) => updateClipSpeed(p, clipId, speed)),
    updateClip: (clipId: string, updater: (c: EditorVideoClip) => EditorVideoClip) =>
      commitTimeline((p) => updateClipProperties(p, clipId, updater)),
    updateAudio: (clipId: string, patch: Partial<EditorAudioClip>) =>
      commitTimeline((p) => updateAudioClip(p, clipId, patch)),
    addOverlay: (partial: Partial<EditorOverlayItem> & Pick<EditorOverlayItem, "kind" | "content">) =>
      commitTimeline((p) => {
        const res = addOverlayItem(p, { ...partial, startMs: playheadMs });
        setSelection({ type: "overlay", overlayId: res.overlayId });
        return res.timeline;
      }),
    updateOverlay: (overlayId: string, patch: Partial<EditorOverlayItem>) =>
      commitTimeline((p) => updateOverlayItem(p, overlayId, patch)),
    importSrt: (srtText: string) => {
      const items = parseSrtSubtitles(srtText);
      if (items.length === 0) return 0;
      commitTimeline((p) => ({ ...p, overlays: [...p.overlays, ...items] }));
      return items.length;
    },
    setGlobalFilter: (presetId: string) =>
      commitTimeline((p) => ({ ...p, globalFilterPreset: presetId })),
  };
}

function probeVideoInBrowser(url: string): Promise<{ durationMs: number; width: number; height: number }> {
  return new Promise((resolve) => {
    const v = document.createElement("video");
    v.preload = "metadata";
    v.onloadedmetadata = () => {
      resolve({
        durationMs: Math.max(1000, Math.round((v.duration || 5) * 1000)),
        width: v.videoWidth || 1080,
        height: v.videoHeight || 1920,
      });
    };
    v.onerror = () => resolve({ durationMs: 5000, width: 1080, height: 1920 });
    v.src = url;
  });
}

function probeAudioDurationInBrowser(url: string): Promise<number> {
  return new Promise((resolve) => {
    const a = document.createElement("audio");
    a.preload = "metadata";
    a.onloadedmetadata = () => resolve(Math.max(1000, Math.round((a.duration || 10) * 1000)));
    a.onerror = () => resolve(10000);
    a.src = url;
  });
}

function probeImageDimensionsInBrowser(url: string): Promise<{ width: number; height: number }> {
  return new Promise((resolve) => {
    const img = new Image();
    img.onload = () => resolve({ width: img.naturalWidth || 1080, height: img.naturalHeight || 1080 });
    img.onerror = () => resolve({ width: 1080, height: 1080 });
    img.src = url;
  });
}
