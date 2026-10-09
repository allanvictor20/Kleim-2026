import { ApiError } from "@kleim/api-client";
import { formatUGX } from "@kleim/types";
import {
  BottomSheet,
  Button,
  Card,
  CodeInput,
  Countdown,
  Icon,
  OptionRow,
  Select,
  Stepper,
  Tag,
  TextInput,
} from "@kleim/ui";
import { RouteMap } from "@kleim/ui/map";
import { useState } from "react";
import { useJobAction, type Job } from "../../lib/api";

type Stop = Job["pickup"];

function StopCard({ label, stop, highlight }: { label: string; stop: Stop; highlight?: boolean }) {
  return (
    <Card urgent={highlight}>
      <div className="k-row k-between">
        <div style={{ minWidth: 0 }}>
          <span className="k-caption k-muted">{label}</span>
          <div className="k-strong">{stop.name}</div>
          <div className="k-small k-muted">{[stop.area, stop.landmark].filter(Boolean).join(" · ")}</div>
          {stop.notes ? <div className="k-small">“{stop.notes}”</div> : null}
        </div>
        <div className="k-row">
          {stop.phone ? (
            <a className="k-icon-btn" href={`tel:${stop.phone}`} aria-label={`Call ${stop.name}`}>
              <Icon name="phone" />
            </a>
          ) : null}
          <a
            className="k-icon-btn"
            href={`https://www.google.com/maps/dir/?api=1&destination=${stop.location.lat},${stop.location.lng}`}
            target="_blank"
            rel="noreferrer"
            aria-label={`Directions to ${stop.name}`}
          >
            <Icon name="map" />
          </a>
        </div>
      </div>
    </Card>
  );
}

/** Code step: one large numeric field; the error says how to fix it (Style Guide §6.3). */
function CodeStep({
  label,
  hint,
  submit,
  busy,
}: {
  label: string;
  hint: string;
  submit: (code: string) => Promise<unknown>;
  busy: boolean;
}) {
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  return (
    <form
      className="k-stack"
      onSubmit={async (e) => {
        e.preventDefault();
        setError(null);
        try {
          await submit(code);
        } catch (err) {
          if (err instanceof ApiError) {
            const left = err.details.attempts_left as number | undefined;
            setError(left !== undefined ? `${err.message} ${left} tries left.` : err.message);
          }
          setCode("");
        }
      }}
    >
      <CodeInput label={label} digits={4} value={code} onChange={setCode} error={error} autoFocus />
      <span className="k-small k-muted">{hint}</span>
      <Button type="submit" big full loading={busy} disabled={code.length !== 4}>
        Confirm
      </Button>
    </form>
  );
}

const RETURN_REASONS = [
  { value: "too_small", label: "Too small" },
  { value: "too_big", label: "Too big" },
  { value: "not_as_pictured", label: "Not as pictured" },
  { value: "changed_mind", label: "Changed mind" },
  { value: "damaged", label: "Damaged" },
  { value: "other", label: "Other" },
];

/** Try-at-door: record kept and returned items, then the customer's code (ORD-05). */
function DoorStep({ job }: { job: Job }) {
  const action = useJobAction(job.id);
  const [returned, setReturned] = useState<Record<string, number>>({});
  const [reasons, setReasons] = useState<Record<string, string>>({});
  const returnedValue = job.items.reduce((sum, i) => sum + (returned[i.id] ?? 0) * i.unit_price, 0);
  const keptAll = returnedValue === 0;
  const tryOnEnds = job.arrived_dropoff_at
    ? new Date(new Date(job.arrived_dropoff_at).getTime() + (job.try_on_minutes ?? 10) * 60_000).toISOString()
    : null;

  return (
    <div className="k-stack-lg">
      {job.try_at_door ? (
        <Card>
          <div className="k-row k-between">
            <span className="k-strong">Try at the door</span>
            {tryOnEnds ? (
              <Countdown deadline={tryOnEnds} prefix="Wait" expiredText="Try-on time is up" />
            ) : null}
          </div>
          <span className="k-small k-muted">Mark anything the customer gives back.</span>
          <div className="k-stack" style={{ marginTop: 10 }}>
            {job.items.map((i) => (
              <div key={i.id} className="k-stack" style={{ gap: 6 }}>
                <div className="k-row k-between">
                  <span>
                    <span className="k-strong">{i.product_name}</span>
                    <span
                      className="k-small k-muted"
                      style={{ display: "block", textTransform: "capitalize" }}
                    >
                      {i.size} · {i.colour} · {formatUGX(i.unit_price)}
                    </span>
                  </span>
                  <Stepper
                    label={`returned ${i.product_name}`}
                    value={returned[i.id] ?? 0}
                    min={0}
                    max={i.quantity}
                    onChange={(v) => setReturned({ ...returned, [i.id]: v })}
                  />
                </div>
                {(returned[i.id] ?? 0) > 0 ? (
                  <Select
                    label="Why was it returned?"
                    options={RETURN_REASONS}
                    value={reasons[i.id] ?? "too_small"}
                    onChange={(e) => setReasons({ ...reasons, [i.id]: e.target.value })}
                  />
                ) : null}
              </div>
            ))}
          </div>
        </Card>
      ) : null}
      {job.cod_amount ? (
        <div className="k-card" style={{ background: "var(--amber-soft)", borderColor: "var(--amber-soft)" }}>
          <span className="k-strong" style={{ color: "var(--amber)" }}>
            {keptAll
              ? `Collect ${formatUGX(job.cod_amount)} in cash`
              : `Collect about ${formatUGX(Math.max(0, job.cod_amount - returnedValue))}; the app confirms the exact amount`}
          </span>
        </div>
      ) : (
        <Tag tone="green">Paid by mobile money. Collect no cash.</Tag>
      )}
      <CodeStep
        label="Customer’s drop-off code"
        hint="Ask the customer to read the 4-digit code from their Kleim app or SMS."
        busy={action.isPending}
        submit={(code) =>
          action.mutateAsync({
            kind: "complete",
            code,
            items: job.items
              .filter((i) => (returned[i.id] ?? 0) > 0)
              .map((i) => ({
                id: i.id,
                returned_quantity: returned[i.id] ?? 0,
                reason: (reasons[i.id] ?? "too_small") as "too_small",
              })),
          })
        }
      />
    </div>
  );
}

function FailSheet({ job, open, onClose }: { job: Job; open: boolean; onClose: () => void }) {
  const action = useJobAction(job.id);
  const [reason, setReason] = useState<"unreachable" | "refused" | "unsafe" | "other">("unreachable");
  const [note, setNote] = useState("");
  return (
    <BottomSheet open={open} onClose={onClose} title="Can’t complete this delivery?">
      <p className="k-small k-muted">
        Call the customer at least 3 times over 10 minutes before marking them unreachable.
      </p>
      {(
        [
          ["unreachable", "Customer unreachable"],
          ["refused", "Customer refused the order"],
          ["unsafe", "Location unsafe"],
          ["other", "Something else"],
        ] as const
      ).map(([value, label]) => (
        <OptionRow
          key={value}
          name="fail"
          checked={reason === value}
          onChange={() => setReason(value)}
          title={label}
        />
      ))}
      <TextInput label="Note for support (optional)" value={note} onChange={(e) => setNote(e.target.value)} />
      <Button
        variant="danger"
        full
        big
        loading={action.isPending}
        onClick={async () => {
          await action.mutateAsync({ kind: "fail", reason, note: note || undefined });
          onClose();
        }}
      >
        Mark delivery failed
      </Button>
    </BottomSheet>
  );
}

/** The current job; the title is always the next physical action (Style Guide §6.3). */
export function JobView({ job }: { job: Job }) {
  const action = useJobAction(job.id);
  const [failOpen, setFailOpen] = useState(false);
  const beforePickup = ["ACCEPTED", "AT_PICKUP"].includes(job.status);
  const returning = ["PARTIALLY_DELIVERED", "RETURNING"].includes(job.status);

  return (
    <div className="k-stack-lg">
      <div>
        <span className="k-small k-muted">Order #{job.order_code}</span>
        <h1 className="k-display">{job.title}</h1>
      </div>
      <RouteMap
        points={[
          { ...job.pickup.location, kind: "store", label: job.pickup.name },
          { ...job.dropoff.location, kind: "home", label: job.dropoff.name },
        ]}
        height={180}
      />
      <StopCard label="Pick up" stop={job.pickup} highlight={beforePickup || returning} />
      <StopCard label="Drop off" stop={job.dropoff} highlight={!beforePickup && !returning} />

      {job.status === "ACCEPTED" ? (
        <Button
          big
          full
          loading={action.isPending}
          onClick={() => action.mutate({ kind: "arrive", stage: "pickup" })}
        >
          I’m at the store
        </Button>
      ) : null}
      {job.status === "AT_PICKUP" ? (
        <CodeStep
          label="Store’s pickup code"
          hint="The store sees this code on their Kleim orders screen when you arrive."
          busy={action.isPending}
          submit={(code) => action.mutateAsync({ kind: "pickup", code })}
        />
      ) : null}
      {job.status === "EN_ROUTE" || job.status === "PICKED_UP" ? (
        <Button
          big
          full
          loading={action.isPending}
          onClick={() => action.mutate({ kind: "arrive", stage: "dropoff" })}
        >
          I’m at the customer
        </Button>
      ) : null}
      {job.status === "AT_DROPOFF" ? <DoorStep job={job} /> : null}
      {returning ? (
        <CodeStep
          label="Store’s return code"
          hint="Hand the returned items to the store; they read you the return code."
          busy={action.isPending}
          submit={(code) => action.mutateAsync({ kind: "return", code })}
        />
      ) : null}
      {job.status === "FAILED" ? (
        <Card>
          <span className="k-strong">Support is deciding the next step</span>
          <p className="k-small k-muted">
            Keep the items safe. We’ll send you back to the customer or to the store.
          </p>
        </Card>
      ) : null}
      {["PICKED_UP", "EN_ROUTE", "AT_DROPOFF"].includes(job.status) ? (
        <Button variant="text" onClick={() => setFailOpen(true)}>
          I can’t complete this delivery
        </Button>
      ) : null}
      <FailSheet job={job} open={failOpen} onClose={() => setFailOpen(false)} />
    </div>
  );
}
