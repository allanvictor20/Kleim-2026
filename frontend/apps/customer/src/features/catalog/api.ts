import { api, call, request, useAuthStore, type components } from "@kleim/api-client";
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useDeliveryAddress } from "../../lib/delivery";

export type ProductSummary = components["schemas"]["ProductSummary"];
export type ProductDetail = components["schemas"]["ProductDetail"];
export type StoreOut = components["schemas"]["StoreOut"];

export interface ProductQuery {
  q?: string;
  occasion?: string;
  category?: string;
  size?: string;
  min_price?: number;
  max_price?: number;
  sort?: "best_match" | "price_asc" | "price_desc" | "nearest" | "newest";
  deliver_today?: boolean;
  store_id?: string;
}

export function useProductSearch(query: ProductQuery, enabled = true) {
  const { addressId } = useDeliveryAddress();
  return useInfiniteQuery({
    queryKey: ["products", query, addressId],
    enabled,
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam }) =>
      call(
        api.GET("/products", {
          params: { query: { ...query, address_id: addressId, cursor: pageParam } },
        }),
      ),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  });
}

export function useProduct(id: string | undefined) {
  const { addressId } = useDeliveryAddress();
  return useQuery({
    queryKey: ["product", id, addressId],
    enabled: !!id,
    queryFn: () =>
      call(
        api.GET("/products/{product_id}", {
          params: { path: { product_id: id! }, query: { address_id: addressId } },
        }),
      ),
  });
}

export function useStore(id: string | undefined) {
  const { addressId } = useDeliveryAddress();
  return useQuery({
    queryKey: ["store", id, addressId],
    enabled: !!id,
    queryFn: () =>
      call(
        api.GET("/stores/{store_id}", {
          params: { path: { store_id: id! }, query: { address_id: addressId } },
        }),
      ),
  });
}

export function useNearbyStores() {
  const { addressId } = useDeliveryAddress();
  return useQuery({
    queryKey: ["stores", addressId],
    queryFn: () => call(api.GET("/stores", { params: { query: { address_id: addressId } } })),
  });
}

export function useTags() {
  return useQuery({ queryKey: ["tags"], queryFn: () => call(api.GET("/catalog/tags")), staleTime: Infinity });
}

export function useFavorites() {
  const status = useAuthStore((s) => s.status);
  return useQuery({
    queryKey: ["favorites"],
    enabled: status === "authenticated",
    queryFn: () => call(api.GET("/me/favorites")),
  });
}

/** Heart toggle; anonymous users are sent to sign in by the caller. */
export function useToggleFavorite() {
  const qc = useQueryClient();
  const favs = useFavorites();
  const saved = new Set((favs.data ?? []).map((f) => `${f.target_type}:${f.target_id}`));
  const mutation = useMutation({
    mutationFn: async ({ type, id }: { type: "product" | "store"; id: string }) => {
      if (saved.has(`${type}:${id}`)) {
        await request(`/me/favorites/${type}/${id}`, { method: "DELETE" });
      } else {
        await call(api.POST("/me/favorites", { body: { target_type: type, target_id: id } }));
      }
    },
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["favorites"] }),
  });
  return {
    isSaved: (type: "product" | "store", id: string) => saved.has(`${type}:${id}`),
    toggle: (type: "product" | "store", id: string) => mutation.mutate({ type, id }),
  };
}

/** Click with ranking position, for later learning-to-rank (SDD §16.4). */
export function logClick(productId: string, position: number, context: string) {
  void request("/events", {
    method: "POST",
    body: JSON.stringify({
      event_type: "click",
      target_type: "product",
      target_id: productId,
      position,
      metadata: { context },
    }),
  }).catch(() => undefined);
}
