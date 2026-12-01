"use client";

import {
  Bot,
  Check,
  Copy,
  MessageSquarePlus,
  Send,
  ShieldCheck,
  Sparkles,
  Trash2,
} from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { AppShell } from "@/components/shell/AppShell";
import { Button } from "@/components/ui/Button";
import { API_BASE, apiFetch, getStoredTokens } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-store";

interface AIThread {
  id: string;
  agent_type: string;
  title: string;
  memory_enabled: boolean;
  last_message_at: string;
}

interface AIMessage {
  id: string;
  role: string;
  content: string;
  structured_data?: {
    memory_used?: boolean;
    rag_sources?: string[];
    guardrail_blocked?: boolean;
  };
  model_used: string;
  created_at: string;
}

const QUICK_PROMPTS = [
  "Giới hạn tải ảnh và video trên VYRO là bao nhiêu?",
  "Creative Studio có những công cụ chỉnh sửa nào?",
  "Cách tắt AI Memory trong cài đặt quyền riêng tư?",
  "Cổng xác nhận HITL bảo vệ tài khoản như thế nào?",
];

export default function AIChatPage() {
  const router = useRouter();
  const { user, loading: authLoading } = useAuth();
  const [threads, setThreads] = useState<AIThread[]>([]);
  const [activeThread, setActiveThread] = useState<AIThread | null>(null);
  const [messages, setMessages] = useState<AIMessage[]>([]);
  const [input, setInput] = useState("");
  const [streamingText, setStreamingText] = useState("");
  const [sending, setSending] = useState(false);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadThreads = useCallback(async () => {
    const res = await apiFetch<AIThread[]>("/ai/threads");
    if (res.success && res.data) {
      setThreads(res.data);
      if (res.data.length > 0 && !activeThread) {
        setActiveThread(res.data[0]);
      }
    }
  }, [activeThread]);

  const loadMessages = useCallback(async (threadId: string) => {
    const res = await apiFetch<AIMessage[]>(`/ai/threads/${threadId}/messages`);
    if (res.success && res.data) {
      setMessages(res.data);
    }
  }, []);

  useEffect(() => {
    if (!authLoading && !user) {
      router.replace("/login");
    }
  }, [authLoading, user, router]);

  useEffect(() => {
    if (user) {
      void loadThreads();
    }
  }, [user, loadThreads]);

  useEffect(() => {
    if (activeThread) {
      void loadMessages(activeThread.id);
    } else {
      setMessages([]);
    }
  }, [activeThread, loadMessages]);

  const createNewThread = async (): Promise<AIThread | null> => {
    setError(null);
    const res = await apiFetch<AIThread>("/ai/threads", {
      method: "POST",
      body: JSON.stringify({ agent_type: "CHATBOT", title: "Hỏi đáp VYRO AI" }),
    });
    if (!res.success || !res.data) {
      setError(res.error?.message || "Không thể tạo hội thoại AI.");
      return null;
    }
    const created = res.data;
    setThreads((prev) => [created, ...prev]);
    setActiveThread(created);
    return created;
  };

  const handleDeleteThread = async (threadId: string) => {
    await apiFetch(`/ai/threads/${threadId}`, { method: "DELETE" });
    setThreads((prev) => prev.filter((t) => t.id !== threadId));
    if (activeThread?.id === threadId) {
      setActiveThread(null);
    }
  };

  const sendMessage = async (textToSend?: string) => {
    const content = (textToSend ?? input).trim();
    if (!content || sending) return;
    setError(null);
    setSending(true);
    setStreamingText("");

    let targetThread = activeThread;
    if (!targetThread) {
      targetThread = await createNewThread();
      if (!targetThread) {
        setSending(false);
        return;
      }
    }

    if (!textToSend) setInput("");
    const optimisticUserMsg: AIMessage = {
      id: `local-${Date.now()}`,
      role: "USER",
      content,
      model_used: "user-input",
      created_at: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, optimisticUserMsg]);

    try {
      const { access } = getStoredTokens();
      const resp = await fetch(`${API_BASE}/ai/threads/${targetThread.id}/chat`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...(access ? { Authorization: `Bearer ${access}` } : {}),
        },
        body: JSON.stringify({ message: content, stream: true }),
      });

      if (!resp.ok || !resp.body) {
        const fallbackRes = await apiFetch<AIMessage>(`/ai/threads/${targetThread.id}/chat`, {
          method: "POST",
          body: JSON.stringify({ message: content, stream: false }),
        });
        if (!fallbackRes.success || !fallbackRes.data) {
          setError(fallbackRes.error?.message || "Lỗi khi gọi AI Chatbot.");
        } else {
          await loadMessages(targetThread.id);
        }
        return;
      }

      const reader = resp.body.getReader();
      const decoder = new TextDecoder("utf-8");
      let buffer = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const events = buffer.split("\n\n");
        buffer = events.pop() ?? "";
        for (const block of events) {
          const lines = block.split("\n");
          const eventLine = lines.find((l) => l.startsWith("event:"));
          const dataLine = lines.find((l) => l.startsWith("data:"));
          if (!dataLine) continue;
          const eventName = eventLine?.slice(6).trim();
          const parsed = JSON.parse(dataLine.slice(5).trim()) as {
            delta?: string;
            message?: AIMessage;
          };
          if (eventName === "delta" && parsed.delta) {
            setStreamingText((prev) => prev + parsed.delta);
          } else if (eventName === "done") {
            setStreamingText("");
            await loadMessages(targetThread.id);
          }
        }
      }
    } catch {
      setError("Mất kết nối stream AI, vui lòng thử lại.");
    } finally {
      setSending(false);
    }
  };

  const handleCopy = async (id: string, text: string) => {
    await navigator.clipboard.writeText(text);
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 1500);
  };

  return (
    <AppShell activeNav="ai">
      <div className="mx-auto max-w-6xl px-4 py-6 space-y-5">
        <header className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="font-display text-2xl font-bold flex items-center gap-2">
              <Bot className="h-6 w-6 text-brand-pulse" />
              VYRO AI Chatbot (RAG &amp; Streaming)
            </h1>
            <p className="text-xs text-ink-secondary mt-1">
              Hỏi đáp tài liệu VYRO chính thức, bảo vệ PII và tuân thủ cài đặt AI Memory.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <Link
              href="/ai/studio"
              className="rounded-xl border vyro-border bg-surface px-3.5 py-2 text-xs font-medium text-ink-secondary hover:text-ink-primary flex items-center gap-1.5"
            >
              <Sparkles className="h-3.5 w-3.5 text-brand-indigo" />
              Mở AI Studio (8 Agents)
            </Link>
            <Button size="sm" onClick={() => void createNewThread()}>
              <MessageSquarePlus className="h-4 w-4" /> Hội thoại mới
            </Button>
          </div>
        </header>

        <div className="grid gap-5 lg:grid-cols-12">
          <aside className="lg:col-span-4 rounded-3xl border vyro-border bg-surface p-4 space-y-3 h-fit">
            <div className="flex items-center justify-between text-xs text-ink-secondary">
              <span className="font-semibold uppercase tracking-wide">Hội thoại của bạn</span>
              <span className="font-mono">{threads.length}</span>
            </div>
            {threads.length === 0 ? (
              <p className="text-xs text-ink-secondary py-4 text-center">
                Chưa có hội thoại nào. Hãy chọn prompt gợi ý bên phải để bắt đầu!
              </p>
            ) : (
              <div className="space-y-1.5 max-h-[420px] overflow-y-auto">
                {threads.map((t) => (
                  <div
                    key={t.id}
                    className={`flex items-center justify-between rounded-xl px-3 py-2.5 text-xs border transition-colors ${
                      activeThread?.id === t.id
                        ? "border-brand-indigo bg-brand-indigo/15 text-ink-primary"
                        : "vyro-border bg-elevated text-ink-secondary hover:text-ink-primary"
                    }`}
                  >
                    <button
                      type="button"
                      onClick={() => setActiveThread(t)}
                      className="flex-1 text-left truncate font-medium"
                    >
                      {t.title}
                    </button>
                    <button
                      type="button"
                      aria-label="Xóa hội thoại"
                      onClick={() => void handleDeleteThread(t.id)}
                      className="ml-2 text-ink-secondary hover:text-red-400"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            )}
          </aside>

          <section className="lg:col-span-8 rounded-3xl border vyro-border bg-surface p-5 flex flex-col min-h-[540px]">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b vyro-border pb-3 mb-4">
              <div className="flex items-center gap-2 text-xs">
                <ShieldCheck className="h-4 w-4 text-brand-pulse" />
                <span>
                  AI Memory:{" "}
                  <strong className="text-ink-primary">
                    {activeThread ? (activeThread.memory_enabled ? "Đang bật" : "Đã tắt") : "Tự động theo Cài đặt"}
                  </strong>
                </span>
              </div>
              <Link href="/settings" className="text-xs text-brand-pulse hover:underline">
                Đổi trong Cài đặt quyền riêng tư
              </Link>
            </div>

            {messages.length === 0 && !streamingText && (
              <div className="my-auto space-y-4 text-center py-6">
                <p className="text-sm text-ink-secondary">
                  Chọn nhanh một câu hỏi phổ biến hoặc nhập yêu cầu bên dưới:
                </p>
                <div className="grid gap-2 sm:grid-cols-2">
                  {QUICK_PROMPTS.map((q) => (
                    <button
                      key={q}
                      type="button"
                      onClick={() => void sendMessage(q)}
                      className="rounded-2xl border vyro-border bg-elevated p-3 text-left text-xs text-ink-primary hover:border-brand-indigo/60 transition-colors"
                    >
                      {q}
                    </button>
                  ))}
                </div>
              </div>
            )}

            <div className="flex-1 space-y-3 overflow-y-auto max-h-[420px] pr-1">
              {messages.map((m) => (
                <div
                  key={m.id}
                  className={`rounded-2xl p-3.5 text-sm space-y-2 ${
                    m.role === "USER"
                      ? "ml-8 bg-brand-indigo/20 border border-brand-indigo/30"
                      : "mr-4 bg-elevated border vyro-border"
                  }`}
                >
                  <div className="flex items-center justify-between text-[11px] font-mono text-ink-secondary">
                    <span>{m.role === "USER" ? "Bạn" : `VYRO AI • ${m.model_used}`}</span>
                    {m.role !== "USER" && (
                      <button
                        type="button"
                        onClick={() => void handleCopy(m.id, m.content)}
                        className="inline-flex items-center gap-1 hover:text-ink-primary"
                      >
                        {copiedId === m.id ? (
                          <Check className="h-3 w-3 text-green-400" />
                        ) : (
                          <Copy className="h-3 w-3" />
                        )}
                        Sao chép
                      </button>
                    )}
                  </div>
                  <p className="whitespace-pre-wrap leading-relaxed">{m.content}</p>
                  {m.structured_data?.rag_sources && m.structured_data.rag_sources.length > 0 && (
                    <div className="flex flex-wrap gap-1.5 pt-1">
                      {m.structured_data.rag_sources.map((src) => (
                        <span
                          key={src}
                          className="rounded-full bg-brand-pulse/15 px-2 py-0.5 text-[10px] font-mono text-brand-pulse"
                        >
                          RAG: {src}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              ))}
              {streamingText && (
                <div className="mr-4 rounded-2xl border vyro-border bg-elevated p-3.5 text-sm">
                  <p className="text-[11px] font-mono text-brand-pulse mb-1">Đang trả lời...</p>
                  <p className="whitespace-pre-wrap">{streamingText}</p>
                </div>
              )}
            </div>

            {error && (
              <div className="mt-3 rounded-xl border border-red-500/40 bg-red-500/10 px-3 py-2 text-xs text-red-300">
                {error}
              </div>
            )}

            <form
              onSubmit={(e) => {
                e.preventDefault();
                void sendMessage();
              }}
              className="mt-4 flex gap-2"
            >
              <input
                type="text"
                value={input}
                onChange={(e) => setInput(e.target.value)}
                placeholder="Nhập câu hỏi cho VYRO AI..."
                className="flex-1 rounded-xl border vyro-border bg-elevated px-3.5 py-2.5 text-sm focus:border-brand-indigo focus:outline-none"
              />
              <Button type="submit" loading={sending}>
                <Send className="h-4 w-4" /> Gửi
              </Button>
            </form>
          </section>
        </div>
      </div>
    </AppShell>
  );
}
