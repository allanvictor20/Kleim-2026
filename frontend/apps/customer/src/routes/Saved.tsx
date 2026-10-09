import { Card, EmptyState, ErrorState, PageHeader, SkeletonList } from "@kleim/ui";
import { Link, useNavigate } from "react-router-dom";
import { useFavorites } from "../features/catalog/api";
import { ProductGrid } from "../features/catalog/ProductGrid";

export function SavedScreen() {
  const favs = useFavorites();
  const navigate = useNavigate();
  if (favs.isLoading) return <SkeletonList rows={4} />;
  if (favs.isError) return <ErrorState onRetry={() => void favs.refetch()} />;
  const products = (favs.data ?? []).flatMap((f) => (f.product ? [f.product] : []));
  const stores = (favs.data ?? []).flatMap((f) => (f.store ? [f.store] : []));
  return (
    <>
      <PageHeader title="Saved" back={() => navigate(-1)} />
      {products.length === 0 && stores.length === 0 ? (
        <EmptyState
          title="Nothing saved yet"
          text="Tap the heart on items and stores you like to find them here."
          action={
            <Link className="k-btn" to="/search">
              Explore
            </Link>
          }
        />
      ) : null}
      {stores.length ? (
        <div className="k-stack">
          {stores.map((s) => (
            <Link key={s.id} to={`/s/${s.id}`} style={{ color: "inherit", textDecoration: "none" }}>
              <Card>
                <span className="k-strong">{s.name}</span>
              </Card>
            </Link>
          ))}
        </div>
      ) : null}
      {products.length ? <ProductGrid items={products} context="saved" /> : null}
    </>
  );
}
