import { ApiError, api, call, type components } from "@kleim/api-client";
import { useToast } from "@kleim/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

export type Job = components["schemas"]["DeliveryJob"];
export type RiderProfile = components["schemas"]["RiderProfileOut"];

export function useRiderProfile() {
  return useQuery({ queryKey: ["rider-profile"], queryFn: () => call(api.GET("/rider/profile")) });
}

export function useDeliveries(enabled = true) {
  return useQuery({
    queryKey: ["rider-deliveries"],
    enabled,
    queryFn: () => call(api.GET("/rider/deliveries")),
    refetchInterval: 8000, // the WebSocket pushes offers immediately; this is the safety net
  });
}

export function useAvailability() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { online: boolean; location?: { lat: number; lng: number } }) =>
      call(api.PATCH("/rider/availability", { body })),
    onSuccess: (p) => {
      qc.setQueryData(["rider-profile"], p);
      void qc.invalidateQueries({ queryKey: ["rider-deliveries"] });
    },
  });
}

type Action =
  | { kind: "accept" | "decline" }
  | { kind: "arrive"; stage: "pickup" | "dropoff" }
  | { kind: "pickup" | "return"; code: string }
  | {
      kind: "complete";
      code: string;
      items: {
        id: string;
        returned_quantity: number;
        reason?: components["schemas"]["ItemOutcome"]["reason"];
      }[];
    }
  | { kind: "fail"; reason: "unreachable" | "refused" | "unsafe" | "other"; note?: string };

/** Every job action in one mutation so the screen shows one consistent error message. */
export function useJobAction(id: string | undefined) {
  const qc = useQueryClient();
  const toast = useToast();
  return useMutation({
    mutationFn: async (a: Action) => {
      const path = { params: { path: { delivery_id: id! } } };
      switch (a.kind) {
        case "accept":
          return call(api.POST("/rider/deliveries/{delivery_id}/accept", path));
        case "decline":
          return call(api.POST("/rider/deliveries/{delivery_id}/decline", path));
        case "arrive":
          return call(
            api.POST("/rider/deliveries/{delivery_id}/arrive", { ...path, body: { stage: a.stage } }),
          );
        case "pickup":
          return call(
            api.POST("/rider/deliveries/{delivery_id}/pickup", { ...path, body: { code: a.code } }),
          );
        case "return":
          return call(
            api.POST("/rider/deliveries/{delivery_id}/return-items", { ...path, body: { code: a.code } }),
          );
        case "complete":
          return call(
            api.POST("/rider/deliveries/{delivery_id}/complete", {
              ...path,
              body: { code: a.code, items: a.items },
            }),
          );
        case "fail":
          return call(
            api.POST("/rider/deliveries/{delivery_id}/fail", {
              ...path,
              body: { reason: a.reason, note: a.note },
            }),
          );
      }
    },
    onError: (e) => {
      if (!(e instanceof ApiError && ["CODE_INVALID", "CODE_LOCKED"].includes(e.code))) {
        toast(e instanceof ApiError ? e.message : "No connection. Try again when you have signal.");
      }
    },
    onSettled: () => void qc.invalidateQueries({ queryKey: ["rider-deliveries"] }),
  });
}
