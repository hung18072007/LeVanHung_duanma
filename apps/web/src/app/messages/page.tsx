"use client";

import {
  Archive,
  ArrowLeft,
  Check,
  CheckCheck,
  Edit3,
  FileText,
  Forward,
  Info,
  Mic,
  Paperclip,
  Pin,
  Plus,
  Reply,
  RotateCcw,
  Search,
  Send,
  Smile,
  Square,
  Trash2,
  Users,
  X,
} from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";

import { ConversationDetailsPanel } from "@/components/messages/ConversationDetailsDrawer";
import { AppShell } from "@/components/shell/AppShell";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { Modal } from "@/components/ui/Modal";
import { Drawer } from "@/components/ui/Overlay";
import { Skeleton } from "@/components/ui/Skeleton";
import { useToast } from "@/components/ui/Toast";
import { apiFetch, type SearchResultOut, type UserSummary } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-store";
import {
  type ChatMediaKind,
  type ConversationItem,
  type MessageItem,
  parseUtcDate,
  uploadChatMediaToPipeline,
} from "@/lib/messaging-api";
import { useRealtime } from "@/lib/realtime-store";
import { wsClient } from "@/lib/ws-client";

const QUICK_EMOJIS = ["👍", "❤️", "😂", "😮", "😢", "🔥", "🎉", "👏"];

function MessengerWorkspace() {
  const searchParams = useSearchParams();
  const initialConvParam = searchParams.get("conversationId");
  const { user, loading: authLoading } = useAuth();
  const { wsStatus, refreshBadges } = useRealtime();
  const { pushToast } = useToast();

  const [conversations, setConversations] = useState<ConversationItem[]>([]);
  const [loadingConvs, setLoadingConvs] = useState(true);
  const [convSearch, setConvSearch] = useState("");
  const [convFilter, setConvFilter] = useState<"all" | "unread" | "archived">("all");
  const [selectedConvId, setSelectedConvId] = useState<string | null>(initialConvParam);

  const [messages, setMessages] = useState<MessageItem[]>([]);
  const [loadingMsgs, setLoadingMsgs] = useState(false);
  const [hasOlder, setHasOlder] = useState(true);
  const [loadingOlder, setLoadingOlder] = useState(false);

  const [msgText, setMsgText] = useState("");
  const [replyTo, setReplyTo] = useState<MessageItem | null>(null);
  const [editingMsg, setEditingMsg] = useState<MessageItem | null>(null);
  const [emojiMenuForMsgId, setEmojiMenuForMsgId] = useState<string | null>(null);
  const [composerEmojiOpen, setComposerEmojiOpen] = useState(false);
  const [typingUsers, setTypingUsers] = useState<Record<string, boolean>>({});
  const [sending, setSending] = useState(false);
  const [uploadPct, setUploadPct] = useState<number | null>(null);

  // Voice recording
  const [recording, setRecording] = useState(false);
  const [recordSeconds, setRecordSeconds] = useState(0);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const audioChunksRef = useRef<Blob[]>([]);
  const recordTimerRef = useRef<ReturnType<typeof setInterval> | null>(null);

  // Search messages in active conversation
  const [msgSearchOpen, setMsgSearchOpen] = useState(false);
  const [msgSearchQuery, setMsgSearchQuery] = useState("");
  const [msgSearchResults, setMsgSearchResults] = useState<MessageItem[]>([]);

  // Details panel (desktop + mobile drawer)
  const [detailsOpen, setDetailsOpen] = useState(true);
  const [mobileDetailsOpen, setMobileDetailsOpen] = useState(false);

  // Forward modal
  const [forwardMsg, setForwardMsg] = useState<MessageItem | null>(null);

  // New Chat Modal
  const [newChatOpen, setNewChatOpen] = useState(false);
  const [userQuery, setUserQuery] = useState("");
  const [foundUsers, setFoundUsers] = useState<UserSummary[]>([]);
  const [pickedUsers, setPickedUsers] = useState<UserSummary[]>([]);
  const [groupTitle, setGroupTitle] = useState("");

  const bottomRef = useRef<HTMLDivElement | null>(null);
  const messageRefs = useRef<Record<string, HTMLDivElement | null>>({});
  const selectedConvIdRef = useRef<string | null>(selectedConvId);
  const typingTimeoutRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    selectedConvIdRef.current = selectedConvId;
  }, [selectedConvId]);

  useEffect(() => {
    if (initialConvParam) {
      setSelectedConvId(initialConvParam);
    }
  }, [initialConvParam]);

  const loadConversations = useCallback(async () => {
    const params = new URLSearchParams();
    if (convSearch.trim()) params.set("q", convSearch.trim());
    params.set("archived", convFilter === "archived" ? "true" : "false");
    const res = await apiFetch<ConversationItem[]>(`/conversations?${params.toString()}`);
    if (res.success && res.data) {
      setConversations(res.data);
    }
    setLoadingConvs(false);
  }, [convFilter, convSearch]);

  const loadMessages = useCallback(
    async (convId: string) => {
      setLoadingMsgs(true);
      const res = await apiFetch<MessageItem[]>(`/conversations/${convId}/messages?limit=40`);
      if (res.success && res.data) {
        setMessages(res.data);
        setHasOlder(res.data.length >= 40);
        const last = res.data[res.data.length - 1];
        if (last) {
          void apiFetch(`/conversations/${convId}/read`, {
            method: "POST",
            body: JSON.stringify({ message_id: last.id, device_id: "vyro-web" }),
          }).then(() => refreshBadges());
        }
      }
      setLoadingMsgs(false);
    },
    [refreshBadges]
  );

  const loadOlderMessages = async () => {
    if (!selectedConvId || loadingOlder || !hasOlder || messages.length === 0) return;
    setLoadingOlder(true);
    const oldestId = messages[0].id;
    const res = await apiFetch<MessageItem[]>(
      `/conversations/${selectedConvId}/messages?limit=30&before_id=${oldestId}`
    );
    if (res.success && res.data) {
      setHasOlder(res.data.length >= 30);
      if (res.data.length > 0) {
        setMessages((prev) => {
          const existing = new Set(prev.map((m) => m.id));
          return [...res.data!.filter((m) => !existing.has(m.id)), ...prev];
        });
      }
    }
    setLoadingOlder(false);
  };

  useEffect(() => {
    if (!user) return;
    void loadConversations();
  }, [loadConversations, user]);

  useEffect(() => {
    if (!user) return;
    const unsubEvents = wsClient.subscribe((ev) => {
      const currentConvId = selectedConvIdRef.current;

      if (ev.event_type === "message:new" || ev.event_type === "message.new") {
        const msg = ev.payload as unknown as MessageItem;
        if (msg.conversation_id === currentConvId) {
          setMessages((prev) => {
            const withoutOptimistic = prev.filter((m) => m.client_msg_id !== msg.client_msg_id);
            return withoutOptimistic.some((m) => m.id === msg.id)
              ? withoutOptimistic
              : [...withoutOptimistic, msg];
          });
          if (msg.sender_id !== user.id) {
            void apiFetch(`/conversations/${msg.conversation_id}/read`, {
              method: "POST",
              body: JSON.stringify({ message_id: msg.id, device_id: "vyro-web" }),
            }).then(() => refreshBadges());
          }
        }
        void loadConversations();
      } else if (ev.event_type === "message:updated") {
        const updated = ev.payload as unknown as MessageItem;
        if (updated.conversation_id === currentConvId) {
          setMessages((prev) => prev.map((m) => (m.id === updated.id ? updated : m)));
        }
        void loadConversations();
      } else if (ev.event_type === "message:deleted") {
        const mid = String(ev.payload.id || ev.payload.message_id || "");
        const cid = String(ev.payload.conversation_id || ev.conversation_id || "");
        if (cid === currentConvId && mid) {
          setMessages((prev) =>
            prev.map((m) =>
              m.id === mid
                ? {
                    ...m,
                    body: "",
                    attachments: [],
                    reactions: [],
                    is_pinned: false,
                    unsent_at: String(ev.payload.unsent_at || new Date().toISOString()),
                  }
                : m
            )
          );
        }
        void loadConversations();
      } else if (ev.event_type === "message:reaction") {
        const cid = String(ev.payload.conversation_id || ev.conversation_id || "");
        const mid = String(ev.payload.message_id || "");
        const reactions = (ev.payload.reactions as MessageItem["reactions"]) || [];
        if (cid === currentConvId && mid) {
          setMessages((prev) =>
            prev.map((m) =>
              m.id === mid
                ? {
                    ...m,
                    reactions: reactions.map((r) => ({
                      ...r,
                      reacted_by_me: r.user_ids?.includes(user.id) ?? false,
                    })),
                  }
                : m
            )
          );
        }
      } else if (ev.event_type === "message:delivered") {
        const cid = String(ev.payload.conversation_id || "");
        const mids = (ev.payload.message_ids as string[]) || [];
        if (cid === currentConvId && mids.length > 0) {
          setMessages((prev) =>
            prev.map((m) =>
              mids.includes(m.id) && m.status === "SENT" ? { ...m, status: "DELIVERED" } : m
            )
          );
        }
      } else if (
        ev.event_type === "message:read" ||
        ev.event_type === "message.read_receipt"
      ) {
        const cid = String(ev.payload.conversation_id || "");
        const readerId = String(ev.payload.user_id || "");
        if (cid === currentConvId && readerId && readerId !== user.id) {
          setMessages((prev) =>
            prev.map((m) =>
              m.sender_id === user.id
                ? {
                    ...m,
                    status: "READ",
                    read_by_user_ids: m.read_by_user_ids.includes(readerId)
                      ? m.read_by_user_ids
                      : [...m.read_by_user_ids, readerId],
                  }
                : m
            )
          );
        }
        void loadConversations();
      } else if (
        ev.event_type === "message:typing" ||
        ev.event_type === "typing.start" ||
        ev.event_type === "typing.stop"
      ) {
        const cid = String(ev.payload.conversation_id || ev.conversation_id || "");
        const uid = String(ev.payload.user_id || "");
        const isTyping =
          ev.event_type === "message:typing"
            ? Boolean(ev.payload.is_typing)
            : ev.event_type === "typing.start";
        if (cid === currentConvId && uid && uid !== user.id) {
          setTypingUsers((prev) => ({ ...prev, [uid]: isTyping }));
        }
      } else if (
        ev.event_type === "user:online" ||
        ev.event_type === "user:offline" ||
        ev.event_type === "conversation:created" ||
        ev.event_type === "conversation:updated" ||
        ev.event_type === "conversation:member_added" ||
        ev.event_type === "conversation:member_removed"
      ) {
        void loadConversations();
      }
    });
    return () => unsubEvents();
  }, [loadConversations, refreshBadges, user]);

  useEffect(() => {
    if (selectedConvId && user) {
      setTypingUsers({});
      setReplyTo(null);
      setEditingMsg(null);
      setMsgSearchOpen(false);
      setMsgSearchResults([]);
      void loadMessages(selectedConvId);
    }
  }, [loadMessages, selectedConvId, user]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length, selectedConvId]);

  useEffect(() => {
    if (!userQuery.trim()) {
      setFoundUsers([]);
      return;
    }
    const t = setTimeout(async () => {
      const res = await apiFetch<SearchResultOut>(
        `/search?q=${encodeURIComponent(userQuery.trim())}&type=users&limit=10`
      );
      setFoundUsers(res.success && res.data ? res.data.users.filter((u) => u.id !== user?.id) : []);
    }, 250);
    return () => clearTimeout(t);
  }, [user?.id, userQuery]);

  const activeConv = useMemo(
    () => conversations.find((c) => c.id === selectedConvId) ?? null,
    [conversations, selectedConvId]
  );

  const visibleConversations = useMemo(() => {
    if (convFilter === "unread") {
      return conversations.filter((c) => c.unread_count > 0);
    }
    return conversations;
  }, [convFilter, conversations]);

  const getConvTitle = (c: ConversationItem) => {
    if (c.conv_type === "GROUP") return c.title || "Nhóm chat";
    const other = c.members.find((m) => m.user_id !== user?.id);
    return other?.display_name || other?.username || "Hội thoại";
  };

  const isPeerOnline = (c: ConversationItem) => {
    return c.members.some((m) => m.user_id !== user?.id && m.is_online);
  };

  const jumpToMessage = (messageId: string) => {
    const el = messageRefs.current[messageId];
    if (el) {
      el.scrollIntoView({ behavior: "smooth", block: "center" });
      el.classList.add("ring-2", "ring-brand-pulse");
      setTimeout(() => el.classList.remove("ring-2", "ring-brand-pulse"), 1600);
    } else {
      pushToast("Tin nhắn nằm ở trang cũ hơn — hãy cuộn lên tải thêm.", "info");
    }
  };

  const sendTyping = (isTyping: boolean) => {
    if (!selectedConvId) return;
    wsClient.send(
      "message:typing",
      { conversation_id: selectedConvId, is_typing: isTyping },
      selectedConvId
    );
  };

  const handleSendText = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedConvId || !user || !msgText.trim() || sending) return;
    const body = msgText.trim();

    if (editingMsg) {
      setSending(true);
      const res = await apiFetch<MessageItem>(`/messages/${editingMsg.id}`, {
        method: "PATCH",
        body: JSON.stringify({ body }),
      });
      setSending(false);
      if (!res.success || !res.data) {
        pushToast(res.error?.message || "Không thể chỉnh sửa tin nhắn.", "error");
        return;
      }
      setMessages((prev) => prev.map((m) => (m.id === editingMsg.id ? res.data! : m)));
      setEditingMsg(null);
      setMsgText("");
      return;
    }

    const clientMsgId = crypto.randomUUID();
    const optimistic: MessageItem = {
      id: `opt-${clientMsgId}`,
      conversation_id: selectedConvId,
      sender_id: user.id,
      sender_username: user.username,
      sender_display_name: user.display_name,
      message_type: "TEXT",
      body,
      status: "SENDING",
      reply_to_message_id: replyTo?.id ?? null,
      reply_to: replyTo
        ? {
            id: replyTo.id,
            sender_id: replyTo.sender_id,
            sender_username: replyTo.sender_username,
            sender_display_name: replyTo.sender_display_name,
            message_type: replyTo.message_type,
            body: replyTo.body,
            is_unsent: Boolean(replyTo.unsent_at),
          }
        : null,
      client_msg_id: clientMsgId,
      attachments: [],
      reactions: [],
      is_pinned: false,
      delivered_count: 0,
      read_count: 0,
      read_by_user_ids: [],
      created_at: new Date().toISOString(),
      _optimistic: true,
    };

    const replyId = replyTo?.id ?? null;
    setMessages((prev) => [...prev, optimistic]);
    setMsgText("");
    setReplyTo(null);
    sendTyping(false);

    setSending(true);
    const res = await apiFetch<MessageItem>(`/conversations/${selectedConvId}/messages`, {
      method: "POST",
      body: JSON.stringify({
        client_msg_id: clientMsgId,
        message_type: "TEXT",
        body,
        reply_to_message_id: replyId,
      }),
    });
    setSending(false);

    if (!res.success || !res.data) {
      setMessages((prev) => prev.filter((m) => m.client_msg_id !== clientMsgId));
      setMsgText(body);
      pushToast(res.error?.message || "Gửi tin nhắn thất bại — đã hoàn tác.", "error");
      return;
    }

    setMessages((prev) => {
      const filtered = prev.filter((m) => m.client_msg_id !== clientMsgId && m.id !== res.data!.id);
      return [...filtered, res.data!];
    });
    void loadConversations();
  };

  const handleUploadAttachment = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file || !selectedConvId) return;

    const kind: ChatMediaKind = file.type.startsWith("image/")
      ? "IMAGE"
      : file.type.startsWith("video/")
      ? "VIDEO"
      : file.type.startsWith("audio/")
      ? "AUDIO"
      : "DOCUMENT";
    const msgType =
      kind === "AUDIO" ? "VOICE" : kind === "IMAGE" || kind === "VIDEO" ? "MEDIA" : "FILE";

    setUploadPct(5);
    const up = await uploadChatMediaToPipeline(file, file.name, kind, (pct) => setUploadPct(pct));
    setUploadPct(null);
    if ("error" in up) {
      pushToast(up.error, "error");
      return;
    }

    const res = await apiFetch<MessageItem>(`/conversations/${selectedConvId}/messages`, {
      method: "POST",
      body: JSON.stringify({
        client_msg_id: crypto.randomUUID(),
        message_type: msgType,
        body: kind === "DOCUMENT" ? file.name : "",
        attachment_media_ids: [up.mediaId],
      }),
    });
    if (!res.success || !res.data) {
      pushToast(res.error?.message || "Không thể gửi tệp đính kèm.", "error");
      return;
    }
    setMessages((prev) => (prev.some((m) => m.id === res.data!.id) ? prev : [...prev, res.data!]));
    void loadConversations();
  };

  const startVoiceRecording = async () => {
    if (!selectedConvId || recording) return;
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      pushToast("Trình duyệt không hỗ trợ ghi âm trực tiếp.", "error");
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const recorder = new MediaRecorder(stream);
      audioChunksRef.current = [];
      recorder.ondataavailable = (ev) => {
        if (ev.data.size > 0) audioChunksRef.current.push(ev.data);
      };
      recorder.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop());
        if (recordTimerRef.current) clearInterval(recordTimerRef.current);
        const blob = new Blob(audioChunksRef.current, { type: recorder.mimeType || "audio/webm" });
        setRecording(false);
        setRecordSeconds(0);
        if (blob.size < 100 || !selectedConvIdRef.current) return;
        setUploadPct(10);
        const up = await uploadChatMediaToPipeline(
          blob,
          `voice_${Date.now()}.webm`,
          "AUDIO",
          (pct) => setUploadPct(pct)
        );
        setUploadPct(null);
        if ("error" in up) {
          pushToast(up.error, "error");
          return;
        }
        const sent = await apiFetch<MessageItem>(
          `/conversations/${selectedConvIdRef.current}/messages`,
          {
            method: "POST",
            body: JSON.stringify({
              client_msg_id: crypto.randomUUID(),
              message_type: "VOICE",
              body: "",
              attachment_media_ids: [up.mediaId],
            }),
          }
        );
        if (sent.success && sent.data) {
          setMessages((prev) =>
            prev.some((m) => m.id === sent.data!.id) ? prev : [...prev, sent.data!]
          );
          void loadConversations();
        }
      };
      mediaRecorderRef.current = recorder;
      recorder.start();
      setRecording(true);
      setRecordSeconds(0);
      recordTimerRef.current = setInterval(() => setRecordSeconds((s) => s + 1), 1000);
    } catch {
      pushToast("Không thể truy cập micro — hãy kiểm tra quyền trình duyệt.", "error");
    }
  };

  const stopVoiceRecording = () => {
    mediaRecorderRef.current?.stop();
  };

  const toggleReaction = async (m: MessageItem, emoji: string) => {
    const existing = m.reactions.find((r) => r.emoji === emoji && r.reacted_by_me);
    const res = await apiFetch<MessageItem>(
      existing
        ? `/messages/${m.id}/reactions?emoji=${encodeURIComponent(emoji)}`
        : `/messages/${m.id}/reactions`,
      {
        method: existing ? "DELETE" : "POST",
        body: existing ? undefined : JSON.stringify({ emoji }),
      }
    );
    setEmojiMenuForMsgId(null);
    if (res.success && res.data) {
      setMessages((prev) => prev.map((x) => (x.id === m.id ? res.data! : x)));
    }
  };

  const handleUnsendOrDelete = async (m: MessageItem, scope: "unsend" | "for_me") => {
    const res = await apiFetch(`/messages/${m.id}?scope=${scope}`, { method: "DELETE" });
    if (!res.success) {
      pushToast(res.error?.message || "Không thể thực hiện thao tác.", "error");
      return;
    }
    if (scope === "for_me") {
      setMessages((prev) => prev.filter((x) => x.id !== m.id));
    } else {
      setMessages((prev) =>
        prev.map((x) =>
          x.id === m.id
            ? { ...x, body: "", attachments: [], reactions: [], unsent_at: new Date().toISOString() }
            : x
        )
      );
    }
    void loadConversations();
  };

  const handlePinToggle = async (m: MessageItem) => {
    const res = await apiFetch<MessageItem>(`/messages/${m.id}/pin`, {
      method: m.is_pinned ? "DELETE" : "POST",
    });
    if (!res.success) {
      pushToast(res.error?.message || "Không thể ghim tin nhắn.", "error");
      return;
    }
    if (res.data) {
      setMessages((prev) => prev.map((x) => (x.id === m.id ? res.data! : x)));
    }
    void loadConversations();
  };

  const handleForwardTo = async (targetConvId: string) => {
    if (!forwardMsg) return;
    const res = await apiFetch<MessageItem>(`/conversations/${targetConvId}/messages`, {
      method: "POST",
      body: JSON.stringify({
        client_msg_id: crypto.randomUUID(),
        message_type: forwardMsg.message_type === "POST_SHARE" ? "POST_SHARE" : "TEXT",
        body: forwardMsg.body || "[Tin nhắn chuyển tiếp]",
        forwarded_from_message_id: forwardMsg.id,
        shared_post_id: forwardMsg.shared_post_id,
      }),
    });
    setForwardMsg(null);
    if (!res.success) {
      pushToast(res.error?.message || "Không thể chuyển tiếp tin nhắn.", "error");
      return;
    }
    pushToast("Đã chuyển tiếp tin nhắn.", "success");
    void loadConversations();
  };

  const handleCreateConversation = async () => {
    if (pickedUsers.length === 0) return;
    const isGroup = pickedUsers.length > 1 || Boolean(groupTitle.trim());
    const res = await apiFetch<ConversationItem>("/conversations", {
      method: "POST",
      body: JSON.stringify({
        conv_type: isGroup ? "GROUP" : "DIRECT",
        participant_ids: pickedUsers.map((u) => u.id),
        title: isGroup ? groupTitle.trim() || "Nhóm VYRO" : null,
      }),
    });
    if (!res.success || !res.data) {
      pushToast(res.error?.message || "Không thể tạo cuộc trò chuyện.", "error");
      return;
    }
    setNewChatOpen(false);
    setPickedUsers([]);
    setGroupTitle("");
    await loadConversations();
    setSelectedConvId(res.data.id);
  };

  const runMessageSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedConvId || !msgSearchQuery.trim()) return;
    const res = await apiFetch<MessageItem[]>(
      `/conversations/${selectedConvId}/messages/search?q=${encodeURIComponent(msgSearchQuery.trim())}`
    );
    if (res.success && res.data) {
      setMsgSearchResults(res.data);
    }
  };

  if (authLoading) {
    return (
      <AppShell activeNav="messages" hideRightPanel fullHeight>
        <div className="p-6">
          <Skeleton className="h-[75dvh] w-full rounded-3xl" />
        </div>
      </AppShell>
    );
  }

  if (!user) {
    return (
      <AppShell activeNav="messages" hideRightPanel>
        <div className="mx-auto max-w-md p-8 text-center space-y-4">
          <p className="font-display text-xl font-semibold">Đăng nhập để sử dụng VYRO Messenger</p>
          <Link href="/login" className="inline-block">
            <Button>Đăng nhập</Button>
          </Link>
        </div>
      </AppShell>
    );
  }

  const anyTyping = Object.values(typingUsers).some(Boolean);
  const gridColsClass =
    activeConv && detailsOpen ? "md:grid-cols-12 xl:grid-cols-12" : "md:grid-cols-12";

  return (
    <AppShell activeNav="messages" hideRightPanel fullHeight>
      <div className="flex h-full flex-col overflow-hidden">
        {wsStatus === "reconnecting" && (
          <div className="shrink-0 bg-amber-500/20 px-4 py-1 text-center text-xs text-amber-200">
            Đang kết nối lại WebSocket realtime...
          </div>
        )}

        <div className={`flex-1 min-h-0 grid ${gridColsClass} overflow-hidden`}>
        {/* Left Conversation Sidebar */}
        <aside
          className={`md:col-span-4 xl:col-span-3 border-r vyro-border bg-surface flex flex-col min-h-0 ${
            selectedConvId ? "hidden md:flex" : "flex"
          }`}
        >
          <div className="border-b vyro-border px-4 py-3.5 space-y-3">
            <div className="flex items-center justify-between">
              <h1 className="font-display text-lg font-bold">Tin nhắn</h1>
              <Button size="sm" variant="secondary" onClick={() => setNewChatOpen(true)}>
                <Plus className="h-4 w-4" /> Mới
              </Button>
            </div>
            <div className="relative">
              <Search className="h-3.5 w-3.5 text-ink-secondary absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                value={convSearch}
                onChange={(e) => setConvSearch(e.target.value)}
                placeholder="Tìm hội thoại..."
                className="w-full rounded-xl border vyro-border bg-elevated/60 pl-8 pr-3 py-1.5 text-xs focus:outline-none focus:ring-1 focus:ring-brand-indigo"
              />
            </div>
            <div className="flex gap-1 text-[11px]">
              {(
                [
                  ["all", "Tất cả"],
                  ["unread", "Chưa đọc"],
                  ["archived", "Lưu trữ"],
                ] as const
              ).map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  onClick={() => setConvFilter(key)}
                  className={`flex-1 rounded-lg py-1 font-medium transition-colors ${
                    convFilter === key
                      ? "bg-brand-indigo text-white"
                      : "bg-elevated/50 text-ink-secondary hover:text-ink-primary"
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>

          <div className="flex-1 overflow-y-auto divide-y divide-white/5">
            {loadingConvs ? (
              <div className="p-4 space-y-3">
                {[1, 2, 3, 4].map((i) => (
                  <Skeleton key={i} className="h-14 w-full rounded-2xl" />
                ))}
              </div>
            ) : visibleConversations.length === 0 ? (
              <div className="p-8 text-center text-xs text-ink-secondary">
                {convFilter === "archived" ? (
                  <span className="inline-flex items-center gap-1">
                    <Archive className="h-3.5 w-3.5" /> Chưa có hội thoại lưu trữ.
                  </span>
                ) : (
                  "Chưa có cuộc trò chuyện nào. Bấm \"Mới\" để bắt đầu."
                )}
              </div>
            ) : (
              visibleConversations.map((c) => {
                const peer = c.members.find((m) => m.user_id !== user?.id);
                const avSrc = c.avatar_url || peer?.avatar_url;
                return (
                  <button
                    key={c.id}
                    type="button"
                    onClick={() => setSelectedConvId(c.id)}
                    className={`w-full px-3.5 py-3 text-left flex items-center justify-between gap-2.5 hover:bg-white/5 transition-colors ${
                      selectedConvId === c.id ? "bg-brand-indigo/15" : ""
                    }`}
                  >
                    <div className="flex items-center gap-2.5 min-w-0">
                      <div className="relative flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-brand-indigo/25 font-bold text-xs text-brand-pulse overflow-hidden">
                        {avSrc ? (
                          /* eslint-disable-next-line @next/next/no-img-element */
                          <img src={avSrc} alt={getConvTitle(c)} className="h-full w-full object-cover" />
                        ) : c.conv_type === "GROUP" ? (
                          <Users className="h-5 w-5" />
                        ) : (
                          getConvTitle(c).slice(0, 2).toUpperCase()
                        )}
                        {isPeerOnline(c) && (
                          <span className="absolute bottom-0 right-0 h-3 w-3 rounded-full border-2 border-surface bg-emerald-400" />
                        )}
                      </div>
                      <div className="min-w-0">
                        <p className="text-sm font-semibold truncate flex items-center gap-1">
                          {c.is_pinned && <Pin className="h-3 w-3 shrink-0 text-brand-pulse" />}
                          <span className="truncate">{getConvTitle(c)}</span>
                        </p>
                        <p className="text-xs text-ink-secondary truncate">
                          {c.last_message_preview || "Bắt đầu trò chuyện"}
                        </p>
                      </div>
                    </div>
                    <div className="flex flex-col items-end gap-1 shrink-0">
                      {c.last_message_at && (
                        <span className="text-[10px] font-mono text-ink-secondary">
                          {parseUtcDate(c.last_message_at).toLocaleTimeString("vi-VN", {
                            hour: "2-digit",
                            minute: "2-digit",
                          })}
                        </span>
                      )}
                      {c.unread_count > 0 && (
                        <span className="rounded-full bg-brand-coral px-2 py-0.5 font-mono text-[10px] font-bold text-white">
                          {c.unread_count}
                        </span>
                      )}
                    </div>
                  </button>
                );
              })
            )}
          </div>
        </aside>

        {/* Center Chat Workspace */}
        <section
          className={`${
            activeConv && detailsOpen ? "md:col-span-8 xl:col-span-6" : "md:col-span-8 xl:col-span-9"
          } flex flex-col bg-canvas min-h-0 ${!selectedConvId ? "hidden md:flex" : "flex"}`}
        >
          {!activeConv ? (
            <div className="flex-1 flex flex-col items-center justify-center gap-3 p-6 text-center text-sm text-ink-secondary">
              <p>Chọn một hội thoại bên trái hoặc tạo cuộc trò chuyện mới.</p>
              <Button size="sm" onClick={() => setNewChatOpen(true)}>
                <Plus className="h-4 w-4" /> Nhắn tin mới
              </Button>
            </div>
          ) : (
            <>
              <header className="flex items-center justify-between border-b vyro-border bg-surface px-4 py-3">
                <div className="flex items-center gap-3 min-w-0">
                  <button
                    type="button"
                    aria-label="Quay lại danh sách"
                    onClick={() => setSelectedConvId(null)}
                    className="md:hidden rounded-lg p-1.5 hover:bg-white/10"
                  >
                    <ArrowLeft className="h-5 w-5" />
                  </button>
                  <div className="min-w-0">
                    <p className="font-semibold text-sm truncate">{getConvTitle(activeConv)}</p>
                    <p className="text-[11px] text-ink-secondary truncate">
                      {anyTyping
                        ? "Đang nhập tin nhắn..."
                        : isPeerOnline(activeConv)
                        ? "Đang hoạt động"
                        : `${activeConv.members.length} thành viên`}
                    </p>
                  </div>
                </div>
                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    aria-label="Tìm trong hội thoại"
                    onClick={() => setMsgSearchOpen((v) => !v)}
                    className="rounded-xl p-2 text-ink-secondary hover:bg-white/10"
                  >
                    <Search className="h-4 w-4" />
                  </button>
                  <button
                    type="button"
                    aria-label="Thông tin hội thoại"
                    onClick={() => {
                      if (window.innerWidth >= 1280) {
                        setDetailsOpen((v) => !v);
                      } else {
                        setMobileDetailsOpen(true);
                      }
                    }}
                    className="rounded-xl p-2 text-ink-secondary hover:bg-white/10"
                  >
                    <Info className="h-4 w-4" />
                  </button>
                </div>
              </header>

              {/* In-chat Search Bar */}
              {msgSearchOpen && (
                <div className="border-b vyro-border bg-surface/80 px-4 py-2 space-y-2">
                  <form onSubmit={runMessageSearch} className="flex items-center gap-2">
                    <input
                      value={msgSearchQuery}
                      onChange={(e) => setMsgSearchQuery(e.target.value)}
                      placeholder="Tìm nội dung tin nhắn..."
                      className="flex-1 rounded-xl border vyro-border bg-elevated px-3 py-1.5 text-xs focus:outline-none"
                    />
                    <Button size="sm" type="submit">
                      Tìm
                    </Button>
                    <button
                      type="button"
                      onClick={() => {
                        setMsgSearchOpen(false);
                        setMsgSearchResults([]);
                      }}
                      className="p-1 text-ink-secondary"
                    >
                      <X className="h-4 w-4" />
                    </button>
                  </form>
                  {msgSearchResults.length > 0 && (
                    <div className="max-h-32 overflow-y-auto space-y-1 text-xs">
                      {msgSearchResults.map((r) => (
                        <button
                          key={r.id}
                          type="button"
                          onClick={() => jumpToMessage(r.id)}
                          className="w-full rounded-lg bg-elevated/60 px-2.5 py-1.5 text-left hover:bg-white/10 truncate"
                        >
                          <span className="font-semibold">@{r.sender_username}: </span>
                          {r.body}
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              )}

              {/* Messages Scroll Area */}
              <div className="flex-1 overflow-y-auto p-4 space-y-3">
                {hasOlder && messages.length > 0 && (
                  <div className="text-center">
                    <Button
                      size="sm"
                      variant="ghost"
                      loading={loadingOlder}
                      onClick={() => void loadOlderMessages()}
                    >
                      Tải tin nhắn cũ hơn
                    </Button>
                  </div>
                )}

                {loadingMsgs ? (
                  <div className="space-y-3">
                    {[1, 2, 3].map((i) => (
                      <Skeleton key={i} className="h-12 w-2/3 rounded-2xl" />
                    ))}
                  </div>
                ) : (
                  messages.map((m) => {
                    const isMine = m.sender_id === user?.id;
                    const isUnsent = Boolean(m.unsent_at);
                    return (
                      <div
                        key={m.id}
                        ref={(el) => {
                          messageRefs.current[m.id] = el;
                        }}
                        className={`group flex flex-col rounded-xl transition-all ${
                          isMine ? "items-end" : "items-start"
                        }`}
                      >
                        {!isMine && activeConv.conv_type === "GROUP" && (
                          <span className="mb-1 text-[11px] text-ink-secondary">
                            @{m.sender_username || "member"}
                          </span>
                        )}

                        <div className={`flex items-end gap-1.5 max-w-[85%] ${isMine ? "flex-row-reverse" : ""}`}>
                          <div
                            className={`rounded-2xl px-3.5 py-2.5 text-sm space-y-2 ${
                              isUnsent
                                ? "border vyro-border bg-surface/60 italic text-ink-secondary"
                                : isMine
                                ? "bg-brand-indigo text-white rounded-br-sm"
                                : "bg-elevated text-ink-primary rounded-bl-sm"
                            }`}
                          >
                            {isUnsent ? (
                              <p className="text-xs">Tin nhắn đã được thu hồi</p>
                            ) : (
                              <>
                                {m.forwarded_from_message_id && (
                                  <p className="text-[10px] opacity-80 flex items-center gap-1">
                                    <Forward className="h-3 w-3" /> Đã chuyển tiếp
                                  </p>
                                )}

                                {m.reply_to && (
                                  <button
                                    type="button"
                                    onClick={() => jumpToMessage(m.reply_to!.id)}
                                    className="w-full rounded-xl bg-black/20 px-2.5 py-1.5 text-left text-xs border-l-2 border-brand-pulse"
                                  >
                                    <p className="font-semibold opacity-90 truncate">
                                      {m.reply_to.sender_display_name || m.reply_to.sender_username || "Trả lời"}
                                    </p>
                                    <p className="opacity-80 truncate">
                                      {m.reply_to.is_unsent
                                        ? "Tin nhắn đã thu hồi"
                                        : m.reply_to.body || `[${m.reply_to.message_type}]`}
                                    </p>
                                  </button>
                                )}

                                {m.shared_post_id && (
                                  <Link
                                    href={`/post/${m.shared_post_id}`}
                                    className="block rounded-xl bg-black/20 px-3 py-2 text-xs underline hover:opacity-90"
                                  >
                                    Xem bài viết được chia sẻ ↗
                                  </Link>
                                )}

                                {m.attachments.map((att) =>
                                  att.attachment_kind === "IMAGE" && att.public_url ? (
                                    /* eslint-disable-next-line @next/next/no-img-element */
                                    <img
                                      key={att.id}
                                      src={att.public_url}
                                      alt={att.file_name}
                                      className="max-h-60 rounded-xl object-contain"
                                    />
                                  ) : att.attachment_kind === "VIDEO" && att.public_url ? (
                                    <video
                                      key={att.id}
                                      src={att.public_url}
                                      controls
                                      className="max-h-64 rounded-xl"
                                    />
                                  ) : att.attachment_kind === "VOICE" && att.public_url ? (
                                    <div key={att.id} className="space-y-1">
                                      <audio controls src={att.public_url} className="max-w-[240px] h-9" />
                                    </div>
                                  ) : (
                                    <a
                                      key={att.id}
                                      href={att.public_url || "#"}
                                      target="_blank"
                                      rel="noreferrer"
                                      className="flex items-center gap-2 text-xs underline"
                                    >
                                      <FileText className="h-4 w-4 shrink-0" />
                                      <span className="truncate">{att.file_name}</span>
                                    </a>
                                  )
                                )}

                                {m.body && <p className="whitespace-pre-wrap break-words">{m.body}</p>}
                              </>
                            )}
                          </div>

                          {/* Hover / Quick Actions */}
                          {!isUnsent && !m._optimistic && (
                            <div className="relative opacity-0 group-hover:opacity-100 focus-within:opacity-100 transition-opacity flex items-center gap-0.5 bg-surface/90 border vyro-border rounded-xl px-1 py-0.5 text-ink-secondary">
                              <button
                                type="button"
                                aria-label="Thả cảm xúc"
                                onClick={() =>
                                  setEmojiMenuForMsgId((prev) => (prev === m.id ? null : m.id))
                                }
                                className="p-1 hover:text-ink-primary"
                              >
                                <Smile className="h-3.5 w-3.5" />
                              </button>
                              <button
                                type="button"
                                aria-label="Trả lời"
                                onClick={() => setReplyTo(m)}
                                className="p-1 hover:text-ink-primary"
                              >
                                <Reply className="h-3.5 w-3.5" />
                              </button>
                              <button
                                type="button"
                                aria-label="Chuyển tiếp"
                                onClick={() => setForwardMsg(m)}
                                className="p-1 hover:text-ink-primary"
                              >
                                <Forward className="h-3.5 w-3.5" />
                              </button>
                              <button
                                type="button"
                                aria-label={m.is_pinned ? "Bỏ ghim tin nhắn" : "Ghim tin nhắn"}
                                onClick={() => void handlePinToggle(m)}
                                className={`p-1 hover:text-ink-primary ${m.is_pinned ? "text-brand-pulse" : ""}`}
                              >
                                <Pin className="h-3.5 w-3.5" />
                              </button>
                              {isMine && m.message_type === "TEXT" && (
                                <button
                                  type="button"
                                  aria-label="Chỉnh sửa tin nhắn"
                                  onClick={() => {
                                    setEditingMsg(m);
                                    setMsgText(m.body);
                                  }}
                                  className="p-1 hover:text-ink-primary"
                                >
                                  <Edit3 className="h-3.5 w-3.5" />
                                </button>
                              )}
                              {isMine && (
                                <button
                                  type="button"
                                  aria-label="Thu hồi tin nhắn"
                                  onClick={() => void handleUnsendOrDelete(m, "unsend")}
                                  className="p-1 hover:text-amber-300"
                                >
                                  <RotateCcw className="h-3.5 w-3.5" />
                                </button>
                              )}
                              <button
                                type="button"
                                aria-label="Xóa ở phía tôi"
                                onClick={() => void handleUnsendOrDelete(m, "for_me")}
                                className="p-1 hover:text-red-400"
                              >
                                <Trash2 className="h-3.5 w-3.5" />
                              </button>

                              {emojiMenuForMsgId === m.id && (
                                <div className="absolute bottom-8 right-0 z-30 flex items-center gap-1 rounded-2xl border vyro-border bg-surface p-1.5 shadow-xl">
                                  {QUICK_EMOJIS.map((em) => (
                                    <button
                                      key={em}
                                      type="button"
                                      onClick={() => void toggleReaction(m, em)}
                                      className="rounded-lg px-1.5 py-1 text-sm hover:bg-white/10"
                                    >
                                      {em}
                                    </button>
                                  ))}
                                </div>
                              )}
                            </div>
                          )}
                        </div>

                        {/* Reactions */}
                        {m.reactions.length > 0 && !isUnsent && (
                          <div className="mt-1 flex flex-wrap gap-1">
                            {m.reactions.map((r) => (
                              <button
                                key={r.emoji}
                                type="button"
                                onClick={() => void toggleReaction(m, r.emoji)}
                                className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] ${
                                  r.reacted_by_me
                                    ? "border-brand-indigo bg-brand-indigo/20 text-brand-pulse"
                                    : "vyro-border bg-surface text-ink-secondary"
                                }`}
                              >
                                <span>{r.emoji}</span>
                                <span className="font-mono">{r.count}</span>
                              </button>
                            ))}
                          </div>
                        )}

                        {/* Meta line */}
                        <div className="mt-0.5 flex items-center gap-2 text-[10px] text-ink-secondary">
                          {m.is_pinned && <span className="text-brand-pulse">Đã ghim</span>}
                          {m.edited_at && !isUnsent && <span>Đã chỉnh sửa</span>}
                          <span>
                            {parseUtcDate(m.created_at).toLocaleTimeString("vi-VN", {
                              hour: "2-digit",
                              minute: "2-digit",
                            })}
                          </span>
                          {isMine && !isUnsent && (
                            <span className="inline-flex items-center gap-0.5 text-brand-pulse">
                              {m.status === "READ" ? (
                                <>
                                  <CheckCheck className="h-3 w-3" /> Đã xem
                                </>
                              ) : m.status === "DELIVERED" ? (
                                <>
                                  <CheckCheck className="h-3 w-3 opacity-70" /> Đã nhận
                                </>
                              ) : m.status === "SENDING" ? (
                                "Đang gửi..."
                              ) : (
                                <>
                                  <Check className="h-3 w-3 opacity-70" /> Đã gửi
                                </>
                              )}
                            </span>
                          )}
                        </div>
                      </div>
                    );
                  })
                )}
                <div ref={bottomRef} />
              </div>

              {/* Upload progress */}
              {uploadPct !== null && (
                <div className="border-t vyro-border bg-surface px-4 py-1.5 text-xs text-brand-pulse">
                  Đang kiểm tra an toàn &amp; tải tệp... {uploadPct}%
                </div>
              )}

              {/* Reply / Edit Banner */}
              {(replyTo || editingMsg) && (
                <div className="flex items-center justify-between border-t vyro-border bg-surface/90 px-4 py-2 text-xs">
                  <div className="min-w-0">
                    <p className="font-semibold text-brand-pulse">
                      {editingMsg
                        ? "Đang chỉnh sửa tin nhắn"
                        : `Đang trả lời @${replyTo?.sender_username || "member"}`}
                    </p>
                    <p className="text-ink-secondary truncate">
                      {editingMsg ? editingMsg.body : replyTo?.body || `[${replyTo?.message_type}]`}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => {
                      setReplyTo(null);
                      setEditingMsg(null);
                      if (editingMsg) setMsgText("");
                    }}
                    className="p-1 text-ink-secondary hover:text-ink-primary"
                  >
                    <X className="h-4 w-4" />
                  </button>
                </div>
              )}

              {/* Composer */}
              <form
                onSubmit={handleSendText}
                className="relative border-t vyro-border bg-surface p-3 flex items-center gap-2"
              >
                <label
                  title="Đính kèm ảnh, video hoặc tệp"
                  className="cursor-pointer rounded-xl p-2 text-ink-secondary hover:bg-white/10"
                >
                  <Paperclip className="h-5 w-5" />
                  <input
                    type="file"
                    accept="image/*,video/*,audio/*,.pdf,.txt,.csv,.md,.json,.zip,.docx,.xlsx,.pptx"
                    onChange={handleUploadAttachment}
                    className="hidden"
                  />
                </label>

                <button
                  type="button"
                  aria-label={recording ? "Dừng ghi âm" : "Ghi âm tin nhắn thoại"}
                  onClick={() => (recording ? stopVoiceRecording() : void startVoiceRecording())}
                  className={`rounded-xl p-2 transition-colors ${
                    recording
                      ? "bg-red-500/20 text-red-400 animate-pulse"
                      : "text-ink-secondary hover:bg-white/10"
                  }`}
                >
                  {recording ? <Square className="h-4 w-4" /> : <Mic className="h-5 w-5" />}
                </button>
                {recording && (
                  <span className="font-mono text-xs text-red-400">{recordSeconds}s</span>
                )}

                <div className="relative">
                  <button
                    type="button"
                    aria-label="Chèn biểu tượng cảm xúc"
                    onClick={() => setComposerEmojiOpen((v) => !v)}
                    className="rounded-xl p-2 text-ink-secondary hover:bg-white/10"
                  >
                    <Smile className="h-5 w-5" />
                  </button>
                  {composerEmojiOpen && (
                    <div className="absolute bottom-12 left-0 z-30 flex gap-1 rounded-2xl border vyro-border bg-surface p-2 shadow-xl">
                      {QUICK_EMOJIS.map((em) => (
                        <button
                          key={em}
                          type="button"
                          onClick={() => {
                            setMsgText((t) => `${t}${em}`);
                            setComposerEmojiOpen(false);
                          }}
                          className="rounded-lg px-2 py-1 text-base hover:bg-white/10"
                        >
                          {em}
                        </button>
                      ))}
                    </div>
                  )}
                </div>

                <div className="flex-1 min-w-0">
                  <Input
                    placeholder={editingMsg ? "Nhập nội dung sửa..." : "Nhập tin nhắn..."}
                    value={msgText}
                    onKeyDown={(e) => {
                      if (e.key === "Escape") {
                        setReplyTo(null);
                        setEditingMsg(null);
                      }
                    }}
                    onChange={(e) => {
                      const val = e.target.value;
                      setMsgText(val);
                      sendTyping(Boolean(val.trim()));
                      if (typingTimeoutRef.current) clearTimeout(typingTimeoutRef.current);
                      if (val.trim()) {
                        typingTimeoutRef.current = setTimeout(() => sendTyping(false), 2500);
                      }
                    }}
                  />
                </div>
                <Button type="submit" loading={sending} aria-label="Gửi tin nhắn">
                  <Send className="h-4 w-4" />
                </Button>
              </form>
            </>
          )}
        </section>

        {/* Desktop Right Details Panel */}
        {activeConv && detailsOpen && user && (
          <aside className="hidden xl:block xl:col-span-3 min-h-0">
            <ConversationDetailsPanel
              conversation={activeConv}
              currentUserId={user.id}
              onRefreshConversation={loadConversations}
              onJumpToMessage={jumpToMessage}
              onClose={() => setDetailsOpen(false)}
            />
          </aside>
        )}
        </div>
      </div>

      {/* Tablet / Mobile Details Drawer */}
      {activeConv && user && (
        <Drawer
          open={mobileDetailsOpen}
          onClose={() => setMobileDetailsOpen(false)}
          title="Thông tin hội thoại"
        >
          <ConversationDetailsPanel
            conversation={activeConv}
            currentUserId={user.id}
            onRefreshConversation={loadConversations}
            onJumpToMessage={(mid) => {
              setMobileDetailsOpen(false);
              jumpToMessage(mid);
            }}
          />
        </Drawer>
      )}

      {/* Forward Message Modal */}
      <Modal
        open={Boolean(forwardMsg)}
        onClose={() => setForwardMsg(null)}
        title="Chuyển tiếp tin nhắn"
      >
        <div className="space-y-2 max-h-72 overflow-y-auto">
          {conversations.map((c) => (
            <button
              key={c.id}
              type="button"
              onClick={() => void handleForwardTo(c.id)}
              className="w-full flex items-center justify-between rounded-xl border vyro-border bg-elevated/50 px-3 py-2.5 text-left text-xs hover:bg-white/10"
            >
              <span className="font-semibold truncate">{getConvTitle(c)}</span>
              <span className="text-brand-pulse">Gửi</span>
            </button>
          ))}
        </div>
      </Modal>

      {/* New Chat Modal */}
      <Modal open={newChatOpen} onClose={() => setNewChatOpen(false)} title="Cuộc trò chuyện mới">
        <div className="space-y-4">
          <Input
            label="Tìm người dùng (@username)"
            placeholder="Nhập tên hoặc handle..."
            value={userQuery}
            onChange={(e) => setUserQuery(e.target.value)}
          />
          {pickedUsers.length > 0 && (
            <div className="flex flex-wrap gap-1.5">
              {pickedUsers.map((u) => (
                <button
                  key={u.id}
                  type="button"
                  onClick={() => setPickedUsers((p) => p.filter((x) => x.id !== u.id))}
                  className="rounded-full bg-brand-indigo/25 px-3 py-1 text-xs text-brand-pulse"
                >
                  @{u.username} ×
                </button>
              ))}
            </div>
          )}
          {pickedUsers.length > 1 && (
            <Input
              label="Tên nhóm chat"
              placeholder="Nhóm sáng tạo VYRO"
              value={groupTitle}
              onChange={(e) => setGroupTitle(e.target.value)}
            />
          )}
          <div className="max-h-44 overflow-y-auto space-y-1.5">
            {foundUsers.map((u) => (
              <button
                key={u.id}
                type="button"
                onClick={() =>
                  setPickedUsers((p) => (p.some((x) => x.id === u.id) ? p : [...p, u]))
                }
                className="w-full rounded-xl border vyro-border bg-surface px-3 py-2 text-left text-xs hover:bg-white/5"
              >
                <span className="font-semibold">{u.display_name}</span>{" "}
                <span className="text-ink-secondary">@{u.username}</span>
              </button>
            ))}
          </div>
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setNewChatOpen(false)}>
              Hủy
            </Button>
            <Button disabled={pickedUsers.length === 0} onClick={() => void handleCreateConversation()}>
              Bắt đầu chat
            </Button>
          </div>
        </div>
      </Modal>
    </AppShell>
  );
}

export default function MessengerPage() {
  return (
    <Suspense
      fallback={
        <AppShell activeNav="messages">
          <div className="p-8">
            <Skeleton className="h-96 w-full rounded-3xl" />
          </div>
        </AppShell>
      }
    >
      <MessengerWorkspace />
    </Suspense>
  );
}
