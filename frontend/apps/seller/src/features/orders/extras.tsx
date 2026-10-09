import { DELIVERY_STATUS_LABEL, type DeliveryStatus } from "@kleim/types";
import { CodeBox, Icon, Tag } from "@kleim/ui";
import type { Order } from "./api";

/** Rider status, pickup code once the rider is at the store, return code for returns (M7). */
export function OrderCardExtras({ order }: { order: Order }) {
  const d = order.delivery;
  if (!d) return null;
  return (
    <div className="k-stack" style={{ gap: 8, marginTop: 8 }}>
      <div className="k-row k-between">
        <Tag tone="blue">{DELIVERY_STATUS_LABEL[d.status as DeliveryStatus] ?? d.status}</Tag>
        {d.rider ? (
          <span className="k-row k-small">
            {d.rider.name}
            {d.rider.plate ? ` · ${d.rider.plate}` : ""}
            {d.rider.phone ? (
              <a className="k-icon-btn" href={`tel:${d.rider.phone}`} aria-label="Call the rider">
                <Icon name="phone" size={18} />
              </a>
            ) : null}
          </span>
        ) : null}
      </div>
      {d.pickup_code ? (
        <CodeBox label="Pickup code" code={d.pickup_code} hint="Read this to the rider before handing over" />
      ) : null}
      {d.return_code ? (
        <CodeBox label="Return code" code={d.return_code} hint="Give this once the returned items are back" />
      ) : null}
    </div>
  );
}
