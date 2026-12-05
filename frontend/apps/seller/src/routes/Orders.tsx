import { ApiError } from "@kleim/api-client";
import { SELLER_STATUS_LABEL, formatTime, formatUGX, type OrderStatus } from "@kleim/types";
import {
  Button,
  Card,
  Chip,
  ChipRow,
  Countdown,
  EmptyState,
  ErrorState,
  Money,
  PageHeader,
  Section,
  SkeletonList,
  Stat,
  Tag,
  useSecondsLeft,
  useToast,
} from "@kleim/ui";
import { useState } from "react";
import { OrderCardExtras } from "../features/orders/extras";
import { StockConfirmPanel } from "../features/reliability/Reliability";
import { useAnalytics, useOrderAction, useSellerOrders, type Order } from "../features/orders/api";

/** "Needs your action" first with countdown, Accept (green) and Out of stock (outline) (Style Guide §6.2). */
export function OrdersScreen() {
  const needs = useSellerOrders("needs_action");
  const active = useSellerOrders("active");
  const [period, setPeriod] = useState<"day" | "week" | "month">("day");
  const [showDone, setShowDone] = useState(false);
  const done = useSellerOrders("done");
  const stats = useAnalytics(period);

  return (
    <>
      <PageHeader
        title="Orders"
        subtitle="Accept new orders within the countdown so customers get them today."
      />
      <StockConfirmPanel where="orders" />
      <ChipRow label="Period">
        {(["day", "week", "month"] as const).map((p) => (
          <Chip key={p} selected={period === p} onClick={() => setPeriod(p)}>
            {p === "day" ? "Today" : p === "week" ? "This week" : "This month"}
          </Chip>
        ))}
      </ChipRow>
      <div className="k-stats k-4">
        <Stat label="Sales" value={<Money amount={stats.data?.sales_total ?? 0} />} />
        <Stat label="Orders" value={stats.data?.orders_count ?? 0} />
        <Stat
          label="Acceptance"
          value={
            stats.data?.acceptance_rate != null ? `${Math.round(stats.data.acceptance_rate * 100)}%` : "—"
          }
        />
        <Stat label="Best seller" value={stats.data?.best_sellers?.[0]?.name ?? "—"} />
      </div>

      <Section title="Needs your action">
        {needs.isLoading ? (
          <SkeletonList rows={2} height={120} />
        ) : needs.isError ? (
          <ErrorState onRetry={() => void needs.refetch()} />
        ) : (needs.data?.items ?? []).length === 0 ? (
          <p className="k-muted">Nothing waiting. New orders appear here and by SMS.</p>
        ) : (
          (needs.data?.items ?? []).map((o) => <PendingCard key={o.id} order={o} />)
        )}
      </Section>

      <Section title="In progress">
        {(active.data?.items ?? []).length === 0 ? (
          <p className="k-muted">No orders in progress.</p>
        ) : (
          (active.data?.items ?? []).map((o) => <ActiveCard key={o.id} order={o} />)
        )}
      </Section>

      <Section
        title="Earlier"
        action={
          <Button variant="text" onClick={() => setShowDone(!showDone)}>
            {showDone ? "Hide" : "Show"}
          </Button>
        }
      >
        {showDone ? (
          (done.data?.items ?? []).length === 0 ? (
            <EmptyState title="No past orders" text="Completed, rejected and expired orders show here." />
          ) : (
            (done.data?.items ?? []).map((o) => (
              <Card key={o.id}>
                <div className="k-row k-between">
                  <span className="k-strong">#{o.code}</span>
                  <Tag>{SELLER_STATUS_LABEL[o.status as OrderStatus] ?? o.status}</Tag>
                </div>
                <span className="k-small k-muted">
                  {o.items.length} items · {formatUGX(o.subtotal)}
                </span>
              </Card>
            ))
          )
        ) : null}
      </Section>
    </>
  );
}

function Items({ order }: { order: Order }) {
  return (
    <ul style={{ margin: "8px 0", paddingLeft: 18 }}>
      {order.items.map((i) => (
        <li key={i.id} className="k-small">
          <b>{i.product_name}</b> · {i.size} · <span style={{ textTransform: "capitalize" }}>{i.colour}</span>{" "}
          × {i.quantity}
        </li>
      ))}
    </ul>
  );
}

function PendingCard({ order }: { order: Order }) {
  const actions = useOrderAction();
  const toast = useToast();
  // The server refuses to accept after the deadline and expires the order within ~30 s (UC-05),
  // so once time is up the buttons could only fail: explain what happened instead.
  const secondsLeft = useSecondsLeft(order.seller_deadline_at);
  const expired = !!order.seller_deadline_at && secondsLeft === 0;
  const run = async (fn: () => Promise<unknown>, ok: string) => {
    try {
      await fn();
      toast(ok);
    } catch (e) {
      toast(e instanceof ApiError ? e.message : "Couldn’t update the order. Try again.");
    }
  };
  return (
    <Card urgent={!expired}>
      <div className="k-row k-between">
        <span className="k-strong">
          #{order.code} · <Money amount={order.subtotal} />
        </span>
        {expired ? (
          <Tag>Expired</Tag>
        ) : order.seller_deadline_at ? (
          <Countdown deadline={order.seller_deadline_at} prefix="Respond in" />
        ) : null}
      </div>
      <Items order={order} />
      <span className="k-small k-muted">
        {order.try_at_door ? "Try at the door · " : ""}
        {order.payment_method === "cod" ? "Cash on delivery" : "Mobile money after you accept"}
        {order.address?.area ? ` · ${order.address.area}` : ""}
      </span>
      {expired ? (
        <p className="k-small k-muted" role="status" style={{ marginTop: 10 }}>
          Time ran out, so this order was cancelled. The customer has been told and wasn’t charged, and the
          items are back in your stock.
        </p>
      ) : (
        <div className="k-actions">
          <Button
            variant="success"
            full
            loading={actions.accept.isPending}
            onClick={() => void run(() => actions.accept.mutateAsync(order.id), "Accepted. Start packing.")}
          >
            Accept
          </Button>
          <Button
            variant="outline"
            full
            loading={actions.reject.isPending}
            onClick={() =>
              void run(
                () => actions.reject.mutateAsync({ id: order.id, reason: "out_of_stock" }),
                "Marked out of stock",
              )
            }
          >
            Out of stock
          </Button>
        </div>
      )}
    </Card>
  );
}

function ActiveCard({ order }: { order: Order }) {
  const actions = useOrderAction();
  const toast = useToast();
  return (
    <Card>
      <div className="k-row k-between">
        <span className="k-strong">#{order.code}</span>
        <Tag tone={order.status === "AWAITING_PAYMENT" ? "amber" : "blue"}>
          {SELLER_STATUS_LABEL[order.status as OrderStatus] ?? order.status}
        </Tag>
      </div>
      <Items order={order} />
      {order.promised_by ? (
        <span className="k-small k-muted">Customer promised by {formatTime(order.promised_by)}</span>
      ) : null}
      <OrderCardExtras order={order} />
      {order.status === "PREPARING" ? (
        <div className="k-actions">
          <Button
            full
            loading={actions.ready.isPending}
            onClick={async () => {
              try {
                await actions.ready.mutateAsync(order.id);
                toast("Ready. We’re finding a rider.");
              } catch (e) {
                toast(e instanceof ApiError ? e.message : "Couldn’t update the order.");
              }
            }}
          >
            Mark ready for pickup
          </Button>
        </div>
      ) : null}
    </Card>
  );
}
