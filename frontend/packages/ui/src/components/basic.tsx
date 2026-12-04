import type { ButtonHTMLAttributes, ReactNode } from "react";
import { forwardRef } from "react";
import { formatUGX } from "@kleim/types";
import logoUrl from "../assets/brand/kleim-logo-512.png";
import { Icon, type IconName } from "../icons";

/** Any router link component (React Router's Link fits). */
export type LinkLike = (props: {
  to: string;
  className?: string;
  children?: ReactNode;
  "aria-current"?: "page" | undefined;
  onClick?: () => void;
}) => ReactNode;

type Variant = "primary" | "dark" | "success" | "outline" | "text" | "danger";

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
  full?: boolean;
  big?: boolean;
  small?: boolean;
  loading?: boolean;
  icon?: IconName;
}

const variantClass: Record<Variant, string> = {
  primary: "",
  dark: "k-dark",
  success: "k-success",
  outline: "k-outline",
  text: "k-text",
  danger: "k-danger",
};

/** Min height 50 px; label says what happens. At most one primary per screen (Style Guide §5). */
export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  { variant = "primary", full, big, small, loading, icon, className, children, disabled, type, ...rest },
  ref,
) {
  const cls = [
    "k-btn",
    variantClass[variant],
    full ? "k-full" : "",
    big ? "k-big" : "",
    small ? "k-sm" : "",
    className ?? "",
  ]
    .filter(Boolean)
    .join(" ");
  return (
    <button
      ref={ref}
      type={type ?? "button"}
      className={cls}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      {...rest}
    >
      {loading ? (
        <span className="k-spin" aria-hidden="true" />
      ) : icon ? (
        <Icon name={icon} size={20} />
      ) : null}
      {children}
    </button>
  );
});

export interface IconButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  icon: IconName;
  label: string;
  badge?: number;
  filled?: boolean;
}

export function IconButton({ icon, label, badge, filled, className, ...rest }: IconButtonProps) {
  return (
    <button type="button" aria-label={label} className={`k-icon-btn ${className ?? ""}`} {...rest}>
      <Icon name={icon} filled={filled} />
      {badge ? <span className="k-badge">{badge > 99 ? "99+" : badge}</span> : null}
    </button>
  );
}

export function Chip({
  selected,
  soft,
  children,
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & { selected?: boolean; soft?: boolean }) {
  return (
    <button type="button" className={`k-chip ${soft ? "k-soft" : ""}`} aria-pressed={!!selected} {...rest}>
      {children}
    </button>
  );
}

export function ChipRow({ children, wrap, label }: { children: ReactNode; wrap?: boolean; label?: string }) {
  return (
    <div className={`k-chips ${wrap ? "k-wrap" : ""}`} role="group" aria-label={label}>
      {children}
    </div>
  );
}

export type TagTone = "neutral" | "pink" | "green" | "amber" | "blue";

export function Tag({ tone = "neutral", children }: { tone?: TagTone; children: ReactNode }) {
  return <span className={`k-tag ${tone === "neutral" ? "" : `k-${tone}`}`}>{children}</span>;
}

export function Money({
  amount,
  code = true,
  className,
}: {
  amount: number;
  code?: boolean;
  className?: string;
}) {
  return <span className={`k-money ${className ?? ""}`}>{formatUGX(amount, code)}</span>;
}

export function Card({
  children,
  urgent,
  className,
  as: As = "div",
}: {
  children: ReactNode;
  urgent?: boolean;
  className?: string;
  as?: "div" | "section" | "article" | "li";
}) {
  return <As className={`k-card ${urgent ? "k-urgent" : ""} ${className ?? ""}`}>{children}</As>;
}

export function Stat({ label, value, hint }: { label: string; value: ReactNode; hint?: string }) {
  return (
    <div className="k-stat">
      <span className="k-small k-muted">{label}</span>
      <b>{value}</b>
      {hint ? <span className="k-caption k-muted">{hint}</span> : null}
    </div>
  );
}

export function Skeleton({
  height = 16,
  width = "100%",
  radius,
}: {
  height?: number;
  width?: number | string;
  radius?: number;
}) {
  return <div className="k-skeleton" style={{ height, width, borderRadius: radius }} aria-hidden="true" />;
}

export function SkeletonList({ rows = 4, height = 72 }: { rows?: number; height?: number }) {
  return (
    <div className="k-stack" role="status" aria-label="Loading">
      {Array.from({ length: rows }, (_, i) => (
        <Skeleton key={i} height={height} radius={14} />
      ))}
    </div>
  );
}

/** Product-page loading state shaped like the page: photo, name, price, pickers and button. */
export function DetailSkeleton() {
  return (
    <div className="k-pdp" role="status" aria-label="Loading">
      <div className="k-skeleton k-detail-photo" aria-hidden="true" />
      <div className="k-stack" style={{ gap: 10 }}>
        <Skeleton height={14} width="40%" />
        <Skeleton height={26} width="75%" />
        <Skeleton height={20} width="30%" />
        <Skeleton height={44} radius={12} />
        <Skeleton height={52} radius={26} />
      </div>
    </div>
  );
}

/** First paint while the session is checked: the logo, gently pulsing, instead of grey bars. */
export function AppSplash() {
  return (
    <div className="k-splash" role="status" aria-label="Loading Kleim">
      <Logo size={64} />
    </div>
  );
}

export function Logo({ size = 32 }: { size?: number }) {
  return <img src={logoUrl} width={size} height={Math.round(size * 0.87)} alt="" style={{ width: size }} />;
}

export function Brand({
  subtitle,
  href = "/",
  as: LinkComp,
  wordmark = true,
  logoSize = 32,
}: {
  subtitle?: string;
  href?: string;
  as?: LinkLike;
  /** Show the word “Kleim” beside the logo. Signed-in headers show the logo alone. */
  wordmark?: boolean;
  /** Logo width in pixels; the desktop sidebar uses a larger mark. */
  logoSize?: number;
}) {
  const inner = (
    <>
      <Logo size={logoSize} />
      {wordmark || subtitle ? (
        <span>
          {wordmark ? "Kleim" : null}
          {subtitle ? (
            <span
              className="k-caption"
              style={{ display: "block", fontWeight: 500, opacity: 0.75, letterSpacing: 0 }}
            >
              {subtitle}
            </span>
          ) : null}
        </span>
      ) : null}
    </>
  );
  const label = wordmark ? undefined : "Kleim";
  return LinkComp ? (
    <LinkComp to={href} className="k-brand" aria-label={label}>
      {inner}
    </LinkComp>
  ) : (
    <a href={href} className="k-brand" aria-label={label}>
      {inner}
    </a>
  );
}

export function Divider() {
  return <hr className="k-divider" />;
}
