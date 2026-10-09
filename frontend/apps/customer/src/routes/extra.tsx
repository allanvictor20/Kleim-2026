import { Route } from "react-router-dom";
import { page } from "../lib/shell";
import { BagScreen } from "./Bag";
import { OrderDetailScreen } from "./OrderDetail";
import { OrdersScreen } from "./Orders";

/** Routes added by later modules (bag, orders, tracking, notifications, quiz). */
export function extraRoutes() {
  return [
    <Route key="bag" path="/bag" element={page(<BagScreen />, { nav: false, auth: true })} />,
    <Route key="orders" path="/orders" element={page(<OrdersScreen />, { auth: true })} />,
    <Route key="order" path="/orders/:id" element={page(<OrderDetailScreen />, { auth: true })} />,
  ];
}
