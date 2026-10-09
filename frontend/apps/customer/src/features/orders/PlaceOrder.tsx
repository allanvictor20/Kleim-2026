import { formatUGX } from "@kleim/types";
import { Button } from "@kleim/ui";
import type { Quote } from "../cart/api";

/** Placing the order is wired in M5; the label follows the payment method (Style Guide §6.1). */
export function PlaceOrder({
  quote,
  method,
}: {
  quote: Quote | undefined;
  addressId: string | undefined;
  method: "cod" | "mtn" | "airtel";
  tryAtDoor: boolean;
  coupon: string | undefined;
  onPlaced: (orderId: string) => void;
}) {
  const label = quote
    ? method === "cod"
      ? `Place order · ${formatUGX(quote.total)}`
      : `Place order, pay ${formatUGX(quote.total)} by ${method === "mtn" ? "MTN MoMo" : "Airtel Money"}`
    : "Place order";
  return (
    <Button full disabled>
      {label}
    </Button>
  );
}
