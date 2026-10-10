import { login, register, useAuthStore } from "@kleim/api-client";
import { AuthLayout, RegisterForm, SignInForm, SkeletonList, type AccountRole } from "@kleim/ui";
import { useQueryClient } from "@tanstack/react-query";
import { Navigate, useNavigate, useSearchParams } from "react-router-dom";
import { RIDER_URL, SELLER_URL } from "../lib/links";

/** Only same-site paths are accepted as the place to return to after signing in. */
function safeNext(value: string | null): string {
  return value && value.startsWith("/") && !value.startsWith("//") ? value : "/";
}

export function LoginScreen() {
  const [params] = useSearchParams();
  const status = useAuthStore((s) => s.status);
  const qc = useQueryClient();
  const navigate = useNavigate();
  const next = safeNext(params.get("next"));

  if (status === "unknown") return <SkeletonList rows={3} />;
  if (status === "authenticated") return <Navigate to={next} replace />;
  return (
    <AuthLayout>
      <SignInForm
        title="Welcome back"
        subtitle="Sign in with your email and password."
        registerHref="/register"
        onSubmit={async (email, password) => {
          await login(email, password);
          await qc.invalidateQueries({ queryKey: ["me"] });
          navigate(next, { replace: true });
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
