import { ApiError, api, call, newIdempotencyKey } from "@kleim/api-client";
import { PAYMENT_METHOD_LABEL, formatUGX } from "@kleim/types";
import { Button, Card, Countdown, useToast } from "@kleim/ui";
import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import type { Order } from "./api";

/** "Approve the prompt on your phone" with countdown, retry and switch to cash (M6). */
export function PaymentPanel({ order }: { order: Order }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [busy, setBusy] = useState<string | null>(null);
  const p = order.payment;

  if (order.status === "PAYMENT_FAILED") {
    return (
      <Card urgent>
        <p className="k-strong">Payment wasn’t completed</p>
        <p className="k-small k-muted">
          Nothing was charged and the items were released. You can order again with cash on delivery.
        </p>
        <Link className="k-btn" to={`/s/${order.store.id}`} style={{ marginTop: 10 }}>
          Order again
        </Link>
      </Card>
    );
  }
  if (order.status !== "AWAITING_PAYMENT" || !p) return null;

  const act = async (method: "mtn" | "airtel" | "cod") => {
    setBusy(method);
    try {
      const updated = await call(
        api.POST("/orders/{order_id}/pay", {
          params: { path: { order_id: order.id }, header: { "Idempotency-Key": newIdempotencyKey() } },
          body: { method },
        }),
      );
      qc.setQueryData(["order", order.id], updated);
      toast(method === "cod" ? "Switched to cash on delivery" : "We sent a new prompt to your phone");
    } catch (e) {
      toast(e instanceof ApiError ? e.message : "Couldn’t update the payment. Try again.");
    } finally {
      setBusy(null);
    }
  };

  const simulate = async (outcome: "success" | "failure") => {
    await call(
      api.POST("/dev/payments/{payment_id}/simulate", {
        params: { path: { payment_id: p.id } },
        body: { outcome },
      }),
    );
    void qc.invalidateQueries({ queryKey: ["order", order.id] });
  };

  const failed = p.status === "failed" || p.status === "expired";
  const canRetry = failed && p.prompts_sent < p.max_prompts;
  const method = order.payment_method as "mtn" | "airtel";

  return (
    <Card urgent>
      <div className="k-stack" style={{ gap: 8 }}>
        <span className="k-strong">
          {failed ? "Payment didn’t go through" : `Approve ${formatUGX(order.total)} on your phone`}
        </span>
        <span className="k-small k-muted">
          {failed
            ? "The prompt was declined or timed out. Try again or pay cash when your order arrives."
            : `Check your ${PAYMENT_METHOD_LABEL[method]} prompt and enter your PIN. The store has confirmed your items.`}
        </span>
        {p.expires_at ? (
          <Countdown deadline={p.expires_at} prefix="Time left" expiredText="The payment window closed" />
        ) : null}
        <span className="k-caption k-muted">
          Prompt {p.prompts_sent} of {p.max_prompts}
        </span>
        {canRetry ? (
          <Button full loading={busy === method} onClick={() => void act(method)}>
            Send the prompt again
          </Button>
        ) : null}
        <Button variant="outline" full loading={busy === "cod"} onClick={() => void act("cod")}>
          Switch to cash on delivery
        </Button>
        {import.meta.env.DEV ? (
          <div className="k-row">
            <Button variant="text" small onClick={() => void simulate("success")}>
              Dev: approve
            </Button>
            <Button variant="text" small onClick={() => void simulate("failure")}>
              Dev: decline
            </Button>
          </div>
        ) : null}
      </div>
    </Card>
  );
}
