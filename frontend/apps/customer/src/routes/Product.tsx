import { useAuthStore, useMe } from "@kleim/api-client";
import { OCCASIONS, formatKm, formatTime, formatUGX } from "@kleim/types";
import {
  ColourSwatches,
  EmptyState,
  ErrorState,
  IconButton,
  SizeSelector,
  SkeletonList,
  Tag,
} from "@kleim/ui";
import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useProduct, useToggleFavorite } from "../features/catalog/api";
import { AddToBag } from "../features/cart/AddToBag";

/** Gallery, store badge, price, delivery, colour, size, stock message, tags, sticky add-to-bag (Style Guide §6.1). */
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

  if (product.isLoading) return <SkeletonList rows={4} height={120} />;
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
            <h1 className="k-display" style={{ fontSize: 24 }}>
              {p.name}
            </h1>
            <span className="k-money" style={{ fontSize: 19 }}>
              {formatUGX(selected?.price ?? p.price)}
            </span>
            {(p.reasons ?? []).length ? (
              <span className="k-row" style={{ gap: 4, flexWrap: "wrap" }}>
                {(p.reasons ?? []).map((r) => (
                  <Tag key={r}>{r}</Tag>
                ))}
              </span>
            ) : null}
          </div>
          <div className="k-card k-row" style={{ gap: 10 }}>
            <span className="k-strong">{p.arrives?.startsWith("today") ? "Arrives today" : "Delivery"}</span>
            <span className="k-small k-muted">
              {p.arrives_by
                ? `by ${formatTime(p.arrives_by)}`
                : p.arrives
                  ? p.arrives
                  : "Same-day where the store is open"}
              {" · Try it at the door"}
            </span>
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
              <Tag key={t}>{t.replace("-", " ")}</Tag>
            ))}
          </div>
          <div className="k-sticky-bar">
            <AddToBag product={p} variant={selected} />
          </div>
        </div>
      </div>
    </>
  );
}
