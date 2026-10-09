import { ApiError, api, call } from "@kleim/api-client";
import { ORDER_STATUS_TEXT, formatDateTime, formatUGX, type OrderStatus } from "@kleim/types";
import {
  BottomSheet,
  Button,
  Card,
  Chip,
  ChipRow,
  ConfirmDialog,
  DataTable,
  EmptyState,
  PageHeader,
  Select,
  SkeletonList,
  Tag,
  TextArea,
  TextInput,
  useNow,
  useToast,
  type TagTone,
} from "@kleim/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

type ExceptionItem = {
  type: string;
  title: string;
  detail: string;
  since: string;
  order_id?: string | null;
  delivery_id?: string | null;
  target_id: string;
  actions: string[];
};

const ACTION_LABEL: Record<string, string> = {
  cancel: "Cancel order",
  assign: "Assign rider",
  reattempt: "Re-attempt",
  return: "Return to store",
  reissue_pickup: "Reissue pickup code",
  reissue_dropoff: "Reissue drop-off code",
  reissue_return: "Reissue return code",
  dismiss: "Dismiss",
};

function age(since: string, now: number): string {
  const mins = Math.max(0, Math.round((now - new Date(since).getTime()) / 60000));
  if (mins < 60) return `${mins} min`;
  const hours = Math.floor(mins / 60);
  return hours < 48 ? `${hours} h ${mins % 60} min` : `${Math.floor(hours / 24)} days`;
}

/** Exceptions queue, oldest first, each with one-click actions behind a reason + confirm (ADM-02). */
export function ExceptionsPage() {
  const qc = useQueryClient();
  const toast = useToast();
  const now = useNow(30000);
  const items = useQuery({
    queryKey: ["ops-exceptions"],
    queryFn: () => call(api.GET("/ops/exceptions")),
    refetchInterval: 15000,
  });
  const riders = useQuery({
    queryKey: ["ops-riders"],
    queryFn: () => call(api.GET("/ops/riders/online")),
    refetchInterval: 30000,
  });
  const [pending, setPending] = useState<{ item: ExceptionItem; action: string } | null>(null);
  const [riderId, setRiderId] = useState("");

  const run = useMutation({
    mutationFn: async (reason: string) => {
      const { item, action } = pending!;
      const did = item.delivery_id ?? item.target_id;
      if (action === "cancel")
        return call(
          api.POST("/ops/orders/{order_id}/cancel", {
            params: { path: { order_id: item.order_id! } },
            body: { reason },
          }),
        );
      if (action === "assign")
        return call(
          api.POST("/ops/deliveries/{delivery_id}/assign", {
            params: { path: { delivery_id: did } },
            body: { rider_id: riderId },
          }),
        );
      if (action === "reattempt")
        return call(
          api.POST("/ops/deliveries/{delivery_id}/reattempt", {
            params: { path: { delivery_id: did } },
            body: { reason },
          }),
        );
      if (action === "return")
        return call(
          api.POST("/ops/deliveries/{delivery_id}/return", {
            params: { path: { delivery_id: did } },
            body: { reason },
          }),
        );
      if (action.startsWith("reissue_"))
        return call(
          api.POST("/ops/deliveries/{delivery_id}/reissue-code", {
            params: { path: { delivery_id: did } },
            body: { kind: action.replace("reissue_", "") as "pickup" | "dropoff" | "return" },
          }),
        );
      return call(
        api.POST("/ops/exceptions/dismiss", {
          body: { type: item.type, target_id: item.target_id, note: reason },
        }),
      );
    },
    onSuccess: () => {
      toast("Done");
      setPending(null);
      setRiderId("");
      void qc.invalidateQueries({ queryKey: ["ops-exceptions"] });
      void qc.invalidateQueries({ queryKey: ["ops-orders"] });
    },
    onError: (e) => toast(e instanceof ApiError ? e.message : "Couldn’t complete that"),
  });

  const list = (items.data ?? []) as ExceptionItem[];
  const action = pending?.action ?? "";
  const needsReason = !["assign"].includes(action) && !action.startsWith("reissue_");
  return (
    <>
      <PageHeader
        title="Exceptions"
        subtitle="Anything that needs a person. Oldest first; items clear when the problem does."
        actions={
          <Button small variant="outline" onClick={() => void items.refetch()}>
            Refresh
          </Button>
        }
      />
      {items.isLoading ? (
        <SkeletonList rows={4} />
      ) : !list.length ? (
        <EmptyState title="All clear" text="No exceptions right now. This page refreshes on its own." />
      ) : (
        list.map((item) => (
          <Card
            key={`${item.type}-${item.target_id}`}
            urgent={now - new Date(item.since).getTime() > 15 * 60000}
          >
            <div className="k-row k-between">
              <strong>{item.title}</strong>
              <Tag tone="amber">{age(item.since, now)}</Tag>
            </div>
            <p className="k-muted">{item.detail}</p>
            {item.order_id ? <span className="k-caption">Order {item.order_id.slice(0, 8)}</span> : null}
            <div className="k-row" style={{ flexWrap: "wrap", marginTop: 8 }}>
              {item.actions.map((a) => (
                <Button
                  key={a}
                  small
                  variant={a === "dismiss" ? "text" : a === "cancel" ? "outline" : "primary"}
                  onClick={() => setPending({ item, action: a })}
                >
                  {ACTION_LABEL[a] ?? a}
                </Button>
              ))}
            </div>
          </Card>
        ))
      )}
      {action === "assign" ? (
        <BottomSheet open onClose={() => setPending(null)} title="Assign a rider">
          {riders.data?.length ? (
            <Select
              label="Online rider"
              placeholder="Choose a rider"
              value={riderId}
              onChange={(e) => setRiderId(e.target.value)}
              options={riders.data.map((r) => ({
                value: r.user_id,
                label: `${r.user_id.slice(0, 8)} · seen ${r.last_location_at ? formatDateTime(r.last_location_at) : "—"}`,
              }))}
            />
          ) : (
            <p className="k-muted">No riders are online. Call riders from the roster.</p>
          )}
          <Button full disabled={!riderId} loading={run.isPending} onClick={() => run.mutate("")}>
            Assign
          </Button>
        </BottomSheet>
      ) : (
        <ConfirmDialog
          open={!!pending}
          title={`${ACTION_LABEL[action] ?? action}?`}
          message={pending ? `${pending.item.title}. ${pending.item.detail}` : undefined}
          confirmLabel={ACTION_LABEL[action] ?? "Confirm"}
          danger={action === "cancel" || action === "return"}
          requireReason={needsReason}
          reasonLabel={action === "dismiss" ? "Note (what you did)" : "Reason"}
          loading={run.isPending}
          onConfirm={(reason) => run.mutate(reason)}
          onClose={() => setPending(null)}
        />
      )}
    </>
  );
}

const STATUS_TONE: Record<string, TagTone> = {
  PENDING_SELLER: "amber",
  AWAITING_PAYMENT: "amber",
  DELIVERY_FAILED: "pink",
  IN_TRANSIT: "blue",
  READY_FOR_PICKUP: "blue",
};

/** Live orders board (ADM-02). */
export function LiveOrdersPage() {
  const qc = useQueryClient();
  const toast = useToast();
  const orders = useQuery({
    queryKey: ["ops-orders"],
    queryFn: () => call(api.GET("/ops/orders")),
    refetchInterval: 15000,
  });
  const [cancel, setCancel] = useState<{ id: string; code: string } | null>(null);
  const doCancel = useMutation({
    mutationFn: (reason: string) =>
      call(
        api.POST("/ops/orders/{order_id}/cancel", {
          params: { path: { order_id: cancel!.id } },
          body: { reason },
        }),
      ),
    onSuccess: () => {
      toast("Order cancelled");
      setCancel(null);
      void qc.invalidateQueries({ queryKey: ["ops-orders"] });
    },
    onError: (e) => toast(e instanceof ApiError ? e.message : "Couldn’t cancel"),
  });
  return (
    <>
      <PageHeader
        title="Live orders"
        subtitle="Every order that is still moving. Refreshes every 15 seconds."
      />
      {orders.isLoading ? (
        <SkeletonList rows={6} />
      ) : (
        <DataTable
          rows={orders.data ?? []}
          rowKey={(o) => o.id}
          empty="No live orders."
          columns={[
            { header: "Order", cell: (o) => <strong>#{o.code}</strong> },
            { header: "Placed", cell: (o) => formatDateTime(o.created_at) },
            { header: "Store", cell: (o) => o.store.name },
            {
              header: "Status",
              cell: (o) => (
                <Tag tone={STATUS_TONE[o.status] ?? "neutral"}>
                  {ORDER_STATUS_TEXT[o.status as OrderStatus]?.timeline ?? o.status}
                </Tag>
              ),
            },
            { header: "Pay", cell: (o) => `${o.payment_method.toUpperCase()} · ${o.payment_status}` },
            { header: "Rider", cell: (o) => o.delivery?.rider?.name ?? "—" },
            { header: "Total", numeric: true, cell: (o) => formatUGX(o.total, false) },
            {
              header: "",
              cell: (o) =>
                [
                  "PENDING_SELLER",
                  "ACCEPTED",
                  "AWAITING_PAYMENT",
                  "CONFIRMED",
                  "PREPARING",
                  "READY_FOR_PICKUP",
                ].includes(o.status) ? (
                  <Button small variant="text" onClick={() => setCancel({ id: o.id, code: o.code })}>
                    Cancel
                  </Button>
                ) : null,
            },
          ]}
        />
      )}
      <ConfirmDialog
        open={!!cancel}
        title={`Cancel order #${cancel?.code ?? ""}?`}
        message="Stock is released and the customer is told. Paid orders get a refund record."
        confirmLabel="Cancel order"
        danger
        requireReason
        loading={doCancel.isPending}
        onConfirm={(reason) => doCancel.mutate(reason)}
        onClose={() => setCancel(null)}
      />
    </>
  );
}

const TICKET_TYPE: Record<string, string> = {
  wrong_item: "Wrong item",
  damaged: "Damaged",
  not_received: "Not received",
  late: "Late",
  rider_issue: "Rider issue",
  payment: "Payment",
  other: "Other",
};

type Ticket = {
  id: string;
  order_id?: string | null;
  type: string;
  description?: string | null;
  status: string;
  assigned_to?: string | null;
  resolution?: string | null;
  refund_id?: string | null;
  created_at: string;
};

/** Ticket inbox with assignment, resolution and refund decision (ADM-03). */
export function TicketsPage() {
  const qc = useQueryClient();
  const toast = useToast();
  const [status, setStatus] = useState<"open" | "in_progress" | "resolved" | "closed">("open");
  const [open, setOpen] = useState<Ticket | null>(null);
  const [resolution, setResolution] = useState("");
  const [refund, setRefund] = useState("");
  const tickets = useQuery({
    queryKey: ["ops-tickets", status],
    queryFn: () => call(api.GET("/ops/tickets", { params: { query: { status } } })),
  });
  const order = useQuery({
    queryKey: ["ops-ticket-order", open?.order_id],
    enabled: !!open?.order_id,
    queryFn: () => call(api.GET("/orders/{order_id}", { params: { path: { order_id: open!.order_id! } } })),
  });
  const update = useMutation({
    mutationFn: (body: {
      status?: "open" | "in_progress" | "resolved" | "closed";
      assign_to_me?: boolean;
      resolution?: string;
      refund_amount?: number;
    }) => call(api.PATCH("/ops/tickets/{ticket_id}", { params: { path: { ticket_id: open!.id } }, body })),
    onSuccess: (t) => {
      toast("Ticket updated");
      setOpen(t);
      void qc.invalidateQueries({ queryKey: ["ops-tickets"] });
    },
    onError: (e) => toast(e instanceof ApiError ? e.message : "Couldn’t save"),
  });
  const openTicket = (t: Ticket) => {
    setOpen(t);
    setResolution(t.resolution ?? "");
    setRefund("");
  };
  return (
    <>
      <PageHeader title="Tickets" subtitle="Problems reported by customers, oldest first." />
      <ChipRow label="Status">
        {(["open", "in_progress", "resolved", "closed"] as const).map((s) => (
          <Chip key={s} selected={status === s} onClick={() => setStatus(s)}>
            {s.replace("_", " ")}
          </Chip>
        ))}
      </ChipRow>
      {tickets.isLoading ? (
        <SkeletonList rows={4} />
      ) : (
        <DataTable
          rows={(tickets.data ?? []) as Ticket[]}
          rowKey={(t) => t.id}
          empty="No tickets here."
          columns={[
            { header: "Opened", cell: (t) => formatDateTime(t.created_at) },
            { header: "Type", cell: (t) => <Tag tone="amber">{TICKET_TYPE[t.type] ?? t.type}</Tag> },
            { header: "What happened", cell: (t) => t.description ?? "—" },
            { header: "Assigned", cell: (t) => (t.assigned_to ? "Yes" : "—") },
            {
              header: "",
              cell: (t) => (
                <Button small variant="outline" onClick={() => openTicket(t)}>
                  Open
                </Button>
              ),
            },
          ]}
        />
      )}
      <BottomSheet
        open={!!open}
        onClose={() => setOpen(null)}
        title={open ? (TICKET_TYPE[open.type] ?? "Ticket") : ""}
      >
        {open ? (
          <div className="k-stack">
            <p>{open.description ?? <span className="k-muted">No description</span>}</p>
            {order.data ? (
              <Card>
                <strong>Order #{order.data.code}</strong>
                <div className="k-muted">
                  {order.data.store.name} · {formatUGX(order.data.total)} ·{" "}
                  {ORDER_STATUS_TEXT[order.data.status as OrderStatus]?.timeline ?? order.data.status}
                </div>
              </Card>
            ) : null}
            <div className="k-row">
              <Tag tone={open.status === "resolved" ? "green" : "amber"}>{open.status.replace("_", " ")}</Tag>
              {open.refund_id ? <Tag tone="blue">Refund recorded</Tag> : null}
            </div>
            {!open.assigned_to ? (
              <Button
                variant="outline"
                loading={update.isPending}
                onClick={() => update.mutate({ assign_to_me: true })}
              >
                Assign to me
              </Button>
            ) : null}
            <TextArea label="Resolution" value={resolution} onChange={(e) => setResolution(e.target.value)} />
            {open.order_id && !open.refund_id ? (
              <TextInput
                label="Refund (UGX, optional)"
                inputMode="numeric"
                value={refund}
                onChange={(e) => setRefund(e.target.value.replace(/\D/g, ""))}
              />
            ) : null}
            <Button
              full
              loading={update.isPending}
              disabled={resolution.trim().length < 3}
              onClick={() =>
                update.mutate({
                  status: "resolved",
                  resolution: resolution.trim(),
                  refund_amount: Number(refund) || undefined,
                })
              }
            >
              Resolve{Number(refund) ? ` and refund ${formatUGX(Number(refund))}` : ""}
            </Button>
            {open.status === "resolved" ? (
              <Button full variant="text" onClick={() => update.mutate({ status: "closed" })}>
                Close ticket
              </Button>
            ) : null}
          </div>
        ) : null}
      </BottomSheet>
    </>
  );
}
