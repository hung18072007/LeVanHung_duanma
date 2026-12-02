"use client";

import {
  Archive,
  Bell,
  BellOff,
  Crown,
  FileText,
  Image as ImageIcon,
  LogOut,
  Pin,
  PinOff,
  ShieldCheck,
  UserMinus,
  UserPlus,
  Users,
  X,
} from "lucide-react";
import { useEffect, useState } from "react";

import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { Modal } from "@/components/ui/Modal";
import { useToast } from "@/components/ui/Toast";
import { apiFetch, type SearchResultOut, type UserSummary } from "@/lib/api-client";
import {
  type ConversationItem,
  type MessageAttachmentItem,
  type PinnedMessageItem,
  parseUtcDate,
  uploadChatMediaToPipeline,
} from "@/lib/messaging-api";

interface ConversationDetailsPanelProps {
  conversation: ConversationItem;
  currentUserId: string;
  onRefreshConversation: () => Promise<void>;
  onJumpToMessage: (messageId: string) => void;
  onClose?: () => void;
}

export function ConversationDetailsPanel({
  conversation,
  currentUserId,
  onRefreshConversation,
  onJumpToMessage,
  onClose,
}: ConversationDetailsPanelProps) {
  const { pushToast } = useToast();
  const [pins, setPins] = useState<PinnedMessageItem[]>([]);
  const [attachments, setAttachments] = useState<MessageAttachmentItem[]>([]);
  const [tab, setTab] = useState<"members" | "pins" | "media">("members");
  const [editingTitle, setEditingTitle] = useState(conversation.title || "");
  const [savingTitle, setSavingTitle] = useState(false);

  const [addMemberOpen, setAddMemberOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [foundUsers, setFoundUsers] = useState<UserSummary[]>([]);

  const myMember = conversation.members.find((m) => m.user_id === currentUserId);
  const isOwner = myMember?.member_role === "OWNER";
  const isAdmin = isOwner || myMember?.member_role === "ADMIN";
  const isMuted = Boolean(
    conversation.muted_until && new Date(conversation.muted_until).getTime() > Date.now()
  );

  useEffect(() => {
    setEditingTitle(conversation.title || "");
    void Promise.all([
      apiFetch<PinnedMessageItem[]>(`/conversations/${conversation.id}/pins`),
      apiFetch<MessageAttachmentItem[]>(`/conversations/${conversation.id}/attachments`),
    ]).then(([pinsRes, attRes]) => {
      if (pinsRes.success && pinsRes.data) setPins(pinsRes.data);
      if (attRes.success && attRes.data) setAttachments(attRes.data);
    });
  }, [conversation.id, conversation.pinned_messages_count, conversation.last_message_id, conversation.title]);

  useEffect(() => {
    if (!addMemberOpen || !searchQuery.trim()) {
      setFoundUsers([]);
      return;
    }
    const timer = setTimeout(async () => {
      const res = await apiFetch<SearchResultOut>(
        `/search?q=${encodeURIComponent(searchQuery.trim())}&type=users&limit=10`
      );
      if (res.success && res.data) {
        const existingIds = new Set(conversation.members.map((m) => m.user_id));
        setFoundUsers(res.data.users.filter((u) => !existingIds.has(u.id)));
      }
    }, 250);
    return () => clearTimeout(timer);
  }, [addMemberOpen, conversation.members, searchQuery]);

  const patchConv = async (body: Record<string, unknown>, okMessage: string) => {
    const res = await apiFetch(`/conversations/${conversation.id}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    });
    if (!res.success) {
      pushToast(res.error?.message || "Không thể cập nhật hội thoại.", "error");
      return false;
    }
    pushToast(okMessage, "success");
    await onRefreshConversation();
    return true;
  };

  const handleUploadGroupAvatar = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const uploaded = await uploadChatMediaToPipeline(file, file.name, "IMAGE");
    if ("error" in uploaded) {
      pushToast(uploaded.error, "error");
      return;
    }
    await patchConv({ avatar_media_id: uploaded.mediaId }, "Đã cập nhật ảnh nhóm.");
  };

  const handleAddMember = async (uid: string) => {
    const res = await apiFetch(`/conversations/${conversation.id}/members`, {
      method: "POST",
      body: JSON.stringify({ user_ids: [uid] }),
    });
    if (!res.success) {
      pushToast(res.error?.message || "Không thể thêm thành viên.", "error");
      return;
    }
    pushToast("Đã thêm thành viên vào nhóm.", "success");
    setAddMemberOpen(false);
    setSearchQuery("");
    await onRefreshConversation();
  };

  const handleRemoveMember = async (uid: string) => {
    const res = await apiFetch(`/conversations/${conversation.id}/members/${uid}`, {
      method: "DELETE",
    });
    if (!res.success) {
      pushToast(res.error?.message || "Không thể xóa thành viên.", "error");
      return;
    }
    pushToast(uid === currentUserId ? "Bạn đã rời khỏi nhóm." : "Đã xóa thành viên.", "success");
    await onRefreshConversation();
  };

  const peer = conversation.members.find((m) => m.user_id !== currentUserId);
  const title =
    conversation.conv_type === "GROUP"
      ? conversation.title || "Nhóm VYRO"
      : peer?.display_name || peer?.username || "Hội thoại";

  return (
    <div className="flex h-full flex-col bg-surface border-l vyro-border overflow-hidden">
      <div className="flex items-center justify-between border-b vyro-border px-4 py-3.5">
        <h2 className="font-display text-sm font-semibold">Chi tiết hội thoại</h2>
        {onClose && (
          <button
            type="button"
            aria-label="Đóng chi tiết"
            onClick={onClose}
            className="rounded-lg p-1.5 text-ink-secondary hover:bg-white/10"
          >
            <X className="h-4 w-4" />
          </button>
        )}
      </div>

      <div className="flex-1 overflow-y-auto p-4 space-y-5">
        {/* Identity & Quick Controls */}
        <div className="flex flex-col items-center text-center gap-2">
          <div className="relative h-16 w-16 rounded-2xl bg-brand-indigo/20 flex items-center justify-center overflow-hidden text-brand-pulse font-bold">
            {conversation.avatar_url || peer?.avatar_url ? (
              /* eslint-disable-next-line @next/next/no-img-element */
              <img
                src={conversation.avatar_url || peer?.avatar_url || ""}
                alt={title}
                className="h-full w-full object-cover"
              />
            ) : conversation.conv_type === "GROUP" ? (
              <Users className="h-7 w-7" />
            ) : (
              title.slice(0, 2).toUpperCase()
            )}
          </div>
          <div>
            <p className="font-semibold text-sm">{title}</p>
            <p className="text-xs text-ink-secondary">
              {conversation.conv_type === "GROUP"
                ? `${conversation.members.length} thành viên`
                : peer?.is_online
                ? "Đang trực tuyến"
                : peer?.last_seen_at
                ? `Hoạt động ${parseUtcDate(peer.last_seen_at).toLocaleString("vi-VN")}`
                : "Ngoại tuyến"}
            </p>
          </div>

          <div className="grid grid-cols-3 gap-2 w-full pt-2">
            <button
              type="button"
              onClick={() =>
                void patchConv(
                  { is_pinned: !conversation.is_pinned },
                  conversation.is_pinned ? "Đã bỏ ghim hội thoại." : "Đã ghim hội thoại."
                )
              }
              className="flex flex-col items-center gap-1 rounded-xl border vyro-border bg-elevated/60 p-2 text-[11px] hover:bg-white/5"
            >
              {conversation.is_pinned ? (
                <PinOff className="h-4 w-4 text-brand-pulse" />
              ) : (
                <Pin className="h-4 w-4" />
              )}
              <span>{conversation.is_pinned ? "Bỏ ghim" : "Ghim"}</span>
            </button>

            <button
              type="button"
              onClick={() =>
                void patchConv(
                  { mute_minutes: isMuted ? 0 : 480 },
                  isMuted ? "Đã bật lại thông báo." : "Đã tắt thông báo 8 giờ."
                )
              }
              className="flex flex-col items-center gap-1 rounded-xl border vyro-border bg-elevated/60 p-2 text-[11px] hover:bg-white/5"
            >
              {isMuted ? (
                <Bell className="h-4 w-4 text-amber-400" />
              ) : (
                <BellOff className="h-4 w-4" />
              )}
              <span>{isMuted ? "Bật chuông" : "Tắt chuông"}</span>
            </button>

            <button
              type="button"
              onClick={() =>
                void patchConv(
                  { is_archived: !conversation.is_archived },
                  conversation.is_archived ? "Đã bỏ lưu trữ." : "Đã lưu trữ hội thoại."
                )
              }
              className="flex flex-col items-center gap-1 rounded-xl border vyro-border bg-elevated/60 p-2 text-[11px] hover:bg-white/5"
            >
              <Archive className="h-4 w-4" />
              <span>{conversation.is_archived ? "Bỏ lưu trữ" : "Lưu trữ"}</span>
            </button>
          </div>
        </div>

        {/* Group Settings */}
        {conversation.conv_type === "GROUP" && isAdmin && (
          <div className="rounded-2xl border vyro-border bg-elevated/40 p-3 space-y-2.5">
            <p className="text-xs font-semibold text-ink-secondary">Quản trị nhóm</p>
            <div className="flex gap-2">
              <Input
                value={editingTitle}
                onChange={(e) => setEditingTitle(e.target.value)}
                placeholder="Tên nhóm..."
              />
              <Button
                size="sm"
                loading={savingTitle}
                onClick={async () => {
                  setSavingTitle(true);
                  await patchConv({ title: editingTitle }, "Đã đổi tên nhóm.");
                  setSavingTitle(false);
                }}
              >
                Lưu
              </Button>
            </div>
            <label className="inline-flex cursor-pointer items-center gap-2 rounded-xl border vyro-border bg-surface px-3 py-1.5 text-xs hover:bg-white/5">
              <ImageIcon className="h-3.5 w-3.5 text-brand-pulse" />
              Đổi ảnh nhóm
              <input
                type="file"
                accept="image/*"
                onChange={handleUploadGroupAvatar}
                className="hidden"
              />
            </label>
          </div>
        )}

        {/* Section Tabs */}
        <div className="flex rounded-xl border vyro-border bg-elevated/40 p-1 text-[11px]">
          <button
            type="button"
            onClick={() => setTab("members")}
            className={`flex-1 whitespace-nowrap rounded-lg px-1.5 py-1.5 font-medium ${
              tab === "members" ? "bg-brand-indigo text-white" : "text-ink-secondary"
            }`}
          >
            Thành viên ({conversation.members.length})
          </button>
          <button
            type="button"
            onClick={() => setTab("pins")}
            className={`flex-1 whitespace-nowrap rounded-lg px-1.5 py-1.5 font-medium ${
              tab === "pins" ? "bg-brand-indigo text-white" : "text-ink-secondary"
            }`}
          >
            Ghim ({pins.length})
          </button>
          <button
            type="button"
            onClick={() => setTab("media")}
            className={`flex-1 whitespace-nowrap rounded-lg px-1.5 py-1.5 font-medium ${
              tab === "media" ? "bg-brand-indigo text-white" : "text-ink-secondary"
            }`}
          >
            Media ({attachments.length})
          </button>
        </div>

        {tab === "members" && (
          <div className="space-y-2">
            {conversation.conv_type === "GROUP" && isAdmin && (
              <Button
                size="sm"
                variant="secondary"
                className="w-full"
                onClick={() => setAddMemberOpen(true)}
              >
                <UserPlus className="h-4 w-4" /> Thêm thành viên
              </Button>
            )}
            {conversation.members.map((m) => (
              <div
                key={m.user_id}
                className="flex items-center justify-between gap-2 rounded-xl border vyro-border bg-elevated/40 px-3 py-2"
              >
                <div className="min-w-0">
                  <p className="text-xs font-semibold truncate flex items-center gap-1.5">
                    {m.display_name}
                    {m.member_role === "OWNER" && <Crown className="h-3.5 w-3.5 text-amber-400" />}
                    {m.member_role === "ADMIN" && (
                      <ShieldCheck className="h-3.5 w-3.5 text-brand-pulse" />
                    )}
                  </p>
                  <p className="text-[11px] text-ink-secondary truncate">
                    @{m.username} · {m.is_online ? "Online" : m.member_role}
                  </p>
                </div>
                {conversation.conv_type === "GROUP" && m.user_id !== currentUserId && (
                  <div className="flex items-center gap-1">
                    {isOwner && m.member_role !== "OWNER" && (
                      <button
                        type="button"
                        title="Chuyển quyền trưởng nhóm"
                        onClick={() =>
                          void patchConv(
                            { transfer_owner_to_user_id: m.user_id },
                            `Đã chuyển quyền trưởng nhóm cho @${m.username}.`
                          )
                        }
                        className="rounded-lg p-1.5 text-amber-300 hover:bg-amber-500/10"
                      >
                        <Crown className="h-3.5 w-3.5" />
                      </button>
                    )}
                    {isAdmin && m.member_role !== "OWNER" && (
                      <button
                        type="button"
                        title="Xóa khỏi nhóm"
                        onClick={() => void handleRemoveMember(m.user_id)}
                        className="rounded-lg p-1.5 text-red-400 hover:bg-red-500/10"
                      >
                        <UserMinus className="h-3.5 w-3.5" />
                      </button>
                    )}
                  </div>
                )}
              </div>
            ))}
            {conversation.conv_type === "GROUP" && (
              <Button
                variant="danger"
                size="sm"
                className="w-full mt-2"
                onClick={() => void handleRemoveMember(currentUserId)}
              >
                <LogOut className="h-4 w-4" /> Rời khỏi nhóm
              </Button>
            )}
          </div>
        )}

        {tab === "pins" && (
          <div className="space-y-2">
            {pins.length === 0 ? (
              <p className="text-xs text-ink-secondary text-center py-4">
                Chưa có tin nhắn nào được ghim.
              </p>
            ) : (
              pins.map((p) => (
                <div
                  key={p.id}
                  className="rounded-xl border vyro-border bg-elevated/40 p-2.5 text-xs space-y-1.5"
                >
                  <button
                    type="button"
                    onClick={() => onJumpToMessage(p.message_id)}
                    className="w-full text-left hover:text-brand-pulse"
                  >
                    <p className="font-semibold">
                      @{p.message.sender_username || "member"}
                    </p>
                    <p className="text-ink-secondary line-clamp-2">
                      {p.message.body || `[${p.message.message_type}]`}
                    </p>
                  </button>
                  <button
                    type="button"
                    onClick={async () => {
                      await apiFetch(`/messages/${p.message_id}/pin`, { method: "DELETE" });
                      await onRefreshConversation();
                    }}
                    className="text-[11px] text-amber-300 hover:underline"
                  >
                    Bỏ ghim
                  </button>
                </div>
              ))
            )}
          </div>
        )}

        {tab === "media" && (
          <div className="grid grid-cols-2 gap-2">
            {attachments.length === 0 ? (
              <p className="col-span-2 text-xs text-ink-secondary text-center py-4">
                Chưa có ảnh, video hay tệp chia sẻ.
              </p>
            ) : (
              attachments.map((att) =>
                att.attachment_kind === "IMAGE" && att.public_url ? (
                  <a
                    key={att.id}
                    href={att.public_url}
                    target="_blank"
                    rel="noreferrer"
                    className="block aspect-square rounded-xl overflow-hidden border vyro-border bg-black"
                  >
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img
                      src={att.public_url}
                      alt={att.file_name}
                      className="h-full w-full object-cover"
                    />
                  </a>
                ) : (
                  <a
                    key={att.id}
                    href={att.public_url || "#"}
                    target="_blank"
                    rel="noreferrer"
                    className="col-span-2 flex items-center gap-2 rounded-xl border vyro-border bg-elevated/40 p-2 text-xs hover:bg-white/5"
                  >
                    <FileText className="h-4 w-4 shrink-0 text-brand-pulse" />
                    <span className="truncate">{att.file_name}</span>
                  </a>
                )
              )
            )}
          </div>
        )}
      </div>

      <Modal open={addMemberOpen} onClose={() => setAddMemberOpen(false)} title="Thêm thành viên">
        <div className="space-y-3">
          <Input
            label="Tìm người dùng"
            placeholder="@username..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
          />
          <div className="max-h-56 overflow-y-auto space-y-1.5">
            {foundUsers.map((u) => (
              <button
                key={u.id}
                type="button"
                onClick={() => void handleAddMember(u.id)}
                className="w-full rounded-xl border vyro-border bg-elevated/50 px-3 py-2 text-left text-xs hover:bg-white/10"
              >
                <span className="font-semibold">{u.display_name}</span>{" "}
                <span className="text-ink-secondary">@{u.username}</span>
              </button>
            ))}
          </div>
        </div>
      </Modal>
    </div>
  );
}
