import { ApiError, api, call } from "@kleim/api-client";
import { formatDateTime, formatUGX } from "@kleim/types";
import {
  BottomSheet,
  Button,
  Chip,
  ChipRow,
  DataTable,
  PageHeader,
  Section,
  Select,
  SkeletonList,
  Stat,
  Tag,
  TextInput,
  useToast,
} from "@kleim/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

type Payout = {
  id: string;
  beneficiary_type: string;
  amount: number;
  method: string;
  account?: string | null;
};

/** Payout batches and mark-paid (FIN-01). */
export function PayoutsPage() {
  const qc = useQueryClient();
  const toast = useToast();
  const [status, setStatus] = useState<"pending" | "paid">("pending");
  const [paying, setPaying] = useState<Payout | null>(null);
  const [reference, setReference] = useState("");
  const payouts = useQuery({
    queryKey: ["finance-payouts", status],
    queryFn: () => call(api.GET("/finance/payouts", { params: { query: { status } } })),
  });
  const batch = useMutation({
    mutationFn: () => call(api.POST("/finance/payouts/batch")),
    onSuccess: (b) => {
      toast(`Batch created: ${b.payouts.length} payouts, ${formatUGX(b.total)}`);
      void qc.invalidateQueries({ queryKey: ["finance-payouts"] });
    },
  });
  const markPaid = useMutation({
    mutationFn: () =>
      call(
        api.POST("/finance/payouts/{payout_id}/mark-paid", {
          params: { path: { payout_id: paying!.id } },
          body: { reference },
        }),
      ),
    onSuccess: () => {
      toast("Payout marked paid");
      setPaying(null);
      setReference("");
      void qc.invalidateQueries({ queryKey: ["finance-payouts"] });
    },
    onError: (e) => toast(e instanceof ApiError ? e.message : "Couldn’t save"),
  });
  const rows = payouts.data ?? [];
  return (
    <>
      <PageHeader
        title="Payouts"
        subtitle="Batches include sellers past the 48-hour hold and riders after netting cash held."
        actions={
          <Button loading={batch.isPending} onClick={() => batch.mutate()}>
            Generate batch
          </Button>
        }
      />
      <ChipRow label="Status">
        {(["pending", "paid"] as const).map((s) => (
          <Chip key={s} selected={status === s} onClick={() => setStatus(s)}>
            {s === "pending" ? "To pay" : "Paid"}
          </Chip>
        ))}
      </ChipRow>
      <div className="k-stats">
        <Stat label="Payouts" value={rows.length} />
        <Stat label="Total" value={formatUGX(rows.reduce((s, p) => s + p.amount, 0))} />
      </div>
      {payouts.isLoading ? (
        <SkeletonList rows={4} />
      ) : (
        <DataTable
          rows={rows}
          rowKey={(p) => p.id}
          empty={
            status === "pending" ? "Nothing to pay. Generate a batch on Monday." : "No paid payouts yet."
          }
          columns={[
            { header: "Created", cell: (p) => formatDateTime(p.created_at) },
            {
              header: "To",
              cell: (p) => (
                <Tag tone={p.beneficiary_type === "seller" ? "blue" : "amber"}>{p.beneficiary_type}</Tag>
              ),
            },
            { header: "Account", cell: (p) => `${p.method.toUpperCase()} ${p.account ?? ""}` },
            { header: "Reference", cell: (p) => p.reference ?? "—" },
            { header: "Amount", numeric: true, cell: (p) => formatUGX(p.amount, false) },
            {
              header: "",
              cell: (p) =>
                p.status === "pending" ? (
                  <Button small variant="outline" onClick={() => setPaying(p)}>
                    Mark paid
                  </Button>
                ) : null,
            },
          ]}
        />
      )}
      <BottomSheet open={!!paying} onClose={() => setPaying(null)} title="Record the transfer">
        <p className="k-muted">
          {paying
            ? `${formatUGX(paying.amount)} to ${paying.method.toUpperCase()} ${paying.account ?? ""}`
            : ""}
        </p>
        <TextInput
          label="Transfer reference"
          value={reference}
          onChange={(e) => setReference(e.target.value)}
        />
        <Button
          full
          loading={markPaid.isPending}
          disabled={reference.trim().length < 3}
          onClick={() => markPaid.mutate()}
        >
          Mark paid
        </Button>
      </BottomSheet>
    </>
  );
}

/** Rider COD cash and remittances (SDD §4.5). */
export function CashPage() {
  const qc = useQueryClient();
  const toast = useToast();
  const riders = useQuery({
    queryKey: ["finance-riders-cash"],
    queryFn: () => call(api.GET("/finance/riders/cash")),
  });
  const history = useQuery({
    queryKey: ["finance-remittances"],
    queryFn: () => call(api.GET("/finance/remittances")),
  });
  const [rider, setRider] = useState<{ id: string; held: number } | null>(null);
  const [amount, setAmount] = useState("");
  const [method, setMethod] = useState<"mtn" | "airtel" | "cash" | "bank">("mtn");
  const [reference, setReference] = useState("");
  const record = useMutation({
    mutationFn: () =>
      call(
        api.POST("/finance/remittances", {
          body: { rider_id: rider!.id, amount: Number(amount), method, reference: reference || undefined },
        }),
      ),
    onSuccess: () => {
      toast("Remittance recorded");
      setRider(null);
      void qc.invalidateQueries({ queryKey: ["finance-riders-cash"] });
      void qc.invalidateQueries({ queryKey: ["finance-remittances"] });
    },
    onError: (e) => toast(e instanceof ApiError ? e.message : "Couldn’t save"),
  });
  return (
    <>
      <PageHeader
        title="Rider cash"
        subtitle="Record cash riders hand over. Each remittance needs a reference."
      />
      <DataTable
        rows={riders.data ?? []}
        rowKey={(r) => r.rider_id}
        empty="No rider holds cash."
        columns={[
          { header: "Rider", cell: (r) => r.phone ?? r.rider_id.slice(0, 8) },
          { header: "Cash held", numeric: true, cell: (r) => formatUGX(r.cash_held, false) },
          { header: "Earnings due", numeric: true, cell: (r) => formatUGX(r.earnings_due, false) },
          {
            header: "",
            cell: (r) =>
              r.cash_held > 0 ? (
                <Button
                  small
                  variant="outline"
                  onClick={() => {
                    setRider({ id: r.rider_id, held: r.cash_held });
                    setAmount(String(r.cash_held));
                  }}
                >
                  Record remittance
                </Button>
              ) : null,
          },
        ]}
      />
      <Section title="Recent remittances">
        <DataTable
          rows={history.data ?? []}
          rowKey={(r) => r.id}
          empty="No remittances yet."
          columns={[
            { header: "When", cell: (r) => formatDateTime(r.created_at) },
            { header: "Method", cell: (r) => r.method.toUpperCase() },
            { header: "Reference", cell: (r) => r.reference ?? "—" },
            { header: "Amount", numeric: true, cell: (r) => formatUGX(r.amount, false) },
          ]}
        />
      </Section>
      <BottomSheet open={!!rider} onClose={() => setRider(null)} title="Record remittance">
        <p className="k-muted">The rider holds {rider ? formatUGX(rider.held) : ""}.</p>
        <TextInput
          label="Amount (UGX)"
          inputMode="numeric"
          value={amount}
          onChange={(e) => setAmount(e.target.value)}
        />
        <Select
          label="Method"
          value={method}
          onChange={(e) => setMethod(e.target.value as typeof method)}
          options={[
            { value: "mtn", label: "MTN MoMo" },
            { value: "airtel", label: "Airtel Money" },
            { value: "cash", label: "Cash at hub" },
            { value: "bank", label: "Bank deposit" },
          ]}
        />
        <TextInput label="Reference" value={reference} onChange={(e) => setReference(e.target.value)} />
        <Button full loading={record.isPending} disabled={!Number(amount)} onClick={() => record.mutate()}>
          Record remittance
        </Button>
      </BottomSheet>
    </>
  );
}

/** Ledger totals by account and the balance check (NFR-12). */
export function LedgerPage() {
  const report = useQuery({
    queryKey: ["ledger-report"],
    queryFn: () => call(api.GET("/finance/reports/ledger")),
  });
  if (report.isLoading || !report.data) return <SkeletonList rows={5} />;
  const r = report.data;
  const p = r.platform as Record<string, number>;
  return (
    <>
      <PageHeader title="Ledger" subtitle="Every figure in every app comes from these entries." />
      {r.unbalanced_transactions.length ? (
        <Tag tone="pink">{r.unbalanced_transactions.length} unbalanced transactions: investigate now</Tag>
      ) : (
        <Tag tone="green">All transactions balance</Tag>
      )}
      <div className="k-stats k-4">
        <Stat label="Commission" value={formatUGX(p.commission_revenue ?? 0)} />
        <Stat label="Delivery share" value={formatUGX(p.delivery_revenue ?? 0)} />
        <Stat label="Fees" value={formatUGX(p.fee_revenue ?? 0)} />
        <Stat label="Discounts paid" value={formatUGX(p.discount_expense ?? 0)} />
      </div>
      <DataTable
        rows={r.accounts}
        rowKey={(a) => `${a.owner_type}-${a.owner_id}-${a.account_type}`}
        columns={[
          { header: "Owner", cell: (a) => a.owner_type },
          { header: "Id", cell: (a) => (a.owner_id ? a.owner_id.slice(0, 8) : "—") },
          { header: "Account", cell: (a) => a.account_type.replace(/_/g, " ") },
          { header: "Balance", numeric: true, cell: (a) => formatUGX(a.display, false) },
        ]}
      />
    </>
  );
}
