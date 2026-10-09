import { api, call, newIdempotencyKey, type components } from "@kleim/api-client";
import { isActiveOrder } from "@kleim/types";
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

export type Order = components["schemas"]["OrderOut"];

/** Live updates arrive over SSE (M8); polling every 10 s is the fallback (ADR-009). */
export function useOrder(id: string | undefined, poll = true) {
  return useQuery({
    queryKey: ["order", id],
    enabled: !!id,
    queryFn: () => call(api.GET("/orders/{order_id}", { params: { path: { order_id: id! } } })),
    refetchInterval: (q) => (poll && q.state.data && isActiveOrder(q.state.data.status) ? 10_000 : false),
  });
}

export function useMyOrders() {
  return useInfiniteQuery({
    queryKey: ["my-orders"],
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam }) =>
      call(api.GET("/customer/orders", { params: { query: { cursor: pageParam } } })),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  });
}

export function usePlaceOrder() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      key,
      ...body
    }: {
      key: string;
      address_id: string;
      payment_method: "cod" | "mtn" | "airtel";
      try_at_door: boolean;
      coupon_code?: string;
      expected_total?: number;
    }) => call(api.POST("/orders", { body, params: { header: { "Idempotency-Key": key } } })),
    onSuccess: (order) => {
      qc.setQueryData(["order", order.id], order);
      void qc.invalidateQueries({ queryKey: ["cart"] });
      void qc.invalidateQueries({ queryKey: ["my-orders"] });
    },
  });
}

export function useCancelOrder(id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => call(api.POST("/orders/{order_id}/cancel", { params: { path: { order_id: id } } })),
    onSuccess: (order) => qc.setQueryData(["order", id], order),
  });
}

export { newIdempotencyKey };
