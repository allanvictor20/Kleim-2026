import type { ReactNode } from "react";
import { useState } from "react";
import { Icon } from "../icons";
import { Brand, Button, Logo } from "./basic";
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
    <div className="k-stack-lg k-auth" style={{ paddingTop: 24 }}>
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

export type AccountRole = "customer" | "seller" | "rider";

export interface RegisterValues {
  full_name: string;
  email: string;
  phone: string;
  password: string;
  role: AccountRole;
}

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

function PasswordField({
  label,
  value,
  onChange,
  error,
  hint,
  autoComplete,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  error?: string | null;
  hint?: string;
  autoComplete: string;
}) {
  const [show, setShow] = useState(false);
  return (
    <div className="k-pwfield">
      <TextInput
        label={label}
        type={show ? "text" : "password"}
        autoComplete={autoComplete}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        error={error}
        hint={hint}
      />
      <button type="button" className="k-pwtoggle" onClick={() => setShow((s) => !s)}>
        {show ? "Hide" : "Show"}
      </button>
    </div>
  );
}

/** Split screen on wide displays: brand panel on the left, the form on the right. */
export function AuthLayout({
  children,
  heading = "Fashion from Kampala boutiques, at your door today.",
  points = ["Shop by occasion, size and budget", "Try it on before you pay", "Pay with mobile money or cash"],
  homeHref = "/",
}: {
  children: ReactNode;
  heading?: string;
  points?: string[];
  homeHref?: string;
}) {
  return (
    <div className="k-authwrap">
      <aside className="k-authside">
        <a href={homeHref} className="k-brand">
          <Logo size={40} />
          <span>Kleim</span>
        </a>
        <div className="k-stack-lg">
          <h2>{heading}</h2>
          <ul>
            {points.map((p) => (
              <li key={p}>
                <Icon name="check" size={18} />
                {p}
              </li>
            ))}
          </ul>
        </div>
        <span className="k-small">Kampala, Uganda</span>
      </aside>
      <main className="k-authmain">
        <div className="k-auth k-stack-lg">{children}</div>
      </main>
    </div>
  );
}

/** Email and password sign-in (ADR-015). */
export function SignInForm({
  title,
  subtitle,
  onSubmit,
  registerHref,
  brand = true,
}: {
  title: string;
  subtitle: string;
  onSubmit: (email: string, password: string) => Promise<void>;
  registerHref: string;
  brand?: boolean;
}) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async () => {
    if (!EMAIL_RE.test(email.trim()) || !password) {
      setError("Enter your email address and password.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await onSubmit(email.trim(), password);
    } catch (e) {
      setError(e instanceof Error ? e.message : "We couldn’t sign you in. Try again.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      {brand ? (
        <span className="k-only-mobile">
          <Brand />
        </span>
      ) : null}
      <div className="k-stack" style={{ gap: 6 }}>
        <h1 className="k-display">{title}</h1>
        <p className="k-muted">{subtitle}</p>
      </div>
      <form
        className="k-stack"
        noValidate
        onSubmit={(e) => {
          e.preventDefault();
          void submit();
        }}
      >
        <TextInput
          label="Email address"
          type="email"
          inputMode="email"
          autoComplete="email"
          placeholder="you@example.com"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          autoFocus
        />
        <PasswordField
          label="Password"
          value={password}
          onChange={setPassword}
          autoComplete="current-password"
        />
        {error ? (
          <p className="k-error-text" role="alert">
            {error}
          </p>
        ) : null}
        <Button type="submit" full loading={busy}>
          Sign in
        </Button>
      </form>
      <p className="k-small k-muted" style={{ textAlign: "center" }}>
        New to Kleim? <a href={registerHref}>Create an account</a>
      </p>
    </>
  );
}

const ROLE_CARDS: { value: AccountRole; icon: "bag" | "store" | "truck"; title: string; text: string }[] = [
  { value: "customer", icon: "bag", title: "Shop", text: "Buy outfits" },
  { value: "seller", icon: "store", title: "Sell", text: "Open a store" },
  { value: "rider", icon: "truck", title: "Deliver", text: "Ride and earn" },
];

/** Account creation: name, email, phone (used for mobile money and delivery calls), password. */
export function RegisterForm({
  onSubmit,
  signInHref,
  defaultRole = "customer",
  termsHref = "#",
}: {
  onSubmit: (values: RegisterValues) => Promise<void>;
  signInHref: string;
  defaultRole?: AccountRole;
  termsHref?: string;
}) {
  const [role, setRole] = useState<AccountRole>(defaultRole);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [rawPhone, setRawPhone] = useState("");
  const [password, setPassword] = useState("");
  const [agree, setAgree] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);

  const submit = async () => {
    const next: Record<string, string> = {};
    const phone = normalisePhone(rawPhone);
    if (name.trim().length < 2) next.name = "Enter your full name.";
    if (!EMAIL_RE.test(email.trim())) next.email = "Enter a valid email address.";
    if (!phone) next.phone = "Enter a Ugandan mobile number, for example 0772 123456.";
    if (password.length < 8) next.password = "Use at least 8 characters.";
    if (!agree) next.agree = "Please accept the terms to continue.";
    setErrors(next);
    if (Object.keys(next).length || !phone) return;
    setBusy(true);
    try {
      await onSubmit({ full_name: name.trim(), email: email.trim(), phone, password, role });
    } catch (e) {
      const message = e instanceof Error ? e.message : "We couldn’t create your account. Try again.";
      const lower = message.toLowerCase();
      setErrors(
        lower.includes("email")
          ? { email: message }
          : lower.includes("phone")
            ? { phone: message }
            : { form: message },
      );
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <span className="k-only-mobile">
        <Brand />
      </span>
      <div className="k-stack" style={{ gap: 6 }}>
        <h1 className="k-display">Create your account</h1>
        <p className="k-muted">One account for shopping, selling and delivering.</p>
      </div>
      <form
        className="k-stack"
        noValidate
        onSubmit={(e) => {
          e.preventDefault();
          void submit();
        }}
      >
        <div className="k-stack" style={{ gap: 6 }}>
          <span className="k-label">I want to</span>
          <div className="k-rolecards" role="radiogroup" aria-label="I want to">
            {ROLE_CARDS.map((r) => (
              <button
                key={r.value}
                type="button"
                role="radio"
                aria-checked={role === r.value}
                className="k-rolecard"
                onClick={() => setRole(r.value)}
              >
                <Icon name={r.icon} />
                <b>{r.title}</b>
                <span>{r.text}</span>
              </button>
            ))}
          </div>
        </div>
        <TextInput
          label="Full name"
          autoComplete="name"
          value={name}
          onChange={(e) => setName(e.target.value)}
          error={errors.name}
          maxLength={60}
        />
        <TextInput
          label="Email address"
          type="email"
          inputMode="email"
          autoComplete="email"
          placeholder="you@example.com"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          error={errors.email}
        />
        <TextInput
          label="Phone number"
          type="tel"
          inputMode="tel"
          autoComplete="tel"
          placeholder="0772 123456"
          value={rawPhone}
          onChange={(e) => setRawPhone(e.target.value)}
          error={errors.phone}
          hint="Used for mobile money payments and so the rider can reach you."
        />
        <PasswordField
          label="Password"
          value={password}
          onChange={setPassword}
          error={errors.password}
          hint="At least 8 characters."
          autoComplete="new-password"
        />
        <label className="k-check">
          <input type="checkbox" checked={agree} onChange={(e) => setAgree(e.target.checked)} />
          <span>
            I agree to Kleim’s <a href={termsHref}>terms</a> and privacy policy.
          </span>
        </label>
        {errors.agree || errors.form ? (
          <p className="k-error-text" role="alert">
            {errors.agree ?? errors.form}
          </p>
        ) : null}
        <Button type="submit" full loading={busy}>
          {role === "seller"
            ? "Create account and open a store"
            : role === "rider"
              ? "Create account and apply to ride"
              : "Create account"}
        </Button>
      </form>
      <p className="k-small k-muted" style={{ textAlign: "center" }}>
        Already have an account? <a href={signInHref}>Sign in</a>
      </p>
    </>
  );
}
