"use client";

import { Loader2 } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Button } from "@/components/ui/Button";
import { EditorTopBar } from "@/components/video-editor/EditorTopBar";
import { ExportDialog } from "@/components/video-editor/ExportDialog";
import { MediaLibrary } from "@/components/video-editor/MediaLibrary";
import { PreviewCanvas } from "@/components/video-editor/PreviewCanvas";
import { PropertiesPanel } from "@/components/video-editor/PropertiesPanel";
import { Timeline } from "@/components/video-editor/Timeline";
import { useVideoEditor } from "@/hooks/video-editor/useVideoEditor";
import { useAuth } from "@/lib/auth-store";
import { setCreateHandoff } from "@/lib/studio-drafts";
import type { TransitionType, VideoEditorToolTab } from "@/types/video-editor";

export function EditorWorkspace() {
  const router = useRouter();
  const { user, loading: authLoading } = useAuth();
  const editor = useVideoEditor(Boolean(user));

  const [toolTab, setToolTab] = useState<VideoEditorToolTab>("media");
  const [exportOpen, setExportOpen] = useState(false);

  if (authLoading || (user && editor.loading)) {
    return (
      <div className="flex h-dvh items-center justify-center bg-[#09090F] text-white gap-2 text-sm">
        <Loader2 className="h-5 w-5 animate-spin text-[#22D3EE]" />
        <span>Đang tải VYRO Video Editor Studio...</span>
      </div>
    );
  }

  if (!user) {
    return (
      <div className="flex h-dvh flex-col items-center justify-center bg-[#09090F] px-4 text-center text-white space-y-4">
        <h1 className="font-display text-2xl font-bold">VYRO Video Editor Studio</h1>
        <p className="max-w-md text-sm text-zinc-400">
          Vui lòng đăng nhập để tạo dự án, nhập video/âm thanh, lưu nháp tự động và xuất video MP4.
        </p>
        <div className="flex gap-3">
          <Link href="/login">
            <Button>Đăng nhập ngay</Button>
          </Link>
          <Link href="/create">
            <Button variant="secondary">Quay lại Create</Button>
          </Link>
        </div>
      </div>
    );
  }

  const handleApplyFilter = (presetId: string) => {
    if (editor.selectedClip) {
      editor.updateClip(editor.selectedClip.clipId, (c) => ({
        ...c,
        filterPreset: presetId,
      }));
    } else {
      editor.setGlobalFilter(presetId);
    }
  };

  const handleApplyEffect = (effectId: string) => {
    if (!editor.selectedClip) return;
    editor.updateClip(editor.selectedClip.clipId, (c) => {
      const exists = c.effects.includes(effectId);
      return {
        ...c,
        effects: exists ? c.effects.filter((x) => x !== effectId) : [...c.effects, effectId],
      };
    });
  };

  const handleApplyTransition = (tr: TransitionType) => {
    if (!editor.selectedClip) return;
    editor.updateClip(editor.selectedClip.clipId, (c) => ({ ...c, transitionIn: tr }));
  };

  return (
    <div className="flex h-dvh w-full flex-col overflow-hidden bg-[#09090F] text-white">
      <EditorTopBar
        project={editor.activeProject}
        projects={editor.projects}
        saveStatus={editor.saveStatus}
        canUndo={editor.canUndo}
        canRedo={editor.canRedo}
        onUndo={editor.undo}
        onRedo={editor.redo}
        onSaveNow={() => void editor.saveNow()}
        onRename={(title) => void editor.renameProject(title)}
        onCreateProject={() => void editor.createNewProject()}
        onSelectProject={(id) => void editor.openProject(id)}
        onDuplicateProject={() => void editor.duplicateCurrentProject()}
        onDeleteProject={(id) => void editor.deleteProjectById(id)}
        onOpenExport={() => setExportOpen(true)}
      />

      {editor.error && (
        <div className="flex items-center justify-between bg-rose-500/20 px-4 py-1.5 text-xs text-rose-200">
          <span>{editor.error}</span>
          <button
            type="button"
            onClick={() => editor.setError(null)}
            className="underline ml-4"
          >
            Đóng
          </button>
        </div>
      )}

      {/* Middle 3-Column Studio Workspace */}
      <div className="flex flex-1 flex-col overflow-hidden md:flex-row">
        <div className="max-h-60 md:max-h-none md:h-full">
          <MediaLibrary
            activeTab={toolTab}
            onChangeTab={setToolTab}
            assets={editor.libraryAssets}
            onImportFiles={(files) => void editor.importDeviceFiles(files)}
            onAddAssetToTimeline={(asset, track) =>
              void editor.addLibraryAssetToTimeline(asset, track)
            }
            onAddOverlay={editor.addOverlay}
            onImportSrt={editor.importSrt}
            onApplyFilter={handleApplyFilter}
            onApplyEffect={handleApplyEffect}
            onApplyTransition={handleApplyTransition}
          />
        </div>

        <PreviewCanvas
          timeline={editor.timeline}
          durationMs={editor.durationMs}
          playheadMs={editor.playheadMs}
          playing={editor.playing}
          aspectRatio={editor.activeProject?.aspect_ratio ?? "9:16"}
          onTogglePlay={() => editor.setPlaying((p) => !p)}
          onSeek={editor.setPlayheadMs}
          onChangeAspectRatio={(r) => void editor.changeAspectRatio(r)}
          onSelectOverlay={(ovId) => editor.setSelection({ type: "overlay", overlayId: ovId })}
        />

        <div className="max-h-64 md:max-h-none md:h-full overflow-y-auto">
          <PropertiesPanel
            project={editor.activeProject}
            durationMs={editor.durationMs}
            selection={editor.selection}
            selectedClip={editor.selectedClip}
            selectedAudio={editor.selectedAudio}
            selectedOverlay={editor.selectedOverlay}
            onChangeAspectRatio={(r) => void editor.changeAspectRatio(r)}
            onChangeClipSpeed={editor.changeClipSpeed}
            onUpdateClip={editor.updateClip}
            onUpdateAudio={editor.updateAudio}
            onSplitAudio={editor.splitAtPlayhead}
            onRemoveSelected={editor.deleteSelection}
            onUpdateOverlay={editor.updateOverlay}
          />
        </div>
      </div>

      {/* Bottom Multi-Track Timeline */}
      <Timeline
        timeline={editor.timeline}
        durationMs={editor.durationMs}
        playheadMs={editor.playheadMs}
        zoom={editor.timelineZoom}
        selection={editor.selection}
        onChangeZoom={editor.setTimelineZoom}
        onSeek={editor.setPlayheadMs}
        onSelect={editor.setSelection}
        onSplit={editor.splitAtPlayhead}
        onDuplicateSelected={() => {
          if (editor.selectedClip) editor.duplicateClip(editor.selectedClip.clipId);
        }}
        onDeleteSelected={editor.deleteSelection}
        onSwapFirstTwo={() => editor.reorderTrack("video-main", 0, 1)}
        onMoveClip={editor.moveClip}
        onTrimStart={editor.trimStart}
        onTrimEnd={editor.trimEnd}
        onMoveAudio={(id, start) => editor.updateAudio(id, { timelineStartMs: start })}
        onMoveOverlay={(id, nextStart) => {
          const ov = editor.timeline.overlays.find((o) => o.overlayId === id);
          if (!ov) return;
          const dur = ov.endMs - ov.startMs;
          editor.updateOverlay(id, { startMs: nextStart, endMs: nextStart + dur });
        }}
        onTrimOverlayEnd={(id, nextEnd) => {
          const ov = editor.timeline.overlays.find((o) => o.overlayId === id);
          if (!ov) return;
          editor.updateOverlay(id, { endMs: Math.max(ov.startMs + 300, nextEnd) });
        }}
        onDropAssetToTrack={(assetId, track) => {
          const found = editor.libraryAssets.find((a) => a.assetId === assetId);
          if (found) void editor.addLibraryAssetToTimeline(found, track);
        }}
      />

      <ExportDialog
        open={exportOpen}
        project={editor.activeProject}
        timeline={editor.timeline}
        onEnsureSaved={editor.saveNow}
        onClose={() => setExportOpen(false)}
        onHandoffToCreate={(mediaId, filename, previewUrl) => {
          setCreateHandoff({
            mediaId,
            kind: "VIDEO",
            name: filename,
            previewUrl: previewUrl ?? undefined,
          });
          router.push("/create");
        }}
      />
    </div>
  );
}
