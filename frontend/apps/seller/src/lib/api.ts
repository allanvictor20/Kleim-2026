import { api, call, request, type components } from "@kleim/api-client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

export type SellerStore = components["schemas"]["SellerStoreOut"];
export type SellerProduct = components["schemas"]["SellerProduct"];
export type StoreInput = components["schemas"]["StoreInput"];
export type ProductCreate = components["schemas"]["ProductCreate"];
export type ProductPatch = components["schemas"]["ProductPatch"];
export type VariantInput = components["schemas"]["VariantInput"];

export function useMyStores() {
  return useQuery({ queryKey: ["my-stores"], queryFn: () => call(api.GET("/seller/stores")) });
}

/** The seller's current store (sellers usually own one). */
export function useCurrentStore() {
  const stores = useMyStores();
  return { ...stores, store: stores.data?.[0] };
}

export function useTags() {
  return useQuery({ queryKey: ["tags"], queryFn: () => call(api.GET("/catalog/tags")), staleTime: Infinity });
}

export function useCategories() {
  return useQuery({
    queryKey: ["categories"],
    queryFn: () => call(api.GET("/categories")),
    staleTime: Infinity,
  });
}

export function useProducts(status?: string) {
  return useQuery({
    queryKey: ["seller-products", status ?? "all"],
    queryFn: () => call(api.GET("/seller/products", { params: { query: { status: status || undefined } } })),
  });
}

export function useProduct(id?: string) {
  return useQuery({
    queryKey: ["seller-product", id],
    enabled: !!id,
    queryFn: () => call(api.GET("/seller/products/{product_id}", { params: { path: { product_id: id! } } })),
  });
}

export function useInvalidateCatalog() {
  const qc = useQueryClient();
  return () => {
    void qc.invalidateQueries({ queryKey: ["seller-products"] });
    void qc.invalidateQueries({ queryKey: ["seller-product"] });
  };
}

export function useSetStock() {
  const invalidate = useInvalidateCatalog();
  return useMutation({
    mutationFn: ({ id, qty }: { id: string; qty: number }) =>
      call(
        api.PATCH("/seller/variants/{variant_id}/stock", {
          params: { path: { variant_id: id } },
          body: { stock_quantity: qty },
        }),
      ),
    onSuccess: invalidate,
  });
}

/** Signed upload (Cloudinary, or the local dev endpoint); returns the image URL. */
export async function uploadImage(file: File): Promise<string> {
  if (!["image/jpeg", "image/png", "image/webp"].includes(file.type)) {
    throw new Error("Use a JPG, PNG or WebP photo.");
  }
  if (file.size > 5 * 1024 * 1024) throw new Error("Photos must be 5 MB or smaller.");
  const sig = await call(api.POST("/seller/uploads/sign"));
  const form = new FormData();
  for (const [k, v] of Object.entries(sig.params)) form.append(k, String(v));
  form.append("file", file);
  const res = await fetch(sig.upload_url, { method: "POST", body: form });
  if (!res.ok) throw new Error("The photo didn’t upload. Check your connection and try again.");
  const data = (await res.json()) as { secure_url?: string; url?: string };
  const url = data.secure_url ?? data.url;
  if (!url) throw new Error("The photo didn’t upload. Try again.");
  return url;
}

export async function importCsv(file: File): Promise<{ products_created: number; variants_created: number }> {
  const form = new FormData();
  form.append("file", file);
  return request("/seller/products/import", { method: "POST", body: form });
}
