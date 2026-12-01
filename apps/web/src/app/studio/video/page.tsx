"use client";

import {
  ArrowLeft,
  Film,
  Layers,
  Music,
  Pause,
  Play,
  Plus,
  Save,
  Scissors,
  Trash2,
  Type,
  Volume2,
  VolumeX,
} from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { apiFetch } from "@/lib/api-client";
import {
  saveLocalDraft,
  setCreateHandoff,
  uploadStudioBlobToPipeline,
} from "@/lib/studio-drafts";

interface TimelineClip {
  clipId: string;
  name: string;
  url: string;
  file: File;
  durationMs: number;
  trimInMs: number;
  trimOutMs: number;
  speed: number;
  volume: number;
  muteOriginal: boolean;
  transition: "none" | "fade" | "slide" | "zoom";
}

interface TextOverlayItem {
  id: string;
  kind: "TEXT" | "STICKER" | "SUBTITLE";
  content: string;
  startMs: number;
  endMs: number;
  color: string;
}

interface TemplateItem {
  id: string;
  title: string;
  category: string;
  slot_count: number;
  duration_ms: number;
  template_graph_json: {
    filter_preset?: string;
    slots?: { duration_ms: number; transition?: string }[];
  };
}

export default function VideoEditorPage() {
  const router = useRouter();
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const bgmAudioRef = useRef<HTMLAudioElement | null>(null);
  const exportCanvasRef = useRef<HTMLCanvasElement | null>(null);

  const [clips, setClips] = useState<TimelineClip[]>([]);
  const [selectedIdx, setSelectedIdx] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [filterPreset, setFilterPreset] = useState("none");
  const [overlays, setOverlays] = useState<TextOverlayItem[]>([]);
  const [overlayInput, setOverlayInput] = useState("");
  const [overlayKind, setOverlayKind] = useState<"TEXT" | "STICKER" | "SUBTITLE">("TEXT");

  const [bgmUrl, setBgmUrl] = useState<string | null>(null);
  const [bgmName, setBgmName] = useState<string | null>(null);
  const [bgmVolume, setBgmVolume] = useState(0.6);

  const [templates, setTemplates] = useState<TemplateItem[]>([]);
  const [showTemplates, setShowTemplates] = useState(false);
  const [projectId, setProjectId] = useState<string | null>(null);
  const [exporting, setExporting] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  useEffect(() => {
    void apiFetch<TemplateItem[]>("/studio/templates").then((res) => {
      if (res.success && res.data) setTemplates(res.data);
    });
  }, []);

  const currentClip = clips[selectedIdx] ?? null;

  useEffect(() => {
    const v = videoRef.current;
    if (!v || !currentClip) return;
    v.src = currentClip.url;
    v.playbackRate = currentClip.speed;
    v.muted = currentClip.muteOriginal;
    v.volume = currentClip.volume;
    v.currentTime = currentClip.trimInMs / 1000;
  }, [currentClip]);

  const handleAddClips = (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(e.target.files ?? []);
    files.forEach((file) => {
      const url = URL.createObjectURL(file);
      const tempVid = document.createElement("video");
      tempVid.preload = "metadata";
      tempVid.onloadedmetadata = () => {
        const durMs = Math.max(1000, Math.round(tempVid.duration * 1000));
        setClips((prev) => [
          ...prev,
          {
            clipId: `clip_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`,
            name: file.name,
            url,
            file,
            durationMs: durMs,
            trimInMs: 0,
            trimOutMs: durMs,
            speed: 1,
            volume: 1,
            muteOriginal: false,
            transition: "none",
          },
        ]);
      };
      tempVid.src = url;
    });
  };

  const handleAddBgm = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setBgmUrl(URL.createObjectURL(file));
    setBgmName(file.name);
  };

  const togglePlay = () => {
    const v = videoRef.current;
    if (!v || !currentClip) return;
    if (v.paused) {
      v.playbackRate = currentClip.speed;
      void v.play();
      if (bgmAudioRef.current) {
        bgmAudioRef.current.volume = bgmVolume;
        void bgmAudioRef.current.play().catch(() => {});
      }
      setPlaying(true);
    } else {
      v.pause();
      bgmAudioRef.current?.pause();
      setPlaying(false);
    }
  };

  const splitCurrentClip = () => {
    if (!currentClip || !videoRef.current) return;
    const splitMs = Math.round(videoRef.current.currentTime * 1000);
    if (splitMs <= currentClip.trimInMs + 300 || splitMs >= currentClip.trimOutMs - 300) return;

    const firstHalf: TimelineClip = { ...currentClip, trimOutMs: splitMs };
    const secondHalf: TimelineClip = {
      ...currentClip,
      clipId: `${currentClip.clipId}_split`,
      trimInMs: splitMs,
    };
    setClips((prev) => [
      ...prev.slice(0, selectedIdx),
      firstHalf,
      secondHalf,
      ...prev.slice(selectedIdx + 1),
    ]);
  };

  const updateSelectedClip = (patch: Partial<TimelineClip>) => {
    setClips((prev) =>
      prev.map((c, idx) => (idx === selectedIdx ? { ...c, ...patch } : c))
    );
  };

  const buildProjectGraph = () => {
    let cursorMs = 0;
    const tracks_video = clips.map((c, idx) => {
      const effectiveDur = Math.max(
        500,
        Math.round((c.trimOutMs - c.trimInMs) / c.speed)
      );
      const node = {
        clip_id: c.clipId,
        start_ms: cursorMs,
        end_ms: cursorMs + effectiveDur,
        trim_in_ms: c.trimInMs,
        trim_out_ms: c.trimOutMs,
        speed: c.speed,
        volume: c.volume,
        mute_original: c.muteOriginal,
        transition: c.transition,
        filter_preset: filterPreset,
        z_index: idx,
      };
      cursorMs += effectiveDur;
      return node;
    });

    return {
      tracks_video,
      tracks_audio: bgmName
        ? [
            {
              clip_id: "bgm_1",
              title: bgmName,
              start_ms: 0,
              end_ms: Math.max(1000, cursorMs),
              volume: bgmVolume,
              is_detached: false,
            },
          ]
        : [],
      overlays: overlays.map((o) => ({
        overlay_id: o.id,
        kind: o.kind,
        content: o.content,
        start_ms: o.startMs,
        end_ms: o.endMs,
        color: o.color,
      })),
      filter_preset: filterPreset,
    };
  };

  const handleSaveDraft = async () => {
    const graph = buildProjectGraph();
    await saveLocalDraft({
      id: projectId || `vid_${Date.now()}`,
      kind: "VIDEO",
      title: "Video Studio",
      stateJson: graph,
      updatedAt: Date.now(),
    });
    const res = await apiFetch<{ id: string }>("/studio/projects", {
      method: "POST",
      body: JSON.stringify({
        project_type: "VIDEO",
        title: `Video Studio ${new Date().toLocaleTimeString("vi-VN")}`,
        aspect_ratio: "9:16",
        timeline_json: graph,
      }),
    });
    if (res.success && res.data) setProjectId(res.data.id);
    setStatusMsg("Đã lưu Project Graph JSON lên Server & Thiết bị.");
    setTimeout(() => setStatusMsg(null), 2500);
  };

  const applyTemplate = (tmpl: TemplateItem) => {
    if (tmpl.template_graph_json.filter_preset) {
      setFilterPreset(tmpl.template_graph_json.filter_preset);
    }
    const slots = tmpl.template_graph_json.slots ?? [];
    setClips((prev) =>
      prev.map((c, idx) => {
        const slot = slots[idx];
        if (!slot) return c;
        return {
          ...c,
          trimOutMs: Math.min(c.durationMs, c.trimInMs + slot.duration_ms),
          transition: (slot.transition as TimelineClip["transition"]) || "fade",
        };
      })
    );
    setShowTemplates(false);
    setStatusMsg(`Đã áp dụng mẫu "${tmpl.title}".`);
  };

  const handleExportClientAndPublish = async () => {
    if (clips.length === 0) return;
    setExporting(true);
    setStatusMsg("Đang kết xuất video trên trình duyệt...");

    const canvas = exportCanvasRef.current;
    const v = videoRef.current;
    if (!canvas || !v) {
      setExporting(false);
      return;
    }
    canvas.width = 720;
    canvas.height = 1280;
    const ctx = canvas.getContext("2d");
    if (!ctx) {
      setExporting(false);
      return;
    }

    const stream = canvas.captureStream(30);
    const chunks: BlobPart[] = [];
    const recorder = new MediaRecorder(stream, { mimeType: "video/webm" });
    recorder.ondataavailable = (ev) => {
      if (ev.data.size > 0) chunks.push(ev.data);
    };

    const donePromise = new Promise<Blob>((resolve) => {
      recorder.onstop = () => resolve(new Blob(chunks, { type: "video/webm" }));
    });
    recorder.start();

    for (const clip of clips) {
      v.src = clip.url;
      v.muted = true;
      v.playbackRate = clip.speed;
      v.currentTime = clip.trimInMs / 1000;
      await v.play().catch(() => {});

      const endSec = clip.trimOutMs / 1000;
      await new Promise<void>((resolve) => {
        const draw = () => {
          ctx.fillStyle = "#000";
          ctx.fillRect(0, 0, canvas.width, canvas.height);
          ctx.filter =
            filterPreset === "obsidian"
              ? "contrast(1.14) saturate(0.88)"
              : filterPreset === "warm_film"
              ? "sepia(0.2) saturate(1.2)"
              : filterPreset === "cyber"
              ? "contrast(1.2) saturate(1.3)"
              : "none";
          ctx.drawImage(v, 0, 0, canvas.width, canvas.height);
          ctx.filter = "none";

          const curMs = Math.round(v.currentTime * 1000);
          overlays.forEach((ov) => {
            if (curMs >= ov.startMs && curMs <= ov.endMs) {
              ctx.font = "bold 36px sans-serif";
              ctx.textAlign = "center";
              ctx.fillStyle = ov.color;
              ctx.fillText(ov.content, canvas.width / 2, canvas.height * 0.8);
            }
          });

          if (v.currentTime >= endSec || v.ended) {
            v.pause();
            resolve();
            return;
          }
          requestAnimationFrame(draw);
        };
        requestAnimationFrame(draw);
      });
    }

    recorder.stop();
    const outBlob = await donePromise;

    const up = await uploadStudioBlobToPipeline(outBlob, "studio_export.webm", "VIDEO", (pct, st) =>
      setStatusMsg(`${st} (${pct}%)`)
    );
    setExporting(false);
    if ("error" in up) {
      setStatusMsg(up.error);
      return;
    }
    setCreateHandoff({
      mediaId: up.mediaId,
      kind: "VIDEO",
      name: "studio_export.webm",
      previewUrl: up.previewUrl,
    });
    router.push("/create");
  };

  return (
    <div className="min-h-dvh bg-canvas text-ink-primary flex flex-col">
      <canvas ref={exportCanvasRef} className="hidden" />
      {bgmUrl && <audio ref={bgmAudioRef} src={bgmUrl} loop className="hidden" />}

      {/* Top Bar */}
      <header className="flex items-center justify-between border-b vyro-border bg-surface px-4 py-3">
        <div className="flex items-center gap-3">
          <Link href="/create" className="rounded-xl p-2 hover:bg-white/10">
            <ArrowLeft className="h-5 w-5" />
          </Link>
          <h1 className="font-display text-base font-semibold">VYRO Video Editor</h1>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="ghost" size="sm" onClick={() => setShowTemplates((s) => !s)}>
            <Layers className="h-4 w-4" /> Mẫu dựng sẵn
          </Button>
          <Button variant="secondary" size="sm" onClick={handleSaveDraft} disabled={clips.length === 0}>
            <Save className="h-4 w-4" /> Lưu nháp
          </Button>
          <Button
            size="sm"
            loading={exporting}
            disabled={clips.length === 0}
            onClick={handleExportClientAndPublish}
          >
            Xuất Video
          </Button>
        </div>
      </header>

      {statusMsg && (
        <div className="bg-brand-indigo/20 px-4 py-1.5 text-center text-xs text-brand-pulse">
          {statusMsg}
        </div>
      )}

      {/* Templates Drawer */}
      {showTemplates && (
        <div className="border-b vyro-border bg-elevated px-4 py-3 flex items-center gap-3 overflow-x-auto">
          {templates.map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={() => applyTemplate(t)}
              className="shrink-0 rounded-xl border vyro-border bg-surface px-3.5 py-2 text-left text-xs hover:border-brand-pulse"
            >
              <p className="font-semibold text-ink-primary">{t.title}</p>
              <p className="text-ink-secondary">
                {t.slot_count} clip • {(t.duration_ms / 1000).toFixed(0)}s
              </p>
            </button>
          ))}
        </div>
      )}

      {/* Preview Monitor (45%) */}
      <div className="flex-1 bg-black flex flex-col items-center justify-center p-4 min-h-[38dvh] relative">
        {clips.length === 0 ? (
          <label className="flex flex-col items-center justify-center rounded-3xl border-2 border-dashed vyro-border p-8 cursor-pointer hover:border-brand-indigo">
            <Film className="h-9 w-9 text-brand-pulse" />
            <span className="mt-3 text-sm font-medium">Thêm video clip vào Timeline</span>
            <input
              type="file"
              accept="video/mp4,video/quicktime,video/webm"
              multiple
              onChange={handleAddClips}
              className="hidden"
            />
          </label>
        ) : (
          <div className="relative flex flex-col items-center">
            <video
              ref={videoRef}
              playsInline
              className="max-h-[40dvh] rounded-2xl border vyro-border"
              style={{
                filter:
                  filterPreset === "obsidian"
                    ? "contrast(1.14) saturate(0.88)"
                    : filterPreset === "warm_film"
                    ? "sepia(0.2) saturate(1.2)"
                    : filterPreset === "cyber"
                    ? "contrast(1.2) saturate(1.3)"
                    : "none",
              }}
            />
            <div className="mt-2 flex items-center gap-3">
              <Button size="sm" variant="secondary" onClick={togglePlay}>
                {playing ? <Pause className="h-4 w-4" /> : <Play className="h-4 w-4" />}
                {playing ? "Tạm dừng" : "Phát thử"}
              </Button>
              <label className="cursor-pointer inline-flex items-center gap-1.5 rounded-xl border vyro-border bg-surface px-3 py-1.5 text-xs">
                <Plus className="h-3.5 w-3.5" /> Thêm clip
                <input
                  type="file"
                  accept="video/mp4,video/quicktime,video/webm"
                  multiple
                  onChange={handleAddClips}
                  className="hidden"
                />
              </label>
            </div>
          </div>
        )}
      </div>

      {/* Multi-Track Timeline */}
      <section className="border-t vyro-border bg-surface p-4 space-y-3">
        <div className="flex items-center gap-2 overflow-x-auto pb-1">
          <span className="font-mono text-[11px] text-ink-secondary w-16 shrink-0">VIDEO</span>
          {clips.map((c, idx) => (
            <button
              key={c.clipId}
              type="button"
              onClick={() => setSelectedIdx(idx)}
              className={`shrink-0 rounded-xl border px-3 py-2 text-left text-xs ${
                selectedIdx === idx
                  ? "border-brand-pulse bg-brand-indigo/25"
                  : "vyro-border bg-elevated"
              }`}
            >
              <p className="font-medium truncate max-w-[120px]">{c.name}</p>
              <p className="font-mono text-[10px] text-ink-secondary">
                {((c.trimOutMs - c.trimInMs) / 1000 / c.speed).toFixed(1)}s • {c.speed}x
              </p>
            </button>
          ))}
        </div>

        <div className="flex items-center gap-2 overflow-x-auto">
          <span className="font-mono text-[11px] text-ink-secondary w-16 shrink-0">AUDIO</span>
          <label className="cursor-pointer inline-flex items-center gap-1.5 rounded-xl border vyro-border bg-elevated px-3 py-1.5 text-xs">
            <Music className="h-3.5 w-3.5 text-brand-pulse" />
            {bgmName ? `Nhạc nền: ${bgmName}` : "Thêm nhạc nền"}
            <input type="file" accept="audio/*" onChange={handleAddBgm} className="hidden" />
          </label>
          {bgmName && (
            <input
              type="range"
              min={0}
              max={1}
              step={0.05}
              value={bgmVolume}
              onChange={(e) => setBgmVolume(Number(e.target.value))}
              aria-label="Âm lượng nhạc nền"
              className="w-24 accent-brand-pulse"
            />
          )}
        </div>

        {/* Clip Properties & Overlays Controls */}
        {currentClip && (
          <div className="grid gap-4 md:grid-cols-3 border-t vyro-border pt-3 text-xs">
            <div className="space-y-2">
              <p className="font-semibold">Cắt &amp; Tốc độ Clip #{selectedIdx + 1}</p>
              <div className="flex flex-wrap gap-2">
                <Button size="sm" variant="secondary" onClick={splitCurrentClip}>
                  <Scissors className="h-3.5 w-3.5" /> Tách đôi
                </Button>
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={() =>
                    updateSelectedClip({ muteOriginal: !currentClip.muteOriginal })
                  }
                >
                  {currentClip.muteOriginal ? (
                    <VolumeX className="h-3.5 w-3.5" />
                  ) : (
                    <Volume2 className="h-3.5 w-3.5" />
                  )}
                  {currentClip.muteOriginal ? "Đã tách tiếng" : "Tắt âm gốc"}
                </Button>
                <Button
                  size="sm"
                  variant="danger"
                  onClick={() => {
                    setClips((prev) => prev.filter((_, i) => i !== selectedIdx));
                    setSelectedIdx(0);
                  }}
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </Button>
              </div>
              <div className="flex items-center gap-2">
                <span>Tốc độ:</span>
                {[0.5, 1, 1.5, 2].map((sp) => (
                  <button
                    key={sp}
                    type="button"
                    onClick={() => updateSelectedClip({ speed: sp })}
                    className={`rounded-lg px-2 py-1 font-mono ${
                      currentClip.speed === sp ? "bg-brand-pulse text-black" : "bg-elevated"
                    }`}
                  >
                    {sp}x
                  </button>
                ))}
              </div>
            </div>

            <div className="space-y-2">
              <p className="font-semibold">Bộ lọc &amp; Chuyển cảnh</p>
              <div className="flex flex-wrap gap-1.5">
                {["none", "obsidian", "warm_film", "cyber"].map((fl) => (
                  <button
                    key={fl}
                    type="button"
                    onClick={() => setFilterPreset(fl)}
                    className={`rounded-lg px-2.5 py-1 ${
                      filterPreset === fl ? "bg-brand-indigo text-white" : "bg-elevated"
                    }`}
                  >
                    {fl}
                  </button>
                ))}
              </div>
              <div className="flex items-center gap-2">
                <span>Transition:</span>
                {(["none", "fade", "slide", "zoom"] as const).map((tr) => (
                  <button
                    key={tr}
                    type="button"
                    onClick={() => updateSelectedClip({ transition: tr })}
                    className={`rounded-lg px-2 py-1 ${
                      currentClip.transition === tr ? "bg-brand-pulse text-black" : "bg-elevated"
                    }`}
                  >
                    {tr}
                  </button>
                ))}
              </div>
            </div>

            <div className="space-y-2">
              <p className="font-semibold flex items-center gap-1.5">
                <Type className="h-3.5 w-3.5" /> Văn bản / Sticker / Phụ đề
              </p>
              <div className="flex gap-1.5">
                <select
                  value={overlayKind}
                  onChange={(e) => setOverlayKind(e.target.value as TextOverlayItem["kind"])}
                  className="rounded-lg border vyro-border bg-elevated px-2 text-xs"
                >
                  <option value="TEXT">Chữ</option>
                  <option value="SUBTITLE">Phụ đề</option>
                  <option value="STICKER">Sticker</option>
                </select>
                <div className="flex-1">
                  <Input
                    placeholder="Nội dung hiển thị..."
                    value={overlayInput}
                    onChange={(e) => setOverlayInput(e.target.value)}
                  />
                </div>
                <Button
                  size="sm"
                  onClick={() => {
                    if (!overlayInput.trim()) return;
                    setOverlays((prev) => [
                      ...prev,
                      {
                        id: `ov_${Date.now()}`,
                        kind: overlayKind,
                        content: overlayInput.trim(),
                        startMs: 0,
                        endMs: 3000,
                        color: "#FFFFFF",
                      },
                    ]);
                    setOverlayInput("");
                  }}
                >
                  Thêm
                </Button>
              </div>
            </div>
          </div>
        )}
      </section>
    </div>
  );
}
