import { api, call } from "@kleim/api-client";
import { formatDate, formatUGX } from "@kleim/types";
import { DataTable, ErrorState, Money, PageHeader, Section, SkeletonList, Stat, Tag } from "@kleim/ui";
import { useQuery } from "@tanstack/react-query";
import { useSellerOrders } from "../features/orders/api";

/** Balance payable, pending (holding), paid history and per-order net (SEL-08, prototype Seller › Payouts). */
export function PayoutsScreen() {
  const balance = useQuery({ queryKey: ["seller-balance"], queryFn: () => call(api.GET("/seller/balance")) });
  const payouts = useQuery({ queryKey: ["seller-payouts"], queryFn: () => call(api.GET("/seller/payouts")) });
  const done = useSellerOrders("done");
  const codes = new Map((done.data?.items ?? []).map((o) => [o.id, o]));

  if (balance.isLoading || payouts.isLoading) return <SkeletonList rows={4} />;
  if (balance.isError || payouts.isError) return <ErrorState onRetry={() => void balance.refetch()} />;
  const b = balance.data!;
  return (
    <>
      <PageHeader
        title="Payouts"
        subtitle={`Sales become payable ${b.hold_hours} hours after delivery. Payouts go out every Monday.`}
      />
      <div className="k-stats k-4">
        <Stat label="Available for next payout" value={<Money amount={b.available} />} />
        <Stat label="In holding period" value={<Money amount={b.held} />} />
        <Stat label="Payout on its way" value={<Money amount={b.pending_payout} />} />
        <Stat label="Paid to you so far" value={<Money amount={b.paid_total} />} />
      </div>
      <Section title="Per order">
        <DataTable
          rows={payouts.data?.orders ?? []}
          rowKey={(o) => o.order_id}
          empty="Delivered orders appear here with what you earn after commission."
          columns={[
            { header: "Order", cell: (o) => `#${codes.get(o.order_id)?.code ?? o.order_id.slice(0, 6)}` },
            { header: "Delivered", cell: (o) => formatDate(o.at) },
            {
              header: "Sale",
              numeric: true,
              cell: (o) => {
                const order = codes.get(o.order_id);
                const kept = order?.items.reduce(
                  (s, i) => s + i.unit_price * (i.quantity - (i.returned_quantity ?? 0)),
                  0,
                );
                return kept !== undefined ? formatUGX(kept, false) : "—";
              },
            },
            {
              header: "Commission",
              numeric: true,
              cell: (o) => {
                const c = codes.get(o.order_id)?.commission_amount;
                return c != null ? formatUGX(c, false) : "—";
              },
            },
            { header: "You get", numeric: true, cell: (o) => <b>{formatUGX(o.net, false)}</b> },
          ]}
        />
      </Section>
      <Section title="Payout history">
        <DataTable
          rows={payouts.data?.payouts ?? []}
          rowKey={(p) => p.id}
          empty="Your first payout appears here after your first delivered order clears the holding period."
          columns={[
            { header: "Created", cell: (p) => formatDate(p.created_at) },
            { header: "To", cell: (p) => `${p.method.toUpperCase()} ${p.account ?? ""}` },
            {
              header: "Status",
              cell: (p) => (
                <Tag tone={p.status === "paid" ? "green" : "amber"}>
                  {p.status === "paid" ? "Paid" : "Pending"}
                </Tag>
              ),
            },
            { header: "Reference", cell: (p) => p.reference ?? "—" },
            { header: "Amount", numeric: true, cell: (p) => formatUGX(p.amount, false) },
          ]}
        />
      </Section>
    </>
  );
}
