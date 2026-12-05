import { api, call, request, useAuthStore, type components } from "@kleim/api-client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

export type TryOnResult = components["schemas"]["TryOnResult"];
export type TryOnPhotoStatus = components["schemas"]["TryOnPhotoStatus"];
export type GarmentPhotoType = "model" | "flat-lay";

/** Whether this product can be tried on (public; ADR-016). */
export function useTryOnSupport(productId: string | undefined) {
  return useQuery({
    queryKey: ["try-on-support", productId],
    enabled: !!productId,
    staleTime: 5 * 60 * 1000,
    queryFn: () =>
      call(api.GET("/products/{product_id}/try-on", { params: { path: { product_id: productId! } } })),
  });
}

/** Whether the signed-in customer has saved a try-on photo. */
export function useTryOnPhoto(enabled: boolean) {
  const status = useAuthStore((s) => s.status);
  return useQuery({
    queryKey: ["try-on-photo"],
    enabled: enabled && status === "authenticated",
    queryFn: () => call(api.GET("/me/try-on/photo")),
  });
}

export function useSaveTryOnPhoto() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (file: File) => {
      const form = new FormData();
      form.append("photo", file);
      return request<TryOnPhotoStatus>("/me/try-on/photo", { method: "PUT", body: form });
    },
    onSuccess: (data) => qc.setQueryData(["try-on-photo"], data),
  });
}

export function useDeleteTryOnPhoto() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => request("/me/try-on/photo", { method: "DELETE" }),
    onSuccess: () => qc.setQueryData(["try-on-photo"], { has_photo: false, updated_at: null }),
  });
}

/** Generates the picture; on the free graphics card this can take up to a minute or two. */
export function useTryOn(productId: string) {
  return useMutation({
    mutationFn: (photoType: GarmentPhotoType) =>
      call(
        api.POST("/products/{product_id}/try-on", {
          params: { path: { product_id: productId } },
          body: { photo_type: photoType },
        }),
      ),
  });
}
