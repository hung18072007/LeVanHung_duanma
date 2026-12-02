import { apiFetch, getStoredTokens, type MediaStatusOut } from "@/lib/api-client";

export function parseUtcDate(value: string): Date {
  const hasZone = /([zZ]|[+-]\d{2}:\d{2})$/.test(value);
  return new Date(hasZone ? value : `${value}Z`);
}

export interface ConvMember {
  user_id: string;
  username: string;
  display_name: string;
  avatar_url?: string | null;
  member_role: "OWNER" | "ADMIN" | "MEMBER" | string;
  is_online: boolean;
  last_seen_at?: string | null;
  last_read_message_id?: string | null;
}

export interface ConversationItem {
  id: string;
  conv_type: "DIRECT" | "GROUP";
  title?: string | null;
  avatar_media_id?: string | null;
  avatar_url?: string | null;
  last_message_id?: string | null;
  last_message_at?: string | null;
  last_message_preview?: string | null;
  unread_count: number;
  is_pinned: boolean;
  is_archived: boolean;
  muted_until?: string | null;
  pinned_messages_count: number;
  members: ConvMember[];
}

export interface MessageAttachmentItem {
  id: string;
  media_id: string;
  attachment_kind: "IMAGE" | "VIDEO" | "VOICE" | "FILE" | string;
  file_name: string;
  mime_type?: string | null;
  size_bytes: number;
  duration_ms?: number | null;
  public_url?: string | null;
  thumbnail_url?: string | null;
}

export interface MessageReplySnippet {
  id: string;
  sender_id?: string | null;
  sender_username?: string | null;
  sender_display_name?: string | null;
  message_type: string;
  body: string;
  is_unsent: boolean;
}

export interface MessageReactionSummary {
  emoji: string;
  count: number;
  reacted_by_me: boolean;
  user_ids: string[];
}

export interface MessageItem {
  id: string;
  conversation_id: string;
  sender_id?: string | null;
  sender_username?: string | null;
  sender_display_name?: string | null;
  sender_avatar_url?: string | null;
  message_type: "TEXT" | "MEDIA" | "FILE" | "VOICE" | "POST_SHARE" | string;
  body: string;
  status: "SENDING" | "SENT" | "DELIVERED" | "READ" | "FAILED" | string;
  reply_to_message_id?: string | null;
  reply_to?: MessageReplySnippet | null;
  forwarded_from_message_id?: string | null;
  shared_post_id?: string | null;
  client_msg_id: string;
  attachments: MessageAttachmentItem[];
  reactions: MessageReactionSummary[];
  is_pinned: boolean;
  delivered_count: number;
  read_count: number;
  read_by_user_ids: string[];
  edited_at?: string | null;
  unsent_at?: string | null;
  created_at: string;
  _optimistic?: boolean;
  _error?: string;
}

export interface PinnedMessageItem {
  id: string;
  conversation_id: string;
  message_id: string;
  pinned_by?: string | null;
  pinned_at: string;
  message: MessageItem;
}

export interface NotificationItem {
  id: string;
  notif_type: string;
  category: string;
  entity_type?: string | null;
  entity_id?: string | null;
  payload_json: { text?: string; sender_name?: string; conversation_id?: string; status?: string };
  is_read: boolean;
  read_at?: string | null;
  created_at: string;
  actor?: {
    id: string;
    username: string;
    display_name: string;
    avatar_url?: string | null;
  } | null;
}

export interface NotificationsListResponse {
  items: NotificationItem[];
  unread_count: number;
  next_cursor?: string | null;
  has_more: boolean;
}

export interface NotificationPreferences {
  in_app_enabled: boolean;
  web_push_enabled: boolean;
  mute_all_until?: string | null;
  type_settings: Record<string, boolean>;
}

export interface PushSubscriptionItem {
  id: string;
  endpoint: string;
  device_label?: string | null;
  is_active: boolean;
  last_used_at?: string | null;
  created_at: string;
}

export type ChatMediaKind = "IMAGE" | "VIDEO" | "AUDIO" | "DOCUMENT";

export async function uploadChatMediaToPipeline(
  blob: Blob,
  filename: string,
  kind: ChatMediaKind,
  onProgress?: (pct: number, stage: string) => void
): Promise<{ mediaId: string; previewUrl?: string } | { error: string }> {
  const fallbackMime =
    kind === "IMAGE"
      ? "image/webp"
      : kind === "VIDEO"
      ? "video/webm"
      : kind === "AUDIO"
      ? "audio/webm"
      : "application/octet-stream";

  const initRes = await apiFetch<{
    media_id: string;
    chunk_size_bytes: number;
    upload_urls: { part_number: number; url: string }[];
  }>("/media/uploads/init", {
    method: "POST",
    body: JSON.stringify({
      media_kind: kind,
      filename,
      declared_mime: blob.type || fallbackMime,
      size_bytes: blob.size,
      visibility: "PUBLIC",
    }),
  });

  if (!initRes.success || !initRes.data) {
    return { error: initRes.error?.message || "Không thể khởi tạo tải tệp đính kèm." };
  }

  const { media_id, chunk_size_bytes, upload_urls } = initRes.data;
  const { access } = getStoredTokens();
  const completedParts: { part_number: number; etag: string }[] = [];

  for (const part of upload_urls) {
    const start = (part.part_number - 1) * chunk_size_bytes;
    const end = Math.min(blob.size, start + chunk_size_bytes);
    const chunk = blob.slice(start, end);
    const isLocalChunk = part.url.includes("/media/uploads/");

    const putRes = await fetch(part.url, {
      method: "PUT",
      headers: isLocalChunk && access ? { Authorization: `Bearer ${access}` } : {},
      body: chunk,
    });
    if (!putRes.ok) {
      return { error: `Lỗi tải phần #${part.part_number}` };
    }
    let etag = putRes.headers.get("ETag") || `"part-${part.part_number}"`;
    if (isLocalChunk) {
      const json = (await putRes.json()) as { data?: { etag?: string } };
      if (json.data?.etag) etag = json.data.etag;
    }
    completedParts.push({ part_number: part.part_number, etag });
    onProgress?.(Math.round((completedParts.length / upload_urls.length) * 60), "UPLOADING");
  }

  const completeRes = await apiFetch(`/media/uploads/${media_id}/complete`, {
    method: "POST",
    body: JSON.stringify({ parts: completedParts }),
  });
  if (!completeRes.success) {
    return { error: completeRes.error?.message || "Không thể hoàn tất tải tệp." };
  }

  for (let i = 0; i < 60; i++) {
    const stRes = await apiFetch<MediaStatusOut>(`/media/${media_id}/status`);
    if (stRes.success && stRes.data) {
      onProgress?.(stRes.data.progress_pct, stRes.data.status);
      if (stRes.data.status === "READY") {
        return {
          mediaId: media_id,
          previewUrl: stRes.data.thumbnail_url || stRes.data.public_url || undefined,
        };
      }
      if (stRes.data.status === "FAILED" || stRes.data.status === "REJECTED") {
        return { error: stRes.data.failure_reason || "Tệp bị từ chối khi kiểm tra an toàn." };
      }
    }
    await new Promise((r) => setTimeout(r, 400));
  }

  return { error: "Hết thời gian chờ xử lý tệp đính kèm." };
}
