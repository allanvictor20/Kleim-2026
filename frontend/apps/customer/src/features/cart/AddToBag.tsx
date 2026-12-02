import { ApiError, useAuthStore } from "@kleim/api-client";
import { BottomSheet, Button, useToast } from "@kleim/ui";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import type { ProductDetail } from "../catalog/api";
import { useAddToCart } from "./api";

type Variant = NonNullable<ProductDetail["variants"]>[number];
type Intent = "add" | "buy";

/**
 * "Buy now" (adds and opens the bag) beside "Add size M to bag". The bag holds one store, so an item
 * from a different store opens the "Start a new bag?" sheet (CUS-04).
 */
export function AddToBag({ product, variant }: { product: ProductDetail; variant?: Variant }) {
  const add = useAddToCart();
  const toast = useToast();
  const navigate = useNavigate();
  const status = useAuthStore((s) => s.status);
  const [conflict, setConflict] = useState<{ store: string; intent: Intent } | null>(null);
  const [pending, setPending] = useState<Intent | null>(null);

  const submit = async (intent: Intent, replace = false) => {
    if (!variant) return;
    if (status !== "authenticated") {
      navigate("/profile");
      return;
    }
    setPending(intent);
    try {
      await add.mutateAsync({ variant_id: variant.id, quantity: 1, replace_cart: replace });
      setConflict(null);
      if (intent === "buy") {
        navigate("/bag");
      } else {
        toast(`Size ${variant.size} added to your bag`, {
          action: { label: "View bag", onClick: () => navigate("/bag") },
        });
      }
    } catch (e) {
      if (e instanceof ApiError && e.code === "CART_STORE_CONFLICT") {
        const current = e.details.current_store as { name?: string } | undefined;
        setConflict({ store: current?.name ?? "another store", intent });
      } else {
        toast(e instanceof ApiError ? e.message : "Couldn’t add to your bag. Try again.");
      }
    } finally {
      setPending(null);
    }
  };

  const blocked = !product.in_stock
    ? "Sold out"
    : !variant
      ? "Choose a size"
      : variant.available === 0
        ? "This size is sold out"
        : null;

  return (
    <>
      {blocked || !variant ? (
        <Button full disabled>
          {blocked}
        </Button>
      ) : (
        <div className="k-buybar">
          <Button
            variant="outline"
            full
            loading={pending === "buy"}
            disabled={pending !== null}
            onClick={() => void submit("buy")}
          >
            Buy now
          </Button>
          <Button
            full
            loading={pending === "add"}
            disabled={pending !== null}
            onClick={() => void submit("add")}
          >
            Add size {variant.size} to bag
          </Button>
        </div>
      )}
      <BottomSheet open={!!conflict} onClose={() => setConflict(null)} title="Start a new bag?">
        <p className="k-muted">
          Your bag has items from {conflict?.store}. One order comes from one store, so starting a new bag
          removes them.
        </p>
        <Button
          full
          onClick={() => conflict && void submit(conflict.intent, true)}
          loading={pending !== null}
        >
          Start a new bag
        </Button>
        <Button variant="outline" full onClick={() => navigate("/bag")}>
          Keep my current bag
        </Button>
      </BottomSheet>
    </>
  );
}
