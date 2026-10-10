import type { InputHTMLAttributes, ReactNode, SelectHTMLAttributes, TextareaHTMLAttributes } from "react";
import { forwardRef, useId } from "react";
import { Icon } from "../icons";

interface FieldProps {
  label: string;
  error?: string | null;
  hint?: string;
  children: (id: string, describedBy: string | undefined) => ReactNode;
}

/** Label above, error below in Pink 700, starting with what to do (Style Guide §5). */
export function Field({ label, error, hint, children }: FieldProps) {
  const id = useId();
  const msgId = `${id}-msg`;
  return (
    <div className="k-field">
      <label className="k-label" htmlFor={id}>
        {label}
      </label>
      {children(id, error || hint ? msgId : undefined)}
      {error ? (
        <span id={msgId} className="k-error-text" role="alert">
          {error}
        </span>
      ) : hint ? (
        <span id={msgId} className="k-small k-muted">
          {hint}
        </span>
      ) : null}
    </div>
  );
}

export interface TextInputProps extends InputHTMLAttributes<HTMLInputElement> {
  label: string;
  error?: string | null;
  hint?: string;
}

export const TextInput = forwardRef<HTMLInputElement, TextInputProps>(function TextInput(
  { label, error, hint, className, ...rest },
  ref,
) {
  return (
    <Field label={label} error={error} hint={hint}>
      {(id, describedBy) => (
        <input
          ref={ref}
          id={id}
          className={`k-input ${className ?? ""}`}
          aria-invalid={error ? true : undefined}
          aria-describedby={describedBy}
          {...rest}
        />
      )}
    </Field>
  );
});

export interface SelectProps extends SelectHTMLAttributes<HTMLSelectElement> {
  label: string;
  error?: string | null;
  options: { value: string; label: string }[];
  placeholder?: string;
}

export function Select({ label, error, options, placeholder, ...rest }: SelectProps) {
  return (
    <Field label={label} error={error}>
      {(id, describedBy) => (
        <span className="k-selectwrap">
          <select
            id={id}
            className="k-select"
            aria-invalid={error ? true : undefined}
            aria-describedby={describedBy}
            {...rest}
          >
            {placeholder ? <option value="">{placeholder}</option> : null}
            {options.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
        </span>
      )}
    </Field>
  );
}

export function TextArea({
  label,
  error,
  ...rest
}: TextareaHTMLAttributes<HTMLTextAreaElement> & { label: string; error?: string | null }) {
  return (
    <Field label={label} error={error}>
      {(id, describedBy) => (
        <textarea id={id} className="k-textarea" aria-describedby={describedBy} {...rest} />
      )}
    </Field>
  );
}

export function SearchBox({
  value,
  onChange,
  onSubmit,
  placeholder = "Search dresses, shirts, stores",
}: {
  value: string;
  onChange: (v: string) => void;
  onSubmit?: (v: string) => void;
  placeholder?: string;
}) {
  return (
    <form
      className="k-search"
      role="search"
      onSubmit={(e) => {
        e.preventDefault();
        onSubmit?.(value);
      }}
    >
      <Icon name="search" size={20} />
      <label className="sr-only" htmlFor="k-search-input">
        Search
      </label>
      <input
        id="k-search-input"
        type="search"
        value={value}
        placeholder={placeholder}
        onChange={(e) => onChange(e.target.value)}
        enterKeyHint="search"
      />
    </form>
  );
}

/** One large numeric field for handover codes. */
export function CodeInput({
  label,
  digits,
  value,
  onChange,
  error,
  autoFocus,
}: {
  label: string;
  digits: number;
  value: string;
  onChange: (v: string) => void;
  error?: string | null;
  autoFocus?: boolean;
}) {
  return (
    <Field label={label} error={error}>
      {(id, describedBy) => (
        <input
          id={id}
          className="k-input k-code-input"
          inputMode="numeric"
          autoComplete="one-time-code"
          pattern={`[0-9]{${digits}}`}
          maxLength={digits}
          value={value}
          autoFocus={autoFocus}
          aria-invalid={error ? true : undefined}
          aria-describedby={describedBy}
          onChange={(e) => onChange(e.target.value.replace(/\D/g, "").slice(0, digits))}
        />
      )}
    </Field>
  );
}

export function OptionRow({
  type = "radio",
  name,
  checked,
  onChange,
  title,
  subtitle,
  trailing,
  disabled,
}: {
  type?: "radio" | "checkbox";
  name?: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
  title: ReactNode;
  subtitle?: ReactNode;
  trailing?: ReactNode;
  disabled?: boolean;
}) {
  return (
    <label className={`k-opt ${checked ? "k-on" : ""}`} style={disabled ? { opacity: 0.5 } : undefined}>
      <input
        type={type}
        name={name}
        checked={checked}
        disabled={disabled}
        onChange={(e) => onChange(e.target.checked)}
      />
      <span style={{ flex: 1 }}>
        <span className="k-strong" style={{ display: "block" }}>
          {title}
        </span>
        {subtitle ? <span className="k-small k-muted">{subtitle}</span> : null}
      </span>
      {trailing}
    </label>
  );
}

export function Stepper({
  value,
  onChange,
  min = 0,
  max = 999,
  label,
  colourCoded,
}: {
  value: number;
  onChange: (v: number) => void;
  min?: number;
  max?: number;
  label: string;
  colourCoded?: boolean;
}) {
  const cls = colourCoded ? (value === 0 ? "k-zero" : value <= 2 ? "k-low" : "") : "";
  return (
    <div className="k-stepper" role="group" aria-label={label}>
      <button
        type="button"
        aria-label={`Decrease ${label}`}
        disabled={value <= min}
        onClick={() => onChange(value - 1)}
      >
        −
      </button>
      <output className={cls} aria-live="polite">
        {value}
      </output>
      <button
        type="button"
        aria-label={`Increase ${label}`}
        disabled={value >= max}
        onClick={() => onChange(value + 1)}
      >
        +
      </button>
    </div>
  );
}

export function Toggle({
  checked,
  onChange,
  label,
  disabled,
}: {
  checked: boolean;
  onChange: (v: boolean) => void;
  label: string;
  disabled?: boolean;
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      className="k-toggle"
      disabled={disabled}
      onClick={() => onChange(!checked)}
    />
  );
}
