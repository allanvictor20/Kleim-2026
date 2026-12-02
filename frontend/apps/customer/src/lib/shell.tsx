import { useAuthStore } from "@kleim/api-client";
import { OCCASIONS } from "@kleim/types";
import { BottomNav, MobileShell, SideNav, SkeletonList, ThemeToggle, type NavItem } from "@kleim/ui";
import type { ReactNode } from "react";
import { Link, Navigate, useLocation } from "react-router-dom";
import { HomeHeaderActions } from "../features/home/extras";

/** Phones: four items in the bottom navigation (Style Guide §5). */
const NAV: NavItem[] = [
  { to: "/", label: "Home", icon: "home", exact: true },
  { to: "/search", label: "Explore", icon: "search" },
  { to: "/orders", label: "Orders", icon: "bag" },
  { to: "/profile", label: "Profile", icon: "user" },
];

/** Wide screens: the sidebar has room for Saved as well. */
const SIDE_NAV: NavItem[] = [
  { to: "/", label: "Home", icon: "home", exact: true },
  { to: "/search", label: "Explore", icon: "search" },
  { to: "/saved", label: "Saved", icon: "heart" },
  { to: "/orders", label: "Orders", icon: "bag" },
  { to: "/profile", label: "Profile", icon: "user" },
];

/** Occasions listed in the sidebar, like a shop's departments. */
function OccasionLinks() {
  const { pathname, search } = useLocation();
  const current = pathname === "/search" ? new URLSearchParams(search).get("occasion") : null;
  return (
    <>
      <span className="k-sidenav-label">Shop by occasion</span>
      <nav aria-label="Occasions" className="k-sidenav-list">
        {OCCASIONS.map((o) => (
          <Link
            key={o.key}
            to={`/search?occasion=${o.key}`}
            aria-current={current === o.key ? "page" : undefined}
          >
            {o.label}
          </Link>
        ))}
      </nav>
    </>
  );
}

/** Under the logo: theme, then notifications and bag when signed in, or sign-in and sign-up. */
function SideActions() {
  const status = useAuthStore((s) => s.status);
  return status === "authenticated" ? (
    <>
      <ThemeToggle />
      <HomeHeaderActions />
    </>
  ) : (
    <>
      <ThemeToggle />
      <Link className="k-btn k-sm k-outline" to="/login" style={{ flex: 1 }}>
        Sign in
      </Link>
      <Link className="k-btn k-sm" to="/register" style={{ flex: 1 }}>
        Sign up
      </Link>
    </>
  );
}

/** Sidebar footer: the Kleim promise. */
function SideFoot() {
  return (
    <Link to="/search" className="k-sidenav-promo">
      <span className="k-eyebrow-gold">The Kleim promise</span>
      <b>Try it on at the door</b>
      <span className="k-small k-muted">Same-day from Kampala boutiques. Pay only for what fits.</span>
    </Link>
  );
}

/**
 * Customer layout: phones get one column with the 4-item bottom navigation (Style Guide §5);
 * wide screens get the left sidebar and a full-width or reading-width page.
 */
export function CustomerShell({
  children,
  nav = true,
  wide = false,
  bleed = false,
}: {
  children: ReactNode;
  nav?: boolean;
  wide?: boolean;
  bleed?: boolean;
}) {
  const { pathname } = useLocation();
  return (
    <MobileShell
      narrow={!wide}
      bleed={bleed}
      side={
        <SideNav items={SIDE_NAV} path={pathname} link={Link} actions={<SideActions />} footer={<SideFoot />}>
          <OccasionLinks />
        </SideNav>
      }
      nav={nav ? <BottomNav items={NAV} path={pathname} link={Link} /> : undefined}
    >
      {children}
    </MobileShell>
  );
}

/** Screens that need a signed-in customer (bag, orders, profile). Browsing stays public. */
export function RequireCustomer({ children }: { children: ReactNode }) {
  const status = useAuthStore((s) => s.status);
  const { pathname, search } = useLocation();
  if (status === "unknown") return <SkeletonList rows={3} />;
  if (status === "anonymous") {
    return <Navigate to={`/login?next=${encodeURIComponent(pathname + search)}`} replace />;
  }
  return <>{children}</>;
}

export interface PageOptions {
  nav?: boolean;
  auth?: boolean;
  /** Browsing screens use the full page width on wide screens; the rest stay at reading width. */
  wide?: boolean;
  /** The page lays out its own full-width sections (landing page). */
  bleed?: boolean;
}

export function page(
  element: ReactNode,
  { nav = true, auth = false, wide = false, bleed = false }: PageOptions = {},
) {
  return (
    <CustomerShell nav={nav} wide={wide} bleed={bleed}>
      {auth ? <RequireCustomer>{element}</RequireCustomer> : element}
    </CustomerShell>
  );
}
