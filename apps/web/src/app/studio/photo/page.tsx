"use client";

import {
  ArrowLeft,
  FlipHorizontal,
  FlipVertical,
  ImagePlus,
  RotateCw,
  Save,
  Sparkles,
  Undo2,
} from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { apiFetch } from "@/lib/api-client";
import {
  saveLocalDraft,
  setCreateHandoff,
  uploadStudioBlobToPipeline,
} from "@/lib/studio-drafts";

const PHOTO_FILTERS = [
  { id: "none", label: "Gốc", css: "" },
  { id: "obsidian", label: "Obsidian", css: "contrast(1.14) saturate(0.88)" },
  { id: "warm_film", label: "Phim ấm", css: "sepia(0.2) saturate(1.2)" },
  { id: "cyber", label: "Cyber", css: "contrast(1.2) saturate(1.32)" },
  { id: "bw", label: "Đen trắng", css: "grayscale(1) contrast(1.15)" },
] as const;

const STICKERS = ["🔥", "✨", "⚡", "🎬", "💜", "💎", "🎵", "🚀"];
const CROPS = ["free", "1:1", "4:5", "9:16", "16:9"] as const;
const FRAMES = ["none", "obsidian", "polaroid", "neon"] as const;

export default function PhotoEditorPage() {
  const router = useRouter();
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [imgEl, setImgEl] = useState<HTMLImageElement | null>(null);
  const [activeTab, setActiveTab] = useState<"crop" | "adjust" | "filter" | "overlay">("adjust");

  const [crop, setCrop] = useState<(typeof CROPS)[number]>("free");
  const [rotation, setRotation] = useState(0);
  const [flipH, setFlipH] = useState(false);
  const [flipV, setFlipV] = useState(false);

  const [brightness, setBrightness] = useState(100);
  const [contrast, setContrast] = useState(100);
  const [saturate, setSaturate] = useState(100);
  const [blurPx, setBlurPx] = useState(0);
  const [filterId, setFilterId] = useState<string>("none");
  const [frame, setFrame] = useState<(typeof FRAMES)[number]>("none");

  const [overlayText, setOverlayText] = useState("");
  const [textColor, setTextColor] = useState("#FFFFFF");
  const [sticker, setSticker] = useState<string | null>(null);
  const [compareOrig, setCompareOrig] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const renderCanvas = useCallback(
    (targetCanvas: HTMLCanvasElement, forExport = false) => {
      if (!imgEl) return;
      const ctx = targetCanvas.getContext("2d");
      if (!ctx) return;

      const rotatedSwap = rotation % 180 !== 0;
      const baseW = rotatedSwap ? imgEl.naturalHeight : imgEl.naturalWidth;
      const baseH = rotatedSwap ? imgEl.naturalWidth : imgEl.naturalHeight;

      let outW = baseW;
      let outH = baseH;
      if (crop !== "free") {
        const [rw, rh] = crop.split(":").map(Number);
        const targetRatio = rw / rh;
        if (baseW / baseH > targetRatio) {
          outW = Math.round(baseH * targetRatio);
        } else {
          outH = Math.round(baseW / targetRatio);
        }
      }

      const maxDim = forExport ? 2048 : 960;
      const scale = Math.min(1, maxDim / Math.max(outW, outH));
      targetCanvas.width = Math.max(1, Math.round(outW * scale));
      targetCanvas.height = Math.max(1, Math.round(outH * scale));

      ctx.clearRect(0, 0, targetCanvas.width, targetCanvas.height);
      ctx.save();

      if (!compareOrig) {
        const presetCss = PHOTO_FILTERS.find((f) => f.id === filterId)?.css ?? "";
        ctx.filter = `brightness(${brightness}%) contrast(${contrast}%) saturate(${saturate}%) blur(${blurPx}px) ${presetCss}`.trim();
      }

      ctx.translate(targetCanvas.width / 2, targetCanvas.height / 2);
      ctx.rotate((rotation * Math.PI) / 180);
      ctx.scale(flipH ? -1 : 1, flipV ? -1 : 1);

      const drawW = imgEl.naturalWidth * scale;
      const drawH = imgEl.naturalHeight * scale;
      ctx.drawImage(imgEl, -drawW / 2, -drawH / 2, drawW, drawH);
      ctx.restore();

      if (!compareOrig) {
        if (frame === "obsidian") {
          ctx.strokeStyle = "#1B1D27";
          ctx.lineWidth = Math.round(targetCanvas.width * 0.04);
          ctx.strokeRect(0, 0, targetCanvas.width, targetCanvas.height);
        } else if (frame === "polaroid") {
          const pad = Math.round(targetCanvas.width * 0.04);
          ctx.strokeStyle = "#F4F5F8";
          ctx.lineWidth = pad * 2;
          ctx.strokeRect(0, 0, targetCanvas.width, targetCanvas.height);
        } else if (frame === "neon") {
          ctx.strokeStyle = "#00E5C3";
          ctx.lineWidth = Math.max(6, Math.round(targetCanvas.width * 0.015));
          ctx.strokeRect(10, 10, targetCanvas.width - 20, targetCanvas.height - 20);
        }

        if (sticker) {
          ctx.font = `${Math.round(targetCanvas.width * 0.14)}px sans-serif`;
          ctx.textAlign = "center";
          ctx.fillText(sticker, targetCanvas.width * 0.82, targetCanvas.height * 0.2);
        }

        if (overlayText.trim()) {
          ctx.font = `bold ${Math.round(targetCanvas.width * 0.065)}px sans-serif`;
          ctx.textAlign = "center";
          ctx.fillStyle = "rgba(0,0,0,0.45)";
          ctx.fillText(
            overlayText,
            targetCanvas.width / 2 + 2,
            targetCanvas.height * 0.86 + 2
          );
          ctx.fillStyle = textColor;
          ctx.fillText(overlayText, targetCanvas.width / 2, targetCanvas.height * 0.86);
        }
      }
    },
    [
      blurPx,
      brightness,
      compareOrig,
      contrast,
      crop,
      filterId,
      flipH,
      flipV,
      frame,
      imgEl,
      overlayText,
      rotation,
      saturate,
      sticker,
      textColor,
    ]
  );

  useEffect(() => {
    if (canvasRef.current && imgEl) {
      renderCanvas(canvasRef.current, false);
    }
  }, [imgEl, renderCanvas]);

  const handleSelectImage = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const url = URL.createObjectURL(file);
    const image = new window.Image();
    image.onload = () => setImgEl(image);
    image.src = url;
  };

  const handleReset = () => {
    setCrop("free");
    setRotation(0);
    setFlipH(false);
    setFlipV(false);
    setBrightness(100);
    setContrast(100);
    setSaturate(100);
    setBlurPx(0);
    setFilterId("none");
    setFrame("none");
    setOverlayText("");
    setSticker(null);
  };

  const handleSaveDraft = async () => {
    const state = {
      crop,
      rotation,
      flipH,
      flipV,
      brightness,
      contrast,
      saturate,
      blurPx,
      filterId,
      frame,
      overlayText,
      sticker,
    };
    await saveLocalDraft({
      id: `photo_${Date.now()}`,
      kind: "PHOTO",
      title: "Ảnh chỉnh sửa",
      stateJson: state,
      updatedAt: Date.now(),
    });
    await apiFetch("/studio/projects", {
      method: "POST",
      body: JSON.stringify({
        project_type: "PHOTO",
        title: "Ảnh Studio",
        aspect_ratio: crop === "free" || crop === "4:5" ? "3:4" : crop,
        timeline_json: {
          tracks_video: [],
          tracks_audio: [],
          overlays: [],
          filter_preset: filterId,
          photo_adjustments: state,
        },
      }),
    }).catch(() => {});
    setStatusMsg("Đã lưu bản nháp chỉnh sửa ảnh.");
    setTimeout(() => setStatusMsg(null), 2500);
  };

  const handleExportAndContinue = async () => {
    if (!imgEl) return;
    setExporting(true);
    setStatusMsg("Đang xuất ảnh chất lượng cao...");

    const exportCanvas = document.createElement("canvas");
    renderCanvas(exportCanvas, true);
    const blob = await new Promise<Blob | null>((resolve) =>
      exportCanvas.toBlob(resolve, "image/webp", 0.92)
    );
    if (!blob) {
      setExporting(false);
      setStatusMsg("Không thể xuất ảnh.");
      return;
    }

    const res = await uploadStudioBlobToPipeline(blob, "edited_photo.webp", "IMAGE", (pct, st) =>
      setStatusMsg(`${st} (${pct}%)`)
    );
    setExporting(false);
    if ("error" in res) {
      setStatusMsg(res.error);
      return;
    }
    setCreateHandoff({
      mediaId: res.mediaId,
      kind: "IMAGE",
      name: "edited_photo.webp",
      previewUrl: res.previewUrl,
    });
    router.push("/create");
  };

  return (
    <div className="min-h-dvh bg-canvas text-ink-primary flex flex-col">
      {/* Top Toolbar */}
      <header className="flex items-center justify-between border-b vyro-border bg-surface px-4 py-3">
        <div className="flex items-center gap-3">
          <Link href="/create" className="rounded-xl p-2 hover:bg-white/10">
            <ArrowLeft className="h-5 w-5" />
          </Link>
          <h1 className="font-display text-base font-semibold">Photo Editor</h1>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="ghost" size="sm" onClick={handleReset}>
            <Undo2 className="h-4 w-4" /> Reset
          </Button>
          <Button variant="secondary" size="sm" onClick={handleSaveDraft} disabled={!imgEl}>
            <Save className="h-4 w-4" /> Lưu nháp
          </Button>
          <Button size="sm" loading={exporting} disabled={!imgEl} onClick={handleExportAndContinue}>
            Xuất &amp; Đăng bài
          </Button>
        </div>
      </header>

      {statusMsg && (
        <div className="bg-brand-indigo/20 px-4 py-1.5 text-center text-xs text-brand-pulse">
          {statusMsg}
        </div>
      )}

      {/* Workspace */}
      <div className="flex-1 grid lg:grid-cols-12">
        <div className="lg:col-span-8 flex flex-col items-center justify-center bg-black/70 p-4 relative min-h-[52dvh]">
          {!imgEl ? (
            <label className="flex flex-col items-center justify-center rounded-3xl border-2 border-dashed vyro-border p-10 cursor-pointer hover:border-brand-indigo">
              <ImagePlus className="h-10 w-10 text-brand-pulse" />
              <span className="mt-3 text-sm font-medium">Chọn ảnh để chỉnh sửa</span>
              <span className="mt-1 text-xs text-ink-secondary">Hỗ trợ JPG, PNG, WEBP</span>
              <input
                type="file"
                accept="image/jpeg,image/png,image/webp"
                onChange={handleSelectImage}
                className="hidden"
              />
            </label>
          ) : (
            <>
              <canvas ref={canvasRef} className="max-h-[65dvh] max-w-full rounded-xl shadow-2xl" />
              <button
                type="button"
                onMouseDown={() => setCompareOrig(true)}
                onMouseUp={() => setCompareOrig(false)}
                onMouseLeave={() => setCompareOrig(false)}
                onTouchStart={() => setCompareOrig(true)}
                onTouchEnd={() => setCompareOrig(false)}
                className="mt-3 rounded-full border vyro-border bg-surface/90 px-3.5 py-1.5 text-xs text-ink-secondary hover:text-ink-primary"
              >
                Nhấn giữ để so sánh Ảnh gốc
              </button>
            </>
          )}
        </div>

        {/* Tool Panel */}
        <aside className="lg:col-span-4 border-t lg:border-t-0 lg:border-l vyro-border bg-surface p-5 flex flex-col gap-5">
          <div className="grid grid-cols-4 gap-1.5 rounded-2xl bg-elevated p-1 text-xs">
            {(
              [
                ["crop", "Cắt/Xoay"],
                ["adjust", "Màu sắc"],
                ["filter", "Bộ lọc"],
                ["overlay", "Chữ/Khung"],
              ] as const
            ).map(([id, label]) => (
              <button
                key={id}
                type="button"
                onClick={() => setActiveTab(id)}
                className={`rounded-xl py-2 font-medium ${
                  activeTab === id ? "bg-brand-indigo text-white" : "text-ink-secondary"
                }`}
              >
                {label}
              </button>
            ))}
          </div>

          {activeTab === "crop" && (
            <div className="space-y-4">
              <div className="flex flex-wrap gap-2">
                {CROPS.map((c) => (
                  <button
                    key={c}
                    type="button"
                    onClick={() => setCrop(c)}
                    className={`rounded-xl border vyro-border px-3 py-1.5 text-xs font-mono ${
                      crop === c ? "bg-brand-pulse text-black font-semibold" : "bg-elevated"
                    }`}
                  >
                    {c === "free" ? "Tự do" : c}
                  </button>
                ))}
              </div>
              <div className="flex gap-2">
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() => setRotation((r) => (r + 90) % 360)}
                >
                  <RotateCw className="h-4 w-4" /> Xoay 90°
                </Button>
                <Button variant="secondary" size="sm" onClick={() => setFlipH((f) => !f)}>
                  <FlipHorizontal className="h-4 w-4" /> Lật ngang
                </Button>
                <Button variant="secondary" size="sm" onClick={() => setFlipV((f) => !f)}>
                  <FlipVertical className="h-4 w-4" /> Lật dọc
                </Button>
              </div>
            </div>
          )}

          {activeTab === "adjust" && (
            <div className="space-y-3.5 text-xs">
              <label className="block">
                <div className="flex justify-between mb-1">
                  <span>Độ sáng</span>
                  <span className="font-mono">{brightness}%</span>
                </div>
                <input
                  type="range"
                  min={40}
                  max={180}
                  value={brightness}
                  onChange={(e) => setBrightness(Number(e.target.value))}
                  className="w-full accent-brand-pulse"
                />
              </label>
              <label className="block">
                <div className="flex justify-between mb-1">
                  <span>Độ tương phản</span>
                  <span className="font-mono">{contrast}%</span>
                </div>
                <input
                  type="range"
                  min={50}
                  max={180}
                  value={contrast}
                  onChange={(e) => setContrast(Number(e.target.value))}
                  className="w-full accent-brand-pulse"
                />
              </label>
              <label className="block">
                <div className="flex justify-between mb-1">
                  <span>Độ bão hòa</span>
                  <span className="font-mono">{saturate}%</span>
                </div>
                <input
                  type="range"
                  min={0}
                  max={200}
                  value={saturate}
                  onChange={(e) => setSaturate(Number(e.target.value))}
                  className="w-full accent-brand-pulse"
                />
              </label>
              <label className="block">
                <div className="flex justify-between mb-1">
                  <span>Làm mờ (Blur)</span>
                  <span className="font-mono">{blurPx}px</span>
                </div>
                <input
                  type="range"
                  min={0}
                  max={12}
                  value={blurPx}
                  onChange={(e) => setBlurPx(Number(e.target.value))}
                  className="w-full accent-brand-pulse"
                />
              </label>
            </div>
          )}

          {activeTab === "filter" && (
            <div className="grid grid-cols-2 gap-2.5">
              {PHOTO_FILTERS.map((f) => (
                <button
                  key={f.id}
                  type="button"
                  onClick={() => setFilterId(f.id)}
                  className={`rounded-xl border vyro-border p-3 text-left text-xs ${
                    filterId === f.id
                      ? "bg-brand-indigo/25 border-brand-indigo text-white"
                      : "bg-elevated text-ink-secondary"
                  }`}
                >
                  <Sparkles className="h-4 w-4 mb-1 text-brand-pulse" />
                  {f.label}
                </button>
              ))}
            </div>
          )}

          {activeTab === "overlay" && (
            <div className="space-y-4">
              <Input
                label="Chữ trên ảnh"
                placeholder="Nhập văn bản..."
                value={overlayText}
                onChange={(e) => setOverlayText(e.target.value)}
              />
              <div className="flex items-center gap-3 text-xs">
                <span>Màu chữ:</span>
                <input
                  type="color"
                  value={textColor}
                  onChange={(e) => setTextColor(e.target.value)}
                  className="h-8 w-12 rounded bg-transparent cursor-pointer"
                />
              </div>
              <div>
                <p className="text-xs font-medium mb-2">Sticker</p>
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() => setSticker(null)}
                    className="rounded-lg border vyro-border px-2.5 py-1 text-xs"
                  >
                    Tắt
                  </button>
                  {STICKERS.map((s) => (
                    <button
                      key={s}
                      type="button"
                      onClick={() => setSticker(s)}
                      className={`rounded-lg p-1.5 text-lg ${
                        sticker === s ? "bg-brand-indigo/30" : "bg-elevated"
                      }`}
                    >
                      {s}
                    </button>
                  ))}
                </div>
              </div>
              <div>
                <p className="text-xs font-medium mb-2">Khung ảnh</p>
                <div className="flex flex-wrap gap-2">
                  {FRAMES.map((fr) => (
                    <button
                      key={fr}
                      type="button"
                      onClick={() => setFrame(fr)}
                      className={`rounded-xl border vyro-border px-3 py-1.5 text-xs ${
                        frame === fr ? "bg-brand-pulse text-black font-semibold" : "bg-elevated"
                      }`}
                    >
                      {fr}
                    </button>
                  ))}
                </div>
              </div>
            </div>
          )}
        </aside>
      </div>
    </div>
  );
}
