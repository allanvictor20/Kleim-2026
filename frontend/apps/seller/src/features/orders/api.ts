import { api, call, type components } from "@kleim/api-client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

export type Order = components["schemas"]["OrderOut"];

export function useSellerOrders(group: "needs_action" | "active" | "done") {
  return useQuery({
    queryKey: ["seller-orders", group],
    queryFn: () => call(api.GET("/seller/orders", { params: { query: { group } } })),
    refetchInterval: group === "done" ? false : 10_000, // SSE and SMS cover the closed dashboard (M8)
  });
}

export function useAnalytics(period: "day" | "week" | "month") {
  return useQuery({
    queryKey: ["seller-analytics", period],
    queryFn: () => call(api.GET("/seller/analytics", { params: { query: { period } } })),
  });
}

export function useOrderAction() {
  const qc = useQueryClient();
  const done = () => {
    void qc.invalidateQueries({ queryKey: ["seller-orders"] });
    void qc.invalidateQueries({ queryKey: ["seller-analytics"] });
  };
  return {
    accept: useMutation({
      mutationFn: (id: string) =>
        call(api.POST("/seller/orders/{order_id}/accept", { params: { path: { order_id: id } } })),
      onSettled: done,
    }),
    reject: useMutation({
      mutationFn: ({ id, reason }: { id: string; reason: "out_of_stock" | "store_closing" | "other" }) =>
        call(
          api.POST("/seller/orders/{order_id}/reject", {
            params: { path: { order_id: id } },
            body: { reason },
          }),
        ),
      onSettled: done,
    }),
    ready: useMutation({
      mutationFn: (id: string) =>
        call(api.POST("/seller/orders/{order_id}/ready", { params: { path: { order_id: id } } })),
      onSettled: done,
    }),
  };
}
