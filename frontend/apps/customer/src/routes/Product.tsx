import { useAuthStore, useMe } from "@kleim/api-client";
import { OCCASIONS, formatKm, formatTime, formatUGX } from "@kleim/types";
import {
  ColourSwatches,
  DetailSkeleton,
  EmptyState,
  ErrorState,
  Icon,
  IconButton,
  Section,
  SizeSelector,
  Tag,
  cardReasons,
} from "@kleim/ui";
import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useProduct, useProductSearch, useToggleFavorite } from "../features/catalog/api";
import { ProductGrid } from "../features/catalog/ProductGrid";
import { AddToBag } from "../features/cart/AddToBag";
import { TryOnButton } from "../features/tryon/TryOn";

/**
 * Gallery, store, serif name and champagne price, colour and size, delivery promise, the three Kleim
 * promises, tags, sticky "Buy now" and "Add to bag", then more from the same boutique (Style Guide §6.1).
 */
export function ProductScreen() {
  const { id } = useParams();
  const navigate = useNavigate();
  const product = useProduct(id);
  const me = useMe();
  const status = useAuthStore((s) => s.status);
  const fav = useToggleFavorite();
  const variants = useMemo(() => product.data?.variants ?? [], [product.data]);
  const colours = useMemo(() => [...new Set(variants.map((v) => v.colour))], [variants]);
  const [colour, setColour] = useState<string | null>(null);
  const [size, setSize] = useState<string | null>(null);
  const storeId = product.data?.store.id;
  const more = useProductSearch({ store_id: storeId, sort: "best_match" }, !!storeId);

  useEffect(() => {
    if (!product.data || colour) return;
    const usual = me.data?.profile?.usual_size;
    const withUsual = variants.find((v) => v.size === usual && v.available > 0);
    const firstAvailable = variants.find((v) => v.available > 0);
    const pick = withUsual ?? firstAvailable ?? variants[0];
    if (pick) {
      setColour(pick.colour);
      if (pick.available > 0) setSize(pick.size); // pre-select the usual size if in stock
    }
  }, [product.data, variants, me.data, colour]);

  if (product.isLoading) return <DetailSkeleton />;
  if (product.isError || !product.data) {
    return product.error &&
      "status" in product.error &&
      (product.error as { status: number }).status === 404 ? (
      <EmptyState
        title="This item isn’t available"
        text="It may have sold out or been removed by the store."
        action={
          <Link className="k-btn" to="/search">
            Keep browsing
          </Link>
        }
      />
    ) : (
      <ErrorState onRetry={() => void product.refetch()} />
    );
  }
  const p = product.data;
  const sizesForColour = variants.filter((v) => v.colour === colour);
  const selected = variants.find((v) => v.colour === colour && v.size === size);
  const stockMessage = !p.in_stock
    ? { tone: "pink" as const, text: "Sold out" }
    : selected && selected.available <= 2
      ? { tone: "amber" as const, text: `Only ${selected.available} left` }
      : null;
  const saved = fav.isSaved("product", p.id);
  // The store line already shows distance and the "Reliable store" badge.
  const moreItems = (more.data?.pages.flatMap((pg) => pg.items) ?? [])
    .filter((m) => m.id !== p.id)
    .slice(0, 10);
  const reasons = cardReasons(p.reasons).filter((r) => r !== "Reliable store");
  const arrives = p.arrives ?? "";
  const delivery = arrives.startsWith("today ")
    ? { title: "Arrives today", text: `By ${arrives.slice(6)}.` }
    : arrives.startsWith("later today")
      ? {
          title: "Delivery",
          text: `Estimated later today, around ${arrives.slice(12)}. The store hasn’t confirmed this time yet.`,
        }
      : arrives
        ? { title: "Delivery", text: `Arrives ${arrives}.` }
        : p.arrives_by
          ? { title: "Delivery", text: `By ${formatTime(p.arrives_by)}.` }
          : { title: "Delivery", text: "Same-day where the store is open." };

  return (
    <>
      <div className="k-row k-between">
        <IconButton icon="back" label="Back" onClick={() => navigate(-1)} />
        <IconButton
          icon="heart"
          label={saved ? "Remove from saved" : "Save"}
          filled={saved}
          style={saved ? { color: "var(--pink)" } : undefined}
          onClick={() => (status === "authenticated" ? fav.toggle("product", p.id) : navigate("/profile"))}
        />
      </div>
      <div className="k-pdp">
        <div className="k-gallery" aria-label="Photos">
          {(p.images ?? []).map((img) => (
            <img key={img.id} src={img.url} alt={img.alt_text ?? p.name} />
          ))}
        </div>
        <div className="k-pdp-info">
          <div className="k-stack" style={{ gap: 6 }}>
            <Link
              to={`/s/${p.store.id}`}
              className="k-row k-small"
              style={{ color: "var(--muted)", textDecoration: "none" }}
            >
              {p.store.name}
              {p.reliability_score != null && p.reliability_score >= 85 ? (
                <Tag tone="blue">Reliable store</Tag>
              ) : null}
              {p.distance_km != null ? <span>· {formatKm(p.distance_km)}</span> : null}
            </Link>
            <h1 className="k-display">{p.name}</h1>
            <span className="k-price">{formatUGX(selected?.price ?? p.price)}</span>
          </div>
          {colours.length > 1 || colours[0] !== undefined ? (
            <div className="k-stack" style={{ gap: 8 }}>
              <span className="k-label">
                Colour: <span style={{ textTransform: "capitalize", fontWeight: 500 }}>{colour}</span>
              </span>
              <ColourSwatches
                colours={colours}
                value={colour}
                onChange={(c) => {
                  setColour(c);
                  setSize(null);
                }}
              />
            </div>
          ) : null}
          <div className="k-stack" style={{ gap: 8 }}>
            <span className="k-label">Size</span>
            <SizeSelector
              options={sizesForColour.map((v) => ({ size: v.size, available: v.available > 0 }))}
              value={size}
              onChange={setSize}
            />
            {stockMessage ? <Tag tone={stockMessage.tone}>{stockMessage.text}</Tag> : null}
          </div>
          <TryOnButton product={p} />
          {reasons.length ? (
            <span className="k-row" style={{ gap: 4, flexWrap: "wrap" }}>
              {reasons.map((r) => (
                <Tag key={r}>{r}</Tag>
              ))}
            </span>
          ) : null}
          <div className="k-card k-stack" style={{ gap: 2 }}>
            <span className="k-strong">{delivery.title}</span>
            <span className="k-small k-muted">{delivery.text}</span>
          </div>
          <div className="k-trust" aria-label="How Kleim delivers">
            <div>
              <Icon name="truck" size={20} />
              Boda delivery
              <span>same day when the store can</span>
            </div>
            <div>
              <Icon name="check" size={20} />
              Try at the door
              <span>pay for what fits</span>
            </div>
            <div>
              <Icon name="cash" size={20} />
              Cash or MoMo
              <span>pay your way</span>
            </div>
          </div>
          {p.description ? <p className="k-muted">{p.description}</p> : null}
          <div className="k-row" style={{ flexWrap: "wrap", gap: 6 }}>
            {(p.occasion_tags ?? []).map((t) => (
              <Link
                key={t}
                to={`/search?occasion=${t}`}
                className="k-tag k-blue"
                style={{ textDecoration: "none" }}
              >
                {OCCASIONS.find((o) => o.key === t)?.label ?? t}
              </Link>
            ))}
            {(p.style_tags ?? []).map((t) => (
              <Tag key={t}>{styleLabel(t)}</Tag>
            ))}
          </div>
          <div className="k-sticky-bar">
            <AddToBag product={p} variant={selected} />
          </div>
        </div>
      </div>
      {moreItems.length > 0 ? (
        <Section title="You may also like">
          <ProductGrid items={moreItems} context="product_more" rail />
        </Section>
      ) : null}
    </>
  );
}

/** "african-print" → "African print", matching the capitalised occasion tags. */
function styleLabel(tag: string): string {
  const words = tag.replace(/[-_]+/g, " ").trim();
  return words.charAt(0).toUpperCase() + words.slice(1);
}
