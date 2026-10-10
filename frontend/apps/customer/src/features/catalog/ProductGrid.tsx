import { useAuthStore } from "@kleim/api-client";
import { Button, ProductCard, ProductCardSkeleton } from "@kleim/ui";
import { Link, useNavigate } from "react-router-dom";
import { logClick, useToggleFavorite, type ProductSummary } from "./api";

export function ProductGrid({
  items,
  loading,
  context,
  hasMore,
  loadingMore,
  onMore,
  rail,
}: {
  items: ProductSummary[];
  loading?: boolean;
  context: string;
  hasMore?: boolean;
  loadingMore?: boolean;
  onMore?: () => void;
  rail?: boolean;
}) {
  const fav = useToggleFavorite();
  const status = useAuthStore((s) => s.status);
  const navigate = useNavigate();
  const save = (id: string) =>
    status === "authenticated" ? fav.toggle("product", id) : navigate("/profile");

  if (loading) {
    return (
      <div className={rail ? "k-hscroll" : "k-pgrid"}>
        {Array.from({ length: rail ? 4 : 10 }, (_, i) => (
          <div key={i} className={rail ? "k-rail" : undefined} style={rail ? { flexShrink: 0 } : undefined}>
            <ProductCardSkeleton />
          </div>
        ))}
      </div>
    );
  }
  return (
    <>
      <div className={rail ? "k-hscroll" : "k-pgrid"}>
        {items.map((p, i) => (
          <div key={p.id} onClickCapture={() => logClick(p.id, i, context)}>
            <ProductCard
              product={p}
              href={`/p/${p.id}`}
              link={Link}
              layout={rail ? "rail" : "grid"}
              saved={fav.isSaved("product", p.id)}
              onToggleSave={() => save(p.id)}
            />
          </div>
        ))}
      </div>
      {hasMore && onMore ? (
        <Button variant="outline" full loading={loadingMore} onClick={onMore}>
          Show more
        </Button>
      ) : null}
    </>
  );
}
