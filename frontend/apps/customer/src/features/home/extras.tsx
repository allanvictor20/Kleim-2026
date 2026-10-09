import { NotificationBell, useAuthStore } from "@kleim/api-client";
import { ORDER_STATUS_TEXT, formatTime, isActiveOrder, type OrderStatus } from "@kleim/types";
import { Card, IconButton, Tag } from "@kleim/ui";
import { Link, useNavigate } from "react-router-dom";
import { useCart } from "../cart/api";
import { useMyOrders } from "../orders/api";

/** Notification bell (M8) and bag with item count (M4). */
export function HomeHeaderActions() {
  const navigate = useNavigate();
  const status = useAuthStore((s) => s.status);
  const cart = useCart();
  if (status !== "authenticated") return null;
  return (
    <div className="k-row">
      <NotificationBell onOpen={() => navigate("/notifications")} />
      <IconButton
        icon="bag"
        label="Your bag"
        badge={cart.data?.count ?? 0}
        onClick={() => navigate("/bag")}
      />
    </div>
  );
}

/** Active order card above the fold when one exists (Style Guide §6.1). */
export function HomeExtras() {
  const status = useAuthStore((s) => s.status);
  const orders = useMyOrders();
  if (status !== "authenticated") return null;
  const active = orders.data?.pages[0]?.items.find((o) => isActiveOrder(o.status));
  if (!active) return null;
  const text = ORDER_STATUS_TEXT[active.status as OrderStatus];
  return (
    <Link to={`/orders/${active.id}`} style={{ color: "inherit", textDecoration: "none" }}>
      <Card urgent={active.status === "AWAITING_PAYMENT"}>
        <div className="k-row k-between">
          <span className="k-strong">{text?.headline ?? active.status}</span>
          <Tag tone="blue">#{active.code}</Tag>
        </div>
        <span className="k-small k-muted">
          {active.store.name}
          {active.promised_by ? ` · arriving by ${formatTime(active.promised_by)}` : ""}
        </span>
      </Card>
    </Link>
  );
}
