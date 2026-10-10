import { NotificationsScreen } from "@kleim/api-client";
import { Route, useNavigate } from "react-router-dom";
import { StyleQuizScreen } from "../features/recommendations/StyleQuiz";
import { ReportProblemScreen } from "../features/support/ReportProblem";
import { page } from "../lib/shell";
import { BagScreen } from "./Bag";
import { OrderDetailScreen } from "./OrderDetail";
import { OrdersScreen } from "./Orders";

function Notifications() {
  const navigate = useNavigate();
  return <NotificationsScreen onOpenOrder={(id) => navigate(`/orders/${id}`)} />;
}

/** Routes added by later modules (bag, orders, tracking, notifications, quiz). */
export function extraRoutes() {
  return [
    <Route key="bag" path="/bag" element={page(<BagScreen />, { nav: false, auth: true, wide: true })} />,
    <Route key="orders" path="/orders" element={page(<OrdersScreen />, { auth: true })} />,
    <Route key="order" path="/orders/:id" element={page(<OrderDetailScreen />, { auth: true })} />,
    <Route
      key="help"
      path="/orders/:id/help"
      element={page(<ReportProblemScreen />, { nav: false, auth: true })}
    />,
    <Route key="quiz" path="/quiz" element={page(<StyleQuizScreen />, { nav: false, auth: true })} />,
    <Route key="notifications" path="/notifications" element={page(<Notifications />, { auth: true })} />,
  ];
}
