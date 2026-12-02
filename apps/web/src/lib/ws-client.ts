import { apiFetch } from "@/lib/api-client";

export type WsConnectionStatus = "disconnected" | "connecting" | "connected" | "reconnecting";

export interface WsServerEvent {
  event_id: string;
  event_type: string;
  conversation_id: string | null;
  sender_id: string | null;
  payload: Record<string, unknown>;
  created_at: string;
  // Backward-compatible fields
  type: string;
  data: Record<string, unknown>;
}

type EventListener = (event: WsServerEvent) => void;
type StatusListener = (status: WsConnectionStatus) => void;

const WS_BASE = process.env.NEXT_PUBLIC_WS_URL || "ws://127.0.0.1:8000/ws/v1";
const MAX_SEEN_EVENT_IDS = 1024;

export function normalizeWsEvent(raw: unknown): WsServerEvent | null {
  if (!raw || typeof raw !== "object") return null;
  const obj = raw as Record<string, unknown>;
  const eventType = String(obj.event_type || obj.type || "");
  if (!eventType) return null;
  const payload =
    obj.payload && typeof obj.payload === "object"
      ? (obj.payload as Record<string, unknown>)
      : obj.data && typeof obj.data === "object"
      ? (obj.data as Record<string, unknown>)
      : {};
  const eventId = String(
    obj.event_id ||
      `${eventType}:${obj.conversation_id || ""}:${payload.id || payload.message_id || Date.now()}`
  );
  return {
    event_id: eventId,
    event_type: eventType,
    conversation_id: obj.conversation_id ? String(obj.conversation_id) : null,
    sender_id: obj.sender_id ? String(obj.sender_id) : null,
    payload,
    created_at: String(obj.created_at || new Date().toISOString()),
    type: eventType,
    data: payload,
  };
}

class VyroWsClient {
  private socket: WebSocket | null = null;
  private listeners = new Set<EventListener>();
  private statusListeners = new Set<StatusListener>();
  private heartbeatTimer: ReturnType<typeof setInterval> | null = null;
  private reconnectTimer: ReturnType<typeof setTimeout> | null = null;
  private seenEventIds: string[] = [];
  private seenEventSet = new Set<string>();
  private retryDelayMs = 1000;
  private shouldRun = false;
  private status: WsConnectionStatus = "disconnected";
  private connectingPromise: Promise<void> | null = null;

  private setStatus(next: WsConnectionStatus) {
    this.status = next;
    this.statusListeners.forEach((cb) => cb(next));
  }

  public getStatus(): WsConnectionStatus {
    return this.status;
  }

  public subscribe(cb: EventListener): () => void {
    this.listeners.add(cb);
    return () => this.listeners.delete(cb);
  }

  public subscribeStatus(cb: StatusListener): () => void {
    this.statusListeners.add(cb);
    cb(this.status);
    return () => this.statusListeners.delete(cb);
  }

  private rememberEvent(eventId: string): boolean {
    if (this.seenEventSet.has(eventId)) return false;
    this.seenEventIds.push(eventId);
    this.seenEventSet.add(eventId);
    if (this.seenEventIds.length > MAX_SEEN_EVENT_IDS) {
      const oldest = this.seenEventIds.shift();
      if (oldest) this.seenEventSet.delete(oldest);
    }
    return true;
  }

  public async connect(): Promise<void> {
    if (this.socket && this.socket.readyState <= WebSocket.OPEN) return;
    if (this.connectingPromise) return this.connectingPromise;

    this.shouldRun = true;
    this.setStatus(this.retryDelayMs > 1000 ? "reconnecting" : "connecting");

    this.connectingPromise = (async () => {
      try {
        const ticketRes = await apiFetch<{ ticket: string }>("/auth/ws-ticket", {
          method: "POST",
        });
        if (!ticketRes.success || !ticketRes.data?.ticket) {
          this.scheduleReconnect();
          return;
        }
        if (!this.shouldRun) return;

        const ws = new WebSocket(`${WS_BASE}?ticket=${encodeURIComponent(ticketRes.data.ticket)}`);
        this.socket = ws;

        ws.onopen = () => {
          this.retryDelayMs = 1000;
          this.setStatus("connected");
          if (this.heartbeatTimer) clearInterval(this.heartbeatTimer);
          this.heartbeatTimer = setInterval(() => {
            this.send("ping", {});
          }, 25_000);
        };

        ws.onmessage = (ev) => {
          try {
            const parsed = normalizeWsEvent(JSON.parse(String(ev.data)));
            if (!parsed) return;
            if (!this.rememberEvent(parsed.event_id)) return;
            this.listeners.forEach((cb) => cb(parsed));
          } catch {
            // ignore malformed frames
          }
        };

        ws.onerror = () => {
          // Close handler will trigger reconnect cleanly
        };

        ws.onclose = () => {
          if (this.heartbeatTimer) clearInterval(this.heartbeatTimer);
          this.socket = null;
          if (this.shouldRun) {
            this.scheduleReconnect();
          } else {
            this.setStatus("disconnected");
          }
        };
      } finally {
        this.connectingPromise = null;
      }
    })();

    return this.connectingPromise;
  }

  private scheduleReconnect() {
    if (!this.shouldRun) return;
    this.setStatus("reconnecting");
    if (this.reconnectTimer) clearTimeout(this.reconnectTimer);
    this.reconnectTimer = setTimeout(() => {
      void this.connect();
    }, this.retryDelayMs);
    this.retryDelayMs = Math.min(20_000, this.retryDelayMs * 2);
  }

  public send(eventType: string, payload: Record<string, unknown>, conversationId?: string) {
    if (this.socket?.readyState === WebSocket.OPEN) {
      this.socket.send(
        JSON.stringify({
          event_type: eventType,
          type: eventType,
          conversation_id: conversationId ?? payload.conversation_id ?? null,
          payload,
          data: payload,
        })
      );
    }
  }

  public disconnect() {
    this.shouldRun = false;
    if (this.heartbeatTimer) clearInterval(this.heartbeatTimer);
    if (this.reconnectTimer) clearTimeout(this.reconnectTimer);
    this.socket?.close();
    this.socket = null;
    this.setStatus("disconnected");
  }
}

export const wsClient = new VyroWsClient();
