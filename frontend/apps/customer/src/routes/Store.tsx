import { useAuthStore } from "@kleim/api-client";
import { formatKm } from "@kleim/types";
import { EmptyState, IconButton, PageHeader, SkeletonList, Tag } from "@kleim/ui";
import { useNavigate, useParams } from "react-router-dom";
import { useProductSearch, useStore, useToggleFavorite } from "../features/catalog/api";
import { ProductGrid } from "../features/catalog/ProductGrid";

export function StoreScreen() {
  const { id } = useParams();
  const navigate = useNavigate();
  const store = useStore(id);
  const products = useProductSearch({ store_id: id, sort: "newest" }, !!id);
  const fav = useToggleFavorite();
  const status = useAuthStore((s) => s.status);
  if (store.isLoading) return <SkeletonList rows={3} />;
  if (!store.data)
    return <EmptyState title="Store not found" text="This boutique isn’t on Kleim right now." />;
  const s = store.data;
  const items = products.data?.pages.flatMap((p) => p.items) ?? [];
  const saved = id ? fav.isSaved("store", id) : false;
  return (
    <>
      <PageHeader
        title={s.name}
        back={() => navigate(-1)}
        subtitle={
          <span className="k-row" style={{ gap: 6 }}>
            <Tag tone={s.is_open ? "green" : "neutral"}>{s.is_open ? "Open now" : "Closed now"}</Tag>
            {s.area}
            {s.distance_km != null ? ` · ${formatKm(s.distance_km)}` : ""}
          </span>
        }
        actions={
          <IconButton
            icon="heart"
            label={saved ? "Remove store from saved" : "Save store"}
            filled={saved}
            onClick={() =>
              status === "authenticated" && id ? fav.toggle("store", id) : navigate("/profile")
            }
          />
        }
      />
      {s.description ? <p className="k-muted">{s.description}</p> : null}
      {!products.isLoading && items.length === 0 ? (
        <EmptyState
          title="Nothing in stock right now"
          text="This store is restocking. Save it to come back later."
        />
      ) : (
        <ProductGrid
          items={items}
          loading={products.isLoading}
          context={`store:${id}`}
          hasMore={products.hasNextPage}
          loadingMore={products.isFetchingNextPage}
          onMore={() => void products.fetchNextPage()}
        />
      )}
    </>
  );
}
