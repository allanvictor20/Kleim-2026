import { subscribeOrderEvents } from "@kleim/api-client";
import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import type { Order } from "./api";
import { LivePanel } from "./LivePanel";
import { PaymentPanel } from "./PaymentPanel";
import { ReviewPrompt } from "../support/ReviewPrompt";

/** Payment panel (M6) sits at the top of the order screen. */
export function OrderTopExtras({ order }: { order: Order }) {
  return <PaymentPanel order={order} />;
}

/** Map, rider and drop-off code (M7, M8); review prompt once delivered (M10). */
export function OrderLiveExtras({ order }: { order: Order }) {
  return (
    <>
      <LivePanel order={order} />
      <ReviewPrompt order={order} />
    </>
  );
}

/**
 * Live order updates over SSE (CUS-05, TRK-01). Returns true while the stream is healthy; false makes
 * the screen fall back to polling every 10 seconds.
 */
export function useOrderStream(id: string | undefined): boolean {
  const qc = useQueryClient();
  const [live, setLive] = useState(false);
  useEffect(() => {
    if (!id) return;
    return subscribeOrderEvents(
      id,
      (e) => {
        if (e.type === "rider.location") {
          qc.setQueryData<Order>(["order", id], (o) =>
            o?.delivery?.rider
              ? {
                  ...o,
                  delivery: {
                    ...o.delivery,
                    rider: {
                      ...o.delivery.rider,
                      lat: e.data.lat as number,
                      lng: e.data.lng as number,
                      location_at: e.data.at as string,
                    },
                  },
                }
              : o,
          );
        } else {
          void qc.invalidateQueries({ queryKey: ["order", id] });
          void qc.invalidateQueries({ queryKey: ["my-orders"] });
          void qc.invalidateQueries({ queryKey: ["notifications"] });
        }
      },
      setLive,
    );
  }, [id, qc]);
  return live;
}
