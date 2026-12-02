import { AuthGate, RoleApplication, SessionBoundary } from "@kleim/api-client";
import { AppSplash, BottomNav, EmptyState, MobileShell, ThemeToggle, TopNav, type NavItem } from "@kleim/ui";
import type { ReactNode } from "react";
import { Link, Route, Routes, useLocation } from "react-router-dom";
import { riderRoutes } from "./routes/extra";
import { JobScreen } from "./routes/Job";
import { ProfileScreen } from "./routes/Profile";

const NAV: NavItem[] = [
  { to: "/", label: "Job", icon: "truck", exact: true },
  { to: "/earnings", label: "Earnings", icon: "wallet" },
  { to: "/notifications", label: "Alerts", icon: "bell" },
  { to: "/profile", label: "Profile", icon: "user" },
];

function Shell({ children }: { children: ReactNode }) {
  const { pathname } = useLocation();
  return (
    <MobileShell
      top={
        <TopNav
          items={NAV}
          path={pathname}
          link={Link}
          subtitle="Rider"
          actions={<ThemeToggle />}
          wordmark={false}
        />
      }
      nav={<BottomNav items={NAV} path={pathname} link={Link} />}
    >
      {children}
    </MobileShell>
  );
}

export function App() {
  return (
    <SessionBoundary fallback={<AppSplash />}>
      <AuthGate
        role="rider"
        title="Ride with Kleim"
        subtitle="Sign in with your email and password to receive delivery jobs."
        heading="Earn with your boda, on your hours."
        points={[
          "Paid for every delivery you complete",
          "Offers come from boutiques near you",
          "Cash and mobile money tracked for you",
        ]}
        missingRole={(me) => (
          <RoleApplication
            me={me}
            role="rider"
            title="Deliver for Kleim"
            text="Earn per delivery with your boda. Apply, then bring your ID and plate number for verification."
            pendingText="We’re reviewing your rider application. We’ll SMS you when you can start taking jobs."
          />
        )}
      >
        <Shell>
          <Routes>
            <Route path="/" element={<JobScreen />} />
            <Route path="/profile" element={<ProfileScreen />} />
            {riderRoutes()}
            <Route
              path="*"
              element={<EmptyState title="Coming soon" text="This screen arrives with its module." />}
            />
          </Routes>
        </Shell>
      </AuthGate>
    </SessionBoundary>
  );
}
