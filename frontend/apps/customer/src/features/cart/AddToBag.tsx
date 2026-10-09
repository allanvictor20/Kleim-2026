import { Button } from "@kleim/ui";
import type { ProductDetail } from "../catalog/api";

type Variant = NonNullable<ProductDetail["variants"]>[number];

/** Add-to-bag action; the single-store cart arrives in M4. */
export function AddToBag({ product, variant }: { product: ProductDetail; variant?: Variant }) {
  return (
    <Button full disabled={!product.in_stock || !variant || variant.available === 0}>
      {!product.in_stock ? "Sold out" : variant ? "Add to bag" : "Choose a size"}
    </Button>
  );
}
