import type { Order } from "./api";

/** Pickup code, rider and return code on active orders (M7). */
export function OrderCardExtras(_: { order: Order }) {
  return null;
}
