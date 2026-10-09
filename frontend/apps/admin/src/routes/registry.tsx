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
  return [
    { to: "/", label: "Overview", icon: "grid", exact: true },
    { to: "/ops/exceptions", label: "Exceptions", icon: "alert", roles: OPS },
    { to: "/ops/orders", label: "Live orders", icon: "list", roles: OPS },
    { to: "/ops/tickets", label: "Tickets", icon: "ticket", roles: OPS },
    { to: "/admin/approvals", label: "Approvals", icon: "shield", roles: ADMIN },
    { to: "/admin/moderation", label: "Moderation", icon: "eye", roles: ADMIN },
    { to: "/admin/settings", label: "Settings", icon: "settings", roles: ADMIN },
    { to: "/admin/zones", label: "Zones", icon: "map", roles: ADMIN },
    { to: "/admin/coupons", label: "Coupons", icon: "tag", roles: ADMIN },
    { to: "/admin/audit", label: "Audit log", icon: "list", roles: ADMIN },
    { to: "/finance/payouts", label: "Payouts", icon: "wallet", roles: FINANCE },
    { to: "/finance/cash", label: "Rider cash", icon: "cash", roles: FINANCE },
    { to: "/finance/ledger", label: "Ledger", icon: "chart", roles: FINANCE },
    { to: "/dev-payments", label: "Dev payments", icon: "cash", roles: OPS },
    { to: "/ui", label: "Components", icon: "sparkle", roles: ADMIN },
  ];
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
    <Route key="dev-payments" path="/dev-payments" element={<DevPaymentsScreen />} />,
    <Route key="payouts" path="/finance/payouts" element={<PayoutsPage />} />,
    <Route key="cash" path="/finance/cash" element={<CashPage />} />,
    <Route key="ledger" path="/finance/ledger" element={<LedgerPage />} />,
  ];
}
