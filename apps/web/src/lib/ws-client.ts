import { apiFetch } from "@/lib/api-client";

export type WsConnectionStatus = "disconnected" | "connecting" | "connected" | "reconnecting";

export interface WsServerEvent {
  type: string;
  data: Record<string, unknown>;
}

type EventListener = (event: WsServerEvent) => void;
type StatusListener = (status: WsConnectionStatus) => void;

const WS_BASE = process.env.NEXT_PUBLIC_WS_URL || "ws://127.0.0.1:8000/ws/v1";

class VyroWsClient {
  private socket: WebSocket | null = null;
  private listeners = new Set<EventListener>();
  private statusListeners = new Set<StatusListener>();
  private heartbeatTimer: ReturnType<typeof setInterval> | null = null;
  private reconnectTimer: ReturnType<typeof setTimeout> | null = null;
  private retryDelayMs = 1000;
  private shouldRun = false;
  private status: WsConnectionStatus = "disconnected";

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

  public async connect(): Promise<void> {
    if (this.socket && this.socket.readyState <= WebSocket.OPEN) return;
    this.shouldRun = true;
    this.setStatus(this.retryDelayMs > 1000 ? "reconnecting" : "connecting");

    const ticketRes = await apiFetch<{ ticket: string }>("/auth/ws-ticket", {
      method: "POST",
    });
    if (!ticketRes.success || !ticketRes.data?.ticket) {
      this.scheduleReconnect();
      return;
    }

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
        const parsed = JSON.parse(String(ev.data)) as WsServerEvent;
        this.listeners.forEach((cb) => cb(parsed));
      } catch {
        // ignore malformed frames
      }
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
  }

  private scheduleReconnect() {
    if (!this.shouldRun) return;
    this.setStatus("reconnecting");
    if (this.reconnectTimer) clearTimeout(this.reconnectTimer);
    this.reconnectTimer = setTimeout(() => {
      void this.connect();
    }, this.retryDelayMs);
    this.retryDelayMs = Math.min(15_000, this.retryDelayMs * 2);
  }

  public send(type: string, data: Record<string, unknown>) {
    if (this.socket?.readyState === WebSocket.OPEN) {
      this.socket.send(JSON.stringify({ type, data }));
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
