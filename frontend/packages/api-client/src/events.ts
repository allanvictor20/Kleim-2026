/**
 * Server-Sent Events for order timelines (ADR-009). EventSource cannot send headers, so the access
 * token goes in the query string for this stream only. The browser resends Last-Event-ID on
 * reconnect so missed events are replayed. Falls back to polling when SSE keeps failing.
 */
import { API_BASE } from "./client";
import { useAuthStore } from "./auth-store";

export interface OrderStreamEvent {
  type: "order.status" | "rider.location" | "delivery.status";
  data: Record<string, unknown>;
}

export function subscribeOrderEvents(
  orderId: string,
  onEvent: (e: OrderStreamEvent) => void,
  onFallback?: () => void,
): () => void {
  let es: EventSource | null = null;
  let failures = 0;
  let closed = false;

  const open = () => {
    const token = useAuthStore.getState().accessToken ?? "";
    es = new EventSource(`${API_BASE}/orders/${orderId}/events?access_token=${encodeURIComponent(token)}`);
    for (const type of ["order.status", "rider.location", "delivery.status"] as const) {
      es.addEventListener(type, (msg) => {
        failures = 0;
        try {
          onEvent({ type, data: JSON.parse((msg as MessageEvent).data) });
        } catch {
          /* ignore malformed event */
        }
      });
    }
    es.onerror = () => {
      failures += 1;
      if (failures >= 3 && es) {
        es.close();
        onFallback?.();
        if (!closed) window.setTimeout(open, 30_000);
      }
    };
  };
  open();
  return () => {
    closed = true;
    es?.close();
  };
}

/** Rider WebSocket URL (offers in, location out). */
export function riderSocketUrl(): string {
  const token = useAuthStore.getState().accessToken ?? "";
  const proto = window.location.protocol === "https:" ? "wss" : "ws";
  return `${proto}://${window.location.host}${API_BASE}/rider/ws?access_token=${encodeURIComponent(token)}`;
}
