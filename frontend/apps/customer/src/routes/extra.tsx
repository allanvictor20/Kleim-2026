import { Route } from "react-router-dom";
import { page } from "../lib/shell";
import { BagScreen } from "./Bag";

/** Routes added by later modules (bag, orders, tracking, notifications, quiz). */
export function extraRoutes() {
  return [<Route key="bag" path="/bag" element={page(<BagScreen />, { nav: false, auth: true })} />];
}
