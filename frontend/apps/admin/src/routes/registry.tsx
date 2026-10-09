import type { NavItem } from "@kleim/ui";
import { EmptyState } from "@kleim/ui";
import { Route } from "react-router-dom";
import { DevPaymentsScreen } from "./DevPayments";
import { CashPage, LedgerPage, PayoutsPage } from "./Finance";

export type AdminNavItem = NavItem & { roles?: string[] };

/** Console pages; each module adds its own (finance in M9, operations and admin in M10). */
export function adminNav(): AdminNavItem[] {
  return [
    { to: "/", label: "Overview", icon: "grid", exact: true },
    { to: "/finance/payouts", label: "Payouts", icon: "wallet", roles: ["finance", "admin"] },
    { to: "/finance/cash", label: "Rider cash", icon: "cash", roles: ["finance", "admin"] },
    { to: "/finance/ledger", label: "Ledger", icon: "chart", roles: ["finance", "admin"] },
    { to: "/dev-payments", label: "Dev payments", icon: "cash", roles: ["admin", "support"] },
    { to: "/ui", label: "Components", icon: "sparkle" },
  ];
}

export function adminRoutes() {
  return [
    <Route
      key="home"
      path="/"
      element={<EmptyState title="Kleim operations" text="Choose a page from the menu." />}
    />,
    <Route key="dev-payments" path="/dev-payments" element={<DevPaymentsScreen />} />,
    <Route key="payouts" path="/finance/payouts" element={<PayoutsPage />} />,
    <Route key="cash" path="/finance/cash" element={<CashPage />} />,
    <Route key="ledger" path="/finance/ledger" element={<LedgerPage />} />,
  ];
}
