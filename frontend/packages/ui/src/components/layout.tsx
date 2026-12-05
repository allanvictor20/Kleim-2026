import type { ReactNode } from "react";
import { Fragment, useState } from "react";
import { Icon, type IconName } from "../icons";
import { ThemeToggle } from "../theme";
import { Brand, IconButton, type LinkLike } from "./basic";
import { OfflineBanner } from "./feedback";

export interface NavItem {
  to: string;
  label: string;
  icon: IconName;
  dot?: boolean;
  badge?: number;
  exact?: boolean;
  /** Sidebar section heading (seller and admin); a heading shows where the group changes. */
  group?: string;
}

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

/** Wide screens: brand, the same items as the bottom navigation, and actions on the right. */
export function TopNav({
  items,
  path,
  link: L,
  subtitle,
  actions,
  wordmark = true,
}: {
  items: NavItem[];
  path: string;
  link: LinkLike;
  subtitle?: string;
  actions?: ReactNode;
  /** Pass false once the person is signed in: the header then shows the logo alone. */
  wordmark?: boolean;
}) {
  return (
    <header className="k-topnav">
      <div className="k-topnav-in">
        <Brand subtitle={subtitle} as={L} wordmark={wordmark} />
        <nav aria-label="Main">
          {items.map((it) => (
            <L key={it.to} to={it.to} aria-current={isCurrent(path, it) ? "page" : undefined}>
              {it.label}
              {it.dot ? <span className="k-dot" aria-label="new" /> : null}
            </L>
          ))}
        </nav>
        {actions ? <div className="k-row">{actions}</div> : null}
      </div>
    </header>
  );
}

/**
 * Wide screens: a floating panel on the left with the brand, quick actions, the main pages, an
 * optional extra section (the customer app lists occasions) and a footer. Phones never show it;
 * they keep the bottom navigation.
 */
export function SideNav({
  items,
  path,
  link: L,
  actions,
  children,
  footer,
}: {
  items: NavItem[];
  path: string;
  link: LinkLike;
  /** Icon buttons under the brand (theme, notifications, bag). */
  actions?: ReactNode;
  /** Extra section under the main pages. */
  children?: ReactNode;
  footer?: ReactNode;
}) {
  return (
    <aside className="k-sidenav" aria-label="Sidebar">
      <div className="k-sidenav-head">
        <Brand as={L} />
        {actions ? <div className="k-row k-sidenav-actions">{actions}</div> : null}
      </div>
      <nav aria-label="Main" className="k-sidenav-main">
        {items.map((it) => (
          <L key={it.to} to={it.to} aria-current={isCurrent(path, it) ? "page" : undefined}>
            <Icon name={it.icon} size={19} />
            <span>{it.label}</span>
            {it.dot ? <span className="k-dot" aria-label="new" /> : null}
          </L>
        ))}
      </nav>
      {children ? <div className="k-sidenav-extra">{children}</div> : null}
      {footer ? <div className="k-sidenav-foot">{footer}</div> : null}
    </aside>
  );
}

/**
 * Customer and rider layout. Phones get one column with the bottom navigation. Wide screens get
 * either the top navigation (``top``) or the left sidebar (``side``), and a centred page
 * (``narrow`` for forms and reading, full width for browsing).
 */
export function MobileShell({
  children,
  nav,
  top,
  side,
  narrow = true,
  bleed = false,
}: {
  children: ReactNode;
  nav?: ReactNode;
  top?: ReactNode;
  side?: ReactNode;
  narrow?: boolean;
  /** Full-width page that lays out its own sections (landing page). */
  bleed?: boolean;
}) {
  return (
    <div className={`k-app ${side ? "k-with-side" : ""}`}>
      <OfflineBanner />
      {top}
      <div className="k-shell-row">
        {side}
        <div className="k-mobile">
          <main className={bleed ? "k-bleed" : `k-screen ${narrow ? "k-narrow" : ""}`}>{children}</main>
          {nav}
        </div>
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
        <Brand subtitle={subtitle} as={L} wordmark={false} />
        <div className="k-row" style={{ gap: 6 }}>
          <ThemeToggle />
          {topRight}
        </div>
      </div>
      <div className="k-desk">
        <aside className={`k-side ${open ? "k-open" : ""}`}>
          <div className="k-row k-between">
            <Brand subtitle={subtitle} as={L} wordmark={false} logoSize={38} />
            {open ? (
              <button
                type="button"
                className="k-icon-btn"
                aria-label="Close menu"
                onClick={() => setOpen(false)}
              >
                <Icon name="close" />
              </button>
            ) : null}
          </div>
          <nav aria-label="Main">
            {items.map((it, i) => (
              <Fragment key={it.to}>
                {it.group && it.group !== items[i - 1]?.group ? (
                  <span className="k-side-group">{it.group}</span>
                ) : null}
                <L
                  to={it.to}
                  aria-current={isCurrent(path, it) ? "page" : undefined}
                  onClick={() => setOpen(false)}
                >
                  <span className="k-row" style={{ gap: 12 }}>
                    <Icon name={it.icon} size={20} />
                    {it.label}
                  </span>
                  {it.badge ? (
                    <span className="k-tag k-pink" aria-label={`${it.badge} waiting`}>
                      {it.badge}
                    </span>
                  ) : null}
                </L>
              </Fragment>
            ))}
          </nav>
          {footer ? <div className="k-side-foot">{footer}</div> : null}
        </aside>
        <main className="k-content">
          {/* On phones these live in the top bar instead, so they appear only once. */}
          <div className="k-row k-between k-desk-tools" style={{ justifyContent: "flex-end" }}>
            <ThemeToggle />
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
