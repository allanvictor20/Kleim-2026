import { ApiError } from "@kleim/api-client";
import { Button, ChipRow, Chip, TextArea, TextInput, useToast } from "@kleim/ui";
import { PinPicker, type LatLng } from "@kleim/ui/map";
import { useState } from "react";
import { useSaveAddress, type Address } from "./api";

const LABELS = ["Home", "Hostel", "Work"];

/** Address picker: map pin, area, landmark, notes, contact phone, label (SDD §20, ADDR-01). */
export function AddressForm({ address, onDone }: { address?: Address; onDone: () => void }) {
  const [label, setLabel] = useState(address?.label ?? "Home");
  const [pin, setPin] = useState<LatLng | null>(address?.location ?? null);
  const [area, setArea] = useState(address?.area ?? "");
  const [landmark, setLandmark] = useState(address?.landmark ?? "");
  const [notes, setNotes] = useState(address?.notes ?? "");
  const [phone, setPhone] = useState(address?.contact_phone ?? "");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const save = useSaveAddress(address?.id);
  const toast = useToast();

  const submit = async () => {
    const e: Record<string, string> = {};
    if (!pin) e.location = "Drop a pin where the rider should come.";
    if (area.trim().length < 2) e.area = "Add the area, for example Kikoni.";
    if (!/^\+?[0-9 ]{9,16}$/.test(phone.trim())) e.contact_phone = "Add a phone number the rider can call.";
    setErrors(e);
    if (Object.keys(e).length || !pin) return;
    try {
      await save.mutateAsync({
        label,
        location: pin,
        area: area.trim(),
        landmark: landmark.trim() || undefined,
        notes: notes.trim() || undefined,
        contact_phone: phone.trim(),
      });
      toast("Address saved");
      onDone();
    } catch (err) {
      if (err instanceof ApiError) {
        const fe = err.fieldErrors();
        setErrors(Object.keys(fe).length ? fe : { form: err.message });
      }
    }
  };

  return (
    <form
      className="k-stack-lg"
      onSubmit={(ev) => {
        ev.preventDefault();
        void submit();
      }}
    >
      <div className="k-stack">
        <span className="k-label">Where should the rider come?</span>
        <PinPicker value={pin} onChange={setPin} />
        {errors.location || errors["location.lat"] ? (
          <span className="k-error-text">{errors.location ?? "Pins must be inside Uganda."}</span>
        ) : null}
      </div>
      <ChipRow label="Label">
        {LABELS.map((l) => (
          <Chip key={l} selected={label === l} onClick={() => setLabel(l)}>
            {l}
          </Chip>
        ))}
      </ChipRow>
      <TextInput
        label="Area"
        placeholder="Kikoni"
        value={area}
        onChange={(e) => setArea(e.target.value)}
        error={errors.area}
      />
      <TextInput
        label="Landmark"
        placeholder="Blue gate opposite the chapati stand"
        value={landmark}
        onChange={(e) => setLandmark(e.target.value)}
      />
      <TextArea label="Notes for the rider" value={notes} onChange={(e) => setNotes(e.target.value)} />
      <TextInput
        label="Contact phone"
        type="tel"
        inputMode="tel"
        placeholder="+256 772 123456"
        value={phone}
        onChange={(e) => setPhone(e.target.value)}
        error={errors.contact_phone}
        hint="The rider calls this number if they can’t find you."
      />
      {errors.form ? <p className="k-error-text">{errors.form}</p> : null}
      <Button type="submit" full loading={save.isPending}>
        Save address
      </Button>
    </form>
  );
}
