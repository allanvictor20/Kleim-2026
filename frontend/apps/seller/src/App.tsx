import { AuthGate, RoleApplication, SessionBoundary } from "@kleim/api-client";
import { DesktopShell, EmptyState, SkeletonList, type NavItem } from "@kleim/ui";
import type { ReactNode } from "react";
import { Link, Route, Routes, useLocation } from "react-router-dom";

const NAV: NavItem[] = [
  { to: "/", label: "Orders", icon: "list", exact: true },
  { to: "/products", label: "Products", icon: "tag" },
  { to: "/stock", label: "Stock", icon: "box" },
  { to: "/payouts", label: "Payouts", icon: "wallet" },
  { to: "/store", label: "Store", icon: "store" },
];

function Shell({ children }: { children: ReactNode }) {
  const { pathname } = useLocation();
  return (
    <DesktopShell items={NAV} path={pathname} link={Link} subtitle="Seller">
      {children}
    </DesktopShell>
  );
}

export function App() {
  return (
    <SessionBoundary fallback={<SkeletonList rows={4} />}>
      <AuthGate
        role="seller"
        allowPending
        title="Sell on Kleim"
        subtitle="Sign in with the phone number for your boutique."
        missingRole={(me) => (
          <RoleApplication
            me={me}
            role="seller"
            title="Open your Kleim store"
            text="Reach customers across Kampala with same-day delivery. Apply, set up your store, and our team will verify it."
            pendingText="We’re reviewing your seller application. You can set up your store once it’s approved."
          />
        )}
      >
        <Shell>
          <Routes>
            <Route path="*" element={<EmptyState title="Seller" text="Screens arrive module by module." />} />
          </Routes>
        </Shell>
      </AuthGate>
    </SessionBoundary>
  );
}
