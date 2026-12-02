"use client";

import {
  ArrowLeft,
  Check,
  Copy,
  Download,
  FolderOpen,
  Loader2,
  Plus,
  Redo2,
  Save,
  Trash2,
  Undo2,
} from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { Button } from "@/components/ui/Button";
import type { SaveStatus } from "@/hooks/video-editor/useVideoEditor";
import type { VideoProjectOut } from "@/types/video-editor";

export interface EditorTopBarProps {
  project: VideoProjectOut | null;
  projects: VideoProjectOut[];
  saveStatus: SaveStatus;
  canUndo: boolean;
  canRedo: boolean;
  onUndo: () => void;
  onRedo: () => void;
  onSaveNow: () => void;
  onRename: (title: string) => void;
  onCreateProject: () => void;
  onSelectProject: (id: string) => void;
  onDuplicateProject: () => void;
  onDeleteProject: (id: string) => void;
  onOpenExport: () => void;
}

export function EditorTopBar({
  project,
  projects,
  saveStatus,
  canUndo,
  canRedo,
  onUndo,
  onRedo,
  onSaveNow,
  onRename,
  onCreateProject,
  onSelectProject,
  onDuplicateProject,
  onDeleteProject,
  onOpenExport,
}: EditorTopBarProps) {
  const [editingTitle, setEditingTitle] = useState(false);
  const [draftTitle, setDraftTitle] = useState(project?.title ?? "");
  const [projectsOpen, setProjectsOpen] = useState(false);

  const commitTitle = () => {
    setEditingTitle(false);
    if (draftTitle.trim() && draftTitle.trim() !== project?.title) {
      onRename(draftTitle.trim());
    }
  };

  return (
    <header className="relative z-30 flex flex-wrap items-center justify-between gap-2 border-b border-white/10 bg-[#12121C] px-3 py-2 text-white">
      <div className="flex items-center gap-2 min-w-0">
        <Link
          href="/create"
          aria-label="Quay lại Create"
          className="flex h-8 w-8 items-center justify-center rounded-lg border border-white/10 bg-[#1B1B29] hover:bg-white/10"
        >
          <ArrowLeft className="h-4 w-4" />
        </Link>

        <div className="hidden sm:flex items-center gap-1.5 rounded-lg bg-gradient-to-r from-[#8B5CF6]/20 to-[#22D3EE]/20 px-2.5 py-1 border border-[#8B5CF6]/30">
          <span className="font-display text-xs font-bold tracking-wider text-white">VYRO</span>
          <span className="text-[10px] font-mono text-[#22D3EE]">EDITOR</span>
        </div>

        {editingTitle ? (
          <input
            autoFocus
            value={draftTitle}
            onChange={(e) => setDraftTitle(e.target.value)}
            onBlur={commitTitle}
            onKeyDown={(e) => {
              if (e.key === "Enter") commitTitle();
              if (e.key === "Escape") setEditingTitle(false);
            }}
            aria-label="Đổi tên dự án"
            className="h-8 rounded-lg border border-[#8B5CF6] bg-[#1B1B29] px-2.5 text-xs font-medium text-white focus:outline-none"
          />
        ) : (
          <button
            type="button"
            onClick={() => {
              setDraftTitle(project?.title ?? "");
              setEditingTitle(true);
            }}
            title="Nhấn để đổi tên dự án"
            className="max-w-[180px] truncate rounded-lg px-2 py-1 text-left text-xs font-semibold hover:bg-white/10"
          >
            {project?.title ?? "VYRO Video Project"}
          </button>
        )}

        <span
          aria-live="polite"
          className={`hidden md:inline-flex items-center gap-1 rounded-full px-2 py-0.5 font-mono text-[10px] ${
            saveStatus === "SAVING"
              ? "bg-amber-500/15 text-amber-300"
              : saveStatus === "ERROR"
              ? "bg-rose-500/20 text-rose-300"
              : saveStatus === "UNSAVED"
              ? "bg-zinc-700 text-zinc-200"
              : "bg-emerald-500/15 text-emerald-300"
          }`}
        >
          {saveStatus === "SAVING" && <Loader2 className="h-2.5 w-2.5 animate-spin" />}
          {saveStatus === "SAVED" && <Check className="h-2.5 w-2.5" />}
          {saveStatus === "SAVED"
            ? "Đã lưu"
            : saveStatus === "SAVING"
            ? "Đang lưu..."
            : saveStatus === "ERROR"
            ? "Lỗi lưu"
            : "Chưa lưu"}
        </span>
      </div>

      <div className="flex items-center gap-1.5">
        <button
          type="button"
          onClick={() => setProjectsOpen((o) => !o)}
          aria-label="Quản lý dự án"
          className="inline-flex h-8 items-center gap-1 rounded-lg border border-white/10 bg-[#1B1B29] px-2.5 text-xs hover:bg-white/10"
        >
          <FolderOpen className="h-3.5 w-3.5 text-[#22D3EE]" />
          <span className="hidden sm:inline">Dự án ({projects.length})</span>
        </button>

        <button
          type="button"
          disabled={!canUndo}
          onClick={onUndo}
          aria-label="Hoàn tác (Ctrl+Z)"
          title="Hoàn tác (Ctrl+Z)"
          className="flex h-8 w-8 items-center justify-center rounded-lg border border-white/10 bg-[#1B1B29] hover:bg-white/10 disabled:opacity-35"
        >
          <Undo2 className="h-3.5 w-3.5" />
        </button>

        <button
          type="button"
          disabled={!canRedo}
          onClick={onRedo}
          aria-label="Làm lại (Ctrl+Y)"
          title="Làm lại (Ctrl+Y)"
          className="flex h-8 w-8 items-center justify-center rounded-lg border border-white/10 bg-[#1B1B29] hover:bg-white/10 disabled:opacity-35"
        >
          <Redo2 className="h-3.5 w-3.5" />
        </button>

        <Button size="sm" variant="secondary" onClick={onSaveNow}>
          <Save className="h-3.5 w-3.5" /> <span className="hidden sm:inline">Lưu</span>
        </Button>

        <Button size="sm" onClick={onOpenExport}>
          <Download className="h-3.5 w-3.5" /> Xuất Video
        </Button>
      </div>

      {projectsOpen && (
        <div
          role="dialog"
          aria-label="Danh sách dự án video"
          className="absolute right-3 top-12 z-50 w-80 rounded-2xl border border-white/15 bg-[#12121C] p-3 shadow-2xl space-y-2.5"
        >
          <div className="flex items-center justify-between border-b border-white/10 pb-2">
            <span className="text-xs font-semibold">Dự án của bạn</span>
            <div className="flex items-center gap-1">
              <button
                type="button"
                onClick={() => {
                  onCreateProject();
                  setProjectsOpen(false);
                }}
                className="inline-flex items-center gap-1 rounded-lg bg-[#8B5CF6] px-2 py-1 text-[11px] font-medium hover:bg-[#7c4dff]"
              >
                <Plus className="h-3 w-3" /> Tạo mới
              </button>
              {project && (
                <button
                  type="button"
                  title="Nhân bản dự án hiện tại"
                  onClick={() => {
                    onDuplicateProject();
                    setProjectsOpen(false);
                  }}
                  className="rounded-lg bg-white/10 p-1.5 hover:bg-white/20"
                >
                  <Copy className="h-3 w-3" />
                </button>
              )}
            </div>
          </div>

          <ul className="max-h-60 space-y-1 overflow-y-auto text-xs">
            {projects.map((p) => (
              <li
                key={p.id}
                className={`flex items-center justify-between gap-2 rounded-xl px-2.5 py-2 ${
                  p.id === project?.id ? "bg-[#8B5CF6]/20 border border-[#8B5CF6]/40" : "hover:bg-white/5"
                }`}
              >
                <button
                  type="button"
                  onClick={() => {
                    onSelectProject(p.id);
                    setProjectsOpen(false);
                  }}
                  className="min-w-0 flex-1 text-left"
                >
                  <p className="truncate font-medium">{p.title}</p>
                  <p className="font-mono text-[10px] text-zinc-400">
                    {p.aspect_ratio} · {(p.duration_ms / 1000).toFixed(1)}s
                  </p>
                </button>
                <button
                  type="button"
                  aria-label={`Xóa dự án ${p.title}`}
                  onClick={() => onDeleteProject(p.id)}
                  className="rounded p-1 text-zinc-400 hover:bg-rose-500/20 hover:text-rose-300"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </header>
  );
}
