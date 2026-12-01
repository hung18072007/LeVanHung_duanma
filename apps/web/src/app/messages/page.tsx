"use client";

import {
  ArrowLeft,
  BellOff,
  CheckCheck,
  FileText,
  Paperclip,
  Plus,
  Send,
  Users,
} from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";

import { AppShell } from "@/components/shell/AppShell";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { Modal } from "@/components/ui/Modal";
import { apiFetch, type SearchResultOut, type UserSummary } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-store";
import { uploadStudioBlobToPipeline } from "@/lib/studio-drafts";
import { wsClient, type WsConnectionStatus } from "@/lib/ws-client";

interface ConvMember {
  user_id: string;
  username: string;
  display_name: string;
  avatar_url?: string | null;
  member_role: string;
  is_online: boolean;
  last_read_message_id?: string | null;
}

interface ConversationItem {
  id: string;
  conv_type: "DIRECT" | "GROUP";
  title?: string | null;
  last_message_id?: string | null;
  last_message_at?: string | null;
  last_message_preview?: string | null;
  unread_count: number;
  members: ConvMember[];
}

interface MessageItem {
  id: string;
  conversation_id: string;
  sender_id?: string | null;
  sender_username?: string | null;
  sender_display_name?: string | null;
  message_type: string;
  body: string;
  client_msg_id: string;
  created_at: string;
  attachments: {
    id: string;
    attachment_kind: string;
    file_name: string;
    public_url?: string | null;
    thumbnail_url?: string | null;
  }[];
}

export default function MessengerPage() {
  const { user, loading: authLoading } = useAuth();
  const [wsStatus, setWsStatus] = useState<WsConnectionStatus>("disconnected");
  const [conversations, setConversations] = useState<ConversationItem[]>([]);
  const [selectedConvId, setSelectedConvId] = useState<string | null>(null);
  const [messages, setMessages] = useState<MessageItem[]>([]);
  const [msgText, setMsgText] = useState("");
  const [typingUsers, setTypingUsers] = useState<Record<string, boolean>>({});
  const [sending, setSending] = useState(false);

  // New Chat Modal
  const [newChatOpen, setNewChatOpen] = useState(false);
  const [userQuery, setUserQuery] = useState("");
  const [foundUsers, setFoundUsers] = useState<UserSummary[]>([]);
  const [pickedUsers, setPickedUsers] = useState<UserSummary[]>([]);
  const [groupTitle, setGroupTitle] = useState("");
  const bottomRef = useRef<HTMLDivElement | null>(null);

  const loadConversations = useCallback(async () => {
    const res = await apiFetch<ConversationItem[]>("/conversations");
    if (res.success && res.data) {
      setConversations(res.data);
    }
  }, []);

  const loadMessages = useCallback(async (convId: string) => {
    const res = await apiFetch<MessageItem[]>(`/conversations/${convId}/messages?limit=50`);
    if (res.success && res.data) {
      setMessages(res.data);
      const last = res.data[res.data.length - 1];
      if (last) {
        void apiFetch(`/conversations/${convId}/read`, {
          method: "POST",
          body: JSON.stringify({ message_id: last.id }),
        });
      }
    }
  }, []);

  useEffect(() => {
    if (!user) return;
    void loadConversations();
    void wsClient.connect();

    const unsubStatus = wsClient.subscribeStatus(setWsStatus);
    const unsubEvents = wsClient.subscribe((ev) => {
      if (ev.type === "message.new") {
        const msg = ev.data as unknown as MessageItem;
        if (msg.conversation_id === selectedConvId) {
          setMessages((prev) =>
            prev.some((m) => m.id === msg.id) ? prev : [...prev, msg]
          );
          if (msg.sender_id !== user.id) {
            void apiFetch(`/conversations/${msg.conversation_id}/read`, {
              method: "POST",
              body: JSON.stringify({ message_id: msg.id }),
            });
          }
        }
        void loadConversations();
      } else if (ev.type === "typing.start" || ev.type === "typing.stop") {
        const cid = String(ev.data.conversation_id || "");
        const uid = String(ev.data.user_id || "");
        if (cid === selectedConvId && uid !== user.id) {
          setTypingUsers((prev) => ({ ...prev, [uid]: ev.type === "typing.start" }));
        }
      } else if (ev.type === "message.read_receipt") {
        void loadConversations();
      }
    });

    return () => {
      unsubStatus();
      unsubEvents();
    };
  }, [loadConversations, selectedConvId, user]);

  useEffect(() => {
    if (selectedConvId) {
      void loadMessages(selectedConvId);
    }
  }, [loadMessages, selectedConvId]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length]);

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

  const activeConv = conversations.find((c) => c.id === selectedConvId) ?? null;

  const getConvTitle = (c: ConversationItem) => {
    if (c.conv_type === "GROUP") return c.title || "Nhóm chat";
    const other = c.members.find((m) => m.user_id !== user?.id);
    return other?.display_name || other?.username || "Hội thoại";
  };

  const isPeerOnline = (c: ConversationItem) => {
    return c.members.some((m) => m.user_id !== user?.id && m.is_online);
  };

  const handleSendText = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedConvId || !msgText.trim() || sending) return;
    setSending(true);
    const body = msgText.trim();
    setMsgText("");
    wsClient.send("typing.stop", { conversation_id: selectedConvId });
    await apiFetch(`/conversations/${selectedConvId}/messages`, {
      method: "POST",
      body: JSON.stringify({
        client_msg_id: crypto.randomUUID(),
        message_type: "TEXT",
        body,
      }),
    });
    setSending(false);
    void loadMessages(selectedConvId);
    void loadConversations();
  };

  const handleUploadAttachment = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file || !selectedConvId) return;
    const isImage = file.type.startsWith("image/");
    const isVideo = file.type.startsWith("video/");
    const kind = isImage ? "IMAGE" : isVideo ? "VIDEO" : "IMAGE";
    const res = await uploadStudioBlobToPipeline(file, file.name, kind);
    if ("error" in res) return;

    await apiFetch(`/conversations/${selectedConvId}/messages`, {
      method: "POST",
      body: JSON.stringify({
        client_msg_id: crypto.randomUUID(),
        message_type: isImage || isVideo ? "MEDIA" : "FILE",
        body: file.name,
        attachment_media_ids: [res.mediaId],
      }),
    });
    void loadMessages(selectedConvId);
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
    if (res.success && res.data) {
      setNewChatOpen(false);
      setPickedUsers([]);
      setGroupTitle("");
      await loadConversations();
      setSelectedConvId(res.data.id);
    }
  };

  if (!authLoading && !user) {
    return (
      <AppShell activeNav="messages">
        <div className="mx-auto max-w-md p-8 text-center">
          <p className="font-display text-xl font-semibold">Đăng nhập để nhắn tin</p>
          <Link href="/login" className="mt-4 inline-block">
            <Button>Đăng nhập</Button>
          </Link>
        </div>
      </AppShell>
    );
  }

  const anyTyping = Object.values(typingUsers).some(Boolean);

  return (
    <AppShell activeNav="messages">
      {wsStatus === "reconnecting" && (
        <div className="bg-amber-500/20 px-4 py-1 text-center text-xs text-amber-200">
          Đang kết nối lại WebSocket realtime...
        </div>
      )}

      <div className="h-[calc(100dvh-4rem)] md:h-dvh grid md:grid-cols-12">
        {/* Master List */}
        <aside
          className={`md:col-span-4 border-r vyro-border bg-surface flex flex-col ${
            selectedConvId ? "hidden md:flex" : "flex"
          }`}
        >
          <div className="flex items-center justify-between border-b vyro-border px-4 py-4">
            <h1 className="font-display text-lg font-bold">Tin nhắn</h1>
            <Button size="sm" variant="secondary" onClick={() => setNewChatOpen(true)}>
              <Plus className="h-4 w-4" /> Mới
            </Button>
          </div>

          <div className="flex-1 overflow-y-auto divide-y divide-white/5">
            {conversations.length === 0 ? (
              <div className="p-8 text-center text-xs text-ink-secondary">
                Chưa có cuộc trò chuyện nào. Bấm &ldquo;Mới&rdquo; để bắt đầu.
              </div>
            ) : (
              conversations.map((c) => (
                <button
                  key={c.id}
                  type="button"
                  onClick={() => setSelectedConvId(c.id)}
                  className={`w-full px-4 py-3.5 text-left flex items-center justify-between gap-3 hover:bg-white/5 ${
                    selectedConvId === c.id ? "bg-brand-indigo/15" : ""
                  }`}
                >
                  <div className="flex items-center gap-3 min-w-0">
                    <div className="relative flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-brand-indigo/25 font-bold text-xs text-brand-pulse">
                      {c.conv_type === "GROUP" ? (
                        <Users className="h-5 w-5" />
                      ) : (
                        getConvTitle(c).slice(0, 2).toUpperCase()
                      )}
                      {isPeerOnline(c) && (
                        <span className="absolute bottom-0 right-0 h-3 w-3 rounded-full border-2 border-surface bg-green-400" />
                      )}
                    </div>
                    <div className="min-w-0">
                      <p className="text-sm font-semibold truncate">{getConvTitle(c)}</p>
                      <p className="text-xs text-ink-secondary truncate">
                        {c.last_message_preview || "Bắt đầu trò chuyện"}
                      </p>
                    </div>
                  </div>
                  {c.unread_count > 0 && (
                    <span className="rounded-full bg-brand-coral px-2 py-0.5 font-mono text-[11px] font-bold text-white">
                      {c.unread_count}
                    </span>
                  )}
                </button>
              ))
            )}
          </div>
        </aside>

        {/* Detail Chat Pane */}
        <section
          className={`md:col-span-8 flex flex-col bg-canvas ${
            !selectedConvId ? "hidden md:flex" : "flex"
          }`}
        >
          {!activeConv ? (
            <div className="flex-1 flex items-center justify-center text-sm text-ink-secondary">
              Chọn một hội thoại để bắt đầu nhắn tin realtime.
            </div>
          ) : (
            <>
              <header className="flex items-center justify-between border-b vyro-border bg-surface px-4 py-3">
                <div className="flex items-center gap-3">
                  <button
                    type="button"
                    onClick={() => setSelectedConvId(null)}
                    className="md:hidden rounded-lg p-1.5 hover:bg-white/10"
                  >
                    <ArrowLeft className="h-5 w-5" />
                  </button>
                  <div>
                    <p className="font-semibold text-sm">{getConvTitle(activeConv)}</p>
                    <p className="text-[11px] text-ink-secondary">
                      {anyTyping
                        ? "Đang nhập..."
                        : isPeerOnline(activeConv)
                        ? "Đang hoạt động"
                        : `${activeConv.members.length} thành viên`}
                    </p>
                  </div>
                </div>
                <button
                  type="button"
                  aria-label="Tắt thông báo"
                  onClick={() =>
                    void apiFetch(`/conversations/${activeConv.id}`, {
                      method: "PATCH",
                      body: JSON.stringify({ mute_minutes: 480 }),
                    })
                  }
                  className="rounded-lg p-2 text-ink-secondary hover:bg-white/10"
                >
                  <BellOff className="h-4 w-4" />
                </button>
              </header>

              <div className="flex-1 overflow-y-auto p-4 space-y-3">
                {messages.map((m) => {
                  const isMine = m.sender_id === user?.id;
                  const readByPeer =
                    isMine &&
                    activeConv.members.some(
                      (mem) => mem.user_id !== user?.id && mem.last_read_message_id === m.id
                    );
                  return (
                    <div
                      key={m.id}
                      className={`flex flex-col ${isMine ? "items-end" : "items-start"}`}
                    >
                      {!isMine && activeConv.conv_type === "GROUP" && (
                        <span className="mb-1 text-[11px] text-ink-secondary">
                          @{m.sender_username}
                        </span>
                      )}
                      <div
                        className={`max-w-[78%] rounded-2xl px-4 py-2.5 text-sm space-y-2 ${
                          isMine
                            ? "bg-brand-indigo text-white rounded-br-sm"
                            : "bg-elevated text-ink-primary rounded-bl-sm"
                        }`}
                      >
                        {m.attachments.map((att) =>
                          att.attachment_kind === "IMAGE" && att.public_url ? (
                            /* eslint-disable-next-line @next/next/no-img-element */
                            <img
                              key={att.id}
                              src={att.public_url}
                              alt={att.file_name}
                              className="max-h-60 rounded-xl object-contain"
                            />
                          ) : (
                            <a
                              key={att.id}
                              href={att.public_url || "#"}
                              target="_blank"
                              rel="noreferrer"
                              className="flex items-center gap-2 text-xs underline"
                            >
                              <FileText className="h-4 w-4" /> {att.file_name}
                            </a>
                          )
                        )}
                        {m.body && <p className="whitespace-pre-wrap">{m.body}</p>}
                      </div>
                      {readByPeer && (
                        <span className="mt-1 inline-flex items-center gap-1 text-[10px] text-brand-pulse">
                          <CheckCheck className="h-3 w-3" /> Đã xem
                        </span>
                      )}
                    </div>
                  );
                })}
                <div ref={bottomRef} />
              </div>

              <form
                onSubmit={handleSendText}
                className="border-t vyro-border bg-surface p-3 flex items-center gap-2"
              >
                <label className="cursor-pointer rounded-xl p-2.5 text-ink-secondary hover:bg-white/10">
                  <Paperclip className="h-5 w-5" />
                  <input
                    type="file"
                    accept="image/*,video/*"
                    onChange={handleUploadAttachment}
                    className="hidden"
                  />
                </label>
                <div className="flex-1">
                  <Input
                    placeholder="Nhập tin nhắn..."
                    value={msgText}
                    onChange={(e) => {
                      setMsgText(e.target.value);
                      wsClient.send(e.target.value ? "typing.start" : "typing.stop", {
                        conversation_id: activeConv.id,
                      });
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
      </div>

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
          <div className="max-h-40 overflow-y-auto space-y-1.5">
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
            <Button disabled={pickedUsers.length === 0} onClick={handleCreateConversation}>
              Bắt đầu chat
            </Button>
          </div>
        </div>
      </Modal>
    </AppShell>
  );
}
