import { ApiError, api, call } from "@kleim/api-client";
import { formatDateTime } from "@kleim/types";
import {
  Button,
  Card,
  ConfirmDialog,
  EmptyState,
  PageHeader,
  Section,
  SkeletonList,
  Tag,
  useToast,
} from "@kleim/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

type Decision = { kind: "seller" | "rider"; id: string; approve: boolean; label: string };

function KycDocs({ docs }: { docs?: Record<string, unknown> | null }) {
  const entries = Object.entries(docs ?? {});
  if (!entries.length) return <span className="k-muted">No documents uploaded</span>;
  return (
    <ul className="k-stack" style={{ gap: 4 }}>
      {entries.map(([k, v]) => (
        <li key={k}>
          {k.replace(/_/g, " ")}:{" "}
          {typeof v === "string" && v.startsWith("http") ? (
            <a href={v} target="_blank" rel="noreferrer">
              open
            </a>
          ) : (
            String(v)
          )}
        </li>
      ))}
    </ul>
  );
}

function useDecision() {
  const qc = useQueryClient();
  const toast = useToast();
  const [decision, setDecision] = useState<Decision | null>(null);
  const mutation = useMutation({
    mutationFn: ({ d, reason }: { d: Decision; reason: string }) => {
      const body = { reason: reason || undefined };
      if (d.kind === "seller") {
        const opts = { params: { path: { user_id: d.id } }, body };
        return call(
          d.approve
            ? api.POST("/admin/sellers/{user_id}/approve", opts)
            : api.POST("/admin/sellers/{user_id}/suspend", opts),
        );
      }
      const opts = { params: { path: { user_id: d.id } }, body };
      return call(
        d.approve
          ? api.POST("/admin/riders/{user_id}/approve", opts)
          : api.POST("/admin/riders/{user_id}/suspend", opts),
      );
    },
    onSuccess: (_r, { d }) => {
      toast(d.approve ? "Approved" : "Suspended");
      setDecision(null);
      void qc.invalidateQueries({ queryKey: ["approvals"] });
    },
    onError: (e) => toast(e instanceof ApiError ? e.message : "Couldn’t save"),
  });
  const dialog = (
    <ConfirmDialog
      open={!!decision}
      title={decision?.approve ? `Approve ${decision.label}?` : `Suspend ${decision?.label ?? ""}?`}
      message={
        decision?.approve
          ? "They can start trading immediately. Check the KYC documents first."
          : "They will stop receiving orders. Give a reason; it is kept in the audit log."
      }
      confirmLabel={decision?.approve ? "Approve" : "Suspend"}
      danger={!decision?.approve}
      requireReason={!decision?.approve}
      loading={mutation.isPending}
      onConfirm={(reason) => decision && mutation.mutate({ d: decision, reason })}
      onClose={() => setDecision(null)}
    />
  );
  return { setDecision, dialog };
}

/** Seller and rider approvals with KYC review (ADM-01). */
export function ApprovalsPage() {
  const sellers = useQuery({
    queryKey: ["approvals", "sellers"],
    queryFn: () => call(api.GET("/admin/sellers/pending")),
  });
  const riders = useQuery({
    queryKey: ["approvals", "riders"],
    queryFn: () => call(api.GET("/admin/riders/pending")),
  });
  const { setDecision, dialog } = useDecision();
  return (
    <>
      <PageHeader
        title="Approvals"
        subtitle="New sellers, stores and riders waiting for review, oldest first."
      />
      <Section title={`Sellers and stores (${sellers.data?.length ?? 0})`}>
        {sellers.isLoading ? (
          <SkeletonList rows={2} />
        ) : !sellers.data?.length ? (
          <EmptyState title="No sellers waiting" text="New applications appear here." />
        ) : (
          sellers.data.map((s) => (
            <Card key={s.user_id}>
              <div className="k-row k-between">
                <div>
                  <strong>{s.phone}</strong>
                  <div className="k-muted">Applied {formatDateTime(s.applied_at)}</div>
                </div>
                <Tag tone={s.role_status === "pending" ? "amber" : "blue"}>
                  {s.role_status === "pending" ? "New seller" : "Extra store"}
                </Tag>
              </div>
              {s.stores.map((store) => (
                <div key={store.id} className="k-stack" style={{ marginTop: 12 }}>
                  <strong>{store.name}</strong>
                  <span className="k-muted">
                    {store.address_text ?? store.area ?? "No address"} · payout{" "}
                    {store.payout_method?.toUpperCase() ?? "—"} {store.payout_account ?? ""}
                  </span>
                  <KycDocs docs={store.kyc_documents} />
                </div>
              ))}
              <div className="k-row" style={{ marginTop: 12 }}>
                <Button
                  small
                  onClick={() =>
                    setDecision({
                      kind: "seller",
                      id: s.user_id,
                      approve: true,
                      label: s.stores[0]?.name ?? s.phone,
                    })
                  }
                >
                  Approve
                </Button>
                <Button
                  small
                  variant="outline"
                  onClick={() =>
                    setDecision({
                      kind: "seller",
                      id: s.user_id,
                      approve: false,
                      label: s.stores[0]?.name ?? s.phone,
                    })
                  }
                >
                  Suspend
                </Button>
              </div>
            </Card>
          ))
        )}
      </Section>
      <Section title={`Riders (${riders.data?.length ?? 0})`}>
        {riders.isLoading ? (
          <SkeletonList rows={2} />
        ) : !riders.data?.length ? (
          <EmptyState title="No riders waiting" text="New rider sign-ups appear here." />
        ) : (
          riders.data.map((r) => (
            <Card key={r.user_id}>
              <div className="k-row k-between">
                <div>
                  <strong>{r.phone}</strong>
                  <div className="k-muted">
                    {r.vehicle_type ?? "boda"} {r.plate_number ?? ""} · applied {formatDateTime(r.applied_at)}
                  </div>
                </div>
                <Tag tone={r.kyc_status === "submitted" ? "blue" : "amber"}>
                  {r.kyc_status.replace(/_/g, " ")}
                </Tag>
              </div>
              <KycDocs docs={r.kyc_documents} />
              <div className="k-row" style={{ marginTop: 12 }}>
                <Button
                  small
                  onClick={() => setDecision({ kind: "rider", id: r.user_id, approve: true, label: r.phone })}
                >
                  Approve
                </Button>
                <Button
                  small
                  variant="outline"
                  onClick={() =>
                    setDecision({ kind: "rider", id: r.user_id, approve: false, label: r.phone })
                  }
                >
                  Suspend
                </Button>
              </div>
            </Card>
          ))
        )}
      </Section>
      {dialog}
    </>
  );
}

/** Product and review moderation with a reason (ADM-01). */
export function ModerationPage() {
  const qc = useQueryClient();
  const toast = useToast();
  const products = useQuery({
    queryKey: ["moderation", "products"],
    queryFn: () => call(api.GET("/admin/products/moderation")),
  });
  const reviews = useQuery({
    queryKey: ["moderation", "reviews"],
    queryFn: () => call(api.GET("/admin/reviews")),
  });
  const [target, setTarget] = useState<
    | { kind: "product"; id: string; name: string; action: "hide" | "remove" | "approve" }
    | { kind: "review"; id: string; visible: boolean }
    | null
  >(null);
  const act = useMutation({
    mutationFn: async (reason: string): Promise<unknown> => {
      if (!target) throw new Error("nothing selected");
      if (target.kind === "product") {
        return call(
          api.POST("/admin/products/{product_id}/moderate", {
            params: { path: { product_id: target.id } },
            body: { action: target.action, reason },
          }),
        );
      }
      return call(
        api.POST("/admin/reviews/{review_id}/moderate", {
          params: { path: { review_id: target.id } },
          body: { visible: target.visible, reason },
        }),
      );
    },
    onSuccess: () => {
      toast("Saved");
      setTarget(null);
      void qc.invalidateQueries({ queryKey: ["moderation"] });
    },
    onError: (e) => toast(e instanceof ApiError ? e.message : "Couldn’t save"),
  });
  return (
    <>
      <PageHeader
        title="Moderation"
        subtitle="Newest listings and reviews. Hide anything that breaks the photo or content rules."
      />
      <Section title="Listings">
        {products.isLoading ? (
          <SkeletonList rows={4} />
        ) : !products.data?.length ? (
          <EmptyState title="No listings" text="New products appear here." />
        ) : (
          <div className="k-grid-auto">
            {products.data.map((p) => (
              <Card key={p.id}>
                {p.images?.[0] ? (
                  <img
                    src={p.images[0].url}
                    alt={p.images[0].alt_text ?? p.name}
                    style={{ width: "100%", aspectRatio: "4/5", objectFit: "cover", borderRadius: 8 }}
                  />
                ) : (
                  <Tag tone="pink">No photo</Tag>
                )}
                <strong>{p.name}</strong>
                <div className="k-muted">
                  {p.store.name} · {formatDateTime(p.created_at)}
                </div>
                <div className="k-row" style={{ flexWrap: "wrap" }}>
                  <Tag tone={p.status === "active" ? "green" : "amber"}>{p.status}</Tag>
                  {p.status !== "active" && p.status !== "removed" ? (
                    <Button
                      small
                      variant="outline"
                      onClick={() =>
                        setTarget({ kind: "product", id: p.id, name: p.name, action: "approve" })
                      }
                    >
                      Approve
                    </Button>
                  ) : null}
                  {p.status === "active" ? (
                    <Button
                      small
                      variant="outline"
                      onClick={() => setTarget({ kind: "product", id: p.id, name: p.name, action: "hide" })}
                    >
                      Hide
                    </Button>
                  ) : null}
                  {p.status !== "removed" ? (
                    <Button
                      small
                      variant="text"
                      onClick={() => setTarget({ kind: "product", id: p.id, name: p.name, action: "remove" })}
                    >
                      Remove
                    </Button>
                  ) : null}
                </div>
              </Card>
            ))}
          </div>
        )}
      </Section>
      <Section title="Reviews">
        {reviews.data?.length ? (
          reviews.data.map((r) => (
            <Card key={r.id}>
              <div className="k-row k-between">
                <strong>
                  {"★".repeat(r.rating)}
                  {"☆".repeat(5 - r.rating)}
                </strong>
                <Tag tone={r.status === "visible" ? "green" : "neutral"}>{r.status}</Tag>
              </div>
              <p>{r.comment ?? <span className="k-muted">No comment</span>}</p>
              <Button
                small
                variant="outline"
                onClick={() => setTarget({ kind: "review", id: r.id, visible: r.status !== "visible" })}
              >
                {r.status === "visible" ? "Hide" : "Show again"}
              </Button>
            </Card>
          ))
        ) : (
          <EmptyState title="No reviews yet" text="Reviews appear after delivered orders." />
        )}
      </Section>
      <ConfirmDialog
        open={!!target}
        title={
          target?.kind === "product"
            ? `${target.action[0]!.toUpperCase()}${target.action.slice(1)} “${target.name}”?`
            : target?.visible
              ? "Show this review again?"
              : "Hide this review?"
        }
        message="The seller sees the reason. It is kept in the audit log."
        confirmLabel="Confirm"
        danger={target?.kind === "product" && target.action === "remove"}
        requireReason
        loading={act.isPending}
        onConfirm={(reason) => act.mutate(reason)}
        onClose={() => setTarget(null)}
      />
    </>
  );
}
