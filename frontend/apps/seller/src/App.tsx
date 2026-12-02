import {
  AuthGate,
  NotificationBell,
  NotificationsScreen,
  RoleApplication,
  SessionBoundary,
} from "@kleim/api-client";
import { AppSplash, DesktopShell, EmptyState, SkeletonList, type NavItem } from "@kleim/ui";
import type { ReactNode } from "react";
import { Link, Navigate, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { useStoreStream } from "./lib/live";
import { useCurrentStore } from "./lib/api";
import { OrdersScreen } from "./routes/Orders";
import { PayoutsScreen } from "./routes/Payouts";
import { ProductEditScreen } from "./routes/ProductEdit";
import { ProductsScreen } from "./routes/Products";
import { StockScreen } from "./routes/Stock";
import { StoreSettingsScreen } from "./routes/StoreSettings";

const NAV: NavItem[] = [
  { to: "/", label: "Orders", icon: "list", exact: true },
  { to: "/products", label: "Products", icon: "tag" },
  { to: "/stock", label: "Stock", icon: "box" },
  { to: "/payouts", label: "Payouts", icon: "wallet" },
  { to: "/store", label: "Store", icon: "store" },
];

function Shell({ children }: { children: ReactNode }) {
  const { pathname } = useLocation();
  const navigate = useNavigate();
  const { store } = useCurrentStore();
  useStoreStream(store?.status === "active" ? store.id : undefined);
  return (
    <DesktopShell
      items={NAV}
      path={pathname}
      link={Link}
      subtitle="Seller"
      topRight={<NotificationBell onOpen={() => navigate("/notifications")} />}
      footer={
        store ? (
          <>
            <b>{store.name}</b>
            <div style={{ opacity: 0.75 }}>
              {store.status === "active" ? "Live on Kleim" : "Waiting for approval"}
            </div>
          </>
        ) : undefined
      }
    >
      {children}
    </DesktopShell>
  );
}

/** Sellers without a store are sent to the setup wizard first. */
function RequireStore({ children }: { children: ReactNode }) {
  const { store, isLoading } = useCurrentStore();
  if (isLoading) return <SkeletonList rows={4} />;
  if (!store) return <Navigate to="/store" replace />;
  return <>{children}</>;
}

function Soon({ title }: { title: string }) {
  return <EmptyState title={title} text="This part of the seller app arrives with its module." />;
}

export function App() {
  return (
    <SessionBoundary fallback={<AppSplash />}>
      <AuthGate
        role="seller"
        allowPending
        title="Sell on Kleim"
        subtitle="Sign in with your email and password to manage your boutique."
        heading="Reach shoppers across Kampala, today."
        points={[
          "New orders reach you by SMS and in the app",
          "A rider collects from your shop, so you never leave the rail",
          "Payouts every week, with every shilling in your ledger",
        ]}
        missingRole={(me) => (
          <RoleApplication
            me={me}
            role="seller"
            title="Open your Kleim store"
            text="Reach customers across Kampala with same-day delivery. Apply, set up your store, and our team will verify it."
            pendingText="We’re reviewing your seller application."
          />
        )}
      >
        <Shell>
          <Routes>
            <Route path="/store" element={<StoreSettingsScreen />} />
            <Route
              path="/"
              element={
                <RequireStore>
                  <OrdersScreen />
                </RequireStore>
              }
            />
            <Route
              path="/products"
              element={
                <RequireStore>
                  <ProductsScreen />
                </RequireStore>
              }
            />
            <Route
              path="/products/new"
              element={
                <RequireStore>
                  <ProductEditScreen />
                </RequireStore>
              }
            />
            <Route
              path="/products/:id"
              element={
                <RequireStore>
                  <ProductEditScreen />
                </RequireStore>
              }
            />
            <Route
              path="/stock"
              element={
                <RequireStore>
                  <StockScreen />
                </RequireStore>
              }
            />
            <Route
              path="/payouts"
              element={
                <RequireStore>
                  <PayoutsScreen />
                </RequireStore>
              }
            />
            <Route path="/notifications" element={<NotificationsScreen />} />
            <Route path="*" element={<Soon title="Page not found" />} />
          </Routes>
        </Shell>
      </AuthGate>
    </SessionBoundary>
  );
}
