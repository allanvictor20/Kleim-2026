import { api, call, hasRole, useMe } from "@kleim/api-client";
import { Card, PageHeader, Stat, Tag } from "@kleim/ui";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";

/** What needs attention now, per role. */
export function OverviewPage() {
  const me = useMe();
  const ops = hasRole(me.data, "support") || hasRole(me.data, "admin");
  const admin = hasRole(me.data, "admin");
  const exceptions = useQuery({
    queryKey: ["ops-exceptions"],
    enabled: ops,
    queryFn: () => call(api.GET("/ops/exceptions")),
    refetchInterval: 30000,
  });
  const tickets = useQuery({
    queryKey: ["ops-tickets", "open"],
    enabled: ops,
    queryFn: () => call(api.GET("/ops/tickets", { params: { query: { status: "open" } } })),
  });
  const orders = useQuery({
    queryKey: ["ops-orders"],
    enabled: ops,
    queryFn: () => call(api.GET("/ops/orders")),
  });
  const sellers = useQuery({
    queryKey: ["approvals", "sellers"],
    enabled: admin,
    queryFn: () => call(api.GET("/admin/sellers/pending")),
  });
  const riders = useQuery({
    queryKey: ["approvals", "riders"],
    enabled: admin,
    queryFn: () => call(api.GET("/admin/riders/pending")),
  });
  const approvals = (sellers.data?.length ?? 0) + (riders.data?.length ?? 0);
  const loading =
    (ops && (exceptions.isLoading || tickets.isLoading || orders.isLoading)) ||
    (admin && (sellers.isLoading || riders.isLoading));
  const attention: { to: string; label: string; count: number; hint: string }[] = [
    ...(ops
      ? [
          {
            to: "/ops/exceptions",
            label: "Exceptions",
            count: exceptions.data?.length ?? 0,
            hint: "Orders stuck or at risk",
          },
          {
            to: "/ops/tickets",
            label: "Open tickets",
            count: tickets.data?.length ?? 0,
            hint: "Customers waiting",
          },
        ]
      : []),
    ...(admin
      ? [
          {
            to: "/admin/approvals",
            label: "Approvals",
            count: approvals,
            hint: "Stores and riders to review",
          },
        ]
      : []),
  ].filter((a) => a.count > 0);

  return (
    <>
      <PageHeader title="Kleim operations" subtitle="What needs a person right now." />
      {ops ? (
        <div className="k-stats k-4">
          <Stat label="Exceptions" value={exceptions.data?.length ?? "…"} />
          <Stat label="Open tickets" value={tickets.data?.length ?? "…"} />
          <Stat label="Live orders" value={orders.data?.length ?? "…"} />
          {admin ? (
            <Stat label="Approvals waiting" value={sellers.data && riders.data ? approvals : "…"} />
          ) : null}
        </div>
      ) : null}
      {ops || admin ? (
        loading ? null : attention.length === 0 ? (
          <Card>
            <div className="k-row k-between">
              <span className="k-strong">All clear</span>
              <Tag tone="green">Nothing waiting</Tag>
            </div>
            <span className="k-small k-muted">
              No exceptions, open tickets{admin ? " or approvals" : ""} need a person right now. This page
              refreshes every 30 seconds.
            </span>
          </Card>
        ) : (
          <Card>
            <span className="k-strong">Needs attention</span>
            <nav className="k-attention" aria-label="Needs attention">
              {attention.map((a) => (
                <Link key={a.to} to={a.to}>
                  <span className="k-stack" style={{ gap: 2 }}>
                    <span className="k-strong">{a.label}</span>
                    <span className="k-small k-muted">{a.hint}</span>
                  </span>
                  <Tag tone="pink">{a.count}</Tag>
                </Link>
              ))}
            </nav>
          </Card>
        )
      ) : null}
      {hasRole(me.data, "finance") || admin ? (
        <Card>
          <div className="k-row k-between">
            <span className="k-strong">Finance</span>
            <Link to="/finance/payouts" className="k-btn k-sm k-outline">
              Go to payouts
            </Link>
          </div>
          <span className="k-small k-muted">Approve seller payouts and reconcile rider cash.</span>
        </Card>
      ) : null}
    </>
  );
}
