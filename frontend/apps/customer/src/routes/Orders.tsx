import { ORDER_STATUS_TEXT, formatDateTime, formatUGX, type OrderStatus } from "@kleim/types";
import { Button, Card, EmptyState, ErrorState, PageHeader, SkeletonList, Tag } from "@kleim/ui";
import { Link } from "react-router-dom";
import { useMyOrders } from "../features/orders/api";

export function OrdersScreen() {
  const orders = useMyOrders();
  const items = orders.data?.pages.flatMap((p) => p.items) ?? [];
  if (orders.isLoading) return <SkeletonList rows={4} />;
  if (orders.isError) return <ErrorState onRetry={() => void orders.refetch()} />;
  return (
    <>
      <PageHeader title="Orders" />
      {items.length === 0 ? (
        <EmptyState
          title="No orders yet"
          text="Orders you place show up here with live tracking."
          action={
            <Link className="k-btn" to="/search">
              Start shopping
            </Link>
          }
        />
      ) : (
        <div className="k-stack">
          {items.map((o) => {
            const text = ORDER_STATUS_TEXT[o.status as OrderStatus];
            return (
              <Link key={o.id} to={`/orders/${o.id}`} style={{ color: "inherit", textDecoration: "none" }}>
                <Card>
                  <div className="k-row k-between">
                    <span className="k-strong">{o.store.name}</span>
                    <Tag tone={text?.tone === "neutral" ? "neutral" : text?.tone}>
                      {text?.headline ?? o.status}
                    </Tag>
                  </div>
                  <div className="k-row k-between k-small k-muted" style={{ marginTop: 6 }}>
                    <span>
                      #{o.code} · {formatDateTime(o.created_at)}
                    </span>
                    <span className="k-money">{formatUGX(o.total)}</span>
                  </div>
                </Card>
              </Link>
            );
          })}
          {orders.hasNextPage ? (
            <Button
              variant="outline"
              full
              onClick={() => void orders.fetchNextPage()}
              loading={orders.isFetchingNextPage}
            >
              Show older orders
            </Button>
          ) : null}
        </div>
      )}
    </>
  );
}
