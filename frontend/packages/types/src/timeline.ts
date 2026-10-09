import { ORDER_STATUS_TEXT, type OrderStatus } from "./index";

export interface HistoryEvent {
  from_status?: string | null;
  to_status: string;
  reason?: string | null;
  at: string;
}

export interface TimelineRow {
  label: string;
  at?: string | null;
  state: "done" | "now" | "todo" | "bad";
  note?: string | null;
}

const BAD = new Set([
  "REJECTED",
  "EXPIRED",
  "PAYMENT_FAILED",
  "DELIVERY_FAILED",
  "CANCELLED_BY_CUSTOMER",
  "CANCELLED",
]);
const SHOWN = new Set([
  "PENDING_SELLER",
  "AWAITING_PAYMENT",
  "PREPARING",
  "READY_FOR_PICKUP",
  "IN_TRANSIT",
  "DELIVERED",
  "PARTIALLY_DELIVERED",
  "RETURNED",
  ...BAD,
]);
const NEXT: OrderStatus[] = ["PENDING_SELLER", "PREPARING", "READY_FOR_PICKUP", "IN_TRANSIT", "DELIVERED"];

/** Customer timeline: what happened (with times), then the remaining happy-path steps greyed out. */
export function buildTimeline(status: string, history: HistoryEvent[]): TimelineRow[] {
  const rows: TimelineRow[] = history
    .filter((h) => SHOWN.has(h.to_status))
    .map((h) => ({
      label: ORDER_STATUS_TEXT[h.to_status as OrderStatus]?.timeline ?? h.to_status,
      at: h.at,
      state: BAD.has(h.to_status) ? "bad" : "done",
      note: BAD.has(h.to_status) && h.reason ? h.reason.replace(/_/g, " ") : null,
    }));
  if (rows.length && !BAD.has(status) && !["DELIVERED", "PARTIALLY_DELIVERED", "RETURNED"].includes(status)) {
    rows[rows.length - 1].state = "now";
    const reached = new Set(history.map((h) => h.to_status));
    const idx = Math.max(...NEXT.map((s, i) => (reached.has(s) ? i : -1)));
    for (const s of NEXT.slice(idx + 1)) {
      rows.push({ label: ORDER_STATUS_TEXT[s].timeline, state: "todo" });
    }
  }
  return rows;
}
