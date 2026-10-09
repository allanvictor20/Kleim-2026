import { AuthGate, SessionBoundary } from "@kleim/api-client";
import { ComponentPreview, DesktopShell, EmptyState, SkeletonList, type NavItem } from "@kleim/ui";
import type { ReactNode } from "react";
import { Link, Route, Routes, useLocation } from "react-router-dom";

const NAV: NavItem[] = [
  { to: "/", label: "Overview", icon: "grid", exact: true },
  { to: "/ui", label: "Components", icon: "sparkle" },
];

function Shell({ children }: { children: ReactNode }) {
  const { pathname } = useLocation();
  return (
    <DesktopShell items={NAV} path={pathname} link={Link} subtitle="Operations">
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
        subtitle="Staff sign in with their work phone number."
      >
        <Shell>
          <Routes>
            <Route path="/ui" element={<ComponentPreview />} />
            <Route
              path="*"
              element={<EmptyState title="Operations" text="Screens arrive module by module." />}
            />
          </Routes>
        </Shell>
      </AuthGate>
    </SessionBoundary>
  );
}
