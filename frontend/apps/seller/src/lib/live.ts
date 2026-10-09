import { subscribeStoreEvents } from "@kleim/api-client";
import { useToast } from "@kleim/ui";
import { useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";

/** Live dashboard: every order change for the store refreshes the queue within seconds (M8). */
export function useStoreStream(storeId: string | undefined) {
  const qc = useQueryClient();
  const toast = useToast();
  useEffect(() => {
    if (!storeId) return;
    return subscribeStoreEvents(storeId, (e) => {
      void qc.invalidateQueries({ queryKey: ["seller-orders"] });
      void qc.invalidateQueries({ queryKey: ["seller-analytics"] });
      void qc.invalidateQueries({ queryKey: ["notifications"] });
      if (e.type === "order.status" && e.data.status === "PENDING_SELLER") {
        toast(`New order #${String(e.data.code ?? "")}. Accept it before the countdown ends.`);
      }
    });
  }, [storeId, qc, toast]);
}
