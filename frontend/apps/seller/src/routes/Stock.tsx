import { ApiError } from "@kleim/api-client";
import { Card, EmptyState, ErrorState, PageHeader, SkeletonList, Stepper, Tag, useToast } from "@kleim/ui";
import { useEffect, useRef, useState } from "react";
import { ReliabilityCard, StockConfirmPanel } from "../features/reliability/Reliability";
import { useProducts, useSetStock } from "../lib/api";

/** Variant stock with +/− steppers; 0 in Pink 700, 1–2 in amber (Style Guide §6.2). */
export function StockScreen() {
  const products = useProducts("active");
  if (products.isLoading) return <SkeletonList rows={5} />;
  if (products.isError) return <ErrorState onRetry={() => void products.refetch()} />;
  const items = products.data?.items ?? [];
  return (
    <>
      <PageHeader title="Stock" subtitle="Changes save automatically. Reserved items are in open orders." />
      <StockConfirmPanel where="stock" />
      {items.length === 0 ? (
        <EmptyState title="No live products" text="Publish a product to manage its stock here." />
      ) : (
        <div className="k-grid-auto" style={{ gridTemplateColumns: "repeat(auto-fill, minmax(300px, 1fr))" }}>
          {items.map((p) => (
            <Card key={p.id}>
              <div className="k-row k-between">
                <span className="k-strong">{p.name}</span>
                {p.low_stock ? <Tag tone="amber">Low stock</Tag> : null}
              </div>
              <div className="k-stack" style={{ marginTop: 10, gap: 8 }}>
                {(p.variants ?? [])
                  .filter((v) => v.active)
                  .map((v) => (
                    <VariantRow
                      key={v.id}
                      id={v.id}
                      label={`${v.size} · ${v.colour}`}
                      stock={v.stock_quantity}
                      reserved={v.reserved_quantity ?? 0}
                    />
                  ))}
              </div>
            </Card>
          ))}
        </div>
      )}
      <ReliabilityCard />
    </>
  );
}

function VariantRow({
  id,
  label,
  stock,
  reserved,
}: {
  id: string;
  label: string;
  stock: number;
  reserved: number;
}) {
  const [value, setValue] = useState(stock);
  const setStock = useSetStock();
  const toast = useToast();
  const timer = useRef<number>();
  useEffect(() => setValue(stock), [stock]);

  const change = (v: number) => {
    setValue(v);
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => {
      setStock.mutate(
        { id, qty: v },
        {
          onError: (e) => {
            toast(e instanceof ApiError ? e.message : "Couldn’t save stock");
            setValue(stock);
          },
        },
      );
    }, 600);
  };

  return (
    <div className="k-row k-between">
      <span>
        <span style={{ textTransform: "capitalize" }}>{label}</span>
        {reserved ? <span className="k-caption k-muted"> · {reserved} reserved</span> : null}
      </span>
      <Stepper label={`stock for ${label}`} value={value} min={reserved} onChange={change} colourCoded />
    </div>
  );
}
