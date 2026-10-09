import { ApiError } from "@kleim/api-client";
import {
  ORDER_STATUS_TEXT,
  PAYMENT_METHOD_LABEL,
  buildTimeline,
  formatTime,
  formatUGX,
  type OrderStatus,
} from "@kleim/types";
import {
  Button,
  Card,
  ConfirmDialog,
  EmptyState,
  ErrorState,
  PageHeader,
  Section,
  SkeletonList,
  StatusTimeline,
  Tag,
  useToast,
} from "@kleim/ui";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useCancelOrder, useOrder } from "../features/orders/api";
import { OrderLiveExtras, OrderTopExtras, useOrderStream } from "../features/orders/extras";

/** Order tracking: headline, timeline, items, totals (live updates arrive in M8). */
export function OrderDetailScreen() {
  const { id } = useParams();
  const navigate = useNavigate();
  const live = useOrderStream(id);
  const order = useOrder(id, !live);
  const cancel = useCancelOrder(id ?? "");
  const toast = useToast();
  const [confirm, setConfirm] = useState(false);

  if (order.isLoading) return <SkeletonList rows={5} />;
  if (order.isError || !order.data) {
    return order.error instanceof ApiError && order.error.status === 404 ? (
      <EmptyState title="Order not found" text="Check the link or open it from your orders." />
    ) : (
      <ErrorState onRetry={() => void order.refetch()} />
    );
  }
  const o = order.data;
  const text = ORDER_STATUS_TEXT[o.status as OrderStatus];
  const headline =
    o.status === "IN_TRANSIT" && o.promised_by ? `Arriving by ${formatTime(o.promised_by)}` : text?.headline;

  return (
    <>
      <PageHeader
        title={headline ?? o.status}
        subtitle={`Order #${o.code} · ${o.store.name}`}
        back={() => navigate("/orders")}
      />
      <OrderTopExtras order={o} />
      {o.status === "DELIVERED" ? <Tag tone="green">Delivered. Enjoy your outfit!</Tag> : null}
      <Card>
        <StatusTimeline items={buildTimeline(o.status, o.history)} />
      </Card>
      <OrderLiveExtras order={o} />
      <Section title="Items">
        {o.items.map((i) => (
          <div key={i.id} className="k-row">
            {i.image_url ? (
              <img
                src={i.image_url}
                alt=""
                width={52}
                height={64}
                style={{ objectFit: "cover", borderRadius: 8 }}
              />
            ) : null}
            <div style={{ flex: 1 }}>
              <div className="k-strong">{i.product_name}</div>
              <div className="k-small k-muted" style={{ textTransform: "capitalize" }}>
                {i.size} · {i.colour} · ×{i.quantity}
              </div>
              {i.returned_quantity ? (
                <Tag tone="amber">{i.returned_quantity} returned at the door</Tag>
              ) : null}
            </div>
            <span className="k-money k-small">{formatUGX(i.unit_price * i.quantity)}</span>
          </div>
        ))}
      </Section>
      <Card>
        <div className="k-stack" style={{ gap: 6 }}>
          <div className="k-row k-between k-small">
            <span className="k-muted">Delivery</span>
            <span>{formatUGX(o.delivery_fee)}</span>
          </div>
          {o.discount_total ? (
            <div className="k-row k-between k-small">
              <span className="k-muted">Discount</span>
              <span>− {formatUGX(o.discount_total)}</span>
            </div>
          ) : null}
          <div className="k-row k-between">
            <span className="k-strong">Total</span>
            <span className="k-money">{formatUGX(o.total)}</span>
          </div>
          <span className="k-small k-muted">
            {PAYMENT_METHOD_LABEL[o.payment_method]}
            {o.try_at_door ? " · Try at the door" : ""}
            {o.address ? ` · ${o.address.label ?? ""} ${o.address.area}` : ""}
          </span>
        </div>
      </Card>
      {o.can_cancel ? (
        <>
          <Button variant="outline" full onClick={() => setConfirm(true)}>
            Cancel order
          </Button>
          <ConfirmDialog
            open={confirm}
            title="Cancel this order?"
            message="It’s free to cancel until the store confirms."
            confirmLabel="Cancel order"
            danger
            loading={cancel.isPending}
            onClose={() => setConfirm(false)}
            onConfirm={async () => {
              try {
                await cancel.mutateAsync();
                toast("Order cancelled");
              } catch (e) {
                toast(e instanceof ApiError ? e.message : "Couldn’t cancel. Try again.");
              }
              setConfirm(false);
            }}
          />
        </>
      ) : null}
      <Link className="k-btn k-text" to={`/orders/${o.id}/help`}>
        Report a problem
      </Link>
    </>
  );
}
