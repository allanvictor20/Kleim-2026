import { ApiError, api, call } from "@kleim/api-client";
import { formatDateTime } from "@kleim/types";
import { Button, Card, Stat, Tag, useToast } from "@kleim/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";

export function useReliability() {
  return useQuery({
    queryKey: ["seller-reliability"],
    queryFn: () => call(api.GET("/seller/reliability")),
    staleTime: 60_000,
  });
}

/**
 * “Confirm today’s stock” (SEL-09). Confirming happens on the Stock page, where the counts are in view;
 * the Orders page only points there, so nobody confirms counts they have not looked at.
 */
export function StockConfirmPanel({ where }: { where: "orders" | "stock" }) {
  const qc = useQueryClient();
  const toast = useToast();
  const rel = useReliability();
  const confirm = useMutation({
    mutationFn: () => call(api.POST("/seller/stock/confirm", { body: {} })),
    onSuccess: (r) => {
      toast(`${(r as { confirmed?: number }).confirmed ?? 0} products confirmed for today`);
      void qc.invalidateQueries({ queryKey: ["seller-reliability"] });
      void qc.invalidateQueries({ queryKey: ["seller-products"] });
    },
    onError: (e) => toast(e instanceof ApiError ? e.message : "Couldn’t confirm. Try again."),
  });
  const store = rel.data?.[0];
  if (!store || store.active_products === 0) return null;
  if (store.confirmed_today) {
    return (
      <Card>
        <div className="k-row k-between">
          <span className="k-strong">Today’s stock is confirmed</span>
          <Tag tone="green">Fresh</Tag>
        </div>
        <span className="k-small k-muted">
          Last confirmed {store.last_confirmed_at ? formatDateTime(store.last_confirmed_at) : "today"}.
        </span>
      </Card>
    );
  }
  const stale = store.stale_products ?? 0;
  const staleText = stale ? `${stale} ${stale === 1 ? "item is" : "items are"} out of date.` : "";
  if (where === "orders") {
    return (
      <Card urgent>
        <div className="k-callout">
          <div className="k-callout-text">
            <span className="k-strong">Confirm today’s stock</span>
            <span className="k-small k-muted">
              Confirmed items rank higher and can show “Arrives today” to shoppers. {staleText}
            </span>
          </div>
          <Link to="/stock" className="k-btn">
            Review stock
          </Link>
        </div>
      </Card>
    );
  }
  return (
    <Card urgent>
      <div className="k-callout">
        <div className="k-callout-text">
          <span className="k-strong">Confirm today’s stock</span>
          <span className="k-small k-muted">
            Check each count below against your rails and fix anything that’s wrong, then confirm. {staleText}
          </span>
        </div>
        <Button loading={confirm.isPending} onClick={() => confirm.mutate()}>
          I’ve checked: stock is correct
        </Button>
      </div>
    </Card>
  );
}

/** Reliability score card (SEL-10, prototype screen 6). */
export function ReliabilityCard() {
  const rel = useReliability();
  const s = rel.data?.[0];
  if (!s) return null;
  const tone = s.score >= 90 ? "green" : s.score >= 70 ? "amber" : "pink";
  return (
    <Card>
      <div className="k-row k-between">
        <span className="k-strong">Reliability</span>
        <Tag tone={tone}>{s.score} / 100</Tag>
      </div>
      <div className="k-stats k-4" style={{ marginTop: 10 }}>
        <Stat
          label="Accepted"
          value={s.acceptance_rate != null ? `${Math.round(s.acceptance_rate * 100)}%` : "—"}
        />
        <Stat
          label="Median reply"
          value={s.median_response_minutes != null ? `${s.median_response_minutes} min` : "—"}
        />
        <Stat label="Out-of-stock rejections" value={s.stock_rejections} />
        <Stat label="Expired" value={s.expired} />
      </div>
      <span className="k-small k-muted">
        Last 30 days, {s.orders} orders. Reply within 3 minutes and keep stock confirmed to rank higher.
      </span>
    </Card>
  );
}
