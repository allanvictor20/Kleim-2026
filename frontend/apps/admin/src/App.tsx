import { AuthGate, SessionBoundary, hasRole, useMe } from "@kleim/api-client";
import { ComponentPreview, DesktopShell, EmptyState, SkeletonList, type NavItem } from "@kleim/ui";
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
    <SessionBoundary fallback={<SkeletonList rows={4} />}>
      <AuthGate
        role={["admin", "support", "finance"]}
        title="Kleim operations"
        subtitle="Staff sign in with their work email and password."
      >
        <Shell>
          <Routes>
            {adminRoutes()}
            <Route path="/ui" element={<ComponentPreview />} />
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
