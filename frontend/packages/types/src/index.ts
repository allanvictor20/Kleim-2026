/** Shared enums, status wording (UI/UX Style Guide §7.2) and formatters. */

export const ORDER_STATUSES = [
  "PENDING_SELLER",
  "ACCEPTED",
  "AWAITING_PAYMENT",
  "CONFIRMED",
  "PREPARING",
  "READY_FOR_PICKUP",
  "IN_TRANSIT",
  "DELIVERED",
  "PARTIALLY_DELIVERED",
  "RETURNED",
  "DELIVERY_FAILED",
  "REJECTED",
  "EXPIRED",
  "CANCELLED_BY_CUSTOMER",
  "PAYMENT_FAILED",
  "CANCELLED",
] as const;
export type OrderStatus = (typeof ORDER_STATUSES)[number];

export const DELIVERY_STATUSES = [
  "UNASSIGNED",
  "OFFERED",
  "ACCEPTED",
  "AT_PICKUP",
  "PICKED_UP",
  "EN_ROUTE",
  "AT_DROPOFF",
  "DELIVERED",
  "PARTIALLY_DELIVERED",
  "RETURNING",
  "RETURNED_TO_SELLER",
  "FAILED",
  "CANCELLED",
] as const;
export type DeliveryStatus = (typeof DELIVERY_STATUSES)[number];

interface Wording {
  headline: string;
  timeline: string;
  tone: "neutral" | "blue" | "green" | "amber" | "pink";
}

export const ORDER_STATUS_TEXT: Record<OrderStatus, Wording> = {
  PENDING_SELLER: { headline: "Waiting for the store to confirm", timeline: "Order placed", tone: "amber" },
  ACCEPTED: { headline: "Store confirmed your order", timeline: "Store confirmed", tone: "blue" },
  AWAITING_PAYMENT: {
    headline: "Approve the payment prompt",
    timeline: "Store confirmed, payment requested",
    tone: "amber",
  },
  CONFIRMED: { headline: "Order confirmed", timeline: "Order confirmed", tone: "blue" },
  PREPARING: { headline: "Store is packing your order", timeline: "Store is packing", tone: "blue" },
  READY_FOR_PICKUP: { headline: "Ready, finding a rider", timeline: "Ready for pickup", tone: "blue" },
  IN_TRANSIT: { headline: "On the way", timeline: "Picked up by rider", tone: "blue" },
  DELIVERED: { headline: "Delivered", timeline: "Delivered", tone: "green" },
  PARTIALLY_DELIVERED: {
    headline: "Delivered, some items returned",
    timeline: "Delivered, some items returned",
    tone: "green",
  },
  RETURNED: { headline: "All items returned at the door", timeline: "All items returned", tone: "neutral" },
  REJECTED: { headline: "Store couldn’t fulfil this order", timeline: "Rejected by store", tone: "pink" },
  EXPIRED: {
    headline: "Store didn’t respond in time",
    timeline: "Expired: no response from store",
    tone: "pink",
  },
  PAYMENT_FAILED: { headline: "Payment wasn’t completed", timeline: "Payment not completed", tone: "pink" },
  DELIVERY_FAILED: { headline: "Delivery failed", timeline: "Delivery failed", tone: "pink" },
  CANCELLED_BY_CUSTOMER: { headline: "Cancelled", timeline: "Cancelled by you", tone: "neutral" },
  CANCELLED: { headline: "Cancelled", timeline: "Cancelled by Kleim support", tone: "neutral" },
};

/** Seller-facing short labels. */
export const SELLER_STATUS_LABEL: Record<OrderStatus, string> = {
  PENDING_SELLER: "Needs your action",
  ACCEPTED: "Accepted",
  AWAITING_PAYMENT: "Waiting for payment",
  CONFIRMED: "Confirmed",
  PREPARING: "Preparing",
  READY_FOR_PICKUP: "Ready for pickup",
  IN_TRANSIT: "With rider",
  DELIVERED: "Delivered",
  PARTIALLY_DELIVERED: "Partly returned",
  RETURNED: "Returned",
  DELIVERY_FAILED: "Delivery failed",
  REJECTED: "Rejected",
  EXPIRED: "Expired",
  CANCELLED_BY_CUSTOMER: "Cancelled by customer",
  PAYMENT_FAILED: "Payment failed",
  CANCELLED: "Cancelled",
};

export const DELIVERY_STATUS_LABEL: Record<DeliveryStatus, string> = {
  UNASSIGNED: "Finding a rider",
  OFFERED: "Offered to rider",
  ACCEPTED: "Head to the store",
  AT_PICKUP: "Collect the items",
  PICKED_UP: "Picked up",
  EN_ROUTE: "Head to the customer",
  AT_DROPOFF: "Hand over the items",
  DELIVERED: "Delivered",
  PARTIALLY_DELIVERED: "Return the declined items",
  RETURNING: "Return items to the store",
  RETURNED_TO_SELLER: "Returned to store",
  FAILED: "Delivery failed",
  CANCELLED: "Cancelled",
};

/** Customer happy path shown as a timeline with remaining steps greyed out. */
export const ORDER_HAPPY_PATH: OrderStatus[] = [
  "PENDING_SELLER",
  "PREPARING",
  "READY_FOR_PICKUP",
  "IN_TRANSIT",
  "DELIVERED",
];

export const TERMINAL_BAD: OrderStatus[] = [
  "REJECTED",
  "EXPIRED",
  "PAYMENT_FAILED",
  "CANCELLED_BY_CUSTOMER",
  "CANCELLED",
  "RETURNED",
];
export const ACTIVE_ORDER: OrderStatus[] = [
  "PENDING_SELLER",
  "ACCEPTED",
  "AWAITING_PAYMENT",
  "CONFIRMED",
  "PREPARING",
  "READY_FOR_PICKUP",
  "IN_TRANSIT",
  "DELIVERY_FAILED",
];

export const isActiveOrder = (s: string): boolean => (ACTIVE_ORDER as string[]).includes(s);

/** UGX 145,000 — currency code, space, comma thousands, no decimals (Style Guide §4.2). */
export function formatUGX(amount: number | null | undefined, withCode = true): string {
  const n = Math.round(amount ?? 0);
  const body = Math.abs(n)
    .toString()
    .replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  return `${n < 0 ? "−" : ""}${withCode ? "UGX " : ""}${body}`;
}

const EAT = "Africa/Kampala";

export function formatTime(iso: string | Date | null | undefined): string {
  if (!iso) return "";
  const d = typeof iso === "string" ? new Date(iso) : iso;
  return d
    .toLocaleTimeString("en-GB", { hour: "numeric", minute: "2-digit", hour12: true, timeZone: EAT })
    .replace(" ", " ")
    .toLowerCase();
}

export function formatDate(iso: string | Date | null | undefined): string {
  if (!iso) return "";
  const d = typeof iso === "string" ? new Date(iso) : iso;
  return d.toLocaleDateString("en-GB", { day: "numeric", month: "short", timeZone: EAT });
}

export function formatDateTime(iso: string | Date | null | undefined): string {
  if (!iso) return "";
  return `${formatDate(iso)}, ${formatTime(iso)}`;
}

export function formatKm(km: number | null | undefined): string {
  if (km === null || km === undefined) return "";
  return km < 1 ? `${Math.round(km * 1000)} m` : `${km.toFixed(1)} km`;
}

/** "3:05" from seconds; used by countdowns. */
export function formatCountdown(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

export const OCCASIONS: { key: string; label: string }[] = [
  { key: "campus", label: "Campus" },
  { key: "wedding", label: "Wedding" },
  { key: "kwanjula", label: "Kwanjula" },
  { key: "party", label: "Party" },
  { key: "church", label: "Church" },
  { key: "interview", label: "Interview" },
  { key: "date", label: "Date night" },
  { key: "graduation", label: "Graduation" },
  { key: "casual", label: "Casual" },
];

export const SIZES = ["XS", "S", "M", "L", "XL", "XXL"];

export const PAYMENT_METHOD_LABEL: Record<string, string> = {
  cod: "Cash on delivery",
  mtn: "MTN MoMo",
  airtel: "Airtel Money",
};

export type Role = "customer" | "seller" | "rider" | "support" | "finance" | "admin";

/** Map a colour name to a swatch fill; unknown colours fall back to a neutral token. */
export const COLOUR_SWATCH: Record<string, string> = {
  black: "#111111",
  white: "#ffffff",
  red: "#c81e3a",
  blue: "#1f4fd1",
  navy: "#1b2a4a",
  green: "#2f7d4f",
  yellow: "#f2c230",
  pink: "#f06ba8",
  purple: "#7a3fb0",
  orange: "#e9782b",
  brown: "#7b4b2a",
  beige: "#e5d3b3",
  cream: "#f4ecd8",
  grey: "#8a8f98",
  gray: "#8a8f98",
  gold: "#c9a227",
  silver: "#b8bec7",
  maroon: "#6b1a2b",
  wine: "#6b1a2b",
  teal: "#1e8a8a",
  khaki: "#b3a46b",
  multi: "linear-gradient(135deg,#f06ba8,#f2c230,#1f4fd1)",
};
export const swatchFor = (colour: string): string =>
  COLOUR_SWATCH[colour.trim().toLowerCase()] ?? "var(--chip)";

export { buildTimeline, type HistoryEvent, type TimelineRow } from "./timeline";
