import { AuthGate, SessionBoundary, hasRole, useMe } from "@kleim/api-client";
import { AppSplash, ComponentPreview, DesktopShell, EmptyState, type NavItem } from "@kleim/ui";
import type { ReactNode } from "react";
import { Link, Route, Routes, useLocation } from "react-router-dom";
import { adminRoutes, adminNav } from "./routes/registry";

function Shell({ children }: { children: ReactNode }) {
  const { pathname } = useLocation();
  const me = useMe();
  const items: NavItem[] = adminNav().filter((n) => !n.roles || n.roles.some((r) => hasRole(me.data, r)));
  return (
    <DesktopShell
      items={items}
      path={pathname}
      link={Link}
      subtitle="Operations"
      footer={me.data ? <span>{me.data.email ?? me.data.phone}</span> : undefined}
    >
      {children}
    </DesktopShell>
  );
}

export function App() {
  return (
    <SessionBoundary fallback={<AppSplash />}>
      <AuthGate
        role={["admin", "support", "finance"]}
        title="Kleim operations"
        subtitle="Staff sign in with their work email and password."
        heading="Keep Kleim running smoothly."
        points={[
          "See what needs a person right now",
          "Approve stores and riders",
          "Settle payouts and rider cash",
        ]}
      >
        <Shell>
          <Routes>
            {adminRoutes()}
            {import.meta.env.DEV ? <Route path="/ui" element={<ComponentPreview />} /> : null}
            <Route
              path="*"
              element={<EmptyState title="Page not found" text="Choose a page from the menu." />}
            />
          </Routes>
        </Shell>
      </AuthGate>
    </SessionBoundary>
  );
}
