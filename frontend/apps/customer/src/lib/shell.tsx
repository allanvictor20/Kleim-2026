import { AuthGate } from "@kleim/api-client";
import { BottomNav, MobileShell, type NavItem } from "@kleim/ui";
import type { ReactNode } from "react";
import { Link, useLocation } from "react-router-dom";

const NAV: NavItem[] = [
  { to: "/", label: "Home", icon: "home", exact: true },
  { to: "/search", label: "Explore", icon: "search" },
  { to: "/orders", label: "Orders", icon: "bag" },
  { to: "/profile", label: "Profile", icon: "user" },
];

/** Customer layout: phone column with the 4-item bottom navigation (Style Guide §5). */
export function CustomerShell({ children, nav = true }: { children: ReactNode; nav?: boolean }) {
  const { pathname } = useLocation();
  return (
    <MobileShell nav={nav ? <BottomNav items={NAV} path={pathname} link={Link} /> : undefined}>
      {children}
    </MobileShell>
  );
}

/** Screens that need a signed-in customer (bag, orders, profile). Browsing stays public. */
export function RequireCustomer({ children }: { children: ReactNode }) {
  return (
    <AuthGate
      role="customer"
      title="Sign in to Kleim"
      subtitle="Use your phone number. We’ll text you a code."
      shell={false}
    >
      {children}
    </AuthGate>
  );
}

export interface PageOptions {
  nav?: boolean;
  auth?: boolean;
}

export function page(element: ReactNode, { nav = true, auth = false }: PageOptions = {}) {
  return (
    <CustomerShell nav={nav}>{auth ? <RequireCustomer>{element}</RequireCustomer> : element}</CustomerShell>
  );
}
