import { apiFetch } from "@/lib/api-client";

export interface PushSubscribeOutcome {
  supported: boolean;
  configured: boolean;
  subscribed: boolean;
  permission: NotificationPermission | "unsupported";
  message: string;
}

function urlBase64ToUint8Array(base64String: string): Uint8Array {
  const padding = "=".repeat((4 - (base64String.length % 4)) % 4);
  const base64 = (base64String + padding).replace(/-/g, "+").replace(/_/g, "/");
  const rawData = atob(base64);
  const outputArray = new Uint8Array(rawData.length);
  for (let i = 0; i < rawData.length; i += 1) {
    outputArray[i] = rawData.charCodeAt(i);
  }
  return outputArray;
}

export function isWebPushSupported(): boolean {
  return (
    typeof window !== "undefined" &&
    "Notification" in window &&
    "serviceWorker" in navigator &&
    "PushManager" in window
  );
}

export async function subscribeBrowserWebPush(deviceLabel?: string): Promise<PushSubscribeOutcome> {
  if (!isWebPushSupported()) {
    return {
      supported: false,
      configured: false,
      subscribed: false,
      permission: "unsupported",
      message: "Trình duyệt hiện tại không hỗ trợ Web Push Notifications.",
    };
  }

  const vapidRes = await apiFetch<{ configured: boolean; public_key: string | null }>(
    "/notifications/push/vapid-key"
  );
  if (!vapidRes.success || !vapidRes.data?.configured || !vapidRes.data.public_key) {
    return {
      supported: true,
      configured: false,
      subscribed: false,
      permission: Notification.permission,
      message:
        "Máy chủ chưa cấu hình VAPID keys; hệ thống vẫn đồng bộ thông báo thời gian thực qua WebSocket.",
    };
  }

  const permission = await Notification.requestPermission();
  if (permission !== "granted") {
    return {
      supported: true,
      configured: true,
      subscribed: false,
      permission,
      message: "Bạn chưa cấp quyền hiển thị thông báo trên trình duyệt.",
    };
  }

  const reg = await navigator.serviceWorker.ready;
  let sub = await reg.pushManager.getSubscription();
  if (!sub) {
    const keyBytes = urlBase64ToUint8Array(vapidRes.data.public_key);
    sub = await reg.pushManager.subscribe({
      userVisibleOnly: true,
      applicationServerKey: keyBytes.buffer as ArrayBuffer,
    });
  }

  const json = sub.toJSON();
  const p256dh = json.keys?.p256dh;
  const auth = json.keys?.auth;
  if (!json.endpoint || !p256dh || !auth) {
    return {
      supported: true,
      configured: true,
      subscribed: false,
      permission,
      message: "Không đọc được khóa mã hóa subscription từ trình duyệt.",
    };
  }

  const saveRes = await apiFetch("/notifications/push/subscribe", {
    method: "POST",
    body: JSON.stringify({
      endpoint: json.endpoint,
      keys: { p256dh, auth },
      device_label: deviceLabel || navigator.platform || "Web Browser",
    }),
  });

  if (!saveRes.success) {
    return {
      supported: true,
      configured: true,
      subscribed: false,
      permission,
      message: saveRes.error?.message || "Không thể lưu đăng ký push lên máy chủ.",
    };
  }

  return {
    supported: true,
    configured: true,
    subscribed: true,
    permission,
    message: "Đã bật thông báo đẩy Web Push cho thiết bị này.",
  };
}

export async function unsubscribeBrowserWebPush(): Promise<boolean> {
  if (!isWebPushSupported()) return false;
  const reg = await navigator.serviceWorker.ready;
  const sub = await reg.pushManager.getSubscription();
  if (!sub) return false;
  const endpoint = sub.endpoint;
  await sub.unsubscribe();
  await apiFetch("/notifications/push/unsubscribe", {
    method: "DELETE",
    body: JSON.stringify({ endpoint }),
  });
  return true;
}
