"use client";

import { Ban, ShieldOff, VolumeX } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/Button";
import { Modal } from "@/components/ui/Modal";
import { useToast } from "@/components/ui/Toast";
import { blockUser, muteUser, restrictUser, unmuteUser, unrestrictUser } from "@/lib/trust-safety-api";

export function BlockConfirmModal({
  open,
  onClose,
  targetUserId,
  targetUsername,
  onCompleted,
}: {
  open: boolean;
  onClose: () => void;
  targetUserId: string;
  targetUsername: string;
  onCompleted?: () => void;
}) {
  const { pushToast } = useToast();
  const [busy, setBusy] = useState(false);

  const handleConfirm = async () => {
    setBusy(true);
    const res = await blockUser(targetUserId);
    setBusy(false);
    if (!res.success) {
      pushToast(res.error?.message || "Không thể chặn tài khoản.", "error");
      return;
    }
    pushToast(`Đã chặn @${targetUsername}.`, "success");
    onCompleted?.();
    onClose();
  };

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={`Chặn @${targetUsername}?`}
      description="Tài khoản bị chặn sẽ không thể theo dõi, nhắn tin, nhắc tên hay tương tác với bài viết của bạn."
    >
      <div className="space-y-4 text-xs text-ink-secondary">
        <ul className="list-disc pl-4 space-y-1">
          <li>Tự động hủy theo dõi hai chiều giữa hai tài khoản.</li>
          <li>Không đề xuất hai tài khoản cho nhau trên trang Khám phá và Tìm kiếm.</li>
          <li>Dữ liệu lịch sử vẫn được bảo toàn an toàn; bạn có thể gỡ chặn bất cứ lúc nào.</li>
        </ul>
        <div className="flex justify-end gap-2">
          <Button variant="ghost" size="sm" onClick={onClose} disabled={busy}>
            Hủy
          </Button>
          <Button variant="danger" size="sm" loading={busy} onClick={() => void handleConfirm()}>
            <Ban className="h-3.5 w-3.5" /> Xác nhận chặn
          </Button>
        </div>
      </div>
    </Modal>
  );
}

export function MuteSettingsModal({
  open,
  onClose,
  targetUserId,
  targetUsername,
  isMuted,
  onChanged,
}: {
  open: boolean;
  onClose: () => void;
  targetUserId: string;
  targetUsername: string;
  isMuted: boolean;
  onChanged?: (muted: boolean) => void;
}) {
  const { pushToast } = useToast();
  const [mutePosts, setMutePosts] = useState(true);
  const [muteStories, setMuteStories] = useState(true);
  const [muteNotifications, setMuteNotifications] = useState(true);
  const [busy, setBusy] = useState(false);

  const handleSave = async () => {
    setBusy(true);
    const res = await muteUser(targetUserId, {
      mute_posts: mutePosts,
      mute_stories: muteStories,
      mute_notifications: muteNotifications,
    });
    setBusy(false);
    if (!res.success) {
      pushToast(res.error?.message || "Không thể cập nhật mute.", "error");
      return;
    }
    pushToast(`Đã ẩn (mute) @${targetUsername} một cách kín đáo.`, "success");
    onChanged?.(true);
    onClose();
  };

  const handleUnmute = async () => {
    setBusy(true);
    const res = await unmuteUser(targetUserId);
    setBusy(false);
    if (res.success) {
      pushToast(`Đã bật lại nội dung từ @${targetUsername}.`, "success");
      onChanged?.(false);
      onClose();
    }
  };

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={`Ẩn (Mute) @${targetUsername}`}
      description="Giảm hiển thị nội dung và tắt thông báo từ tài khoản này. Họ sẽ không nhận được thông báo."
    >
      <div className="space-y-3 text-xs">
        <label className="flex items-center justify-between rounded-xl border vyro-border bg-surface p-3 cursor-pointer">
          <span>Ẩn bài viết trên Bảng tin</span>
          <input
            type="checkbox"
            checked={mutePosts}
            onChange={(e) => setMutePosts(e.target.checked)}
            className="h-4 w-4 accent-brand-indigo"
          />
        </label>
        <label className="flex items-center justify-between rounded-xl border vyro-border bg-surface p-3 cursor-pointer">
          <span>Ẩn story và nội dung ngắn</span>
          <input
            type="checkbox"
            checked={muteStories}
            onChange={(e) => setMuteStories(e.target.checked)}
            className="h-4 w-4 accent-brand-indigo"
          />
        </label>
        <label className="flex items-center justify-between rounded-xl border vyro-border bg-surface p-3 cursor-pointer">
          <span>Tắt thông báo từ tài khoản này</span>
          <input
            type="checkbox"
            checked={muteNotifications}
            onChange={(e) => setMuteNotifications(e.target.checked)}
            className="h-4 w-4 accent-brand-indigo"
          />
        </label>

        <div className="flex justify-end gap-2 pt-2">
          {isMuted && (
            <Button variant="secondary" size="sm" disabled={busy} onClick={() => void handleUnmute()}>
              Gỡ Mute
            </Button>
          )}
          <Button variant="ghost" size="sm" onClick={onClose} disabled={busy}>
            Đóng
          </Button>
          <Button size="sm" loading={busy} onClick={() => void handleSave()}>
            <VolumeX className="h-3.5 w-3.5" /> Lưu Mute
          </Button>
        </div>
      </div>
    </Modal>
  );
}

export function RestrictSettingsModal({
  open,
  onClose,
  targetUserId,
  targetUsername,
  isRestricted,
  onChanged,
}: {
  open: boolean;
  onClose: () => void;
  targetUserId: string;
  targetUsername: string;
  isRestricted: boolean;
  onChanged?: (restricted: boolean) => void;
}) {
  const { pushToast } = useToast();
  const [restrictComments, setRestrictComments] = useState(true);
  const [restrictMessages, setRestrictMessages] = useState(true);
  const [restrictInteractions, setRestrictInteractions] = useState(true);
  const [busy, setBusy] = useState(false);

  const handleSave = async () => {
    setBusy(true);
    const res = await restrictUser(targetUserId, {
      restrict_comments: restrictComments,
      restrict_messages: restrictMessages,
      restrict_interactions: restrictInteractions,
    });
    setBusy(false);
    if (!res.success) {
      pushToast(res.error?.message || "Không thể áp dụng hạn chế.", "error");
      return;
    }
    pushToast(`Đã hạn chế tương tác từ @${targetUsername}.`, "success");
    onChanged?.(true);
    onClose();
  };

  const handleUnrestrict = async () => {
    setBusy(true);
    const res = await unrestrictUser(targetUserId);
    setBusy(false);
    if (res.success) {
      pushToast(`Đã gỡ hạn chế với @${targetUsername}.`, "success");
      onChanged?.(false);
      onClose();
    }
  };

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={`Hạn chế (Restrict) @${targetUsername}`}
      description="Mức bảo vệ nhẹ hơn chặn: bình luận từ người này chỉ bạn nhìn thấy và hạn chế nhắn tin/tương tác không mong muốn."
    >
      <div className="space-y-3 text-xs">
        <label className="flex items-center justify-between rounded-xl border vyro-border bg-surface p-3 cursor-pointer">
          <span>Kiểm soát hiển thị bình luận trên bài viết của bạn</span>
          <input
            type="checkbox"
            checked={restrictComments}
            onChange={(e) => setRestrictComments(e.target.checked)}
            className="h-4 w-4 accent-brand-indigo"
          />
        </label>
        <label className="flex items-center justify-between rounded-xl border vyro-border bg-surface p-3 cursor-pointer">
          <span>Hạn chế gửi tin nhắn trực tiếp mới tới bạn</span>
          <input
            type="checkbox"
            checked={restrictMessages}
            onChange={(e) => setRestrictMessages(e.target.checked)}
            className="h-4 w-4 accent-brand-indigo"
          />
        </label>
        <label className="flex items-center justify-between rounded-xl border vyro-border bg-surface p-3 cursor-pointer">
          <span>Tắt thông báo tương tác từ người này</span>
          <input
            type="checkbox"
            checked={restrictInteractions}
            onChange={(e) => setRestrictInteractions(e.target.checked)}
            className="h-4 w-4 accent-brand-indigo"
          />
        </label>

        <div className="flex justify-end gap-2 pt-2">
          {isRestricted && (
            <Button
              variant="secondary"
              size="sm"
              disabled={busy}
              onClick={() => void handleUnrestrict()}
            >
              Gỡ Restrict
            </Button>
          )}
          <Button variant="ghost" size="sm" onClick={onClose} disabled={busy}>
            Đóng
          </Button>
          <Button size="sm" loading={busy} onClick={() => void handleSave()}>
            <ShieldOff className="h-3.5 w-3.5" /> Lưu Restrict
          </Button>
        </div>
      </div>
    </Modal>
  );
}
