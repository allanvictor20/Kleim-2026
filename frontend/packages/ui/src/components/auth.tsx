import { useState } from "react";
import { Brand, Button } from "./basic";
import { CodeInput, TextInput } from "./forms";

/** Normalise Ugandan numbers to E.164 (+256…). */
export function normalisePhone(raw: string): string | null {
  const digits = raw.replace(/[^\d+]/g, "");
  let n = digits;
  if (n.startsWith("+256")) n = n.slice(4);
  else if (n.startsWith("256")) n = n.slice(3);
  else if (n.startsWith("0")) n = n.slice(1);
  return /^7\d{8}$/.test(n) ? `+256${n}` : null;
}

/**
 * Phone entry then 6-digit SMS code (AUTH-01). The app supplies the two API calls so this
 * component stays independent of the API client.
 */
export function PhoneLogin({
  title,
  subtitle,
  onRequest,
  onVerify,
}: {
  title: string;
  subtitle: string;
  onRequest: (phone: string) => Promise<void>;
  onVerify: (phone: string, code: string) => Promise<void>;
}) {
  const [step, setStep] = useState<"phone" | "code">("phone");
  const [raw, setRaw] = useState("");
  const [phone, setPhone] = useState("");
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const send = async () => {
    const p = normalisePhone(raw);
    if (!p) {
      setError("Enter a Ugandan mobile number, for example 0772 123456.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await onRequest(p);
      setPhone(p);
      setStep("code");
    } catch (e) {
      setError(e instanceof Error ? e.message : "We couldn’t send the code. Try again.");
    } finally {
      setBusy(false);
    }
  };

  const verify = async () => {
    setBusy(true);
    setError(null);
    try {
      await onVerify(phone, code);
    } catch (e) {
      setError(e instanceof Error ? e.message : "That code doesn’t match. Check the SMS and try again.");
      setCode("");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="k-stack-lg" style={{ paddingTop: 24 }}>
      <Brand />
      <div className="k-stack" style={{ gap: 6 }}>
        <h1 className="k-display">{title}</h1>
        <p className="k-muted">{subtitle}</p>
      </div>
      {step === "phone" ? (
        <form
          className="k-stack"
          onSubmit={(e) => {
            e.preventDefault();
            void send();
          }}
        >
          <TextInput
            label="Phone number"
            type="tel"
            inputMode="tel"
            autoComplete="tel"
            placeholder="0772 123456"
            value={raw}
            onChange={(e) => setRaw(e.target.value)}
            error={error}
            autoFocus
          />
          <Button type="submit" full loading={busy}>
            Send code
          </Button>
          <p className="k-small k-muted">We’ll send a 6-digit code by SMS. Standard SMS rates may apply.</p>
        </form>
      ) : (
        <form
          className="k-stack"
          onSubmit={(e) => {
            e.preventDefault();
            void verify();
          }}
        >
          <p className="k-small">
            Code sent to <b>{phone}</b>.{" "}
            <button
              type="button"
              className="k-btn k-text"
              style={{ display: "inline", minHeight: 0, padding: 0 }}
              onClick={() => {
                setStep("phone");
                setCode("");
                setError(null);
              }}
            >
              Change number
            </button>
          </p>
          <CodeInput
            label="6-digit code"
            digits={6}
            value={code}
            onChange={setCode}
            error={error}
            autoFocus
          />
          <Button type="submit" full loading={busy} disabled={code.length !== 6}>
            Continue
          </Button>
          <Button variant="text" onClick={() => void send()} disabled={busy}>
            Send a new code
          </Button>
        </form>
      )}
    </div>
  );
}
