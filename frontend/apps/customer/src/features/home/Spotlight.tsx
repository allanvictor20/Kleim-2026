import { formatKm, formatUGX } from "@kleim/types";
import { cardReasons } from "@kleim/ui";
import { Link } from "react-router-dom";
import { logClick, type ProductSummary } from "../catalog/api";

/** A featured piece shown large like a lookbook page; Home shows the top picks in a carousel. */
export function Spotlight({ item, position = 0 }: { item: ProductSummary; position?: number }) {
  const reason = cardReasons(item.reasons)[0];
  return (
    <Link
      to={`/p/${item.id}`}
      className="k-spotlight"
      onClickCapture={() => logClick(item.id, position, "home_spotlight")}
    >
      {item.image_url ? <img src={item.image_url} alt={item.name} /> : <span className="k-skeleton" />}
      <div className="k-spotlight-copy">
        <span className="k-eyebrow-gold">Picked for you{reason ? ` · ${reason}` : ""}</span>
        <h2>{item.name}</h2>
        <span className="k-small k-muted">
          {item.store?.name}
          {item.distance_km != null ? ` · ${formatKm(item.distance_km)}` : ""}
        </span>
        <span className="k-price">{formatUGX(item.price)}</span>
        <span className="k-btn k-sm">View the piece</span>
      </div>
    </Link>
  );
}
