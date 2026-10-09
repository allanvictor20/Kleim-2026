import { ApiError, useAuthStore } from "@kleim/api-client";
import { BottomSheet, Button, useToast } from "@kleim/ui";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import type { ProductDetail } from "../catalog/api";
import { useAddToCart } from "./api";

type Variant = NonNullable<ProductDetail["variants"]>[number];

/** Add to the single-store bag; a different store opens the "Start a new bag?" sheet (CUS-04). */
export function AddToBag({ product, variant }: { product: ProductDetail; variant?: Variant }) {
  const add = useAddToCart();
  const toast = useToast();
  const navigate = useNavigate();
  const status = useAuthStore((s) => s.status);
  const [conflict, setConflict] = useState<string | null>(null);

  const submit = async (replace = false) => {
    if (!variant) return;
    if (status !== "authenticated") {
      navigate("/profile");
      return;
    }
    try {
      await add.mutateAsync({ variant_id: variant.id, quantity: 1, replace_cart: replace });
      setConflict(null);
      toast("Added to your bag");
    } catch (e) {
      if (e instanceof ApiError && e.code === "CART_STORE_CONFLICT") {
        const current = e.details.current_store as { name?: string } | undefined;
        setConflict(current?.name ?? "another store");
      } else {
        toast(e instanceof ApiError ? e.message : "Couldn’t add to your bag. Try again.");
      }
    }
  };

  const label = !product.in_stock
    ? "Sold out"
    : !variant
      ? "Choose a size"
      : variant.available === 0
        ? "This size is sold out"
        : "Add to bag";

  return (
    <>
      <Button
        full
        loading={add.isPending}
        disabled={!product.in_stock || !variant || variant.available === 0}
        onClick={() => void submit()}
      >
        {label}
      </Button>
      <BottomSheet open={!!conflict} onClose={() => setConflict(null)} title="Start a new bag?">
        <p className="k-muted">
          Your bag has items from {conflict}. One order comes from one store, so starting a new bag removes
          them.
        </p>
        <Button full onClick={() => void submit(true)} loading={add.isPending}>
          Start a new bag
        </Button>
        <Button variant="outline" full onClick={() => navigate("/bag")}>
          Keep my current bag
        </Button>
      </BottomSheet>
    </>
  );
}
