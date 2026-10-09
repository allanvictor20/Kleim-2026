import { ApiError, api, call } from "@kleim/api-client";
import { Button, Card, IconButton, TextArea, useToast } from "@kleim/ui";
import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import type { Order } from "../orders/api";

const REVIEWED_KEY = "kleim.reviewed";

function reviewed(): string[] {
  try {
    return JSON.parse(localStorage.getItem(REVIEWED_KEY) ?? "[]") as string[];
  } catch {
    return [];
  }
}

function remember(orderId: string) {
  try {
    localStorage.setItem(REVIEWED_KEY, JSON.stringify([...reviewed(), orderId].slice(-50)));
  } catch {
    /* storage unavailable: the server still rejects a second review */
  }
}

/** Review prompt after a completed delivery, for an item the customer kept (CUS-06). */
export function ReviewPrompt({ order }: { order: Order }) {
  const toast = useToast();
  const kept = order.items.filter((i) => i.product_id && (i.returned_quantity ?? 0) < i.quantity);
  const [done, setDone] = useState(() => reviewed().includes(order.id));
  const [rating, setRating] = useState(0);
  const [comment, setComment] = useState("");
  const send = useMutation({
    mutationFn: () =>
      call(
        api.POST("/reviews", {
          body: {
            order_id: order.id,
            product_id: kept[0]?.product_id ?? undefined,
            rating,
            comment: comment.trim() || undefined,
          },
        }),
      ),
    onSuccess: () => {
      toast("Thanks for your review");
      remember(order.id);
      setDone(true);
    },
    onError: (e) => {
      if (e instanceof ApiError && e.status === 409) {
        remember(order.id);
        setDone(true);
      } else toast(e instanceof ApiError ? e.message : "Couldn’t send. Try again.");
    },
  });
  if (done || !kept.length || !["DELIVERED", "PARTIALLY_DELIVERED"].includes(order.status)) return null;
  return (
    <Card>
      <div className="k-stack">
        <strong>How was {kept[0]!.product_name}?</strong>
        <div className="k-row" aria-label="Rating">
          {[1, 2, 3, 4, 5].map((n) => (
            <IconButton
              key={n}
              icon="star"
              label={`${n} star${n > 1 ? "s" : ""}`}
              aria-pressed={n <= rating}
              onClick={() => setRating(n)}
              filled={n <= rating}
            />
          ))}
        </div>
        {rating ? (
          <>
            <TextArea
              label="Anything to add? (optional)"
              maxLength={600}
              value={comment}
              onChange={(e) => setComment(e.target.value)}
            />
            <Button full loading={send.isPending} onClick={() => send.mutate()}>
              Send review
            </Button>
          </>
        ) : null}
      </div>
    </Card>
  );
}
