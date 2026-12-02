import { api, call } from "@kleim/api-client";
import { formatUGX } from "@kleim/types";
import { Card, EmptyState, ErrorState, Money, SkeletonList, Toggle, useToast } from "@kleim/ui";
import { useQuery } from "@tanstack/react-query";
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
  const earnings = useQuery({
    queryKey: ["rider-earnings"],
    queryFn: () => call(api.GET("/rider/earnings")),
    enabled: !!profile.data && !online,
  });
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

  if (!online && !current) {
    return (
      <>
        <div className="k-go-online-wrap">
          <h1 className="k-display" style={{ fontSize: 22 }}>
            You’re offline
          </h1>
          <button
            type="button"
            className="k-go-online"
            disabled={availability.isPending}
            onClick={() => void toggle(true)}
          >
            {availability.isPending ? "Going online…" : "Go online"}
          </button>
          <span className="k-small k-muted">
            Tap to start receiving delivery offers. Keep the app open while you ride.
          </span>
        </div>
        {earnings.data ? (
          <Card>
            <div className="k-row k-between">
              <span className="k-small k-muted">Earned today</span>
              <Money amount={earnings.data.today} />
            </div>
            <div className="k-row k-between">
              <span className="k-small k-muted">This week</span>
              <Money amount={earnings.data.week} />
            </div>
          </Card>
        ) : null}
        <LastDelivery job={lastDone} />
      </>
    );
  }

  return (
    <>
      <div className="k-row k-between">
        <div>
          <h1 className="k-display" style={{ fontSize: 22 }}>
            {current ? "On a job" : online ? "Waiting for deliveries" : "You’re offline"}
          </h1>
          <span className="k-small k-muted">
            {current ? "Follow the steps below." : "Keep the app open while you ride."}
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
      ) : (
        <EmptyState
          title="No offers right now"
          text="Offers appear here with a 45-second countdown. Stay near the shops in your zone."
        />
      )}
      {!current ? <LastDelivery job={lastDone} /> : null}
    </>
  );
}

type RecentJob = NonNullable<NonNullable<ReturnType<typeof useDeliveries>["data"]>["recent"]>[number];

function LastDelivery({ job }: { job: RecentJob | undefined }) {
  if (!job || !["DELIVERED", "RETURNED_TO_SELLER"].includes(job.status)) return null;
  return (
    <Card>
      <span className="k-small k-muted">Last delivery · #{job.order_code}</span>
      <div className="k-strong">
        Earned {formatUGX(job.earning)}
        {job.cash_collected ? ` · collected ${formatUGX(job.cash_collected)} cash` : ""}
      </div>
    </Card>
  );
}
