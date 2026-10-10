import { SessionBoundary, useAuthStore } from "@kleim/api-client";
import { EmptyState, SkeletonList } from "@kleim/ui";
import { Link, Route, Routes } from "react-router-dom";
import { page } from "./lib/shell";
import { extraRoutes } from "./routes/extra";
import { AddressEditScreen } from "./routes/AddressEdit";
import { LoginScreen, RegisterScreen } from "./routes/Auth";
import { LandingScreen } from "./routes/Landing";
import { HomeScreen } from "./routes/Home";
import { ProductScreen } from "./routes/Product";
import { ProfileScreen } from "./routes/Profile";
import { SavedScreen } from "./routes/Saved";
import { SearchScreen } from "./routes/Search";
import { StoreScreen } from "./routes/Store";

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

/** Signed-out visitors get the landing page; signed-in customers go straight to the shop. */
function Root() {
  const status = useAuthStore((s) => s.status);
  return status === "authenticated"
    ? page(<HomeScreen />, { wide: true })
    : page(<LandingScreen />, { bleed: true });
}

export function App() {
  return (
    <SessionBoundary fallback={<SkeletonList rows={4} />}>
      <Routes>
        <Route path="/" element={<Root />} />
        <Route path="/login" element={<LoginScreen />} />
        <Route path="/register" element={<RegisterScreen />} />
        <Route path="/search" element={page(<SearchScreen />, { wide: true })} />
        <Route path="/p/:id" element={page(<ProductScreen />, { nav: false, wide: true })} />
        <Route path="/s/:id" element={page(<StoreScreen />, { wide: true })} />
        <Route path="/saved" element={page(<SavedScreen />, { auth: true, wide: true })} />
        <Route path="/profile" element={page(<ProfileScreen />, { auth: true, wide: true })} />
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
