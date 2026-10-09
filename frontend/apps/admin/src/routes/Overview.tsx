import { api, call, hasRole, useMe } from "@kleim/api-client";
import { Button, Card, PageHeader, Stat } from "@kleim/ui";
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
  return (
    <>
      <PageHeader title="Kleim operations" subtitle="What needs a person right now." />
      {ops ? (
        <div className="k-stats k-4">
          <Stat label="Exceptions" value={exceptions.data?.length ?? "…"} />
          <Stat label="Open tickets" value={tickets.data?.length ?? "…"} />
          <Stat label="Live orders" value={orders.data?.length ?? "…"} />
          {admin ? (
            <Stat
              label="Approvals waiting"
              value={(sellers.data?.length ?? 0) + (riders.data?.length ?? 0)}
            />
          ) : null}
        </div>
      ) : null}
      <Card>
        <div className="k-row" style={{ flexWrap: "wrap" }}>
          {ops ? (
            <>
              <Link to="/ops/exceptions">
                <Button small>Open exceptions</Button>
              </Link>
              <Link to="/ops/tickets">
                <Button small variant="outline">
                  Tickets
                </Button>
              </Link>
            </>
          ) : null}
          {hasRole(me.data, "finance") || admin ? (
            <Link to="/finance/payouts">
              <Button small variant="outline">
                Payouts
              </Button>
            </Link>
          ) : null}
        </div>
      </Card>
    </>
  );
}
