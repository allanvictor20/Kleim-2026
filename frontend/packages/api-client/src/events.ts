/**
 * Server-Sent Events for order timelines and the seller dashboard (ADR-009). EventSource cannot send
 * headers, so the access token goes in the query string for these streams only. The browser resends
 * Last-Event-ID on reconnect so missed events are replayed. After repeated failures the caller is told
 * to fall back to polling.
 */
import { API_BASE } from "./client";
import { useAuthStore } from "./auth-store";

export interface StreamEvent {
  type: "order.status" | "rider.location" | "delivery.status";
  data: Record<string, unknown>;
}

const TYPES = ["order.status", "rider.location", "delivery.status"] as const;

function subscribe(
  path: string,
  onEvent: (e: StreamEvent) => void,
  onHealth?: (live: boolean) => void,
): () => void {
  let es: EventSource | null = null;
  let failures = 0;
  let closed = false;
  let retryTimer: number | undefined;

  const open = () => {
    const token = useAuthStore.getState().accessToken ?? "";
    es = new EventSource(`${API_BASE}${path}?access_token=${encodeURIComponent(token)}`);
    es.onopen = () => {
      failures = 0;
      onHealth?.(true);
    };
    for (const type of TYPES) {
      es.addEventListener(type, (msg) => {
        try {
          onEvent({ type, data: JSON.parse((msg as MessageEvent).data) as Record<string, unknown> });
        } catch {
          /* ignore malformed event */
        }
      });
    }
    es.onerror = () => {
      failures += 1;
      if (failures >= 3 && es) {
        es.close();
        onHealth?.(false);
        if (!closed) retryTimer = window.setTimeout(open, 30_000); // token may have refreshed meanwhile
      }
    };
  };
  open();
  return () => {
    closed = true;
    window.clearTimeout(retryTimer);
    es?.close();
  };
}

export function subscribeOrderEvents(
  orderId: string,
  onEvent: (e: StreamEvent) => void,
  onHealth?: (live: boolean) => void,
): () => void {
  return subscribe(`/orders/${orderId}/events`, onEvent, onHealth);
}

export function subscribeStoreEvents(
  storeId: string,
  onEvent: (e: StreamEvent) => void,
  onHealth?: (live: boolean) => void,
): () => void {
  return subscribe(`/seller/stores/${storeId}/events`, onEvent, onHealth);
}

/** Rider WebSocket URL (offers in, location out). */
export function riderSocketUrl(): string {
  const token = useAuthStore.getState().accessToken ?? "";
  const proto = window.location.protocol === "https:" ? "wss" : "ws";
  return `${proto}://${window.location.host}${API_BASE}/rider/ws?access_token=${encodeURIComponent(token)}`;
}
