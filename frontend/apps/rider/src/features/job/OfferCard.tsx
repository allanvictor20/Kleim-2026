import { formatKm, formatUGX } from "@kleim/types";
import { Button, Card, CountdownRing, Tag } from "@kleim/ui";
import type { Job } from "../../lib/api";
import { useJobAction } from "../../lib/api";

/** Offer card: earnings in display type, countdown ring, pickup → drop-off, cash panel (Style Guide §6.3). */
export function OfferCard({ offer }: { offer: Job }) {
  const action = useJobAction(offer.id);
  return (
    <Card urgent>
      <div className="k-stack">
        <div className="k-row k-between" style={{ alignItems: "flex-start" }}>
          <div>
            <span className="k-small k-muted">New delivery · you earn</span>
            <div className="k-display">{formatUGX(offer.earning)}</div>
            <span className="k-small k-muted">
              {formatKm(offer.distance_km)} trip · {offer.items.length} item
              {offer.items.length === 1 ? "" : "s"}
              {offer.try_at_door ? " · try at the door" : ""}
            </span>
          </div>
          {offer.offer_expires_at ? (
            <CountdownRing deadline={offer.offer_expires_at} totalSeconds={45} />
          ) : null}
        </div>
        <ol className="k-timeline">
          <li>
            <span className="k-rail" aria-hidden="true">
              <span className="k-pt" />
              <span className="k-ln" />
            </span>
            <span style={{ paddingBottom: 10 }}>
              <span className="k-strong">Pick up · {offer.pickup.name}</span>
              <span className="k-small k-muted" style={{ display: "block" }}>
                {offer.pickup.area}
              </span>
            </span>
          </li>
          <li className="k-now">
            <span className="k-rail" aria-hidden="true">
              <span className="k-pt" />
            </span>
            <span>
              <span className="k-strong">Drop off · {offer.dropoff.area}</span>
              {offer.dropoff.landmark ? (
                <span className="k-small k-muted" style={{ display: "block" }}>
                  {offer.dropoff.landmark}
                </span>
              ) : null}
            </span>
          </li>
        </ol>
        {offer.cod_amount ? (
          <div
            className="k-card"
            style={{ background: "var(--amber-soft)", borderColor: "var(--amber-soft)" }}
          >
            <span className="k-strong" style={{ color: "var(--amber)" }}>
              Cash to collect: {formatUGX(offer.cod_amount)}
            </span>
          </div>
        ) : (
          <Tag tone="green">Already paid by mobile money</Tag>
        )}
        <div className="k-row">
          <Button
            variant="outline"
            big
            full
            loading={action.isPending && action.variables?.kind === "decline"}
            onClick={() => action.mutate({ kind: "decline" })}
          >
            Decline
          </Button>
          <Button
            big
            full
            loading={action.isPending && action.variables?.kind === "accept"}
            onClick={() => action.mutate({ kind: "accept" })}
          >
            Accept
          </Button>
        </div>
      </div>
    </Card>
  );
}
