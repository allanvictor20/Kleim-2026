import { ApiError } from "@kleim/api-client";
import { PAYMENT_METHOD_LABEL, formatTime, formatUGX } from "@kleim/types";
import {
  Button,
  Card,
  EmptyState,
  ErrorState,
  OptionRow,
  PageHeader,
  Section,
  SkeletonList,
  Stepper,
  Tag,
  TextInput,
} from "@kleim/ui";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { AddressSelector } from "../features/addresses/AddressSelector";
import { useCart, useQuote, useRemoveItem, useSetQuantity } from "../features/cart/api";
import { PlaceOrder } from "../features/orders/PlaceOrder";
import { useDeliveryAddress } from "../lib/delivery";

type Method = "cod" | "mtn" | "airtel";

/** Bag and checkout (SDD §20): single-store notice, items, address, try-at-door, payment, totals. */
export function BagScreen() {
  const navigate = useNavigate();
  const cart = useCart();
  const setQty = useSetQuantity();
  const remove = useRemoveItem();
  const { addressId } = useDeliveryAddress();
  const [couponDraft, setCouponDraft] = useState("");
  const [coupon, setCoupon] = useState<string | undefined>();
  const [tryAtDoor, setTryAtDoor] = useState(true);
  const [method, setMethod] = useState<Method>("cod");
  const items = cart.data?.items ?? [];
  const quote = useQuote(addressId, coupon, items.length > 0);
  const quoteError = quote.error instanceof ApiError ? quote.error : null;

  if (cart.isLoading) return <SkeletonList rows={4} />;
  if (cart.isError) return <ErrorState onRetry={() => void cart.refetch()} />;
  if (items.length === 0) {
    return (
      <>
        <PageHeader title="Your bag" back={() => navigate(-1)} />
        <EmptyState
          title="Your bag is empty"
          text="Find something for your next occasion. Most items can arrive today."
          action={
            <Link className="k-btn" to="/search">
              Start shopping
            </Link>
          }
        />
      </>
    );
  }
  const q = quote.data;

  return (
    <>
      <PageHeader title="Your bag" back={() => navigate(-1)} />
      <div className="k-checkout">
        <div className="k-checkout-main">
          <Card>
            <span className="k-small">
              Everything in this bag comes from <b>{cart.data?.store?.name}</b>. One order, one rider.
            </span>
          </Card>
          <Section title="Items">
            {items.map((i) => (
              <div key={i.id} className="k-row" style={{ alignItems: "flex-start" }}>
                {i.image_url ? (
                  <img
                    src={i.image_url}
                    alt=""
                    width={64}
                    height={80}
                    style={{ objectFit: "cover", borderRadius: 10 }}
                  />
                ) : null}
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div className="k-strong">{i.product_name}</div>
                  <div className="k-small k-muted" style={{ textTransform: "capitalize" }}>
                    {i.size} · {i.colour}
                  </div>
                  <div className="k-money k-small">{formatUGX(i.unit_price)}</div>
                  {i.price_changed ? <Tag tone="amber">Price changed since you added it</Tag> : null}
                  {i.available < i.quantity ? <Tag tone="pink">Only {i.available} left</Tag> : null}
                  <div className="k-row k-between" style={{ marginTop: 8 }}>
                    <Stepper
                      label={`quantity of ${i.product_name}`}
                      value={i.quantity}
                      min={1}
                      max={Math.max(1, i.available)}
                      onChange={(v) => setQty.mutate({ id: i.id, quantity: v })}
                    />
                    <Button
                      variant="text"
                      small
                      aria-label={`Remove ${i.product_name}`}
                      onClick={() => remove.mutate(i.id)}
                    >
                      Remove
                    </Button>
                  </div>
                </div>
              </div>
            ))}
          </Section>
          <Section title="Deliver to">
            <AddressSelector detailed />
            {quoteError?.code === "OUTSIDE_SERVICE_AREA" ? (
              <p className="k-error-text">{quoteError.message}</p>
            ) : null}
          </Section>
          <OptionRow
            type="checkbox"
            checked={tryAtDoor}
            onChange={setTryAtDoor}
            title="Try at the door"
            subtitle="The rider waits up to 10 minutes. Pay only for what you keep."
          />
          <Section title="Payment">
            {(["cod", "mtn", "airtel"] as const).map((m) => (
              <OptionRow
                key={m}
                name="payment"
                checked={method === m}
                onChange={() => setMethod(m)}
                title={PAYMENT_METHOD_LABEL[m]}
                subtitle={
                  m === "cod"
                    ? "Pay the rider when your order arrives"
                    : "We send the prompt after the store confirms"
                }
              />
            ))}
          </Section>
        </div>
        <div className="k-checkout-side">
          <form
            className="k-row"
            style={{ alignItems: "flex-end" }}
            onSubmit={(e) => {
              e.preventDefault();
              setCoupon(couponDraft.trim() || undefined);
            }}
          >
            <TextInput
              label="Promo code"
              value={couponDraft}
              onChange={(e) => setCouponDraft(e.target.value)}
              error={quoteError?.code === "COUPON_INVALID" ? quoteError.message : null}
            />
            <Button type="submit" variant="outline" small>
              Apply
            </Button>
          </form>
          <Section title="Order summary">
            {quote.isLoading ? (
              <SkeletonList rows={1} height={110} />
            ) : q ? (
              <Card>
                <dl className="k-stack" style={{ margin: 0, gap: 8 }}>
                  <Line label="Items" value={formatUGX(q.subtotal)} />
                  <Line label={`Delivery · ${q.distance_km} km`} value={formatUGX(q.delivery_fee)} />
                  {q.small_order_fee ? (
                    <Line label="Small-order fee" value={formatUGX(q.small_order_fee)} />
                  ) : null}
                  {q.discount ? <Line label="Discount" value={`− ${formatUGX(q.discount)}`} /> : null}
                  <hr className="k-divider" />
                  <Line label="Total" value={formatUGX(q.total)} strong />
                </dl>
                <p className="k-small k-muted" style={{ marginTop: 8 }}>
                  {q.arrives_today ? "Arrives today" : "Arrives"} by {formatTime(q.arrives_by)} · {q.zone}
                </p>
              </Card>
            ) : quoteError && !["OUTSIDE_SERVICE_AREA", "COUPON_INVALID"].includes(quoteError.code) ? (
              <p className="k-error-text">{quoteError.message}</p>
            ) : !addressId ? (
              <p className="k-small k-muted">Choose a delivery address to see the delivery fee and total.</p>
            ) : null}
          </Section>
          <div className="k-sticky-bar">
            <PlaceOrder
              quote={q}
              addressId={addressId}
              method={method}
              tryAtDoor={tryAtDoor}
              coupon={coupon}
              onPlaced={(id) => navigate(`/orders/${id}`, { replace: true })}
            />
          </div>
        </div>
      </div>
    </>
  );
}

function Line({ label, value, strong }: { label: string; value: string; strong?: boolean }) {
  return (
    <div className="k-row k-between">
      <dt className={strong ? "k-strong" : "k-muted"}>{label}</dt>
      <dd className={strong ? "k-money" : ""} style={{ margin: 0 }}>
        {value}
      </dd>
    </div>
  );
}
