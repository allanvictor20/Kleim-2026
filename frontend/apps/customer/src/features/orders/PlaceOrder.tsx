import { ApiError } from "@kleim/api-client";
import { formatUGX } from "@kleim/types";
import { Button } from "@kleim/ui";
import { useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";
import type { Quote } from "../cart/api";
import { newIdempotencyKey, usePlaceOrder } from "./api";

/** "Place order" creates the order; the label follows the payment method (Style Guide §6.1). */
export function PlaceOrder({
  quote,
  addressId,
  method,
  tryAtDoor,
  coupon,
  onPlaced,
}: {
  quote: Quote | undefined;
  addressId: string | undefined;
  method: "cod" | "mtn" | "airtel";
  tryAtDoor: boolean;
  coupon: string | undefined;
  onPlaced: (orderId: string) => void;
}) {
  const placeOrder = usePlaceOrder();
  const qc = useQueryClient();
  const key = useRef(newIdempotencyKey()); // reused when retrying after a network failure (NFR-11)
  const [error, setError] = useState<string | null>(null);

  const submit = async () => {
    if (!quote || !addressId) return;
    setError(null);
    try {
      const order = await placeOrder.mutateAsync({
        key: key.current,
        address_id: addressId,
        payment_method: method,
        try_at_door: tryAtDoor,
        coupon_code: coupon,
        expected_total: quote.total,
      });
      onPlaced(order.id);
    } catch (e) {
      if (e instanceof ApiError && e.status > 0) key.current = newIdempotencyKey();
      if (e instanceof ApiError && (e.code === "PRICE_CHANGED" || e.code === "OUT_OF_STOCK")) {
        void qc.invalidateQueries({ queryKey: ["quote"] });
        void qc.invalidateQueries({ queryKey: ["cart"] });
      }
      setError(
        e instanceof ApiError ? e.message : "Couldn’t place the order. Check your connection and try again.",
      );
    }
  };

  const label = !quote
    ? "Place order"
    : method === "cod"
      ? `Place order · ${formatUGX(quote.total)}`
      : `Place order · pay ${formatUGX(quote.total)} by ${method === "mtn" ? "MTN MoMo" : "Airtel Money"}`;

  return (
    <div className="k-stack" style={{ gap: 8 }}>
      {error ? (
        <p className="k-error-text" role="alert">
          {error}
        </p>
      ) : null}
      <Button
        full
        big
        loading={placeOrder.isPending}
        disabled={!quote || !addressId}
        onClick={() => void submit()}
      >
        {label}
      </Button>
    </div>
  );
}
