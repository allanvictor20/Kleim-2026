import { SessionBoundary } from "@kleim/api-client";
import { EmptyState, SkeletonList } from "@kleim/ui";
import { Link, Route, Routes } from "react-router-dom";
import { CustomerShell, RequireCustomer } from "./lib/shell";
import { AddressEditScreen } from "./routes/AddressEdit";
import { ProfileScreen } from "./routes/Profile";

function Placeholder({ title }: { title: string }) {
  return (
    <EmptyState
      title={title}
      text="This screen arrives with its module."
      action={
        <Link className="k-btn" to="/profile">
          Go to profile
        </Link>
      }
    />
  );
}

export function App() {
  return (
    <SessionBoundary fallback={<SkeletonList rows={4} />}>
      <Routes>
        <Route
          path="/"
          element={
            <CustomerShell>
              <Placeholder title="What are you dressing for?" />
            </CustomerShell>
          }
        />
        <Route
          path="/profile"
          element={
            <CustomerShell>
              <RequireCustomer>
                <ProfileScreen />
              </RequireCustomer>
            </CustomerShell>
          }
        />
        <Route
          path="/profile/addresses/new"
          element={
            <CustomerShell nav={false}>
              <RequireCustomer>
                <AddressEditScreen />
              </RequireCustomer>
            </CustomerShell>
          }
        />
        <Route
          path="/profile/addresses/:id"
          element={
            <CustomerShell nav={false}>
              <RequireCustomer>
                <AddressEditScreen />
              </RequireCustomer>
            </CustomerShell>
          }
        />
        <Route
          path="*"
          element={
            <CustomerShell>
              <Placeholder title="Page not found" />
            </CustomerShell>
          }
        />
      </Routes>
    </SessionBoundary>
  );
}
