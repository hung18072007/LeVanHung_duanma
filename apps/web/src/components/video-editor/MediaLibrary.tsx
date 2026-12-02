"use client";

import {
  Camera,
  FileText,
  Film,
  ImagePlus,
  Layers,
  Music,
  Palette,
  Plus,
  Smile,
  Sparkles,
  Type,
  Upload,
} from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { FilterCatalogService } from "@/lib/camera/filter-catalog";
import { formatBytes, formatDurationMs } from "@/lib/media-validation";
import type {
  EditorOverlayItem,
  MediaLibraryAsset,
  TextPresetId,
  TransitionType,
  VideoEditorToolTab,
} from "@/types/video-editor";

export interface MediaLibraryProps {
  activeTab: VideoEditorToolTab;
  onChangeTab: (tab: VideoEditorToolTab) => void;
  assets: MediaLibraryAsset[];
  onImportFiles: (files: File[]) => void;
  onAddAssetToTimeline: (asset: MediaLibraryAsset, track?: "video-main" | "video-overlay") => void;
  onAddOverlay: (partial: Partial<EditorOverlayItem> & Pick<EditorOverlayItem, "kind" | "content">) => void;
  onImportSrt: (srtText: string) => number;
  onApplyFilter: (presetId: string) => void;
  onApplyEffect: (effectId: string) => void;
  onApplyTransition: (transition: TransitionType) => void;
}

const TOOL_TABS: { id: VideoEditorToolTab; label: string; Icon: typeof Film }[] = [
  { id: "media", label: "Media", Icon: Film },
  { id: "audio", label: "Audio", Icon: Music },
  { id: "text", label: "Chữ", Icon: Type },
  { id: "stickers", label: "Sticker", Icon: Smile },
  { id: "effects", label: "Hiệu ứng", Icon: Sparkles },
  { id: "transitions", label: "Chuyển cảnh", Icon: Layers },
  { id: "filters", label: "Bộ lọc", Icon: Palette },
];

const TEXT_PRESETS: {
  id: TextPresetId;
  label: string;
  sample: string;
  color: string;
  bgColor: string;
  fontSize: number;
  fontWeight: number;
}[] = [
  { id: "modern", label: "Modern", sample: "VYRO Studio", color: "#FFFFFF", bgColor: "transparent", fontSize: 34, fontWeight: 700 },
  { id: "minimal", label: "Minimal", sample: "Tối giản", color: "#E4E4E7", bgColor: "transparent", fontSize: 26, fontWeight: 500 },
  { id: "bold", label: "Bold", sample: "NỔI BẬT", color: "#FDE047", bgColor: "transparent", fontSize: 40, fontWeight: 900 },
  { id: "neon", label: "Neon", sample: "CYBER PULSE", color: "#22D3EE", bgColor: "rgba(139,92,246,0.28)", fontSize: 34, fontWeight: 800 },
  { id: "subtitle", label: "Subtitle", sample: "Phụ đề cảnh quay", color: "#FFFFFF", bgColor: "rgba(9,9,15,0.75)", fontSize: 24, fontWeight: 600 },
  { id: "cinematic", label: "Cinematic", sample: "ĐIỆN ẢNH", color: "#F8FAFC", bgColor: "transparent", fontSize: 28, fontWeight: 600 },
  { id: "social", label: "Social Media", sample: "@vyro.creator", color: "#FFFFFF", bgColor: "#8B5CF6", fontSize: 26, fontWeight: 700 },
];

const STICKERS = ["🔥", "✨", "🎬", "💜", "⚡", "🎵", "📸", "🚀", "🌟", "💬", "❤️", "👏"];

const EFFECTS = [
  { id: "blur", label: "Làm mờ nhẹ (Blur)" },
  { id: "glow", label: "Phát sáng Highlight (Glow)" },
  { id: "vignette", label: "Viền tối điện ảnh (Vignette)" },
  { id: "grain", label: "Hạt phim (Film Grain)" },
  { id: "tint", label: "Ám sắc VYRO Violet" },
  { id: "fade", label: "Phai màu nhẹ (Fade)" },
  { id: "motion", label: "Nhấn chuyển động nhẹ" },
];

const TRANSITIONS: { id: TransitionType; label: string; serverSupported: boolean }[] = [
  { id: "none", label: "Không", serverSupported: true },
  { id: "fade", label: "Fade (Mờ dần)", serverSupported: true },
  { id: "dissolve", label: "Dissolve (Hòa tan)", serverSupported: true },
  { id: "slide_left", label: "Slide Left (Preview)", serverSupported: false },
  { id: "slide_right", label: "Slide Right (Preview)", serverSupported: false },
  { id: "zoom", label: "Zoom (Preview)", serverSupported: false },
  { id: "wipe", label: "Wipe (Preview)", serverSupported: false },
];

export function MediaLibrary({
  activeTab,
  onChangeTab,
  assets,
  onImportFiles,
  onAddAssetToTimeline,
  onAddOverlay,
  onImportSrt,
  onApplyFilter,
  onApplyEffect,
  onApplyTransition,
}: MediaLibraryProps) {
  const [textDraft, setTextDraft] = useState("");
  const [srtDraft, setSrtDraft] = useState("");
  const [srtStatus, setSrtStatus] = useState<string | null>(null);
  const [dragActive, setDragActive] = useState(false);

  const filters = FilterCatalogService.getAll();
  const visualAssets = assets.filter((a) => a.kind === "VIDEO" || a.kind === "IMAGE");
  const audioAssets = assets.filter((a) => a.kind === "AUDIO");

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setDragActive(false);
    const files = Array.from(e.dataTransfer.files ?? []);
    if (files.length > 0) onImportFiles(files);
  };

  return (
    <aside className="flex h-full flex-col border-r border-white/10 bg-[#12121C] text-white md:flex-row">
      {/* Vertical Icon Rail */}
      <nav
        aria-label="Công cụ Video Editor"
        className="flex shrink-0 flex-row gap-1 overflow-x-auto border-b border-white/10 bg-[#09090F] p-1.5 md:w-16 md:flex-col md:border-b-0 md:border-r"
      >
        {TOOL_TABS.map(({ id, label, Icon }) => {
          const active = activeTab === id;
          return (
            <button
              key={id}
              type="button"
              onClick={() => onChangeTab(id)}
              className={`flex shrink-0 flex-col items-center justify-center gap-1 rounded-xl px-2.5 py-2 text-[10px] font-medium transition-colors ${
                active
                  ? "bg-[#8B5CF6]/25 text-[#22D3EE] border border-[#8B5CF6]/40"
                  : "text-zinc-400 hover:bg-white/5 hover:text-white"
              }`}
            >
              <Icon className="h-4 w-4" />
              <span className="truncate">{label}</span>
            </button>
          );
        })}
      </nav>

      {/* Panel Body */}
      <div className="flex-1 overflow-y-auto p-3 space-y-3 md:w-64">
        {activeTab === "media" && (
          <>
            <div
              onDragOver={(e) => {
                e.preventDefault();
                setDragActive(true);
              }}
              onDragLeave={() => setDragActive(false)}
              onDrop={handleDrop}
              className={`rounded-2xl border-2 border-dashed p-3 text-center transition-colors ${
                dragActive
                  ? "border-[#22D3EE] bg-[#22D3EE]/10"
                  : "border-white/15 bg-[#1B1B29]/60"
              }`}
            >
              <label className="flex cursor-pointer flex-col items-center gap-1.5">
                <Upload className="h-5 w-5 text-[#22D3EE]" />
                <span className="text-xs font-medium">Nhập Video / Ảnh</span>
                <span className="text-[10px] text-zinc-400">Kéo thả hoặc chọn MP4, WebM, MOV, JPG, PNG</span>
                <input
                  type="file"
                  multiple
                  accept="video/mp4,video/webm,video/quicktime,image/jpeg,image/png,image/webp"
                  onChange={(e) => {
                    const list = Array.from(e.target.files ?? []);
                    e.target.value = "";
                    if (list.length > 0) onImportFiles(list);
                  }}
                  className="hidden"
                />
              </label>
            </div>

            <Link
              href="/camera"
              className="flex items-center justify-center gap-1.5 rounded-xl border border-white/10 bg-[#1B1B29] py-2 text-xs text-zinc-200 hover:border-[#8B5CF6]"
            >
              <Camera className="h-3.5 w-3.5 text-[#22D3EE]" /> Mở Camera Studio quay mới
            </Link>

            <div className="space-y-2">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-zinc-400">
                Thư viện ({visualAssets.length})
              </p>
              {visualAssets.length === 0 && (
                <p className="rounded-xl border border-white/10 bg-[#1B1B29]/40 p-3 text-xs text-zinc-400">
                  Chưa có media nào. Hãy tải từ máy hoặc quay từ Camera Studio.
                </p>
              )}
              <div className="grid grid-cols-2 gap-2">
                {visualAssets.map((asset) => (
                  <div
                    key={asset.assetId}
                    draggable
                    onDragStart={(e) => e.dataTransfer.setData("application/vyro-asset", asset.assetId)}
                    className="group relative overflow-hidden rounded-xl border border-white/10 bg-[#1B1B29]"
                  >
                    <div className="aspect-video bg-black relative">
                      {asset.kind === "IMAGE" ? (
                        /* eslint-disable-next-line @next/next/no-img-element */
                        <img
                          src={asset.thumbnailUrl || asset.previewUrl}
                          alt={asset.title}
                          className="h-full w-full object-cover"
                        />
                      ) : (
                        <video
                          src={asset.previewUrl}
                          muted
                          playsInline
                          className="h-full w-full object-cover"
                        />
                      )}
                      <span className="absolute left-1 top-1 rounded bg-black/70 px-1 text-[9px] font-mono">
                        {asset.kind === "IMAGE" ? "IMG" : formatDurationMs(asset.durationMs)}
                      </span>
                      <span className="absolute right-1 top-1 rounded bg-black/70 px-1 text-[9px] font-mono text-[#22D3EE]">
                        {asset.status === "UPLOADING" ? "..." : asset.origin === "CAMERA_STUDIO" ? "CAM" : "OK"}
                      </span>
                    </div>
                    <div className="p-1.5 space-y-1">
                      <p className="truncate text-[11px] font-medium">{asset.title}</p>
                      <p className="font-mono text-[9px] text-zinc-400">
                        {asset.width}×{asset.height} · {formatBytes(asset.sizeBytes)}
                      </p>
                      <div className="flex gap-1">
                        <button
                          type="button"
                          onClick={() => onAddAssetToTimeline(asset, "video-main")}
                          className="flex-1 rounded bg-[#8B5CF6] py-1 text-[10px] font-medium hover:bg-[#7c4dff]"
                        >
                          + Timeline
                        </button>
                        <button
                          type="button"
                          title="Thêm vào Overlay Track"
                          onClick={() => onAddAssetToTimeline(asset, "video-overlay")}
                          className="rounded bg-white/10 px-1.5 py-1 text-[10px] hover:bg-white/20"
                        >
                          PIP
                        </button>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </>
        )}

        {activeTab === "audio" && (
          <div className="space-y-3">
            <label className="flex cursor-pointer flex-col items-center gap-1.5 rounded-2xl border-2 border-dashed border-white/15 bg-[#1B1B29]/60 p-4 text-center hover:border-[#22D3EE]">
              <Music className="h-5 w-5 text-[#22D3EE]" />
              <span className="text-xs font-medium">Nhập nhạc / Âm thanh (MP3, WAV, M4A, AAC)</span>
              <span className="text-[10px] text-zinc-400">Chỉ phát & ghép nhạc hợp lệ do bạn tải lên</span>
              <input
                type="file"
                accept="audio/*"
                multiple
                onChange={(e) => {
                  const list = Array.from(e.target.files ?? []);
                  e.target.value = "";
                  if (list.length > 0) onImportFiles(list);
                }}
                className="hidden"
              />
            </label>

            <div className="space-y-1.5">
              <p className="text-[11px] font-semibold uppercase text-zinc-400">
                Audio trong phiên ({audioAssets.length})
              </p>
              {audioAssets.map((a) => (
                <div
                  key={a.assetId}
                  className="flex items-center justify-between gap-2 rounded-xl border border-white/10 bg-[#1B1B29] p-2 text-xs"
                >
                  <div className="min-w-0">
                    <p className="truncate font-medium">{a.title}</p>
                    <p className="font-mono text-[10px] text-zinc-400">{formatDurationMs(a.durationMs)}</p>
                  </div>
                  <button
                    type="button"
                    onClick={() => onAddAssetToTimeline(a)}
                    className="rounded-lg bg-[#8B5CF6] px-2 py-1 text-[10px]"
                  >
                    + Track
                  </button>
                </div>
              ))}
            </div>
          </div>
        )}

        {activeTab === "text" && (
          <div className="space-y-3">
            <div className="space-y-1.5">
              <p className="text-xs font-semibold">Thêm chữ / Phụ đề thủ công</p>
              <div className="flex gap-1.5">
                <input
                  value={textDraft}
                  onChange={(e) => setTextDraft(e.target.value)}
                  placeholder="Nhập nội dung chữ..."
                  className="flex-1 rounded-xl border border-white/15 bg-[#1B1B29] px-2.5 py-1.5 text-xs text-white"
                />
                <button
                  type="button"
                  onClick={() => {
                    if (!textDraft.trim()) return;
                    onAddOverlay({ kind: "TEXT", content: textDraft.trim() });
                    setTextDraft("");
                  }}
                  className="rounded-xl bg-[#8B5CF6] px-2.5 py-1.5 text-xs font-medium"
                >
                  <Plus className="h-4 w-4" />
                </button>
              </div>
            </div>

            <div className="space-y-1.5">
              <p className="text-[11px] font-semibold uppercase text-zinc-400">Mẫu chữ nhanh</p>
              <div className="grid grid-cols-2 gap-1.5">
                {TEXT_PRESETS.map((p) => (
                  <button
                    key={p.id}
                    type="button"
                    onClick={() =>
                      onAddOverlay({
                        kind: p.id === "subtitle" ? "SUBTITLE" : "TEXT",
                        content: p.sample,
                        preset: p.id,
                        color: p.color,
                        bgColor: p.bgColor,
                        fontSize: p.fontSize,
                        fontWeight: p.fontWeight,
                      })
                    }
                    className="rounded-xl border border-white/10 bg-[#1B1B29] p-2 text-left hover:border-[#22D3EE]"
                  >
                    <p className="text-[10px] text-zinc-400">{p.label}</p>
                    <p className="truncate text-xs font-bold" style={{ color: p.color }}>
                      {p.sample}
                    </p>
                  </button>
                ))}
              </div>
            </div>

            <div className="space-y-1.5 border-t border-white/10 pt-3">
              <p className="flex items-center gap-1 text-xs font-semibold">
                <FileText className="h-3.5 w-3.5 text-[#22D3EE]" /> Nhập phụ đề SRT thủ công
              </p>
              <textarea
                rows={3}
                value={srtDraft}
                onChange={(e) => setSrtDraft(e.target.value)}
                placeholder={"1\n00:00:00,500 --> 00:00:02,500\nXin chào VYRO"}
                className="w-full rounded-xl border border-white/15 bg-[#1B1B29] p-2 font-mono text-[10px] text-white"
              />
              <button
                type="button"
                onClick={() => {
                  const count = onImportSrt(srtDraft);
                  setSrtStatus(
                    count > 0 ? `Đã thêm ${count} dòng phụ đề vào timeline.` : "Định dạng SRT chưa hợp lệ."
                  );
                }}
                className="w-full rounded-xl bg-white/10 py-1.5 text-xs hover:bg-white/20"
              >
                Import SRT
              </button>
              {srtStatus && <p className="text-[11px] text-[#22D3EE]">{srtStatus}</p>}
            </div>
          </div>
        )}

        {activeTab === "stickers" && (
          <div className="space-y-2">
            <p className="text-xs font-semibold">Sticker & Emoji</p>
            <div className="grid grid-cols-4 gap-2">
              {STICKERS.map((emoji) => (
                <button
                  key={emoji}
                  type="button"
                  onClick={() =>
                    onAddOverlay({
                      kind: "STICKER",
                      content: emoji,
                      fontSize: 56,
                    })
                  }
                  className="flex h-12 items-center justify-center rounded-xl border border-white/10 bg-[#1B1B29] text-2xl hover:border-[#22D3EE]"
                >
                  {emoji}
                </button>
              ))}
            </div>
          </div>
        )}

        {activeTab === "effects" && (
          <div className="space-y-2">
            <p className="text-xs font-semibold">Hiệu ứng cho Clip đang chọn</p>
            {EFFECTS.map((ef) => (
              <button
                key={ef.id}
                type="button"
                onClick={() => onApplyEffect(ef.id)}
                className="flex w-full items-center justify-between rounded-xl border border-white/10 bg-[#1B1B29] px-3 py-2 text-left text-xs hover:border-[#8B5CF6]"
              >
                <span>{ef.label}</span>
                <span className="text-[10px] text-[#22D3EE]">Áp dụng</span>
              </button>
            ))}
          </div>
        )}

        {activeTab === "transitions" && (
          <div className="space-y-2">
            <p className="text-xs font-semibold">Chuyển cảnh (Transition In)</p>
            {TRANSITIONS.map((tr) => (
              <button
                key={tr.id}
                type="button"
                onClick={() => onApplyTransition(tr.id)}
                className="flex w-full items-center justify-between rounded-xl border border-white/10 bg-[#1B1B29] px-3 py-2 text-left text-xs hover:border-[#22D3EE]"
              >
                <span>{tr.label}</span>
                {!tr.serverSupported && (
                  <span className="rounded bg-amber-500/15 px-1.5 py-0.5 text-[9px] text-amber-300">
                    Preview/WebM
                  </span>
                )}
              </button>
            ))}
          </div>
        )}

        {activeTab === "filters" && (
          <div className="space-y-2">
            <p className="text-xs font-semibold">Bộ lọc đồng bộ Camera Studio</p>
            <div className="grid grid-cols-2 gap-2">
              {filters.map((f) => (
                <button
                  key={f.id}
                  type="button"
                  onClick={() => onApplyFilter(f.id)}
                  className="flex items-center gap-2 rounded-xl border border-white/10 bg-[#1B1B29] p-2 text-left text-xs hover:border-[#22D3EE]"
                >
                  <span
                    className="h-5 w-5 shrink-0 rounded-full border border-white/20"
                    style={{ background: f.preview }}
                  />
                  <span className="truncate">{f.name}</span>
                </button>
              ))}
            </div>
          </div>
        )}

        {activeTab === "media" && assets.some((a) => a.kind !== "AUDIO") && (
          <div className="hidden">
            <ImagePlus />
          </div>
        )}
      </div>
    </aside>
  );
}
