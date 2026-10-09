import { NotificationsScreen } from "@kleim/api-client";
import { Route } from "react-router-dom";
import { EarningsScreen } from "./Earnings";

/** Rider routes added by later modules (notifications in M8, earnings in M9). */
export function riderRoutes() {
  return [
    <Route key="notifications" path="/notifications" element={<NotificationsScreen />} />,
    <Route key="earnings" path="/earnings" element={<EarningsScreen />} />,
  ];
}
