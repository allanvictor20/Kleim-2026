import { ApiError, api, call } from "@kleim/api-client";
import { Button, Card, OptionRow, Stepper, TextArea, TextInput, Toggle, useToast } from "@kleim/ui";
import { PinPicker, type LatLng } from "@kleim/ui/map";
import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import type { SellerStore } from "../../lib/api";

const DAYS = [
  ["mon", "Monday"],
  ["tue", "Tuesday"],
  ["wed", "Wednesday"],
  ["thu", "Thursday"],
  ["fri", "Friday"],
  ["sat", "Saturday"],
  ["sun", "Sunday"],
] as const;

type Hours = Record<string, { open: string; close: string } | null>;

const DEFAULT_HOURS: Hours = {
  mon: { open: "09:00", close: "20:00" },
  tue: { open: "09:00", close: "20:00" },
  wed: { open: "09:00", close: "20:00" },
  thu: { open: "09:00", close: "20:00" },
  fri: { open: "09:00", close: "20:00" },
  sat: { open: "09:00", close: "20:00" },
  sun: null,
};

const STEPS = ["Details", "Location", "Hours", "Payout"];

/** Store setup wizard: details, location pin, hours, payout number (SEL-01, SDD §19). */
export function StoreForm({ store, onDone }: { store?: SellerStore; onDone: () => void }) {
  const [step, setStep] = useState(0);
  const [name, setName] = useState(store?.name ?? "");
  const [description, setDescription] = useState(store?.description ?? "");
  const [addressText, setAddressText] = useState(store?.address_text ?? "");
  const [pin, setPin] = useState<LatLng | null>(store?.location ?? null);
  const [hours, setHours] = useState<Hours>((store?.opening_hours as Hours) ?? DEFAULT_HOURS);
  const [prep, setPrep] = useState(store?.prep_minutes ?? 15);
  const [radius, setRadius] = useState(store?.service_radius_km ?? 8);
  const [payoutMethod, setPayoutMethod] = useState<"mtn" | "airtel" | "bank">(
    (store?.payout_method as "mtn" | "airtel" | "bank") ?? "mtn",
  );
  const [payoutAccount, setPayoutAccount] = useState(store?.payout_account ?? "");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const qc = useQueryClient();
  const toast = useToast();

  const canNext = [name.trim().length >= 2, !!pin, true, payoutAccount.trim().length >= 6][step];

  const save = async () => {
    if (!pin) return;
    setBusy(true);
    setError(null);
    const body = {
      name: name.trim(),
      description: description.trim() || undefined,
      address_text: addressText.trim() || undefined,
      location: pin,
      opening_hours: hours,
      prep_minutes: prep,
      service_radius_km: radius,
      payout_method: payoutMethod,
      payout_account: payoutAccount.trim(),
    };
    try {
      if (store) {
        await call(
          api.PATCH("/seller/stores/{store_id}", { params: { path: { store_id: store.id } }, body }),
        );
        toast("Store updated");
      } else {
        await call(api.POST("/seller/stores", { body }));
        toast("Store created. We’ll review it shortly.");
      }
      await qc.invalidateQueries({ queryKey: ["my-stores"] });
      onDone();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Couldn’t save. Try again.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="k-stack-lg" style={{ maxWidth: 640 }}>
      <ol
        className="k-row"
        aria-label="Steps"
        style={{ listStyle: "none", padding: 0, margin: 0, flexWrap: "wrap" }}
      >
        {STEPS.map((s, i) => (
          <li key={s}>
            <button
              type="button"
              className="k-chip"
              aria-pressed={i === step}
              aria-current={i === step ? "step" : undefined}
              onClick={() => setStep(i)}
            >
              {i + 1}. {s}
            </button>
          </li>
        ))}
      </ol>

      {step === 0 ? (
        <div className="k-stack">
          <TextInput
            label="Store name"
            value={name}
            onChange={(e) => setName(e.target.value)}
            maxLength={80}
          />
          <TextArea
            label="What you sell"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            maxLength={600}
          />
        </div>
      ) : null}

      {step === 1 ? (
        <div className="k-stack">
          <span className="k-label">Drop a pin on your shop</span>
          <PinPicker value={pin} onChange={setPin} height={300} />
          <TextInput
            label="Address riders can read"
            placeholder="Shop 14, Mabirizi Complex, Kampala Road"
            value={addressText}
            onChange={(e) => setAddressText(e.target.value)}
          />
          <div className="k-row k-between">
            <span>
              <span className="k-strong" style={{ display: "block" }}>
                Delivery radius
              </span>
              <span className="k-small k-muted">Customers further than this can’t order.</span>
            </span>
            <Stepper label="radius in km" value={radius} min={1} max={30} onChange={setRadius} />
          </div>
        </div>
      ) : null}

      {step === 2 ? (
        <div className="k-stack">
          {DAYS.map(([key, label]) => {
            const day = hours[key];
            return (
              <Card key={key}>
                <div className="k-row k-between">
                  <span className="k-strong">{label}</span>
                  <span className="k-row">
                    <span className="k-small k-muted">{day ? "Open" : "Closed"}</span>
                    <Toggle
                      label={`${label} open`}
                      checked={!!day}
                      onChange={(on) =>
                        setHours({ ...hours, [key]: on ? { open: "09:00", close: "20:00" } : null })
                      }
                    />
                  </span>
                </div>
                {day ? (
                  <div className="k-row" style={{ marginTop: 10 }}>
                    <TextInput
                      label="Opens"
                      type="time"
                      value={day.open}
                      onChange={(e) => setHours({ ...hours, [key]: { ...day, open: e.target.value } })}
                    />
                    <TextInput
                      label="Closes"
                      type="time"
                      value={day.close}
                      onChange={(e) => setHours({ ...hours, [key]: { ...day, close: e.target.value } })}
                    />
                  </div>
                ) : null}
              </Card>
            );
          })}
          <div className="k-row k-between">
            <span>
              <span className="k-strong" style={{ display: "block" }}>
                Packing time
              </span>
              <span className="k-small k-muted">Minutes to get an order ready.</span>
            </span>
            <Stepper label="packing minutes" value={prep} min={5} max={120} onChange={setPrep} />
          </div>
        </div>
      ) : null}

      {step === 3 ? (
        <div className="k-stack">
          {(["mtn", "airtel", "bank"] as const).map((m) => (
            <OptionRow
              key={m}
              name="payout"
              checked={payoutMethod === m}
              onChange={() => setPayoutMethod(m)}
              title={{ mtn: "MTN MoMo", airtel: "Airtel Money", bank: "Bank account" }[m]}
            />
          ))}
          <TextInput
            label={payoutMethod === "bank" ? "Account number" : "Mobile money number"}
            value={payoutAccount}
            onChange={(e) => setPayoutAccount(e.target.value)}
            hint="Payouts are sent here every week after the holding period."
          />
        </div>
      ) : null}

      {error ? <p className="k-error-text">{error}</p> : null}
      <div className="k-row">
        {step > 0 ? (
          <Button variant="outline" onClick={() => setStep(step - 1)}>
            Back
          </Button>
        ) : null}
        {step < STEPS.length - 1 ? (
          <Button disabled={!canNext} onClick={() => setStep(step + 1)}>
            Next
          </Button>
        ) : (
          <Button loading={busy} disabled={!canNext || !pin} onClick={() => void save()}>
            {store ? "Save store" : "Create store"}
          </Button>
        )}
      </div>
    </div>
  );
}
