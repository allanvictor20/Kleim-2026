import { api, call, type components } from "@kleim/api-client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

export type Address = components["schemas"]["Address"] & { is_default?: boolean };
export type AddressInput = components["schemas"]["AddressInput"];

export function useAddresses(enabled = true) {
  return useQuery({
    queryKey: ["addresses"],
    queryFn: () => call(api.GET("/me/addresses")) as Promise<Address[]>,
    enabled,
  });
}

export function useSaveAddress(id?: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: AddressInput) =>
      id
        ? call(api.PATCH("/me/addresses/{address_id}", { params: { path: { address_id: id } }, body }))
        : call(api.POST("/me/addresses", { body })),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["addresses"] });
      void qc.invalidateQueries({ queryKey: ["me"] });
    },
  });
}

export function useDeleteAddress() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) =>
      call(api.DELETE("/me/addresses/{address_id}", { params: { path: { address_id: id } } })),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["addresses"] });
      void qc.invalidateQueries({ queryKey: ["me"] });
    },
  });
}
