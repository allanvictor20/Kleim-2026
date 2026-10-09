import { formatUGX } from "@kleim/types";
import { Card, EmptyState, ErrorState, SkeletonList, Toggle, useToast } from "@kleim/ui";
import { JobView } from "../features/job/JobView";
import { OfferCard } from "../features/job/OfferCard";
import { useAvailability, useDeliveries, useRiderProfile } from "../lib/api";
import { currentPosition, useRiderSocket } from "../lib/socket";

/** One job at a time (Style Guide §6.3): offline, waiting, offer or the current job. */
export function JobScreen() {
  const profile = useRiderProfile();
  const online = profile.data?.online ?? false;
  const deliveries = useDeliveries(online || !!profile.data);
  const availability = useAvailability();
  const toast = useToast();
  useRiderSocket(online);

  if (profile.isLoading) return <SkeletonList rows={3} />;
  if (profile.isError) return <ErrorState onRetry={() => void profile.refetch()} />;

  const toggle = async (on: boolean) => {
    const location = on ? await currentPosition() : undefined;
    if (on && !location) toast("Turn on location so we can offer you nearby jobs.");
    availability.mutate({ online: on, location });
  };

  const current = deliveries.data?.current;
  const offer = deliveries.data?.offer;
  const lastDone = deliveries.data?.recent?.[0];

  return (
    <>
      <div className="k-row k-between">
        <div>
          <h1 className="k-display" style={{ fontSize: 22 }}>
            {current ? "On a job" : online ? "Waiting for deliveries" : "You’re offline"}
          </h1>
          <span className="k-small k-muted">
            {online ? "Keep the app open while you ride." : "Go online to receive delivery offers."}
          </span>
        </div>
        <Toggle
          label="Online"
          checked={online}
          onChange={(v) => void toggle(v)}
          disabled={availability.isPending}
        />
      </div>
      {current ? (
        <JobView job={current} />
      ) : offer ? (
        <OfferCard offer={offer} />
      ) : online ? (
        <EmptyState
          title="No offers right now"
          text="Offers appear here with a 45-second countdown. Stay near the shops in your zone."
        />
      ) : (
        <EmptyState title="You’re offline" text="Switch on to start receiving delivery offers." />
      )}
      {!current && lastDone && ["DELIVERED", "RETURNED_TO_SELLER"].includes(lastDone.status) ? (
        <Card>
          <span className="k-small k-muted">Last delivery · #{lastDone.order_code}</span>
          <div className="k-strong">
            Earned {formatUGX(lastDone.earning)}
            {lastDone.cash_collected ? ` · collected ${formatUGX(lastDone.cash_collected)} cash` : ""}
          </div>
        </Card>
      ) : null}
    </>
  );
}
