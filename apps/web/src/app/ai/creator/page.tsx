"use client";

import {
  Calendar,
  Check,
  Clapperboard,
  Copy,
  FileEdit,
  Hash,
  Lightbulb,
  MessageSquareText,
  RefreshCw,
  Send,
  Sparkles,
  Video,
} from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { AppShell } from "@/components/shell/AppShell";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import {
  type AIModelSpec,
  type CreatorCalendarResult,
  type CreatorCaptionsResult,
  type CreatorHashtagsResult,
  type CreatorIdeasResult,
  type CreatorRewriteResult,
  type CreatorScriptResult,
  type CreatorToolEnvelope,
  type CreatorVideoPlanResult,
  type SavedContentCalendar,
  fetchAIModels,
  setCreatorTextHandoff,
} from "@/lib/ai-api";
import { apiFetch } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-store";
import { cn } from "@/lib/utils";

type CreatorTab =
  | "ideas"
  | "scripts"
  | "captions"
  | "hashtags"
  | "calendar"
  | "video_plan"
  | "rewrite";

const TABS: { id: CreatorTab; label: string; icon: typeof Lightbulb }[] = [
  { id: "ideas", label: "Ý tưởng Video", icon: Lightbulb },
  { id: "scripts", label: "Kịch bản", icon: Video },
  { id: "captions", label: "Caption", icon: MessageSquareText },
  { id: "hashtags", label: "Hashtags", icon: Hash },
  { id: "calendar", label: "Lịch Nội dung", icon: Calendar },
  { id: "video_plan", label: "Kế hoạch Dựng", icon: Clapperboard },
  { id: "rewrite", label: "Viết lại", icon: FileEdit },
];

export default function AICreatorStudioPage() {
  const router = useRouter();
  const { user, loading: authLoading } = useAuth();

  const [tab, setTab] = useState<CreatorTab>("ideas");
  const [models, setModels] = useState<AIModelSpec[]>([]);
  const [selectedModel, setSelectedModel] = useState("vyro-assistant-v1");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  // Inputs
  const [ideaTopic, setIdeaTopic] = useState("Review góc làm việc tối giản");
  const [ideaPlatform, setIdeaPlatform] = useState("tiktok");
  const [ideaCount, setIdeaCount] = useState(5);

  const [scriptTopic, setScriptTopic] = useState("3 mẹo quay B-roll đẹp bằng điện thoại");
  const [scriptIndustry, setScriptIndustry] = useState("Công nghệ & Quay dựng");
  const [scriptAudience, setScriptAudience] = useState("Creator mới bắt đầu");
  const [scriptDuration, setScriptDuration] = useState(45);
  const [scriptStyle, setScriptStyle] = useState("Năng động");
  const [scriptGoal, setScriptGoal] = useState("Tăng lượt lưu & chia sẻ");

  const [capTopic, setCapTopic] = useState("Một buổi chiều ghi hình ngoại cảnh tại Đà Lạt");
  const [capType, setCapType] = useState("storytelling");
  const [capTone, setCapTone] = useState("friendly");

  const [tagTopic, setTagTopic] = useState("Nhiếp ảnh & Chỉnh màu");
  const [tagIndustry, setTagIndustry] = useState("Creative Media");
  const [tagAudience, setTagAudience] = useState("Người yêu quay phim");
  const [tagPlatform, setTagPlatform] = useState("tiktok");

  const [calTopic, setCalTopic] = useState("Xây kênh chia sẻ kỹ năng dựng video");
  const [calPlatform, setCalPlatform] = useState("tiktok");
  const [calDays, setCalDays] = useState<7 | 14 | 30>(7);
  const [savedCalendars, setSavedCalendars] = useState<SavedContentCalendar[]>([]);

  const [planConcept, setPlanConcept] = useState("Unboxing và test mic thu âm ngoài trời");
  const [planDuration, setPlanDuration] = useState(30);

  const [rwContent, setRwContent] = useState(
    "Hôm nay mình chia sẻ nhanh cách chỉnh ánh sáng phòng quay nhỏ chỉ với một đèn softbox."
  );
  const [rwMode, setRwMode] = useState("rewrite");
  const [rwTone, setRwTone] = useState("Chuyên nghiệp");
  const [rwLang, setRwLang] = useState("en");

  // Outputs
  const [ideasRes, setIdeasRes] = useState<CreatorToolEnvelope<CreatorIdeasResult> | null>(null);
  const [scriptRes, setScriptRes] = useState<CreatorToolEnvelope<CreatorScriptResult> | null>(null);
  const [capRes, setCapRes] = useState<CreatorToolEnvelope<CreatorCaptionsResult> | null>(null);
  const [tagRes, setTagRes] = useState<CreatorToolEnvelope<CreatorHashtagsResult> | null>(null);
  const [calRes, setCalRes] = useState<CreatorToolEnvelope<CreatorCalendarResult> | null>(null);
  const [planRes, setPlanRes] = useState<CreatorToolEnvelope<CreatorVideoPlanResult> | null>(null);
  const [rwRes, setRwRes] = useState<CreatorToolEnvelope<CreatorRewriteResult> | null>(null);

  const loadSavedCalendars = useCallback(async () => {
    const res = await apiFetch<SavedContentCalendar[]>("/ai/creator/calendars");
    if (res.success && res.data) setSavedCalendars(res.data);
  }, []);

  useEffect(() => {
    if (!user) return;
    void fetchAIModels().then((res) => {
      if (res.success && res.data) {
        setModels(res.data.models);
        setSelectedModel(res.data.default_model);
      }
    });
    void loadSavedCalendars();
  }, [loadSavedCalendars, user]);

  const copyText = (key: string, text: string) => {
    void navigator.clipboard?.writeText(text);
    setCopiedKey(key);
    setTimeout(() => setCopiedKey(null), 1500);
  };

  const runGenerate = async () => {
    setError(null);
    setLoading(true);
    try {
      if (tab === "ideas") {
        const res = await apiFetch<CreatorToolEnvelope<CreatorIdeasResult>>("/ai/creator/ideas", {
          method: "POST",
          body: JSON.stringify({
            topic: ideaTopic,
            platform: ideaPlatform,
            count: ideaCount,
            model: selectedModel,
          }),
        });
        if (!res.success || !res.data) setError(res.error?.message || "Lỗi tạo ý tưởng.");
        else setIdeasRes(res.data);
      } else if (tab === "scripts") {
        const res = await apiFetch<CreatorToolEnvelope<CreatorScriptResult>>(
          "/ai/creator/scripts",
          {
            method: "POST",
            body: JSON.stringify({
              topic: scriptTopic,
              industry: scriptIndustry,
              audience: scriptAudience,
              duration_sec: scriptDuration,
              style: scriptStyle,
              goal: scriptGoal,
              language: "vi",
              model: selectedModel,
            }),
          }
        );
        if (!res.success || !res.data) setError(res.error?.message || "Lỗi viết kịch bản.");
        else setScriptRes(res.data);
      } else if (tab === "captions") {
        const res = await apiFetch<CreatorToolEnvelope<CreatorCaptionsResult>>(
          "/ai/creator/captions",
          {
            method: "POST",
            body: JSON.stringify({
              topic: capTopic,
              caption_type: capType,
              tone: capTone,
              model: selectedModel,
            }),
          }
        );
        if (!res.success || !res.data) setError(res.error?.message || "Lỗi viết caption.");
        else setCapRes(res.data);
      } else if (tab === "hashtags") {
        const res = await apiFetch<CreatorToolEnvelope<CreatorHashtagsResult>>(
          "/ai/creator/hashtags",
          {
            method: "POST",
            body: JSON.stringify({
              topic: tagTopic,
              industry: tagIndustry,
              audience: tagAudience,
              platform: tagPlatform,
              model: selectedModel,
            }),
          }
        );
        if (!res.success || !res.data) setError(res.error?.message || "Lỗi tạo hashtag.");
        else setTagRes(res.data);
      } else if (tab === "calendar") {
        const res = await apiFetch<CreatorToolEnvelope<CreatorCalendarResult>>(
          "/ai/creator/calendar",
          {
            method: "POST",
            body: JSON.stringify({
              topic: calTopic,
              platform: calPlatform,
              days: calDays,
              save_to_db: true,
              model: selectedModel,
            }),
          }
        );
        if (!res.success || !res.data) setError(res.error?.message || "Lỗi lập lịch nội dung.");
        else {
          setCalRes(res.data);
          void loadSavedCalendars();
        }
      } else if (tab === "video_plan") {
        const res = await apiFetch<CreatorToolEnvelope<CreatorVideoPlanResult>>(
          "/ai/creator/video-plan",
          {
            method: "POST",
            body: JSON.stringify({
              concept: planConcept,
              duration_sec: planDuration,
              model: selectedModel,
            }),
          }
        );
        if (!res.success || !res.data) setError(res.error?.message || "Lỗi lập kế hoạch video.");
        else setPlanRes(res.data);
      } else if (tab === "rewrite") {
        const res = await apiFetch<CreatorToolEnvelope<CreatorRewriteResult>>(
          "/ai/creator/rewrite",
          {
            method: "POST",
            body: JSON.stringify({
              content: rwContent,
              mode: rwMode,
              target_tone: rwTone,
              target_language: rwLang,
              model: selectedModel,
            }),
          }
        );
        if (!res.success || !res.data) setError(res.error?.message || "Lỗi viết lại nội dung.");
        else setRwRes(res.data);
      }
    } finally {
      setLoading(false);
    }
  };

  const handoffToCreatePost = (captionText: string, hashtags?: string[]) => {
    setCreatorTextHandoff({
      caption: captionText,
      hashtags,
    });
    router.push("/create");
  };

  const handoffToVideoEditor = (plan: CreatorVideoPlanResult) => {
    setCreatorTextHandoff({
      caption: plan.concept,
      subtitles: plan.editor_ready_overlays.map((o) => ({
        content: o.content,
        start_ms: o.start_ms,
        end_ms: o.end_ms,
      })),
    });
    router.push("/studio/video-editor");
  };

  return (
    <AppShell activeNav="ai" rightPanel={null}>
      <div className="mx-auto max-w-6xl space-y-5 p-4 md:p-6">
        <header className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border vyro-border bg-surface px-4 py-3">
          <div className="space-y-0.5">
            <h1 className="font-display text-lg font-bold flex items-center gap-2">
              <Sparkles className="h-5 w-5 text-brand-pulse" />
              VYRO AI Creator Assistant
            </h1>
            <p className="text-xs text-ink-secondary">
              7 công cụ sáng tạo chuyên biệt — đồng bộ trực tiếp sang Đăng bài &amp; Video Editor
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            <Link
              href="/ai"
              className="rounded-xl border vyro-border bg-elevated px-3 py-1.5 text-xs font-medium hover:border-brand-indigo"
            >
              AI Chatbot
            </Link>
            <Link
              href="/ai/creator"
              className="rounded-xl bg-brand-indigo px-3 py-1.5 text-xs font-medium text-white"
            >
              Creator Studio (7 Công cụ)
            </Link>
            <Link
              href="/ai/agents"
              className="rounded-xl border vyro-border bg-elevated px-3 py-1.5 text-xs font-medium hover:border-brand-pulse"
            >
              AI Agent Center
            </Link>
            <Link
              href="/ai/studio"
              className="rounded-xl border vyro-border bg-elevated px-3 py-1.5 text-xs font-medium hover:border-brand-pulse"
            >
              AI Agents (HITL)
            </Link>
          </div>
        </header>

        {authLoading ? (
          <div className="rounded-2xl border vyro-border bg-surface p-8 text-center text-sm text-ink-secondary">
            Đang tải Creator Assistant...
          </div>
        ) : !user ? (
          <div className="rounded-2xl border vyro-border bg-surface p-8 text-center space-y-3">
            <p className="text-sm text-ink-secondary">
              Vui lòng đăng nhập để sử dụng VYRO AI Creator Assistant.
            </p>
            <Link href="/login">
              <Button>Đăng nhập</Button>
            </Link>
          </div>
        ) : (
          <>
            {/* Tabs Bar */}
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap gap-1.5">
                {TABS.map((t) => {
                  const Icon = t.icon;
                  const active = tab === t.id;
                  return (
                    <button
                      key={t.id}
                      type="button"
                      onClick={() => {
                        setError(null);
                        setTab(t.id);
                      }}
                      className={cn(
                        "inline-flex items-center gap-1.5 rounded-xl border px-3 py-2 text-xs font-medium transition-colors",
                        active
                          ? "border-brand-pulse bg-brand-indigo/15 text-ink-primary"
                          : "vyro-border bg-surface text-ink-secondary hover:text-ink-primary"
                      )}
                    >
                      <Icon className="h-3.5 w-3.5 text-brand-pulse" />
                      {t.label}
                    </button>
                  );
                })}
              </div>

              <select
                aria-label="Chọn AI Model"
                value={selectedModel}
                onChange={(e) => setSelectedModel(e.target.value)}
                className="rounded-xl border vyro-border bg-surface px-2.5 py-1.5 text-xs outline-none"
              >
                {models.length === 0 ? (
                  <option value="vyro-assistant-v1">VYRO Built-in Assistant</option>
                ) : (
                  models.map((m) => (
                    <option key={m.id} value={m.id} disabled={!m.available}>
                      {m.display_name} {!m.available ? "(Cần API Key)" : ""}
                    </option>
                  ))
                )}
              </select>
            </div>

            {error && (
              <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-3.5 py-2.5 text-xs text-rose-200">
                {error}
              </div>
            )}

            <div className="grid gap-5 lg:grid-cols-[360px_1fr]">
              {/* Left Input Form */}
              <section className="h-fit rounded-2xl border vyro-border bg-surface p-4 space-y-3 text-xs">
                {tab === "ideas" && (
                  <>
                    <label className="block space-y-1">
                      <span className="font-semibold">Chủ đề nội dung</span>
                      <input
                        value={ideaTopic}
                        onChange={(e) => setIdeaTopic(e.target.value)}
                        className="w-full rounded-xl border vyro-border bg-elevated px-3 py-2 outline-none"
                      />
                    </label>
                    <div className="grid grid-cols-2 gap-2">
                      <label className="block space-y-1">
                        <span>Nền tảng</span>
                        <select
                          value={ideaPlatform}
                          onChange={(e) => setIdeaPlatform(e.target.value)}
                          className="w-full rounded-xl border vyro-border bg-elevated px-2.5 py-2 outline-none"
                        >
                          <option value="tiktok">TikTok</option>
                          <option value="instagram_reels">Instagram Reels</option>
                          <option value="youtube_shorts">YouTube Shorts</option>
                          <option value="facebook_reels">Facebook Reels</option>
                        </select>
                      </label>
                      <label className="block space-y-1">
                        <span>Số lượng ý tưởng</span>
                        <input
                          type="number"
                          min={1}
                          max={10}
                          value={ideaCount}
                          onChange={(e) => setIdeaCount(Number(e.target.value))}
                          className="w-full rounded-xl border vyro-border bg-elevated px-3 py-2 outline-none"
                        />
                      </label>
                    </div>
                  </>
                )}

                {tab === "scripts" && (
                  <>
                    <label className="block space-y-1">
                      <span className="font-semibold">Chủ đề video</span>
                      <input
                        value={scriptTopic}
                        onChange={(e) => setScriptTopic(e.target.value)}
                        className="w-full rounded-xl border vyro-border bg-elevated px-3 py-2 outline-none"
                      />
                    </label>
                    <div className="grid grid-cols-2 gap-2">
                      <label className="block space-y-1">
                        <span>Lĩnh vực</span>
                        <input
                          value={scriptIndustry}
                          onChange={(e) => setScriptIndustry(e.target.value)}
                          className="w-full rounded-xl border vyro-border bg-elevated px-2.5 py-2 outline-none"
                        />
                      </label>
                      <label className="block space-y-1">
                        <span>Thời lượng (giây)</span>
                        <input
                          type="number"
                          min={15}
                          max={180}
                          value={scriptDuration}
                          onChange={(e) => setScriptDuration(Number(e.target.value))}
                          className="w-full rounded-xl border vyro-border bg-elevated px-2.5 py-2 outline-none"
                        />
                      </label>
                    </div>
                    <label className="block space-y-1">
                      <span>Khán giả mục tiêu</span>
                      <input
                        value={scriptAudience}
                        onChange={(e) => setScriptAudience(e.target.value)}
                        className="w-full rounded-xl border vyro-border bg-elevated px-3 py-2 outline-none"
                      />
                    </label>
                    <div className="grid grid-cols-2 gap-2">
                      <label className="block space-y-1">
                        <span>Phong cách</span>
                        <input
                          value={scriptStyle}
                          onChange={(e) => setScriptStyle(e.target.value)}
                          className="w-full rounded-xl border vyro-border bg-elevated px-2.5 py-2 outline-none"
                        />
                      </label>
                      <label className="block space-y-1">
                        <span>Mục tiêu</span>
                        <input
                          value={scriptGoal}
                          onChange={(e) => setScriptGoal(e.target.value)}
                          className="w-full rounded-xl border vyro-border bg-elevated px-2.5 py-2 outline-none"
                        />
                      </label>
                    </div>
                  </>
                )}

                {tab === "captions" && (
                  <>
                    <label className="block space-y-1">
                      <span className="font-semibold">Nội dung / Bối cảnh bài viết</span>
                      <textarea
                        rows={3}
                        value={capTopic}
                        onChange={(e) => setCapTopic(e.target.value)}
                        className="w-full rounded-xl border vyro-border bg-elevated p-2.5 outline-none"
                      />
                    </label>
                    <div className="grid grid-cols-2 gap-2">
                      <label className="block space-y-1">
                        <span>Thể loại</span>
                        <select
                          value={capType}
                          onChange={(e) => setCapType(e.target.value)}
                          className="w-full rounded-xl border vyro-border bg-elevated px-2.5 py-2 outline-none"
                        >
                          <option value="short">Ngắn gọn</option>
                          <option value="long">Chi tiết</option>
                          <option value="storytelling">Storytelling</option>
                          <option value="promotional">Quảng bá</option>
                          <option value="educational">Chia sẻ kiến thức</option>
                          <option value="funny">Hài hước</option>
                          <option value="emotional">Cảm xúc</option>
                        </select>
                      </label>
                      <label className="block space-y-1">
                        <span>Giọng điệu</span>
                        <select
                          value={capTone}
                          onChange={(e) => setCapTone(e.target.value)}
                          className="w-full rounded-xl border vyro-border bg-elevated px-2.5 py-2 outline-none"
                        >
                          <option value="friendly">Thân thiện</option>
                          <option value="professional">Chuyên nghiệp</option>
                          <option value="funny">Vui vẻ</option>
                          <option value="inspirational">Truyền cảm hứng</option>
                          <option value="minimal">Tối giản</option>
                          <option value="persuasive">Thuyết phục</option>
                        </select>
                      </label>
                    </div>
                  </>
                )}

                {tab === "hashtags" && (
                  <>
                    <label className="block space-y-1">
                      <span className="font-semibold">Chủ đề chính</span>
                      <input
                        value={tagTopic}
                        onChange={(e) => setTagTopic(e.target.value)}
                        className="w-full rounded-xl border vyro-border bg-elevated px-3 py-2 outline-none"
                      />
                    </label>
                    <label className="block space-y-1">
                      <span>Ngành nghề / Lĩnh vực</span>
                      <input
                        value={tagIndustry}
                        onChange={(e) => setTagIndustry(e.target.value)}
                        className="w-full rounded-xl border vyro-border bg-elevated px-3 py-2 outline-none"
                      />
                    </label>
                    <div className="grid grid-cols-2 gap-2">
                      <label className="block space-y-1">
                        <span>Đối tượng</span>
                        <input
                          value={tagAudience}
                          onChange={(e) => setTagAudience(e.target.value)}
                          className="w-full rounded-xl border vyro-border bg-elevated px-2.5 py-2 outline-none"
                        />
                      </label>
                      <label className="block space-y-1">
                        <span>Nền tảng</span>
                        <select
                          value={tagPlatform}
                          onChange={(e) => setTagPlatform(e.target.value)}
                          className="w-full rounded-xl border vyro-border bg-elevated px-2.5 py-2 outline-none"
                        >
                          <option value="tiktok">TikTok</option>
                          <option value="instagram_reels">Instagram Reels</option>
                          <option value="youtube_shorts">YouTube Shorts</option>
                        </select>
                      </label>
                    </div>
                  </>
                )}

                {tab === "calendar" && (
                  <>
                    <label className="block space-y-1">
                      <span className="font-semibold">Định hướng kênh / Chủ đề</span>
                      <input
                        value={calTopic}
                        onChange={(e) => setCalTopic(e.target.value)}
                        className="w-full rounded-xl border vyro-border bg-elevated px-3 py-2 outline-none"
                      />
                    </label>
                    <div className="grid grid-cols-2 gap-2">
                      <label className="block space-y-1">
                        <span>Nền tảng</span>
                        <select
                          value={calPlatform}
                          onChange={(e) => setCalPlatform(e.target.value)}
                          className="w-full rounded-xl border vyro-border bg-elevated px-2.5 py-2 outline-none"
                        >
                          <option value="tiktok">TikTok</option>
                          <option value="instagram_reels">Instagram Reels</option>
                          <option value="youtube_shorts">YouTube Shorts</option>
                        </select>
                      </label>
                      <label className="block space-y-1">
                        <span>Số ngày</span>
                        <select
                          value={calDays}
                          onChange={(e) => setCalDays(Number(e.target.value) as 7 | 14 | 30)}
                          className="w-full rounded-xl border vyro-border bg-elevated px-2.5 py-2 outline-none"
                        >
                          <option value={7}>7 ngày</option>
                          <option value={14}>14 ngày</option>
                          <option value={30}>30 ngày</option>
                        </select>
                      </label>
                    </div>
                  </>
                )}

                {tab === "video_plan" && (
                  <>
                    <label className="block space-y-1">
                      <span className="font-semibold">Ý tưởng / Concept dựng video</span>
                      <textarea
                        rows={4}
                        value={planConcept}
                        onChange={(e) => setPlanConcept(e.target.value)}
                        className="w-full rounded-xl border vyro-border bg-elevated p-2.5 outline-none"
                      />
                    </label>
                    <label className="block space-y-1">
                      <span>Thời lượng dự kiến (giây)</span>
                      <input
                        type="number"
                        min={10}
                        max={180}
                        value={planDuration}
                        onChange={(e) => setPlanDuration(Number(e.target.value))}
                        className="w-full rounded-xl border vyro-border bg-elevated px-3 py-2 outline-none"
                      />
                    </label>
                  </>
                )}

                {tab === "rewrite" && (
                  <>
                    <label className="block space-y-1">
                      <span className="font-semibold">Đoạn văn bản gốc</span>
                      <textarea
                        rows={4}
                        value={rwContent}
                        onChange={(e) => setRwContent(e.target.value)}
                        className="w-full rounded-xl border vyro-border bg-elevated p-2.5 outline-none"
                      />
                    </label>
                    <label className="block space-y-1">
                      <span>Chế độ xử lý</span>
                      <select
                        value={rwMode}
                        onChange={(e) => setRwMode(e.target.value)}
                        className="w-full rounded-xl border vyro-border bg-elevated px-2.5 py-2 outline-none"
                      >
                        <option value="rewrite">Viết lại mượt mà</option>
                        <option value="shorten">Rút gọn súc tích</option>
                        <option value="expand">Mở rộng chi tiết</option>
                        <option value="tone">Đổi giọng điệu</option>
                        <option value="translate">Dịch ngôn ngữ</option>
                        <option value="grammar">Sửa lỗi chính tả / ngữ pháp</option>
                        <option value="optimize_title">Tối ưu tiêu đề / Hook</option>
                        <option value="variants">Tạo nhiều phiên bản</option>
                      </select>
                    </label>
                    <div className="grid grid-cols-2 gap-2">
                      <label className="block space-y-1">
                        <span>Giọng điệu đích</span>
                        <input
                          value={rwTone}
                          onChange={(e) => setRwTone(e.target.value)}
                          className="w-full rounded-xl border vyro-border bg-elevated px-2.5 py-2 outline-none"
                        />
                      </label>
                      <label className="block space-y-1">
                        <span>Ngôn ngữ (nếu dịch)</span>
                        <input
                          value={rwLang}
                          onChange={(e) => setRwLang(e.target.value)}
                          className="w-full rounded-xl border vyro-border bg-elevated px-2.5 py-2 outline-none"
                        />
                      </label>
                    </div>
                  </>
                )}

                <Button
                  className="w-full"
                  loading={loading}
                  onClick={() => void runGenerate()}
                >
                  <RefreshCw className="h-3.5 w-3.5" />
                  Tạo nội dung bằng AI
                </Button>
              </section>

              {/* Right Result Panel */}
              <section className="rounded-2xl border vyro-border bg-surface p-4 sm:p-5 space-y-4">
                {tab === "ideas" &&
                  (ideasRes ? (
                    <div className="space-y-3">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <p className="text-xs text-ink-secondary">{ideasRes.result.disclaimer}</p>
                        <Badge variant="cyan">
                          {ideasRes.provider}/{ideasRes.model}
                        </Badge>
                      </div>
                      <div className="grid gap-3">
                        {ideasRes.result.ideas.map((idea) => (
                          <div
                            key={idea.index}
                            className="rounded-2xl border vyro-border bg-elevated p-3.5 space-y-1.5 text-xs"
                          >
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <h3 className="font-display text-sm font-semibold text-ink-primary">
                                #{idea.index} {idea.title}
                              </h3>
                              <Badge>{idea.duration_sec}s</Badge>
                            </div>
                            <p className="text-brand-pulse font-medium">{idea.hook}</p>
                            <p className="text-ink-secondary">
                              <strong>Góc tiếp cận:</strong> {idea.angle} •{" "}
                              <strong>Khán giả:</strong> {idea.audience}
                            </p>
                            <p className="text-ink-secondary">
                              <strong>Cách quay:</strong> {idea.execution}
                            </p>
                            <div className="flex flex-wrap gap-2 pt-1">
                              <Button
                                size="sm"
                                variant="secondary"
                                onClick={() =>
                                  copyText(`idea-${idea.index}`, `${idea.title}\n${idea.hook}`)
                                }
                              >
                                {copiedKey === `idea-${idea.index}` ? (
                                  <Check className="h-3 w-3" />
                                ) : (
                                  <Copy className="h-3 w-3" />
                                )}
                                Chép
                              </Button>
                              <Button
                                size="sm"
                                onClick={() => {
                                  setScriptTopic(idea.title);
                                  setScriptDuration(idea.duration_sec);
                                  setTab("scripts");
                                }}
                              >
                                Viết kịch bản từ ý tưởng này
                              </Button>
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  ) : (
                    <EmptyPlaceholder label="Nhập chủ đề và bấm Tạo nội dung để nhận danh sách ý tưởng video." />
                  ))}

                {tab === "scripts" &&
                  (scriptRes ? (
                    <div className="space-y-3 text-xs">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <h3 className="font-display text-base font-bold">
                          {scriptRes.result.topic}
                        </h3>
                        <div className="flex flex-wrap gap-1.5">
                          <Button
                            size="sm"
                            variant="secondary"
                            onClick={() =>
                              copyText(
                                "script",
                                `${scriptRes.result.hook}\n\n${scriptRes.result.voice_over}\n\nCTA: ${scriptRes.result.cta}`
                              )
                            }
                          >
                            <Copy className="h-3 w-3" /> Chép kịch bản
                          </Button>
                          <Button
                            size="sm"
                            onClick={() => handoffToCreatePost(scriptRes.result.caption)}
                          >
                            <Send className="h-3 w-3" /> Đăng bài (/create)
                          </Button>
                        </div>
                      </div>
                      <div className="rounded-xl border vyro-border bg-elevated p-3 space-y-1">
                        <p className="font-semibold text-brand-pulse">{scriptRes.result.hook}</p>
                        <p className="text-ink-secondary">{scriptRes.result.opening}</p>
                        <p>{scriptRes.result.main_content}</p>
                      </div>
                      <div className="space-y-2">
                        {scriptRes.result.scenes.map((sc) => (
                          <div
                            key={sc.scene}
                            className="rounded-xl border vyro-border bg-elevated/70 p-3 grid sm:grid-cols-3 gap-2"
                          >
                            <div>
                              <span className="font-semibold">
                                Cảnh {sc.scene} ({sc.duration_sec}s)
                              </span>
                              <p className="text-ink-secondary">{sc.visual}</p>
                            </div>
                            <div>
                              <span className="font-semibold">Lời thoại</span>
                              <p>{sc.voice_over}</p>
                            </div>
                            <div>
                              <span className="font-semibold">Chữ màn hình</span>
                              <p className="text-brand-pulse">{sc.on_screen_text}</p>
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  ) : (
                    <EmptyPlaceholder label="Cấu hình thông số video và bấm Tạo nội dung để sinh kịch bản theo phân cảnh." />
                  ))}

                {tab === "captions" &&
                  (capRes ? (
                    <div className="space-y-2.5 text-xs">
                      {Object.entries(capRes.result.variants).map(([variantName, text]) => (
                        <div
                          key={variantName}
                          className="rounded-xl border vyro-border bg-elevated p-3 space-y-2"
                        >
                          <div className="flex items-center justify-between">
                            <Badge variant="cyan">{variantName}</Badge>
                            <div className="flex gap-1.5">
                              <Button
                                size="sm"
                                variant="secondary"
                                onClick={() => copyText(`cap-${variantName}`, text)}
                              >
                                {copiedKey === `cap-${variantName}` ? (
                                  <Check className="h-3 w-3" />
                                ) : (
                                  <Copy className="h-3 w-3" />
                                )}
                                Chép
                              </Button>
                              <Button size="sm" onClick={() => handoffToCreatePost(text)}>
                                Đưa vào /create
                              </Button>
                            </div>
                          </div>
                          <p className="text-sm leading-relaxed">{text}</p>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <EmptyPlaceholder label="Chọn thể loại và giọng điệu để sinh nhiều phương án caption." />
                  ))}

                {tab === "hashtags" &&
                  (tagRes ? (
                    <div className="space-y-3 text-xs">
                      <p className="text-ink-secondary">{tagRes.result.disclaimer}</p>
                      <div className="grid gap-3 sm:grid-cols-2">
                        {Object.entries(tagRes.result.groups).map(([grp, tags]) => (
                          <div key={grp} className="rounded-xl border vyro-border bg-elevated p-3">
                            <p className="mb-2 font-semibold uppercase text-brand-pulse">{grp}</p>
                            <div className="flex flex-wrap gap-1.5">
                              {tags.map((tag) => (
                                <Badge key={tag}>{tag}</Badge>
                              ))}
                            </div>
                          </div>
                        ))}
                      </div>
                      <div className="flex flex-wrap gap-2">
                        <Button
                          size="sm"
                          variant="secondary"
                          onClick={() => {
                            const all = Object.values(tagRes.result.groups).flat().join(" ");
                            copyText("all-tags", all);
                          }}
                        >
                          <Copy className="h-3 w-3" /> Chép toàn bộ Hashtags
                        </Button>
                        <Button
                          size="sm"
                          onClick={() => {
                            const all = Object.values(tagRes.result.groups).flat();
                            handoffToCreatePost("", all);
                          }}
                        >
                          Đưa Hashtags sang /create
                        </Button>
                      </div>
                    </div>
                  ) : (
                    <EmptyPlaceholder label="Nhập chủ đề và nền tảng để AI phân nhóm hashtag theo tầng." />
                  ))}

                {tab === "calendar" && (
                  <div className="space-y-4 text-xs">
                    {calRes ? (
                      <div className="space-y-2">
                        <div className="flex items-center justify-between">
                          <h3 className="font-display text-sm font-bold">{calRes.result.title}</h3>
                          {calRes.calendar_id && <Badge variant="success">Đã lưu DB</Badge>}
                        </div>
                        <div className="overflow-x-auto rounded-xl border vyro-border">
                          <table className="w-full text-left border-collapse">
                            <thead className="bg-elevated text-ink-secondary">
                              <tr>
                                <th className="p-2.5">Ngày</th>
                                <th className="p-2.5">Chủ đề &amp; Hook</th>
                                <th className="p-2.5">Định dạng</th>
                                <th className="p-2.5">Giờ gợi ý</th>
                              </tr>
                            </thead>
                            <tbody>
                              {calRes.result.items.slice(0, 14).map((it) => (
                                <tr key={it.day} className="border-t vyro-border">
                                  <td className="p-2.5 font-mono">Ngày {it.day}</td>
                                  <td className="p-2.5">
                                    <p className="font-medium">{it.topic}</p>
                                    <p className="text-ink-secondary">{it.hook}</p>
                                  </td>
                                  <td className="p-2.5">{it.content_type}</td>
                                  <td className="p-2.5 font-mono">{it.publishing_suggestion}</td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      </div>
                    ) : (
                      <EmptyPlaceholder label="Chọn thời lượng 7/14/30 ngày để AI lập lịch đăng bài và tự động lưu." />
                    )}

                    {savedCalendars.length > 0 && (
                      <div className="space-y-2 border-t vyro-border pt-3">
                        <h4 className="font-semibold text-ink-secondary">
                          Lịch đã lưu gần đây ({savedCalendars.length})
                        </h4>
                        <div className="grid gap-2 sm:grid-cols-2">
                          {savedCalendars.slice(0, 4).map((cal) => (
                            <div
                              key={cal.id}
                              className="rounded-xl border vyro-border bg-elevated p-2.5"
                            >
                              <p className="font-medium truncate">{cal.title}</p>
                              <p className="font-mono text-[10px] text-ink-secondary">
                                {cal.platform} • {cal.duration_days} ngày
                              </p>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>
                )}

                {tab === "video_plan" &&
                  (planRes ? (
                    <div className="space-y-3 text-xs">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <h3 className="font-display text-sm font-bold">
                          {planRes.result.concept} ({planRes.result.duration_sec}s)
                        </h3>
                        <Button size="sm" onClick={() => handoffToVideoEditor(planRes.result)}>
                          <Clapperboard className="h-3.5 w-3.5" /> Mở VYRO Video Editor Studio
                        </Button>
                      </div>
                      <div className="space-y-2">
                        {planRes.result.scenes.map((sc) => (
                          <div
                            key={sc.scene_index}
                            className="rounded-xl border vyro-border bg-elevated p-3 space-y-1"
                          >
                            <div className="flex items-center justify-between">
                              <span className="font-semibold text-brand-pulse">
                                Phân đoạn {sc.scene_index} ({sc.camera_angle})
                              </span>
                              <Badge>{sc.transition}</Badge>
                            </div>
                            <p>{sc.visual_direction}</p>
                            <p className="text-ink-secondary">
                              <strong>Voice:</strong> {sc.voice_over} • <strong>Nhạc:</strong>{" "}
                              {sc.music_suggestion}
                            </p>
                            <p className="font-mono text-[11px] text-brand-pulse">
                              Sub: &quot;{sc.subtitle}&quot;
                            </p>
                          </div>
                        ))}
                      </div>
                    </div>
                  ) : (
                    <EmptyPlaceholder label="Nhập ý tưởng video để AI chia phân cảnh và xuất sẵn phụ đề cho Video Editor." />
                  ))}

                {tab === "rewrite" &&
                  (rwRes ? (
                    <div className="space-y-3 text-xs">
                      <div className="rounded-xl border vyro-border bg-elevated p-3.5 space-y-2">
                        <div className="flex items-center justify-between">
                          <Badge variant="success">Kết quả chính ({rwRes.result.mode})</Badge>
                          <div className="flex gap-1.5">
                            <Button
                              size="sm"
                              variant="secondary"
                              onClick={() => copyText("rw-main", rwRes.result.primary_output)}
                            >
                              <Copy className="h-3 w-3" /> Chép
                            </Button>
                            <Button
                              size="sm"
                              onClick={() => handoffToCreatePost(rwRes.result.primary_output)}
                            >
                              Đưa vào /create
                            </Button>
                          </div>
                        </div>
                        <p className="text-sm leading-relaxed">{rwRes.result.primary_output}</p>
                      </div>
                      {rwRes.result.variants.map((v, idx) => (
                        <div
                          key={idx}
                          className="flex items-center justify-between gap-2 rounded-xl border vyro-border bg-elevated/60 p-3"
                        >
                          <p>{v}</p>
                          <Button
                            size="sm"
                            variant="secondary"
                            onClick={() => copyText(`rw-${idx}`, v)}
                          >
                            Chép
                          </Button>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <EmptyPlaceholder label="Dán đoạn văn bản cần viết lại, rút gọn, dịch hoặc tối ưu hook." />
                  ))}
              </section>
            </div>
          </>
        )}
      </div>
    </AppShell>
  );
}

function EmptyPlaceholder({ label }: { label: string }) {
  return (
    <div className="flex min-h-[260px] flex-col items-center justify-center rounded-xl border border-dashed vyro-border p-6 text-center text-xs text-ink-secondary">
      <Sparkles className="mb-2 h-6 w-6 text-brand-pulse/60" />
      <p className="max-w-sm">{label}</p>
    </div>
  );
}
