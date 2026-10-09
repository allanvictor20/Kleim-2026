import { formatTime } from "@kleim/types";
import { Card, CodeBox, Icon } from "@kleim/ui";
import { RouteMap, type MapPoint } from "@kleim/ui/map";
import type { Order } from "./api";

/** Tracking (SDD §20): map with the rider after pickup, rider card with call, drop-off code. */
export function LivePanel({ order }: { order: Order }) {
  const d = order.delivery;
  const address = order.address;
  const points: MapPoint[] = [];
  if (address?.lat != null && address.lng != null)
    points.push({ lat: address.lat, lng: address.lng, kind: "home" });
  if (d?.rider?.lat != null && d.rider.lng != null) {
    points.push({ lat: d.rider.lat, lng: d.rider.lng, kind: "rider", label: d.rider.name });
  }
  const showMap = order.status === "IN_TRANSIT" && points.length > 0;

  return (
    <>
      {showMap ? <RouteMap points={points} height={220} /> : null}
      {d?.dropoff_code ? (
        <CodeBox
          label="Drop-off code"
          code={d.dropoff_code}
          hint="Give this to the rider when your order arrives"
        />
      ) : null}
      {d?.rider ? (
        <Card>
          <div className="k-row k-between">
            <div>
              <div className="k-strong">{d.rider.name}</div>
              <div className="k-small k-muted">
                {[d.rider.vehicle === "boda" ? "Boda" : d.rider.vehicle, d.rider.plate]
                  .filter(Boolean)
                  .join(" · ")}
                {d.rider.location_at ? ` · seen ${formatTime(d.rider.location_at)}` : ""}
              </div>
            </div>
            {d.rider.phone ? (
              <a className="k-icon-btn" href={`tel:${d.rider.phone}`} aria-label="Call the rider">
                <Icon name="phone" />
              </a>
            ) : null}
          </div>
        </Card>
      ) : null}
    </>
  );
}
