import type { NavItem } from "@kleim/ui";
import { EmptyState } from "@kleim/ui";
import { Route } from "react-router-dom";
import { DevPaymentsScreen } from "./DevPayments";

export type AdminNavItem = NavItem & { roles?: string[] };

/** Console pages; each module adds its own (finance in M9, operations and admin in M10). */
export function adminNav(): AdminNavItem[] {
  return [
    { to: "/", label: "Overview", icon: "grid", exact: true },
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
  ];
}
