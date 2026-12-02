import type { MouseEvent } from "react";
import { useState } from "react";
import { formatCountdown, formatKm, formatTime, formatUGX, swatchFor } from "@kleim/types";
import { useSecondsLeft } from "../hooks";
import { Icon } from "../icons";
import { Tag, type LinkLike } from "./basic";

export interface ProductCardData {
  id: string;
  name: string;
  price: number;
  image_url?: string | null;
  store?: { id?: string; name?: string } | null;
  distance_km?: number | null;
  in_stock?: boolean;
  arrives?: string | null;
  reasons?: string[];
}

/** "today 5:40 pm" → "Arrives today by 5:40 pm"; "later today 9:50 am" → "Arrives later today". */
export function arrivalText(arrives: string): string {
  if (arrives.startsWith("today ")) return `Arrives today by ${arrives.slice(6)}`;
  if (arrives.startsWith("later today")) return "Arrives later today";
  return `Arrives ${arrives}`;
}

/** Ranking reasons worth showing: distance is already on the store line, so "2.4 km away" is dropped. */
export function cardReasons(reasons: string[] | null | undefined): string[] {
  return (reasons ?? []).filter((r) => !/km away$/i.test(r));
}

/**
 * Image, name, store and distance, price, and at most one reason (Style Guide §5). The arrival badge
 * appears only for a confirmed "today" promise or a sold-out item, so it marks what is different.
 */
export function ProductCard({
  product,
  href,
  link: LinkComp,
  layout = "grid",
  saved,
  onToggleSave,
}: {
  product: ProductCardData;
  href: string;
  link: LinkLike;
  layout?: "rail" | "grid" | "row";
  saved?: boolean;
  onToggleSave?: () => void;
}) {
  const soldOut = product.in_stock === false;
  const cls = [
    "k-pcard",
    layout === "rail" ? "k-rail" : "",
    layout === "row" ? "k-row-card" : "",
    soldOut ? "k-soldout" : "",
  ]
    .filter(Boolean)
    .join(" ");
  const arrivesToday = product.arrives?.startsWith("today ");
  const reason = cardReasons(product.reasons)[0];
  const [loaded, setLoaded] = useState(false);
  return (
    <div style={{ position: "relative" }} className={layout === "rail" ? "k-rail" : undefined}>
      <LinkComp to={href} className={cls}>
        <div className={`k-pimg ${product.image_url && !loaded ? "k-loading" : ""}`}>
          {product.image_url ? (
            <img
              src={product.image_url}
              alt={product.name}
              loading="lazy"
              decoding="async"
              className={loaded ? "k-loaded" : undefined}
              onLoad={() => setLoaded(true)}
              onError={() => setLoaded(true)}
            />
          ) : null}
          {soldOut ? (
            <span className="k-when">
              <Tag>Sold out</Tag>
            </span>
          ) : arrivesToday && product.arrives ? (
            <span className="k-when">
              <Tag tone="green">{arrivalText(product.arrives)}</Tag>
            </span>
          ) : null}
        </div>
        <div style={{ minWidth: 0, display: "flex", flexDirection: "column", gap: 3 }}>
          <span className="k-pname">{product.name}</span>
          <span className="k-small k-muted k-pstore">
            <span className="k-pstore-name">{product.store?.name}</span>
            {product.distance_km != null ? (
              <span className="k-pstore-km">· {formatKm(product.distance_km)}</span>
            ) : null}
          </span>
          <span className="k-money k-small">{formatUGX(product.price)}</span>
          {reason ? (
            <span style={{ display: "flex" }}>
              <Tag>{reason}</Tag>
            </span>
          ) : null}
        </div>
      </LinkComp>
      {onToggleSave ? (
        <button
          type="button"
          className="k-icon-btn k-save-btn"
          style={{
            position: "absolute",
            right: 8,
            top: 8,
            width: 36,
            height: 36,
            color: saved ? "var(--pink)" : "var(--ink)",
          }}
          aria-label={saved ? `Remove ${product.name} from saved` : `Save ${product.name}`}
          aria-pressed={!!saved}
          onClick={(e: MouseEvent) => {
            e.preventDefault();
            onToggleSave();
          }}
        >
          <Icon name="heart" size={18} filled={saved} />
        </button>
      ) : null}
    </div>
  );
}

export function ProductCardSkeleton() {
  return (
    <div className="k-pcard" aria-hidden="true">
      <div className="k-pimg k-skeleton" />
      <div className="k-skeleton" style={{ height: 14, width: "80%" }} />
      <div className="k-skeleton" style={{ height: 12, width: "50%" }} />
    </div>
  );
}

export interface SizeOption {
  size: string;
  available: boolean;
}

/** Sold-out sizes stay visible but disabled (M3 business rule). */
export function SizeSelector({
  options,
  value,
  onChange,
}: {
  options: SizeOption[];
  value: string | null;
  onChange: (size: string) => void;
}) {
  return (
    <div className="k-sizes" role="group" aria-label="Size">
      {options.map((o) => (
        <button
          key={o.size}
          type="button"
          className="k-size"
          aria-pressed={value === o.size}
          disabled={!o.available}
          aria-label={o.available ? `Size ${o.size}` : `Size ${o.size}, sold out`}
          onClick={() => onChange(o.size)}
        >
          {o.size}
        </button>
      ))}
    </div>
  );
}

export function ColourSwatches({
  colours,
  value,
  onChange,
}: {
  colours: string[];
  value: string | null;
  onChange: (c: string) => void;
}) {
  return (
    <div className="k-swatches" role="group" aria-label="Colour">
      {colours.map((c) => (
        <button
          key={c}
          type="button"
          className="k-swatch"
          aria-pressed={value === c}
          aria-label={c}
          title={c}
          style={{ background: swatchFor(c) }}
          onClick={() => onChange(c)}
        />
      ))}
    </div>
  );
}

export interface TimelineItem {
  label: string;
  at?: string | null;
  state: "done" | "now" | "todo" | "bad";
  note?: string | null;
}

/** Vertical timeline: done (green), now (pink ring), to do (grey), failed (Pink 700). */
export function StatusTimeline({ items }: { items: TimelineItem[] }) {
  return (
    <ol className="k-timeline">
      {items.map((it, i) => (
        <li key={`${it.label}-${i}`} className={it.state === "done" ? "" : `k-${it.state}`}>
          <span className="k-rail" aria-hidden="true">
            <span className="k-pt" />
            <span className="k-ln" />
          </span>
          <span style={{ paddingBottom: 10, flex: 1 }}>
            <span className="k-row k-between">
              <span className={`k-tl-label ${it.state === "todo" ? "k-muted" : "k-strong"}`}>{it.label}</span>
              {it.at ? <span className="k-small k-muted">{formatTime(it.at)}</span> : null}
            </span>
            {it.note ? <span className="k-small k-muted">{it.note}</span> : null}
          </span>
        </li>
      ))}
    </ol>
  );
}

export function CodeBox({ label, code, hint }: { label: string; code: string; hint?: string }) {
  return (
    <div className="k-codebox">
      <span>
        <span className="k-small" style={{ display: "block", fontWeight: 700 }}>
          {label}
        </span>
        {hint ? (
          <span className="k-caption" style={{ opacity: 0.9 }}>
            {hint}
          </span>
        ) : null}
      </span>
      <span className="k-code" aria-label={`Code ${code.split("").join(" ")}`}>
        {code}
      </span>
    </div>
  );
}

/** Inline countdown in Pink 700; bold under 60 s. */
export function Countdown({
  deadline,
  prefix,
  expiredText = "Time is up",
}: {
  deadline: string;
  prefix?: string;
  expiredText?: string;
}) {
  const left = useSecondsLeft(deadline);
  return (
    <span className={`k-countdown ${left < 60 ? "k-hurry" : ""}`} aria-live="polite" role="timer">
      {left === 0 ? expiredText : `${prefix ? `${prefix} ` : ""}${formatCountdown(left)}`}
    </span>
  );
}

export function CountdownRing({ deadline, totalSeconds }: { deadline: string; totalSeconds: number }) {
  const left = useSecondsLeft(deadline);
  const r = 28;
  const c = 2 * Math.PI * r;
  const frac = Math.max(0, Math.min(1, left / totalSeconds));
  return (
    <div className="k-ring" role="timer" aria-label={`${left} seconds left`}>
      <svg width="64" height="64" viewBox="0 0 64 64" aria-hidden="true">
        <circle cx="32" cy="32" r={r} fill="none" stroke="var(--line)" strokeWidth="5" />
        <circle
          cx="32"
          cy="32"
          r={r}
          fill="none"
          stroke="var(--pink)"
          strokeWidth="5"
          strokeDasharray={c}
          strokeDashoffset={c * (1 - frac)}
          strokeLinecap="round"
        />
      </svg>
      <span>{left}</span>
    </div>
  );
}
