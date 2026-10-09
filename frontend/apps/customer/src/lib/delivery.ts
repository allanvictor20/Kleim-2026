import { useAuthStore, useMe } from "@kleim/api-client";
import { create } from "zustand";

interface DeliveryState {
  addressId: string | null;
  setAddressId: (id: string | null) => void;
}

/** The address results are measured from. Kept in memory only; defaults to the profile default. */
const useDeliveryStore = create<DeliveryState>((set) => ({
  addressId: null,
  setAddressId: (addressId) => set({ addressId }),
}));

export function useDeliveryAddress(): {
  addressId: string | undefined;
  setAddressId: (id: string | null) => void;
} {
  const chosen = useDeliveryStore((s) => s.addressId);
  const setAddressId = useDeliveryStore((s) => s.setAddressId);
  const status = useAuthStore((s) => s.status);
  const me = useMe();
  const fallback =
    status === "authenticated" ? (me.data?.profile?.default_address_id ?? undefined) : undefined;
  return { addressId: (status === "authenticated" ? chosen : null) ?? fallback ?? undefined, setAddressId };
}
