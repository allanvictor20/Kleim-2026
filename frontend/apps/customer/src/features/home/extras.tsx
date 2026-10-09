import { useAuthStore } from "@kleim/api-client";
import { IconButton } from "@kleim/ui";
import { useNavigate } from "react-router-dom";
import { useCart } from "../cart/api";

/** Bag icon with item count (M4); notifications bell arrives in M8. */
export function HomeHeaderActions() {
  const navigate = useNavigate();
  const status = useAuthStore((s) => s.status);
  const cart = useCart();
  if (status !== "authenticated") return null;
  return (
    <div className="k-row">
      <IconButton
        icon="bag"
        label="Your bag"
        badge={cart.data?.count ?? 0}
        onClick={() => navigate("/bag")}
      />
    </div>
  );
}

/** Active order card arrives in M5. */
export function HomeExtras() {
  return null;
}
