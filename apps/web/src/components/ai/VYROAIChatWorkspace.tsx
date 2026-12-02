"use client";

import {
  Archive,
  BookOpen,
  Bot,
  Brain,
  Check,
  Copy,
  Edit3,
  FileText,
  History,
  Image as ImageIcon,
  Loader2,
  Menu,
  Paperclip,
  Pin,
  Plus,
  RefreshCw,
  RotateCcw,
  Search,
  Send,
  Sparkles,
  Square,
  Trash2,
  X,
} from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";

import { MarkdownMessage } from "@/components/ai/MarkdownMessage";
import { AppShell } from "@/components/shell/AppShell";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Drawer } from "@/components/ui/Overlay";
import {
  type AIAttachmentInput,
  type AIConversation,
  type AIKnowledgeDoc,
  type AIMessage,
  type AIModelSpec,
  type AIUsageMe,
  type AIUserMemory,
  fetchAIConversations,
  fetchAIModels,
  streamAIChat,
} from "@/lib/ai-api";
import { apiFetch } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-store";
import { uploadStudioBlobToPipeline } from "@/lib/studio-drafts";
import { cn } from "@/lib/utils";

const WELCOME_SUGGESTIONS = [
  {
    tag: "Ý tưởng Viral",
    prompt:
      "Gợi ý 5 ý tưởng video ngắn 30 giây cho creator mới trên VYRO về góc làm việc & công nghệ.",
  },
  {
    tag: "Kịch bản 45s",
    prompt:
      "Viết kịch bản video 45 giây review mẹo quay B-roll bằng điện thoại có Hook, 3 phân cảnh và CTA.",
  },
  {
    tag: "Caption & Hashtag",
    prompt:
      "Viết 3 phiên bản caption thân thiện và bộ hashtag phân tầng cho video hậu trường chụp ảnh.",
  },
  {
    tag: "Hỏi đáp VYRO",
    prompt:
      "Tóm tắt các bước chụp ảnh ở Camera Studio và dựng video hoàn chỉnh trên VYRO Video Editor.",
  },
] as const;

export function VYROAIChatWorkspace() {
  const { user, loading: authLoading } = useAuth();

  const [models, setModels] = useState<AIModelSpec[]>([]);
  const [selectedModel, setSelectedModel] = useState<string>("vyro-assistant-v1");
  const [conversations, setConversations] = useState<AIConversation[]>([]);
  const [activeConvId, setActiveConvId] = useState<string | null>(null);
  const [messages, setMessages] = useState<AIMessage[]>([]);

  const [convSearch, setConvSearch] = useState("");
  const [convFilter, setConvFilter] = useState<"ACTIVE" | "ARCHIVED">("ACTIVE");
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false);

  const [renamingId, setRenamingId] = useState<string | null>(null);
  const [renameDraft, setRenameDraft] = useState("");

  const [input, setInput] = useState("");
  const [useRag, setUseRag] = useState(true);
  const [attachments, setAttachments] = useState<AIAttachmentInput[]>([]);
  const [uploadingMedia, setUploadingMedia] = useState(false);

  const [streaming, setStreaming] = useState(false);
  const [streamDraft, setStreamDraft] = useState("");
  const abortRef = useRef<AbortController | null>(null);
  const [lastFailedPrompt, setLastFailedPrompt] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [editingMsgId, setEditingMsgId] = useState<string | null>(null);
  const [editingContent, setEditingContent] = useState("");
  const [copiedMsgId, setCopiedMsgId] = useState<string | null>(null);

  const [usage, setUsage] = useState<AIUsageMe | null>(null);
  const [memoryDrawerOpen, setMemoryDrawerOpen] = useState(false);
  const [ragDrawerOpen, setRagDrawerOpen] = useState(false);

  const [memories, setMemories] = useState<AIUserMemory[]>([]);
  const [memKey, setMemKey] = useState("");
  const [memValue, setMemValue] = useState("");
  const [memCategory, setMemCategory] = useState<AIUserMemory["category"]>("preference");

  const [docs, setDocs] = useState<AIKnowledgeDoc[]>([]);
  const [docTitle, setDocTitle] = useState("");
  const [docContent, setDocContent] = useState("");
  const [savingPanel, setSavingPanel] = useState(false);

  const messagesEndRef = useRef<HTMLDivElement | null>(null);
  const mediaInputRef = useRef<HTMLInputElement | null>(null);
  const docFileInputRef = useRef<HTMLInputElement | null>(null);

  const loadUsage = useCallback(async () => {
    const res = await apiFetch<AIUsageMe>("/ai/usage/me");
    if (res.success && res.data) setUsage(res.data);
  }, []);

  const loadConversations = useCallback(async () => {
    const res = await fetchAIConversations({
      status: convFilter,
      q: convSearch.trim() || undefined,
    });
    if (res.success && res.data) {
      setConversations(res.data);
      if (!activeConvId && res.data.length > 0 && convFilter === "ACTIVE") {
        setActiveConvId(res.data[0].id);
      }
    }
  }, [activeConvId, convFilter, convSearch]);

  useEffect(() => {
    if (!user) return;
    void fetchAIModels().then((res) => {
      if (res.success && res.data) {
        setModels(res.data.models);
        setSelectedModel(res.data.default_model);
      }
    });
    void loadUsage();
  }, [loadUsage, user]);

  useEffect(() => {
    if (!user) return;
    void loadConversations();
  }, [loadConversations, user]);

  const loadMessages = useCallback(async (convId: string) => {
    const res = await apiFetch<AIMessage[]>(`/ai/conversations/${convId}/messages?limit=100`);
    if (res.success && res.data) {
      setMessages(res.data);
    }
  }, []);

  useEffect(() => {
    if (!activeConvId) {
      setMessages([]);
      return;
    }
    void loadMessages(activeConvId);
  }, [activeConvId, loadMessages]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, streamDraft]);

  const openMemoriesDrawer = async () => {
    setMemoryDrawerOpen(true);
    const res = await apiFetch<AIUserMemory[]>("/ai/memories");
    if (res.success && res.data) setMemories(res.data);
  };

  const openRagDrawer = async () => {
    setRagDrawerOpen(true);
    const res = await apiFetch<AIKnowledgeDoc[]>("/ai/knowledge/documents");
    if (res.success && res.data) setDocs(res.data);
  };

  const handleNewConversation = async () => {
    setError(null);
    const res = await apiFetch<AIConversation>("/ai/conversations", {
      method: "POST",
      body: JSON.stringify({
        agent_type: "CHATBOT",
        title: "Hội thoại mới",
        model: selectedModel,
      }),
    });
    if (res.success && res.data) {
      setConvFilter("ACTIVE");
      setActiveConvId(res.data.id);
      setMessages([]);
      setMobileSidebarOpen(false);
      await loadConversations();
    } else {
      setError(res.error?.message || "Không thể tạo hội thoại mới.");
    }
  };

  const handleRenameSubmit = async (convId: string) => {
    const trimmed = renameDraft.trim();
    if (!trimmed) {
      setRenamingId(null);
      return;
    }
    const res = await apiFetch<AIConversation>(`/ai/conversations/${convId}`, {
      method: "PATCH",
      body: JSON.stringify({ title: trimmed }),
    });
    setRenamingId(null);
    if (res.success) await loadConversations();
  };

  const handleTogglePin = async (conv: AIConversation) => {
    const res = await apiFetch<AIConversation>(`/ai/conversations/${conv.id}`, {
      method: "PATCH",
      body: JSON.stringify({ is_pinned: !conv.is_pinned }),
    });
    if (res.success) await loadConversations();
  };

  const handleToggleArchive = async (conv: AIConversation) => {
    const nextStatus = conv.status === "ARCHIVED" ? "ACTIVE" : "ARCHIVED";
    const res = await apiFetch<AIConversation>(`/ai/conversations/${conv.id}`, {
      method: "PATCH",
      body: JSON.stringify({ status: nextStatus }),
    });
    if (res.success) {
      if (activeConvId === conv.id) setActiveConvId(null);
      await loadConversations();
    }
  };

  const handleDeleteConversation = async (convId: string) => {
    const res = await apiFetch(`/ai/conversations/${convId}`, { method: "DELETE" });
    if (res.success) {
      if (activeConvId === convId) {
        setActiveConvId(null);
        setMessages([]);
      }
      await loadConversations();
    }
  };

  const handleStopStream = () => {
    abortRef.current?.abort();
    abortRef.current = null;
    setStreaming(false);
  };

  const sendPrompt = async (promptOverride?: string) => {
    const text = (promptOverride ?? input).trim();
    if (!text || streaming) return;

    setError(null);
    setLastFailedPrompt(null);
    if (!promptOverride) setInput("");

    const optimisticUser: AIMessage = {
      id: `local-${Date.now()}`,
      role: "USER",
      content: text,
      content_type: attachments.length > 0 ? "multimodal" : "text",
      attachments: attachments.map((a) => ({ kind: a.kind, name: a.name })),
      structured_data: {},
      provider_used: "user",
      model_used: "user-input",
      tokens_in: 0,
      tokens_out: 0,
      created_at: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, optimisticUser]);

    const currentAttachments = [...attachments];
    setAttachments([]);

    const controller = new AbortController();
    abortRef.current = controller;
    setStreaming(true);
    setStreamDraft("");

    let resolvedConvId = activeConvId;

    try {
      await streamAIChat(
        {
          conversation_id: activeConvId,
          message: text,
          model: selectedModel,
          use_rag: useRag,
          attachments: currentAttachments,
        },
        {
          onMeta: (convId) => {
            resolvedConvId = convId;
            if (!activeConvId) {
              setActiveConvId(convId);
            }
          },
          onDelta: (delta) => {
            setStreamDraft((prev) => prev + delta);
          },
          onDone: (assistantMsg) => {
            setStreamDraft("");
            setMessages((prev) => [...prev, assistantMsg]);
            void loadUsage();
            void loadConversations();
          },
          onError: (errMsg) => {
            setStreamDraft("");
            setError(errMsg);
            setLastFailedPrompt(text);
          },
        },
        controller.signal
      );
      if (resolvedConvId && !activeConvId) {
        setActiveConvId(resolvedConvId);
      }
    } catch (err) {
      if ((err as Error).name !== "AbortError") {
        setError("Kết nối streaming bị gián đoạn.");
        setLastFailedPrompt(text);
      } else if (streamDraft.trim()) {
        // Keep partial output visible cleanly if stopped mid-stream
        setMessages((prev) => [
          ...prev,
          {
            id: `stopped-${Date.now()}`,
            role: "ASSISTANT",
            content: `${streamDraft}\n\n*(Đã dừng tạo phản hồi)*`,
            content_type: "text",
            attachments: [],
            structured_data: {},
            provider_used: "stopped",
            model_used: selectedModel,
            tokens_in: 0,
            tokens_out: 0,
            created_at: new Date().toISOString(),
          },
        ]);
      }
      setStreamDraft("");
    } finally {
      abortRef.current = null;
      setStreaming(false);
    }
  };

  const handleSaveEditMessage = async (msgId: string) => {
    const trimmed = editingContent.trim();
    if (!trimmed || streaming) return;
    setEditingMsgId(null);
    setStreaming(true);
    setError(null);
    const res = await apiFetch<AIMessage>(`/ai/messages/${msgId}`, {
      method: "PATCH",
      body: JSON.stringify({ content: trimmed, regenerate: true }),
    });
    setStreaming(false);
    if (res.success && activeConvId) {
      await loadMessages(activeConvId);
      void loadUsage();
    } else {
      setError(res.error?.message || "Không thể chỉnh sửa tin nhắn.");
    }
  };

  const handleRegenerateMessage = async (msgId: string) => {
    if (streaming) return;
    setStreaming(true);
    setError(null);
    const res = await apiFetch<AIMessage>(`/ai/messages/${msgId}/regenerate`, {
      method: "POST",
    });
    setStreaming(false);
    if (res.success && activeConvId) {
      await loadMessages(activeConvId);
      void loadUsage();
    } else {
      setError(res.error?.message || "Không thể tạo lại phản hồi.");
    }
  };

  const handleMediaFilePick = async (file: File) => {
    setError(null);
    const isVideo = file.type.startsWith("video/");
    const isImage = file.type.startsWith("image/");
    if (!isImage && !isVideo) {
      setError("Vui lòng chọn tệp ảnh hoặc video hợp lệ.");
      return;
    }
    setUploadingMedia(true);
    const res = await uploadStudioBlobToPipeline(
      file,
      file.name,
      isVideo ? "VIDEO" : "IMAGE"
    );
    setUploadingMedia(false);
    if ("error" in res) {
      setError(res.error);
      return;
    }
    setAttachments((prev) => [
      ...prev.slice(0, 3),
      {
        media_id: res.mediaId,
        kind: isVideo ? "VIDEO" : "IMAGE",
        name: file.name,
      },
    ]);
  };

  const handleDocumentTextPick = async (file: File) => {
    setError(null);
    if (file.size > 1024 * 1024) {
      setError("Tệp văn bản đính kèm tối đa 1MB.");
      return;
    }
    const text = await file.text();
    setAttachments((prev) => [
      ...prev.slice(0, 3),
      {
        kind: "DOCUMENT",
        name: file.name,
        text_excerpt: text.slice(0, 7500),
      },
    ]);
  };

  const handleAddMemory = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!memKey.trim() || !memValue.trim()) return;
    setSavingPanel(true);
    const res = await apiFetch<AIUserMemory>("/ai/memories", {
      method: "POST",
      body: JSON.stringify({
        memory_key: memKey.trim(),
        memory_value: memValue.trim(),
        category: memCategory,
        consented: true,
      }),
    });
    setSavingPanel(false);
    if (res.success && res.data) {
      setMemKey("");
      setMemValue("");
      const refreshed = await apiFetch<AIUserMemory[]>("/ai/memories");
      if (refreshed.success && refreshed.data) setMemories(refreshed.data);
    } else {
      setError(res.error?.message || "Không thể lưu trí nhớ AI.");
    }
  };

  const handleDeleteMemory = async (id: string) => {
    const res = await apiFetch(`/ai/memories/${id}`, { method: "DELETE" });
    if (res.success) setMemories((prev) => prev.filter((m) => m.id !== id));
  };

  const handleAddKnowledgeDoc = async (e: React.FormEvent) => {
    e.preventDefault();
    if (docTitle.trim().length < 2 || docContent.trim().length < 10) return;
    setSavingPanel(true);
    const res = await apiFetch<AIKnowledgeDoc>("/ai/knowledge/documents", {
      method: "POST",
      body: JSON.stringify({
        title: docTitle.trim(),
        content: docContent.trim(),
        visibility: "USER_PRIVATE",
        source_type: "MARKDOWN",
      }),
    });
    setSavingPanel(false);
    if (res.success && res.data) {
      setDocTitle("");
      setDocContent("");
      const refreshed = await apiFetch<AIKnowledgeDoc[]>("/ai/knowledge/documents");
      if (refreshed.success && refreshed.data) setDocs(refreshed.data);
    } else {
      setError(res.error?.message || "Không thể nạp tài liệu RAG.");
    }
  };

  const handleDeleteDoc = async (id: string) => {
    const res = await apiFetch(`/ai/knowledge/documents/${id}`, { method: "DELETE" });
    if (res.success) setDocs((prev) => prev.filter((d) => d.id !== id));
  };

  const renderSidebarBody = () => (
    <div className="flex h-full flex-col gap-3">
      <Button
        size="sm"
        className="w-full justify-center"
        onClick={() => void handleNewConversation()}
      >
        <Plus className="h-4 w-4" />
        Hội thoại mới
      </Button>

      <div className="relative">
        <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-ink-secondary" />
        <input
          value={convSearch}
          onChange={(e) => setConvSearch(e.target.value)}
          placeholder="Tìm lịch sử chat..."
          className="w-full rounded-xl border vyro-border bg-elevated pl-8 pr-3 py-1.5 text-xs outline-none focus:border-brand-indigo"
        />
      </div>

      <div className="grid grid-cols-2 gap-1 rounded-xl bg-elevated p-1 text-xs">
        <button
          type="button"
          onClick={() => setConvFilter("ACTIVE")}
          className={cn(
            "rounded-lg py-1 font-medium transition-colors",
            convFilter === "ACTIVE"
              ? "bg-brand-indigo text-white"
              : "text-ink-secondary hover:text-ink-primary"
          )}
        >
          Đang mở
        </button>
        <button
          type="button"
          onClick={() => setConvFilter("ARCHIVED")}
          className={cn(
            "rounded-lg py-1 font-medium transition-colors",
            convFilter === "ARCHIVED"
              ? "bg-brand-indigo text-white"
              : "text-ink-secondary hover:text-ink-primary"
          )}
        >
          Lưu trữ
        </button>
      </div>

      <div className="flex-1 space-y-1.5 overflow-y-auto pr-0.5">
        {conversations.length === 0 ? (
          <p className="rounded-xl border border-dashed vyro-border p-3 text-center text-xs text-ink-secondary">
            Chưa có hội thoại nào.
          </p>
        ) : (
          conversations.map((conv) => {
            const isSelected = activeConvId === conv.id;
            return (
              <div
                key={conv.id}
                className={cn(
                  "group rounded-xl border px-2.5 py-2 text-xs transition-colors",
                  isSelected
                    ? "border-brand-pulse/60 bg-brand-pulse/10"
                    : "vyro-border bg-elevated/60 hover:border-brand-indigo/40"
                )}
              >
                {renamingId === conv.id ? (
                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      void handleRenameSubmit(conv.id);
                    }}
                    className="flex items-center gap-1"
                  >
                    <input
                      value={renameDraft}
                      onChange={(e) => setRenameDraft(e.target.value)}
                      autoFocus
                      className="min-w-0 flex-1 rounded border vyro-border bg-canvas px-1.5 py-0.5 text-xs outline-none"
                    />
                    <button
                      type="submit"
                      aria-label="Lưu tên"
                      className="rounded p-1 text-emerald-400 hover:bg-white/10"
                    >
                      <Check className="h-3.5 w-3.5" />
                    </button>
                  </form>
                ) : (
                  <div className="flex items-start justify-between gap-1.5">
                    <button
                      type="button"
                      onClick={() => {
                        setActiveConvId(conv.id);
                        setMobileSidebarOpen(false);
                      }}
                      className="min-w-0 flex-1 text-left"
                    >
                      <p className="truncate font-medium text-ink-primary flex items-center gap-1">
                        {conv.is_pinned && (
                          <Pin className="h-3 w-3 shrink-0 text-amber-400" />
                        )}
                        <span className="truncate">{conv.title}</span>
                      </p>
                      <p className="text-[10px] font-mono text-ink-secondary truncate">
                        {conv.model}
                      </p>
                    </button>

                    <div className="flex shrink-0 items-center gap-0.5 opacity-80 group-hover:opacity-100">
                      <button
                        type="button"
                        title={conv.is_pinned ? "Bỏ ghim" : "Ghim"}
                        aria-label="Ghim hội thoại"
                        onClick={() => void handleTogglePin(conv)}
                        className="rounded p-1 text-ink-secondary hover:bg-white/10 hover:text-amber-300"
                      >
                        <Pin className="h-3 w-3" />
                      </button>
                      <button
                        type="button"
                        title="Đổi tên"
                        aria-label="Đổi tên hội thoại"
                        onClick={() => {
                          setRenamingId(conv.id);
                          setRenameDraft(conv.title);
                        }}
                        className="rounded p-1 text-ink-secondary hover:bg-white/10 hover:text-ink-primary"
                      >
                        <Edit3 className="h-3 w-3" />
                      </button>
                      <button
                        type="button"
                        title={conv.status === "ARCHIVED" ? "Khôi phục" : "Lưu trữ"}
                        aria-label="Lưu trữ hội thoại"
                        onClick={() => void handleToggleArchive(conv)}
                        className="rounded p-1 text-ink-secondary hover:bg-white/10 hover:text-ink-primary"
                      >
                        <Archive className="h-3 w-3" />
                      </button>
                      <button
                        type="button"
                        title="Xóa hội thoại"
                        aria-label="Xóa hội thoại"
                        onClick={() => void handleDeleteConversation(conv.id)}
                        className="rounded p-1 text-ink-secondary hover:bg-rose-500/20 hover:text-rose-300"
                      >
                        <Trash2 className="h-3 w-3" />
                      </button>
                    </div>
                  </div>
                )}
              </div>
            );
          })
        )}
      </div>

      {usage && (
        <div className="rounded-xl border vyro-border bg-elevated/80 p-2.5 text-[11px] space-y-1.5">
          <div className="flex items-center justify-between text-ink-secondary">
            <span>Hạn mức hôm nay</span>
            <span className="font-mono text-ink-primary">
              {usage.requests_today}/{usage.daily_limit} req
            </span>
          </div>
          <div className="h-1.5 w-full overflow-hidden rounded-full bg-white/10">
            <div
              className="h-full rounded-full bg-gradient-to-r from-brand-indigo to-brand-pulse"
              style={{
                width: `${Math.min(100, Math.round((usage.requests_today / Math.max(1, usage.daily_limit)) * 100))}%`,
              }}
            />
          </div>
          <p className="font-mono text-[10px] text-ink-secondary">
            {usage.tokens_today.toLocaleString("vi-VN")} tokens • Tháng: $
            {usage.estimated_cost_month_usd.toFixed(4)}
          </p>
        </div>
      )}
    </div>
  );

  return (
    <AppShell activeNav="ai" rightPanel={null}>
      <div className="mx-auto flex h-[calc(100dvh-5.5rem)] md:h-[calc(100dvh-2rem)] max-w-7xl flex-col gap-3 p-3 md:p-5">
        {/* Top AI Ecosystem Switcher Header */}
        <header className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border vyro-border bg-surface px-4 py-2.5">
          <div className="flex items-center gap-2.5">
            <button
              type="button"
              onClick={() => setMobileSidebarOpen(true)}
              aria-label="Mở lịch sử trò chuyện"
              className="lg:hidden rounded-xl border vyro-border p-1.5 text-ink-secondary hover:text-ink-primary"
            >
              <Menu className="h-4 w-4" />
            </button>
            <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-gradient-to-br from-brand-indigo to-brand-pulse text-[#09090F]">
              <Bot className="h-4 w-4" />
            </span>
            <div>
              <h1 className="font-display text-sm sm:text-base font-bold">VYRO AI Assistant</h1>
              <p className="text-[11px] text-ink-secondary hidden sm:block">
                Trò chuyện ngữ cảnh, trích dẫn RAG bảo mật &amp; hỗ trợ sáng tạo
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-1.5">
            <Link
              href="/ai"
              className="rounded-xl bg-brand-indigo px-3 py-1.5 text-xs font-medium text-white"
            >
              AI Chatbot
            </Link>
            <Link
              href="/ai/creator"
              className="rounded-xl border vyro-border bg-elevated px-3 py-1.5 text-xs font-medium hover:border-brand-pulse"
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
              className="rounded-xl border vyro-border bg-elevated px-3 py-1.5 text-xs font-medium hover:border-brand-indigo"
            >
              AI Agents (HITL)
            </Link>
          </div>
        </header>

        {authLoading ? (
          <div className="flex flex-1 items-center justify-center rounded-2xl border vyro-border bg-surface text-sm text-ink-secondary">
            <Loader2 className="mr-2 h-4 w-4 animate-spin" /> Đang tải không gian AI...
          </div>
        ) : !user ? (
          <div className="flex flex-1 flex-col items-center justify-center gap-3 rounded-2xl border vyro-border bg-surface p-8 text-center">
            <Sparkles className="h-8 w-8 text-brand-pulse" />
            <h2 className="font-display text-lg font-bold">Đăng nhập để sử dụng VYRO AI</h2>
            <p className="max-w-md text-xs text-ink-secondary">
              Lưu lịch sử trò chuyện riêng tư, quản lý bộ nhớ cá nhân hóa và sử dụng bộ 7 công cụ
              Creator Studio.
            </p>
            <div className="flex gap-2">
              <Link href="/login">
                <Button>Đăng nhập</Button>
              </Link>
              <Link href="/register">
                <Button variant="secondary">Tạo tài khoản</Button>
              </Link>
            </div>
          </div>
        ) : (
          <div className="grid min-h-0 flex-1 grid-cols-1 gap-3 lg:grid-cols-[270px_1fr]">
            {/* Desktop Conversation Sidebar */}
            <aside className="hidden lg:flex min-h-0 flex-col rounded-2xl border vyro-border bg-surface p-3">
              {renderSidebarBody()}
            </aside>

            {/* Main Chat Workspace */}
            <main className="flex min-h-0 flex-col rounded-2xl border vyro-border bg-surface">
              {/* Model & Controls Bar */}
              <div className="flex flex-wrap items-center justify-between gap-2 border-b vyro-border px-4 py-2.5">
                <div className="flex flex-wrap items-center gap-2">
                  <label htmlFor="vyro-model-select" className="text-xs text-ink-secondary">
                    Model:
                  </label>
                  <select
                    id="vyro-model-select"
                    value={selectedModel}
                    onChange={(e) => setSelectedModel(e.target.value)}
                    className="rounded-xl border vyro-border bg-elevated px-2.5 py-1 text-xs font-medium outline-none focus:border-brand-pulse"
                  >
                    {models.length === 0 ? (
                      <option value="vyro-assistant-v1">VYRO Built-in Assistant</option>
                    ) : (
                      models.map((m) => (
                        <option key={m.id} value={m.id} disabled={!m.available}>
                          {m.display_name} {!m.available ? "(Cần API Key máy chủ)" : ""}
                        </option>
                      ))
                    )}
                  </select>

                  <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border vyro-border bg-elevated px-2.5 py-1 text-xs">
                    <input
                      type="checkbox"
                      checked={useRag}
                      onChange={(e) => setUseRag(e.target.checked)}
                      className="accent-brand-pulse"
                    />
                    <span>Trích dẫn RAG</span>
                  </label>
                </div>

                <div className="flex items-center gap-1.5">
                  <Button size="sm" variant="secondary" onClick={() => void openRagDrawer()}>
                    <BookOpen className="h-3.5 w-3.5" />
                    <span className="hidden sm:inline">Tài liệu RAG</span>
                  </Button>
                  <Button size="sm" variant="secondary" onClick={() => void openMemoriesDrawer()}>
                    <Brain className="h-3.5 w-3.5" />
                    <span className="hidden sm:inline">Memory AI</span>
                  </Button>
                </div>
              </div>

              {/* Message Feed */}
              <div className="flex-1 space-y-4 overflow-y-auto p-4">
                {messages.length === 0 && !streamDraft ? (
                  <div className="mx-auto flex max-w-2xl flex-col items-center justify-center py-6 text-center space-y-5">
                    <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-br from-brand-indigo/25 to-brand-pulse/25 text-brand-pulse">
                      <Sparkles className="h-6 w-6" />
                    </div>
                    <div className="space-y-1">
                      <h2 className="font-display text-lg font-bold">
                        Chào {user.display_name}, hôm nay chúng ta tạo nội dung gì?
                      </h2>
                      <p className="text-xs text-ink-secondary">
                        Hỏi bất kỳ điều gì hoặc chọn một gợi ý nhanh bên dưới để bắt đầu ngay.
                      </p>
                    </div>
                    <div className="grid w-full gap-2.5 sm:grid-cols-2 text-left">
                      {WELCOME_SUGGESTIONS.map((s) => (
                        <button
                          key={s.tag}
                          type="button"
                          onClick={() => void sendPrompt(s.prompt)}
                          className="rounded-2xl border vyro-border bg-elevated/80 p-3.5 transition-colors hover:border-brand-pulse/60 hover:bg-elevated"
                        >
                          <span className="text-[11px] font-semibold text-brand-pulse">{s.tag}</span>
                          <p className="mt-1 text-xs text-ink-primary line-clamp-2">{s.prompt}</p>
                        </button>
                      ))}
                    </div>
                  </div>
                ) : (
                  messages.map((msg) => {
                    const isUser = msg.role === "USER";
                    const ragSources = Array.isArray(msg.structured_data?.rag_sources)
                      ? msg.structured_data.rag_sources
                      : [];
                    return (
                      <div
                        key={msg.id}
                        className={cn("flex flex-col gap-1", isUser ? "items-end" : "items-start")}
                      >
                        <div
                          className={cn(
                            "max-w-[92%] sm:max-w-[82%] rounded-2xl px-4 py-3 text-sm",
                            isUser
                              ? "bg-brand-indigo text-white"
                              : "border vyro-border bg-elevated text-ink-primary"
                          )}
                        >
                          {editingMsgId === msg.id ? (
                            <div className="space-y-2 min-w-[240px]">
                              <textarea
                                value={editingContent}
                                onChange={(e) => setEditingContent(e.target.value)}
                                rows={3}
                                className="w-full rounded-xl bg-black/25 p-2 text-xs text-white outline-none"
                              />
                              <div className="flex justify-end gap-1.5">
                                <Button
                                  size="sm"
                                  variant="secondary"
                                  onClick={() => setEditingMsgId(null)}
                                >
                                  Hủy
                                </Button>
                                <Button
                                  size="sm"
                                  onClick={() => void handleSaveEditMessage(msg.id)}
                                >
                                  Lưu &amp; tạo lại
                                </Button>
                              </div>
                            </div>
                          ) : isUser ? (
                            <div className="space-y-1.5">
                              {msg.attachments.length > 0 && (
                                <div className="flex flex-wrap gap-1">
                                  {msg.attachments.map((att, idx) => (
                                    <span
                                      key={idx}
                                      className="inline-flex items-center gap-1 rounded-md bg-white/15 px-2 py-0.5 text-[11px]"
                                    >
                                      <Paperclip className="h-3 w-3" />
                                      {String(att.name ?? "attachment")}
                                    </span>
                                  ))}
                                </div>
                              )}
                              <p className="whitespace-pre-wrap">{msg.content}</p>
                            </div>
                          ) : (
                            <div className="space-y-2.5">
                              <MarkdownMessage content={msg.content} />
                              {ragSources.length > 0 && (
                                <div className="flex flex-wrap items-center gap-1.5 border-t vyro-border pt-2 text-[11px]">
                                  <span className="text-ink-secondary">Nguồn trích dẫn:</span>
                                  {ragSources.map((src) => (
                                    <Badge key={src} variant="cyan">
                                      {src}
                                    </Badge>
                                  ))}
                                </div>
                              )}
                            </div>
                          )}
                        </div>

                        {/* Message Actions */}
                        {!isUser ? (
                          <div className="flex flex-wrap items-center gap-2 px-1 text-[11px] text-ink-secondary">
                            <span className="font-mono">
                              {msg.provider_used}/{msg.model_used}
                              {msg.tokens_out > 0 ? ` • ${msg.tokens_out} tok` : ""}
                            </span>
                            <button
                              type="button"
                              onClick={() => {
                                void navigator.clipboard?.writeText(msg.content);
                                setCopiedMsgId(msg.id);
                                setTimeout(() => setCopiedMsgId(null), 1500);
                              }}
                              className="inline-flex items-center gap-1 hover:text-ink-primary"
                            >
                              {copiedMsgId === msg.id ? (
                                <Check className="h-3 w-3 text-emerald-400" />
                              ) : (
                                <Copy className="h-3 w-3" />
                              )}
                              {copiedMsgId === msg.id ? "Đã chép" : "Sao chép"}
                            </button>
                            {!msg.id.startsWith("stopped-") && (
                              <button
                                type="button"
                                disabled={streaming}
                                onClick={() => void handleRegenerateMessage(msg.id)}
                                className="inline-flex items-center gap-1 hover:text-ink-primary disabled:opacity-40"
                              >
                                <RefreshCw className="h-3 w-3" /> Tạo lại
                              </button>
                            )}
                          </div>
                        ) : (
                          !msg.id.startsWith("local-") && (
                            <button
                              type="button"
                              disabled={streaming}
                              onClick={() => {
                                setEditingMsgId(msg.id);
                                setEditingContent(msg.content);
                              }}
                              className="inline-flex items-center gap-1 px-1 text-[11px] text-ink-secondary hover:text-ink-primary disabled:opacity-40"
                            >
                              <Edit3 className="h-3 w-3" /> Chỉnh sửa
                            </button>
                          )
                        )}
                      </div>
                    );
                  })
                )}

                {streamDraft && (
                  <div className="flex flex-col items-start gap-1">
                    <div className="max-w-[92%] sm:max-w-[82%] rounded-2xl border border-brand-pulse/40 bg-elevated px-4 py-3 text-sm">
                      <MarkdownMessage content={`${streamDraft} ▋`} />
                    </div>
                  </div>
                )}

                <div ref={messagesEndRef} />
              </div>

              {/* Error + Retry Banner */}
              {error && (
                <div className="mx-4 mb-2 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
                  <span>{error}</span>
                  {lastFailedPrompt && (
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => void sendPrompt(lastFailedPrompt)}
                    >
                      <RotateCcw className="h-3 w-3" /> Thử lại
                    </Button>
                  )}
                </div>
              )}

              {/* Composer */}
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  void sendPrompt();
                }}
                className="border-t vyro-border p-3 space-y-2"
              >
                {attachments.length > 0 && (
                  <div className="flex flex-wrap gap-1.5">
                    {attachments.map((att, idx) => (
                      <span
                        key={idx}
                        className="inline-flex items-center gap-1.5 rounded-lg border vyro-border bg-elevated px-2.5 py-1 text-xs"
                      >
                        <Paperclip className="h-3 w-3 text-brand-pulse" />
                        <span className="max-w-[160px] truncate">{att.name}</span>
                        <button
                          type="button"
                          onClick={() =>
                            setAttachments((prev) => prev.filter((_, i) => i !== idx))
                          }
                          className="text-ink-secondary hover:text-rose-300"
                        >
                          <X className="h-3 w-3" />
                        </button>
                      </span>
                    ))}
                  </div>
                )}

                <div className="flex items-end gap-2">
                  <input
                    ref={mediaInputRef}
                    type="file"
                    accept="image/*,video/*"
                    className="hidden"
                    onChange={(e) => {
                      const f = e.target.files?.[0];
                      if (f) void handleMediaFilePick(f);
                      e.target.value = "";
                    }}
                  />
                  <input
                    ref={docFileInputRef}
                    type="file"
                    accept=".txt,.md,.json,.csv"
                    className="hidden"
                    onChange={(e) => {
                      const f = e.target.files?.[0];
                      if (f) void handleDocumentTextPick(f);
                      e.target.value = "";
                    }}
                  />

                  <button
                    type="button"
                    title="Đính kèm ảnh / video"
                    disabled={uploadingMedia || streaming}
                    onClick={() => mediaInputRef.current?.click()}
                    className="rounded-xl border vyro-border bg-elevated p-2.5 text-ink-secondary hover:border-brand-indigo hover:text-ink-primary disabled:opacity-40"
                  >
                    {uploadingMedia ? (
                      <Loader2 className="h-4 w-4 animate-spin" />
                    ) : (
                      <ImageIcon className="h-4 w-4" />
                    )}
                  </button>
                  <button
                    type="button"
                    title="Đính kèm tài liệu văn bản (.txt, .md, .json)"
                    disabled={streaming}
                    onClick={() => docFileInputRef.current?.click()}
                    className="rounded-xl border vyro-border bg-elevated p-2.5 text-ink-secondary hover:border-brand-pulse hover:text-ink-primary disabled:opacity-40"
                  >
                    <FileText className="h-4 w-4" />
                  </button>

                  <textarea
                    value={input}
                    onChange={(e) => setInput(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" && !e.shiftKey) {
                        e.preventDefault();
                        void sendPrompt();
                      }
                    }}
                    rows={1}
                    placeholder="Nhập câu hỏi hoặc yêu cầu sáng tạo nội dung... (Enter để gửi, Shift+Enter xuống dòng)"
                    className="min-h-[42px] max-h-32 flex-1 resize-y rounded-xl border vyro-border bg-elevated px-3.5 py-2.5 text-sm outline-none focus:border-brand-indigo"
                  />

                  {streaming ? (
                    <Button type="button" variant="danger" onClick={handleStopStream}>
                      <Square className="h-4 w-4" /> Dừng
                    </Button>
                  ) : (
                    <Button type="submit" disabled={!input.trim()}>
                      <Send className="h-4 w-4" /> Gửi
                    </Button>
                  )}
                </div>
              </form>
            </main>
          </div>
        )}
      </div>

      {/* Mobile Conversation Drawer */}
      <Drawer
        open={mobileSidebarOpen}
        onClose={() => setMobileSidebarOpen(false)}
        title="Lịch sử trò chuyện VYRO AI"
      >
        <div className="flex items-center gap-1.5 text-xs text-ink-secondary mb-3">
          <History className="h-3.5 w-3.5" /> Chọn, ghim hoặc lưu trữ cuộc trò chuyện
        </div>
        {renderSidebarBody()}
      </Drawer>

      {/* Consent-Based AI Memory Drawer */}
      <Drawer
        open={memoryDrawerOpen}
        onClose={() => setMemoryDrawerOpen(false)}
        title="Trí nhớ AI cá nhân hóa (Memory)"
      >
        <div className="space-y-4 text-xs">
          <p className="text-ink-secondary">
            Chỉ những thông tin bạn đồng ý lưu tại đây mới được đưa vào ngữ cảnh trò chuyện. Bạn có
            thể xóa bất kỳ lúc nào.
          </p>

          <form onSubmit={(e) => void handleAddMemory(e)} className="space-y-2 rounded-2xl border vyro-border bg-elevated p-3">
            <div className="grid grid-cols-2 gap-2">
              <input
                value={memKey}
                onChange={(e) => setMemKey(e.target.value)}
                placeholder="Từ khóa (vd: phong_cach)"
                className="rounded-xl border vyro-border bg-canvas px-2.5 py-1.5 outline-none"
              />
              <select
                value={memCategory}
                onChange={(e) => setMemCategory(e.target.value as AIUserMemory["category"])}
                className="rounded-xl border vyro-border bg-canvas px-2 py-1.5 outline-none"
              >
                <option value="preference">Sở thích</option>
                <option value="style">Phong cách</option>
                <option value="audience">Khán giả</option>
                <option value="goal">Mục tiêu</option>
              </select>
            </div>
            <input
              value={memValue}
              onChange={(e) => setMemValue(e.target.value)}
              placeholder="Giá trị ghi nhớ (vd: Video 30s năng động cho Gen Z)"
              className="w-full rounded-xl border vyro-border bg-canvas px-2.5 py-1.5 outline-none"
            />
            <Button size="sm" type="submit" loading={savingPanel} className="w-full">
              Lưu ghi nhớ
            </Button>
          </form>

          <div className="space-y-2">
            {memories.length === 0 ? (
              <p className="text-ink-secondary">Chưa có ghi nhớ nào.</p>
            ) : (
              memories.map((m) => (
                <div
                  key={m.id}
                  className="flex items-start justify-between gap-2 rounded-xl border vyro-border bg-elevated p-2.5"
                >
                  <div className="min-w-0">
                    <p className="font-semibold text-ink-primary">
                      {m.memory_key}{" "}
                      <span className="font-normal text-ink-secondary">({m.category})</span>
                    </p>
                    <p className="text-ink-secondary break-words">{m.memory_value}</p>
                  </div>
                  <button
                    type="button"
                    onClick={() => void handleDeleteMemory(m.id)}
                    className="rounded p-1 text-ink-secondary hover:bg-rose-500/20 hover:text-rose-300"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))
            )}
          </div>
        </div>
      </Drawer>

      {/* Private & Public Knowledge RAG Drawer */}
      <Drawer
        open={ragDrawerOpen}
        onClose={() => setRagDrawerOpen(false)}
        title="Kho tri thức & Tài liệu RAG"
      >
        <div className="space-y-4 text-xs">
          <p className="text-ink-secondary">
            Tải ghi chú hoặc hướng dẫn thương hiệu riêng của bạn lên RAG (chế độ{" "}
            <span className="font-mono">USER_PRIVATE</span> — chỉ tài khoản của bạn truy cập được).
          </p>

          <form onSubmit={(e) => void handleAddKnowledgeDoc(e)} className="space-y-2 rounded-2xl border vyro-border bg-elevated p-3">
            <input
              value={docTitle}
              onChange={(e) => setDocTitle(e.target.value)}
              placeholder="Tiêu đề tài liệu (vd: Brand Guidelines kênh Tech)"
              className="w-full rounded-xl border vyro-border bg-canvas px-2.5 py-1.5 outline-none"
            />
            <textarea
              value={docContent}
              onChange={(e) => setDocContent(e.target.value)}
              rows={4}
              placeholder="Nội dung chi tiết tối thiểu 10 ký tự..."
              className="w-full rounded-xl border vyro-border bg-canvas p-2.5 outline-none"
            />
            <Button size="sm" type="submit" loading={savingPanel} className="w-full">
              Nạp vào kho RAG
            </Button>
          </form>

          <div className="space-y-2">
            {docs.length === 0 ? (
              <p className="text-ink-secondary">Chưa có tài liệu nào.</p>
            ) : (
              docs.map((doc) => (
                <div
                  key={doc.id}
                  className="flex items-center justify-between gap-2 rounded-xl border vyro-border bg-elevated p-2.5"
                >
                  <div className="min-w-0">
                    <p className="truncate font-semibold">{doc.title}</p>
                    <p className="font-mono text-[10px] text-ink-secondary">
                      {doc.visibility} • {doc.chunk_count} chunks • {doc.status}
                    </p>
                  </div>
                  {doc.visibility === "USER_PRIVATE" && (
                    <button
                      type="button"
                      onClick={() => void handleDeleteDoc(doc.id)}
                      className="rounded p-1 text-ink-secondary hover:bg-rose-500/20 hover:text-rose-300"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  )}
                </div>
              ))
            )}
          </div>
        </div>
      </Drawer>
    </AppShell>
  );
}
