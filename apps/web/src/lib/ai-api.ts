import { API_BASE, apiFetch, getStoredTokens } from "@/lib/api-client";

export interface AIModelSpec {
  id: string;
  provider: string;
  display_name: string;
  category: string;
  supports_vision: boolean;
  supports_video: boolean;
  supports_streaming: boolean;
  max_output_tokens: number;
  available: boolean;
  is_default: boolean;
}

export interface AIModelsResponse {
  default_provider: string;
  default_model: string;
  models: AIModelSpec[];
}

export interface AIToolSpec {
  name: string;
  description: string;
  required_roles: string[];
  mutating: boolean;
  requires_hitl_confirmation: boolean;
  timeout_seconds: number;
  accessible: boolean;
}

export interface AIConversation {
  id: string;
  agent_type: string;
  title: string;
  provider: string;
  model: string;
  status: "ACTIVE" | "ARCHIVED";
  is_pinned: boolean;
  summary_text?: string | null;
  memory_enabled: boolean;
  last_message_at: string;
  created_at?: string | null;
}

export interface AIAttachmentInput {
  media_id?: string | null;
  kind: "IMAGE" | "VIDEO" | "DOCUMENT";
  name: string;
  text_excerpt?: string | null;
}

export interface AIMessage {
  id: string;
  role: "USER" | "ASSISTANT" | string;
  content: string;
  content_type: string;
  attachments: Record<string, unknown>[];
  structured_data: {
    memory_used?: boolean;
    rag_sources?: string[];
    guardrail_blocked?: boolean;
    multimodal_unsupported?: boolean;
    prompt_version?: string;
    pii_scrubbed?: boolean;
    [key: string]: unknown;
  };
  provider_used: string;
  model_used: string;
  tokens_in: number;
  tokens_out: number;
  created_at: string;
}

export interface AIKnowledgeDoc {
  id: string;
  title: string;
  visibility: "PUBLIC" | "USER_PRIVATE" | "ADMIN";
  source_type: string;
  status: string;
  chunk_count: number;
  created_at: string;
}

export interface AIUserMemory {
  id: string;
  memory_key: string;
  memory_value: string;
  category: "preference" | "style" | "audience" | "goal";
  consented: boolean;
  updated_at: string;
}

export interface AIUsageMe {
  requests_today: number;
  daily_limit: number;
  requests_month: number;
  tokens_today: number;
  tokens_month: number;
  estimated_cost_month_usd: number;
  monthly_budget_limit_usd: number;
  tier: string;
}

export interface AILimitsSummary {
  tier: string;
  requests_per_minute: number;
  daily_request_limit: number;
  max_output_tokens: number;
  max_concurrent_requests: number;
  max_attachment_size_mb: number;
  monthly_budget_limit_usd: number;
}

export interface CreatorToolEnvelope<T> {
  result: T;
  provider: string;
  model: string;
  calendar_id?: string | null;
}

export interface CreatorIdeaItem {
  index: number;
  title: string;
  hook: string;
  angle: string;
  audience: string;
  duration_sec: number;
  execution: string;
  cta: string;
}

export interface CreatorIdeasResult {
  platform: string;
  topic: string;
  disclaimer: string;
  ideas: CreatorIdeaItem[];
}

export interface CreatorScriptScene {
  scene: number;
  duration_sec: number;
  visual: string;
  voice_over: string;
  on_screen_text: string;
}

export interface CreatorScriptResult {
  topic: string;
  hook: string;
  opening: string;
  main_content: string;
  scenes: CreatorScriptScene[];
  voice_over: string;
  on_screen_text: string[];
  suggested_visual: string;
  cta: string;
  caption: string;
}

export interface CreatorCaptionsResult {
  topic: string;
  caption_type: string;
  tone: string;
  variants: Record<string, string>;
}

export interface CreatorHashtagsResult {
  platform: string;
  disclaimer: string;
  groups: {
    broad: string[];
    niche: string[];
    topic: string[];
    brand: string[];
  };
}

export interface CalendarDayItem {
  day: number;
  topic: string;
  platform: string;
  content_type: string;
  hook: string;
  publishing_suggestion: string;
  status: string;
  notes: string;
}

export interface CreatorCalendarResult {
  title: string;
  platform: string;
  days: number;
  items: CalendarDayItem[];
}

export interface SavedContentCalendar {
  id: string;
  title: string;
  platform: string;
  duration_days: number;
  items: CalendarDayItem[];
  created_at: string;
}

export interface CreatorRewriteResult {
  mode: string;
  original?: string;
  primary_output: string;
  variants: string[];
}

export interface CreatorVideoPlanScene {
  scene_index: number;
  start_ms: number;
  end_ms: number;
  duration_sec: number;
  camera_angle: string;
  visual_direction: string;
  voice_over: string;
  subtitle: string;
  music_suggestion: string;
  transition: string;
}

export interface CreatorVideoPlanResult {
  concept: string;
  duration_sec: number;
  scenes: CreatorVideoPlanScene[];
  editor_ready_overlays: {
    kind: string;
    content: string;
    start_ms: number;
    end_ms: number;
  }[];
}

export interface CreatorDraftHandoff {
  caption?: string;
  hashtags?: string[];
  scriptSummary?: string;
  subtitles?: { content: string; start_ms: number; end_ms: number }[];
}

const CREATOR_TEXT_HANDOFF_KEY = "vyro_ai_creator_text_handoff";

export function setCreatorTextHandoff(payload: CreatorDraftHandoff): void {
  if (typeof window !== "undefined") {
    window.sessionStorage.setItem(CREATOR_TEXT_HANDOFF_KEY, JSON.stringify(payload));
  }
}

export function consumeCreatorTextHandoff(): CreatorDraftHandoff | null {
  if (typeof window === "undefined") return null;
  const raw = window.sessionStorage.getItem(CREATOR_TEXT_HANDOFF_KEY);
  if (!raw) return null;
  window.sessionStorage.removeItem(CREATOR_TEXT_HANDOFF_KEY);
  try {
    return JSON.parse(raw) as CreatorDraftHandoff;
  } catch {
    return null;
  }
}

export function parseSseFrame(rawFrame: string): { event: string; data: unknown } | null {
  const lines = rawFrame.split(/\r?\n/);
  let eventName = "message";
  const dataLines: string[] = [];
  for (const line of lines) {
    if (line.startsWith("event:")) {
      eventName = line.slice(6).trim();
    } else if (line.startsWith("data:")) {
      dataLines.push(line.slice(5).trim());
    }
  }
  if (dataLines.length === 0) return null;
  const rawData = dataLines.join("\n");
  try {
    return { event: eventName, data: JSON.parse(rawData) as unknown };
  } catch {
    return { event: eventName, data: rawData };
  }
}

export async function streamAIChat(
  params: {
    conversation_id?: string | null;
    message: string;
    model?: string | null;
    use_rag?: boolean;
    attachments?: AIAttachmentInput[];
  },
  callbacks: {
    onMeta?: (conversationId: string) => void;
    onDelta: (delta: string) => void;
    onDone: (message: AIMessage) => void;
    onError: (message: string) => void;
  },
  signal?: AbortSignal
): Promise<void> {
  const { access } = getStoredTokens();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    Accept: "text/event-stream",
  };
  if (access) headers.Authorization = `Bearer ${access}`;

  const res = await fetch(`${API_BASE}/ai/chat/stream`, {
    method: "POST",
    headers,
    signal,
    body: JSON.stringify({
      conversation_id: params.conversation_id ?? null,
      message: params.message,
      model: params.model ?? null,
      stream: true,
      use_rag: params.use_rag ?? true,
      attachments: params.attachments ?? [],
    }),
  });

  if (!res.ok) {
    let errMsg = `Lỗi kết nối AI (${res.status})`;
    try {
      const parsed = (await res.json()) as { error?: { message?: string } };
      if (parsed.error?.message) errMsg = parsed.error.message;
    } catch {
      // keep default error message
    }
    callbacks.onError(errMsg);
    return;
  }

  if (!res.body) {
    callbacks.onError("Trình duyệt không hỗ trợ streaming response.");
    return;
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const frames = buffer.split("\n\n");
    buffer = frames.pop() ?? "";
    for (const frame of frames) {
      const parsed = parseSseFrame(frame);
      if (!parsed) continue;
      const payload = parsed.data as Record<string, unknown>;
      if (parsed.event === "meta" && typeof payload.conversation_id === "string") {
        callbacks.onMeta?.(payload.conversation_id);
      } else if (parsed.event === "delta" && typeof payload.delta === "string") {
        callbacks.onDelta(payload.delta);
      } else if (parsed.event === "done" && payload.message) {
        callbacks.onDone(payload.message as AIMessage);
      } else if (parsed.event === "error") {
        callbacks.onError(
          typeof payload.message === "string" ? payload.message : "Provider gặp sự cố."
        );
      }
    }
  }
}

export async function fetchAIModels() {
  return apiFetch<AIModelsResponse>("/ai/models");
}

export async function fetchAIConversations(params?: { status?: string; q?: string }) {
  const qs = new URLSearchParams();
  if (params?.status) qs.set("status", params.status);
  if (params?.q) qs.set("q", params.q);
  const query = qs.toString();
  return apiFetch<AIConversation[]>(`/ai/conversations${query ? `?${query}` : ""}`);
}
