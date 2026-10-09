import { api, call, request, useAuthStore, type components } from "@kleim/api-client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

export type Cart = components["schemas"]["CartOut"];
export type Quote = components["schemas"]["QuoteOut"];

export function useCart() {
  const status = useAuthStore((s) => s.status);
  return useQuery({
    queryKey: ["cart"],
    enabled: status === "authenticated",
    queryFn: () => call(api.GET("/cart")),
  });
}

export function useAddToCart() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { variant_id: string; quantity: number; replace_cart?: boolean }) =>
      call(api.POST("/cart/items", { body })),
    onSuccess: (cart) => qc.setQueryData(["cart"], cart),
  });
}

export function useSetQuantity() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, quantity }: { id: string; quantity: number }) =>
      call(api.PATCH("/cart/items/{item_id}", { params: { path: { item_id: id } }, body: { quantity } })),
    onSuccess: (cart) => qc.setQueryData(["cart"], cart),
  });
}

export function useRemoveItem() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => request(`/cart/items/${id}`, { method: "DELETE" }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["cart"] }),
  });
}

export function useQuote(addressId: string | undefined, coupon: string | undefined, enabled: boolean) {
  return useQuery({
    queryKey: ["quote", addressId, coupon],
    enabled: enabled && !!addressId,
    retry: false,
    queryFn: () =>
      call(
        api.POST("/checkout/quote", { body: { address_id: addressId!, coupon_code: coupon || undefined } }),
      ),
  });
}
