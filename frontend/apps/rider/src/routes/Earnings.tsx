import { api, call } from "@kleim/api-client";
import { formatDateTime, formatUGX } from "@kleim/types";
import { Card, ErrorState, Money, PageHeader, Section, SkeletonList, Stat, Tag } from "@kleim/ui";
import { useQuery } from "@tanstack/react-query";

/** Today, this week, cash held and remittance history (RID-05). */
export function EarningsScreen() {
  const earnings = useQuery({
    queryKey: ["rider-earnings"],
    queryFn: () => call(api.GET("/rider/earnings")),
  });
  if (earnings.isLoading) return <SkeletonList rows={4} />;
  if (earnings.isError || !earnings.data) return <ErrorState onRetry={() => void earnings.refetch()} />;
  const e = earnings.data;
  const nearLimit = e.cash_limit ? e.cash_held >= e.cash_limit * 0.8 : false;
  return (
    <>
      <PageHeader title="Earnings" />
      <div className="k-stats">
        <Stat label="Today" value={<Money amount={e.today} />} />
        <Stat label="This week" value={<Money amount={e.week} />} />
        <Stat label="Due to you" value={<Money amount={e.earnings_due} />} hint="Paid every Monday" />
        <Stat label="Paid so far" value={<Money amount={e.paid_total} />} />
      </div>
      <Card urgent={nearLimit}>
        <div className="k-row k-between">
          <span className="k-strong">Cash you hold</span>
          <Money amount={e.cash_held} />
        </div>
        <span className="k-small k-muted">
          {e.cash_limit
            ? nearLimit
              ? `Close to your limit of ${formatUGX(e.cash_limit)}. Remit cash to keep getting cash-on-delivery jobs.`
              : `Limit ${formatUGX(e.cash_limit)}. Your earnings are netted against cash held before payouts.`
            : ""}
        </span>
      </Card>
      <Section title="Remittances">
        {(e.remittances ?? []).length === 0 ? (
          <p className="k-muted">Cash you hand to Kleim appears here with its reference.</p>
        ) : (
          (e.remittances ?? []).map((r) => (
            <Card key={r.id}>
              <div className="k-row k-between">
                <span className="k-strong">{formatUGX(r.amount)}</span>
                <Tag tone="green">{r.method.toUpperCase()}</Tag>
              </div>
              <span className="k-small k-muted">
                {formatDateTime(r.created_at)}
                {r.reference ? ` · ${r.reference}` : ""}
              </span>
            </Card>
          ))
        )}
      </Section>
      <Section title="Payouts">
        {(e.payouts ?? []).length === 0 ? (
          <p className="k-muted">No payouts yet.</p>
        ) : (
          (e.payouts ?? []).map((p) => (
            <Card key={p.id}>
              <div className="k-row k-between">
                <span className="k-strong">{formatUGX(p.amount)}</span>
                <Tag tone={p.status === "paid" ? "green" : "amber"}>
                  {p.status === "paid" ? "Paid" : "Pending"}
                </Tag>
              </div>
              <span className="k-small k-muted">{p.reference ?? formatDateTime(p.created_at)}</span>
            </Card>
          ))
        )}
      </Section>
    </>
  );
}
