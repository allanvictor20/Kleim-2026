import { SessionBoundary } from "@kleim/api-client";
import { EmptyState, SkeletonList } from "@kleim/ui";
import type { ReactNode } from "react";
import { Link, Route, Routes } from "react-router-dom";
import { CustomerShell, RequireCustomer } from "./lib/shell";
import { extraRoutes } from "./routes/extra";
import { AddressEditScreen } from "./routes/AddressEdit";
import { HomeScreen } from "./routes/Home";
import { ProductScreen } from "./routes/Product";
import { ProfileScreen } from "./routes/Profile";
import { SavedScreen } from "./routes/Saved";
import { SearchScreen } from "./routes/Search";
import { StoreScreen } from "./routes/Store";

export interface PageOptions {
  nav?: boolean;
  auth?: boolean;
}

export function page(element: ReactNode, { nav = true, auth = false }: PageOptions = {}) {
  return (
    <CustomerShell nav={nav}>{auth ? <RequireCustomer>{element}</RequireCustomer> : element}</CustomerShell>
  );
}

function NotFound() {
  return (
    <EmptyState
      title="Page not found"
      text="That link doesn’t lead anywhere. Let’s get you back to the shops."
      action={
        <Link className="k-btn" to="/">
          Go home
        </Link>
      }
    />
  );
}

export function App() {
  return (
    <SessionBoundary fallback={<SkeletonList rows={4} />}>
      <Routes>
        <Route path="/" element={page(<HomeScreen />)} />
        <Route path="/search" element={page(<SearchScreen />)} />
        <Route path="/p/:id" element={page(<ProductScreen />, { nav: false })} />
        <Route path="/s/:id" element={page(<StoreScreen />)} />
        <Route path="/saved" element={page(<SavedScreen />, { auth: true })} />
        <Route path="/profile" element={page(<ProfileScreen />, { auth: true })} />
        <Route
          path="/profile/addresses/new"
          element={page(<AddressEditScreen />, { nav: false, auth: true })}
        />
        <Route
          path="/profile/addresses/:id"
          element={page(<AddressEditScreen />, { nav: false, auth: true })}
        />
        {extraRoutes()}
        <Route path="*" element={page(<NotFound />)} />
      </Routes>
    </SessionBoundary>
  );
}
