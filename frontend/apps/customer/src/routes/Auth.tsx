import { homeApp, login, register, useAuthStore, useMe, type HomeApp } from "@kleim/api-client";
import { AuthLayout, RegisterForm, SignInForm, SkeletonList, type AccountRole } from "@kleim/ui";
import { useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";
import { Navigate, useNavigate, useSearchParams } from "react-router-dom";
import { ADMIN_URL, RIDER_URL, SELLER_URL } from "../lib/links";

/** Only same-site paths are accepted as the place to return to after signing in. */
function safeNext(value: string | null): string {
  return value && value.startsWith("/") && !value.startsWith("//") ? value : "/";
}

const APP_URLS: Record<Exclude<HomeApp, "customer">, string> = {
  admin: ADMIN_URL,
  seller: SELLER_URL,
  rider: RIDER_URL,
};

/**
 * Sends a signed-in person to their own app: staff, sellers and riders leave for theirs, shoppers
 * stay here. An explicit ``next`` wins, because they were sent to sign in from a shop page.
 */
function AfterSignIn({ next, explicit }: { next: string; explicit: boolean }) {
  const me = useMe();
  const app = explicit || !me.data ? "customer" : homeApp(me.data);
  const url = app === "customer" ? null : APP_URLS[app];
  useEffect(() => {
    if (url) window.location.replace(url);
  }, [url]);

  if (me.isError) return <Navigate to={next} replace />;
  if (!me.data || url) return <SkeletonList rows={3} />;
  return <Navigate to={next} replace />;
}

export function LoginScreen() {
  const [params] = useSearchParams();
  const status = useAuthStore((s) => s.status);
  const qc = useQueryClient();
  const next = safeNext(params.get("next"));

  if (status === "unknown") return <SkeletonList rows={3} />;
  if (status === "authenticated") return <AfterSignIn next={next} explicit={params.has("next")} />;
  return (
    <AuthLayout>
      <SignInForm
        title="Welcome back"
        subtitle="Sign in with your email and password."
        registerHref="/register"
        onSubmit={async (email, password) => {
          await login(email, password);
          await qc.invalidateQueries({ queryKey: ["me"] });
        }}
      />
    </AuthLayout>
  );
}

const ROLES: AccountRole[] = ["customer", "seller", "rider"];

export function RegisterScreen() {
  const [params] = useSearchParams();
  const status = useAuthStore((s) => s.status);
  const qc = useQueryClient();
  const navigate = useNavigate();
  const asked = params.get("role") as AccountRole | null;
  const defaultRole = asked && ROLES.includes(asked) ? asked : "customer";

  if (status === "unknown") return <SkeletonList rows={3} />;
  return (
    <AuthLayout
      heading="One account for everything Kleim."
      points={[
        "Shop from boutiques across Kampala",
        "Your phone number is saved for mobile money, so paying takes one tap",
        "Open a store or deliver with the same account",
      ]}
    >
      <RegisterForm
        defaultRole={defaultRole}
        signInHref="/login"
        onSubmit={async (values) => {
          await register(values);
          await qc.invalidateQueries({ queryKey: ["me"] });
          // Sellers and riders continue in their own app; the session carries over.
          if (values.role === "seller") window.location.assign(SELLER_URL);
          else if (values.role === "rider") window.location.assign(RIDER_URL);
          else navigate("/", { replace: true });
        }}
      />
    </AuthLayout>
  );
}
