import { useQueryClient } from "@tanstack/react-query";
import { AuthLayout, Button, EmptyState, MobileShell, SignInForm, SkeletonList } from "@kleim/ui";
import type { ReactNode } from "react";
import { useState } from "react";
import { useAuthStore } from "./auth-store";
import { ApiError, request } from "./client";
import { HOME_URL, hasRole, login, logout, useMe, type Me } from "./session";

/**
 * Shows the phone login when there is no session, then checks the role. ``missingRole`` renders
 * when the user is signed in but lacks an approved role (for example "Apply to sell on Kleim").
 */
export function AuthGate({
  role,
  title,
  subtitle,
  children,
  missingRole,
  shell = true,
  allowPending = false,
  heading,
  points,
}: {
  role?: string | string[];
  /** Left-panel copy on wide screens, written for this app's audience. */
  heading?: string;
  points?: string[];
  allowPending?: boolean;
  title: string;
  subtitle: string;
  children: ReactNode;
  missingRole?: (me: Me) => ReactNode;
  shell?: boolean;
}) {
  const status = useAuthStore((s) => s.status);
  const me = useMe();
  const qc = useQueryClient();
  const wrap = (node: ReactNode) => (shell ? <MobileShell>{node}</MobileShell> : <>{node}</>);

  const roles = role === undefined ? [] : Array.isArray(role) ? role : [role];
  if (status === "unknown") return wrap(<SkeletonList rows={3} />);
  if (status === "anonymous") {
    const applyRole = roles.find((r) => r === "seller" || r === "rider");
    const form = (
      <SignInForm
        title={title}
        subtitle={subtitle}
        registerHref={`${HOME_URL}/register${applyRole ? `?role=${applyRole}` : ""}`}
        onSubmit={async (email, password) => {
          await login(email, password);
          await qc.invalidateQueries({ queryKey: ["me"] });
        }}
      />
    );
    return shell ? (
      <AuthLayout homeHref={HOME_URL} heading={heading} points={points}>
        {form}
      </AuthLayout>
    ) : (
      form
    );
  }
  if (me.isLoading || !me.data) return wrap(<SkeletonList rows={3} />);
  if (roles.length && !roles.some((r) => hasRole(me.data, r, !allowPending))) {
    return wrap(missingRole ? missingRole(me.data) : <NoAccess />);
  }
  return <>{children}</>;
}

function SignOut() {
  const qc = useQueryClient();
  return (
    <Button
      variant="text"
      onClick={async () => {
        await logout();
        qc.clear();
      }}
    >
      Sign in with another number
    </Button>
  );
}

function NoAccess() {
  return (
    <EmptyState
      title="This account can’t open this app"
      text="Sign in with an account that has access, or contact Kleim support."
      action={<SignOut />}
    />
  );
}

/** Seller and rider onboarding: request the role, then wait for approval (M1 rule, ADM-01). */
export function RoleApplication({
  me,
  role,
  title,
  text,
  pendingText,
}: {
  me: Me;
  role: "seller" | "rider";
  title: string;
  text: string;
  pendingText: string;
}) {
  const qc = useQueryClient();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const current = me.roles?.find((r) => r.role === role);
  if (current?.status === "pending") {
    return <EmptyState title="Application received" text={pendingText} action={<SignOut />} />;
  }
  if (current?.status === "suspended") {
    return (
      <EmptyState
        title="Account paused"
        text="Your account is paused. Contact Kleim support to find out why and how to restore it."
        action={<SignOut />}
      />
    );
  }
  return (
    <EmptyState
      title={title}
      text={error ?? text}
      action={
        <Button
          loading={busy}
          onClick={async () => {
            setBusy(true);
            try {
              await request("/me/roles", { method: "POST", body: JSON.stringify({ role }) });
              await qc.invalidateQueries({ queryKey: ["me"] });
            } catch (e) {
              setError(e instanceof ApiError ? e.message : "Try again in a moment.");
            } finally {
              setBusy(false);
            }
          }}
        >
          Apply now
        </Button>
      }
    />
  );
}
