import type { NavItem } from "@kleim/ui";
import { Route } from "react-router-dom";
import { ApprovalsPage, ModerationPage } from "./Approvals";
import { DevPaymentsScreen } from "./DevPayments";
import { CashPage, LedgerPage, PayoutsPage } from "./Finance";
import { ExceptionsPage, LiveOrdersPage, TicketsPage } from "./Operations";
import { OverviewPage } from "./Overview";
import { AuditPage, ConfigPage, CouponsPage, ZonesPage } from "./Settings";

export type AdminNavItem = NavItem & { roles?: string[] };

const OPS = ["support", "admin"];
const ADMIN = ["admin"];
const FINANCE = ["finance", "admin"];

/** Console pages. Role separation: admin config, support ops and tickets, finance payouts (M10). */
export function adminNav(): AdminNavItem[] {
  const items: AdminNavItem[] = [
    { to: "/", label: "Overview", icon: "grid", exact: true },
    { to: "/ops/exceptions", label: "Exceptions", icon: "alert", roles: OPS, group: "Operations" },
    { to: "/ops/orders", label: "Live orders", icon: "list", roles: OPS, group: "Operations" },
    { to: "/ops/tickets", label: "Tickets", icon: "ticket", roles: OPS, group: "Operations" },
    { to: "/admin/approvals", label: "Approvals", icon: "shield", roles: ADMIN, group: "Catalogue" },
    { to: "/admin/moderation", label: "Moderation", icon: "eye", roles: ADMIN, group: "Catalogue" },
    { to: "/finance/payouts", label: "Payouts", icon: "wallet", roles: FINANCE, group: "Finance" },
    { to: "/finance/cash", label: "Rider cash", icon: "cash", roles: FINANCE, group: "Finance" },
    { to: "/finance/ledger", label: "Ledger", icon: "chart", roles: FINANCE, group: "Finance" },
    { to: "/admin/settings", label: "Settings", icon: "settings", roles: ADMIN, group: "Settings" },
    { to: "/admin/zones", label: "Zones", icon: "map", roles: ADMIN, group: "Settings" },
    { to: "/admin/coupons", label: "Coupons", icon: "tag", roles: ADMIN, group: "Settings" },
    { to: "/admin/audit", label: "Audit log", icon: "list", roles: ADMIN, group: "Settings" },
  ];
  // Developer tools exist only in local development builds.
  if (import.meta.env.DEV) {
    items.push(
      { to: "/dev-payments", label: "Dev payments", icon: "cash", roles: OPS, group: "Developer" },
      { to: "/ui", label: "Components", icon: "sparkle", roles: ADMIN, group: "Developer" },
    );
  }
  return items;
}

export function adminRoutes() {
  return [
    <Route key="home" path="/" element={<OverviewPage />} />,
    <Route key="exceptions" path="/ops/exceptions" element={<ExceptionsPage />} />,
    <Route key="orders" path="/ops/orders" element={<LiveOrdersPage />} />,
    <Route key="tickets" path="/ops/tickets" element={<TicketsPage />} />,
    <Route key="approvals" path="/admin/approvals" element={<ApprovalsPage />} />,
    <Route key="moderation" path="/admin/moderation" element={<ModerationPage />} />,
    <Route key="settings" path="/admin/settings" element={<ConfigPage />} />,
    <Route key="zones" path="/admin/zones" element={<ZonesPage />} />,
    <Route key="coupons" path="/admin/coupons" element={<CouponsPage />} />,
    <Route key="audit" path="/admin/audit" element={<AuditPage />} />,
    <Route key="payouts" path="/finance/payouts" element={<PayoutsPage />} />,
    <Route key="cash" path="/finance/cash" element={<CashPage />} />,
    <Route key="ledger" path="/finance/ledger" element={<LedgerPage />} />,
    ...(import.meta.env.DEV
      ? [<Route key="dev-payments" path="/dev-payments" element={<DevPaymentsScreen />} />]
      : []),
  ];
}
