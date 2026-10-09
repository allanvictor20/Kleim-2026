import type { Order } from "./api";
import { PaymentPanel } from "./PaymentPanel";

/** Payment panel (M6) sits at the top of the order screen. */
export function OrderTopExtras({ order }: { order: Order }) {
  return <PaymentPanel order={order} />;
}

/** Map, rider and drop-off code (M7, M8). */
export function OrderLiveExtras(_: { order: Order }) {
  return null;
}

/** Server-sent events (M8); false means "keep polling". */
export function useOrderStream(_id: string | undefined): boolean {
  return false;
}
