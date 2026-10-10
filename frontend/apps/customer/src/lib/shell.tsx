import { useAuthStore } from "@kleim/api-client";
import { BottomNav, MobileShell, SkeletonList, ThemeToggle, TopNav, type NavItem } from "@kleim/ui";
import type { ReactNode } from "react";
import { Link, Navigate, useLocation } from "react-router-dom";
import { HomeHeaderActions } from "../features/home/extras";

const NAV: NavItem[] = [
  { to: "/", label: "Home", icon: "home", exact: true },
  { to: "/search", label: "Explore", icon: "search" },
  { to: "/orders", label: "Orders", icon: "bag" },
  { to: "/profile", label: "Profile", icon: "user" },
];

/** Theme switch, then bag and notifications when signed in or sign-in and sign-up otherwise. */
function TopActions() {
  const status = useAuthStore((s) => s.status);
  return (
    <>
      <ThemeToggle />
      {status === "authenticated" ? (
        <HomeHeaderActions />
      ) : (
        <>
          <Link className="k-btn k-sm k-outline" to="/login">
            Sign in
          </Link>
          <Link className="k-btn k-sm" to="/register">
            Sign up
          </Link>
        </>
      )}
    </>
  );
}

/**
 * Customer layout: phones get one column with the 4-item bottom navigation (Style Guide §5);
 * wide screens get the top navigation and a full-width or reading-width page.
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
  const status = useAuthStore((s) => s.status);
  return (
    <MobileShell
      narrow={!wide}
      bleed={bleed}
      top={
        <TopNav
          items={NAV}
          path={pathname}
          link={Link}
          actions={<TopActions />}
          wordmark={status !== "authenticated"}
        />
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
