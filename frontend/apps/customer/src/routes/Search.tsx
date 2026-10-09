import { OCCASIONS, SIZES } from "@kleim/types";
import { Button, Chip, ChipRow, EmptyState, ErrorState, PageHeader, SearchBox, Select } from "@kleim/ui";
import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useProductSearch, type ProductQuery } from "../features/catalog/api";
import { ProductGrid } from "../features/catalog/ProductGrid";

const BUDGETS: { label: string; max: number }[] = [
  { label: "Under 50k", max: 50000 },
  { label: "Under 100k", max: 100000 },
  { label: "Under 150k", max: 150000 },
  { label: "Under 300k", max: 300000 },
];

const SORTS = [
  { value: "best_match", label: "Best match" },
  { value: "nearest", label: "Nearest" },
  { value: "price_asc", label: "Price: low to high" },
  { value: "price_desc", label: "Price: high to low" },
  { value: "newest", label: "Newest" },
];

/** Results: filter chips (not a modal), count, sort, grid; empty state offers Clear filters (Style Guide §6.1). */
export function SearchScreen() {
  const [params, setParams] = useSearchParams();
  const [q, setQ] = useState(params.get("q") ?? "");
  useEffect(() => setQ(params.get("q") ?? ""), [params]);

  const query: ProductQuery = {
    q: params.get("q") || undefined,
    occasion: params.get("occasion") || undefined,
    size: params.get("size") || undefined,
    max_price: params.get("max_price") ? Number(params.get("max_price")) : undefined,
    deliver_today: params.get("deliver_today") === "true" || undefined,
    sort: (params.get("sort") as ProductQuery["sort"]) || "best_match",
  };
  const results = useProductSearch(query);
  const items = results.data?.pages.flatMap((p) => p.items) ?? [];
  const total = results.data?.pages[0]?.total_estimate ?? 0;

  const set = (key: string, value: string | null) => {
    const next = new URLSearchParams(params);
    if (value === null || next.get(key) === value) next.delete(key);
    else next.set(key, value);
    setParams(next, { replace: true });
  };
  const hasFilters = ["occasion", "size", "max_price", "deliver_today", "q"].some((k) => params.get(k));
  const occasionLabel = OCCASIONS.find((o) => o.key === query.occasion)?.label;

  return (
    <>
      <PageHeader
        title={occasionLabel ? `For ${occasionLabel.toLowerCase()}` : query.q ? `“${query.q}”` : "Explore"}
      />
      <SearchBox value={q} onChange={setQ} onSubmit={(v) => set("q", v.trim() || null)} />
      <ChipRow label="Delivery and occasion">
        <Chip soft selected={!!query.deliver_today} onClick={() => set("deliver_today", "true")}>
          Arrives today
        </Chip>
        {OCCASIONS.map((o) => (
          <Chip key={o.key} soft selected={query.occasion === o.key} onClick={() => set("occasion", o.key)}>
            {o.label}
          </Chip>
        ))}
      </ChipRow>
      <ChipRow label="Size and budget">
        {SIZES.map((s) => (
          <Chip key={s} soft selected={query.size === s} onClick={() => set("size", s)}>
            Size {s}
          </Chip>
        ))}
        {BUDGETS.map((b) => (
          <Chip
            key={b.max}
            soft
            selected={query.max_price === b.max}
            onClick={() => set("max_price", String(b.max))}
          >
            {b.label}
          </Chip>
        ))}
      </ChipRow>
      <div className="k-row k-between">
        <span className="k-small k-muted" aria-live="polite">
          {results.isLoading ? "Searching…" : `${total} ${total === 1 ? "item" : "items"}`}
        </span>
        <div style={{ width: 200 }}>
          <Select
            label="Sort"
            options={SORTS}
            value={query.sort}
            onChange={(e) => set("sort", e.target.value === "best_match" ? null : e.target.value)}
          />
        </div>
      </div>
      {results.isError ? (
        <ErrorState onRetry={() => void results.refetch()} />
      ) : !results.isLoading && items.length === 0 ? (
        <EmptyState
          title="Nothing matches all filters"
          text="Try fewer filters or a different size. New stock arrives daily."
          action={
            hasFilters ? (
              <Button variant="outline" onClick={() => setParams(new URLSearchParams(), { replace: true })}>
                Clear filters
              </Button>
            ) : undefined
          }
        />
      ) : (
        <ProductGrid
          items={items}
          loading={results.isLoading}
          context={`search:${query.q ?? query.occasion ?? "all"}`}
          hasMore={results.hasNextPage}
          loadingMore={results.isFetchingNextPage}
          onMore={() => void results.fetchNextPage()}
        />
      )}
    </>
  );
}
