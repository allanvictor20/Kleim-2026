import type { ComponentType, ReactNode } from "react";
import { useState } from "react";
import { Icon, type IconName } from "../icons";
import { Brand, IconButton } from "./basic";
import { OfflineBanner } from "./feedback";

export interface NavItem {
  to: string;
  label: string;
  icon: IconName;
  dot?: boolean;
  badge?: number;
  exact?: boolean;
}

type LinkLike = ComponentType<{
  to: string;
  className?: string;
  children: ReactNode;
  "aria-current"?: "page" | undefined;
  onClick?: () => void;
}>;

const isCurrent = (path: string, item: NavItem) =>
  item.exact || item.to === "/" ? path === item.to : path === item.to || path.startsWith(`${item.to}/`);

/** Customer and rider: fixed bottom navigation with 4 items (Style Guide §5). */
export function BottomNav({ items, path, link: L }: { items: NavItem[]; path: string; link: LinkLike }) {
  return (
    <nav className="k-bottomnav" aria-label="Main">
      {items.map((it) => (
        <L key={it.to} to={it.to} aria-current={isCurrent(path, it) ? "page" : undefined}>
          <Icon name={it.icon} />
          {it.label}
          {it.dot ? <span className="k-dot" aria-label="new" /> : null}
        </L>
      ))}
    </nav>
  );
}

/** Phone-first single column (customer, rider). */
export function MobileShell({ children, nav }: { children: ReactNode; nav?: ReactNode }) {
  return (
    <div className="k-app">
      <OfflineBanner />
      <div className="k-mobile">
        <main className="k-screen">{children}</main>
        {nav}
      </div>
    </div>
  );
}

/** Seller and admin: sidebar navigation plus content (desktop-first, collapses on phones). */
export function DesktopShell({
  items,
  path,
  link: L,
  subtitle,
  footer,
  topRight,
  children,
}: {
  items: NavItem[];
  path: string;
  link: LinkLike;
  subtitle: string;
  footer?: ReactNode;
  topRight?: ReactNode;
  children: ReactNode;
}) {
  const [open, setOpen] = useState(false);
  return (
    <div className="k-app">
      <OfflineBanner />
      <div className="k-topbar">
        <IconButton icon="menu" label="Open menu" onClick={() => setOpen(true)} />
        <Brand subtitle={subtitle} as={L} />
        <div>{topRight}</div>
      </div>
      <div className="k-desk">
        <aside className={`k-side ${open ? "k-open" : ""}`}>
          <div className="k-row k-between">
            <span style={{ color: "#fff" }}>
              <Brand subtitle={subtitle} as={L} />
            </span>
            {open ? (
              <button
                type="button"
                className="k-icon-btn"
                aria-label="Close menu"
                style={{ background: "transparent", color: "#fff" }}
                onClick={() => setOpen(false)}
              >
                <Icon name="close" />
              </button>
            ) : null}
          </div>
          <nav aria-label="Main">
            {items.map((it) => (
              <L
                key={it.to}
                to={it.to}
                aria-current={isCurrent(path, it) ? "page" : undefined}
                onClick={() => setOpen(false)}
              >
                <span className="k-row" style={{ gap: 10 }}>
                  <Icon name={it.icon} size={18} />
                  {it.label}
                </span>
                {it.badge ? (
                  <span className="k-tag k-pink" aria-label={`${it.badge} waiting`}>
                    {it.badge}
                  </span>
                ) : null}
              </L>
            ))}
          </nav>
          {footer ? <div className="k-side-foot">{footer}</div> : null}
        </aside>
        <main className="k-content">
          <div className="k-row k-between" style={{ justifyContent: "flex-end" }}>
            {topRight}
          </div>
          {children}
        </main>
      </div>
    </div>
  );
}

export function PageHeader({
  title,
  subtitle,
  back,
  actions,
}: {
  title: string;
  subtitle?: ReactNode;
  back?: () => void;
  actions?: ReactNode;
}) {
  return (
    <header className="k-row k-between" style={{ alignItems: "flex-start" }}>
      <div className="k-row" style={{ alignItems: "flex-start" }}>
        {back ? <IconButton icon="back" label="Back" onClick={back} /> : null}
        <div>
          <h1 className="k-display">{title}</h1>
          {subtitle ? (
            <div className="k-small k-muted" style={{ marginTop: 4 }}>
              {subtitle}
            </div>
          ) : null}
        </div>
      </div>
      {actions ? <div className="k-row">{actions}</div> : null}
    </header>
  );
}

export function Section({
  title,
  action,
  children,
}: {
  title: string;
  action?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="k-stack">
      <div className="k-row k-between">
        <h2 className="k-section">{title}</h2>
        {action}
      </div>
      {children}
    </section>
  );
}

export function DataTable<T>({
  rows,
  columns,
  rowKey,
  empty = "Nothing here yet.",
}: {
  rows: T[];
  columns: { header: string; cell: (row: T) => ReactNode; numeric?: boolean }[];
  rowKey: (row: T) => string;
  empty?: string;
}) {
  return (
    <div className="k-table-wrap">
      <table className="k-table">
        <thead>
          <tr>
            {columns.map((c) => (
              <th key={c.header} className={c.numeric ? "k-num" : undefined} scope="col">
                {c.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.length === 0 ? (
            <tr>
              <td colSpan={columns.length} className="k-muted">
                {empty}
              </td>
            </tr>
          ) : (
            rows.map((r) => (
              <tr key={rowKey(r)}>
                {columns.map((c) => (
                  <td key={c.header} className={c.numeric ? "k-num" : undefined}>
                    {c.cell(r)}
                  </td>
                ))}
              </tr>
            ))
          )}
        </tbody>
      </table>
    </div>
  );
}
