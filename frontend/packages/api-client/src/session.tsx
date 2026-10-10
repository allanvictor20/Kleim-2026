import { QueryClient, useQuery, useQueryClient } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { useEffect } from "react";
import { ApiError, api, call, refreshSession, request } from "./client";
import { useAuthStore } from "./auth-store";
import type { components } from "./schema";

export type Me = components["schemas"]["MeOut"];

export function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 15_000,
        refetchOnWindowFocus: true,
        retry: (count, error) =>
          !(error instanceof ApiError && error.status >= 400 && error.status < 500) && count < 2,
      },
      mutations: { retry: false },
    },
  });
}

export async function login(email: string, password: string): Promise<void> {
  const data = await call(api.POST("/auth/login", { body: { email, password } }));
  if (data?.access_token) useAuthStore.getState().setToken(data.access_token);
}

export interface RegisterInput {
  full_name: string;
  email: string;
  phone: string;
  password: string;
  role: "customer" | "seller" | "rider";
}

export async function register(input: RegisterInput): Promise<void> {
  const data = await call(api.POST("/auth/register", { body: { ...input, accept_terms: true } }));
  if (data?.access_token) useAuthStore.getState().setToken(data.access_token);
}

/** Where sign-up lives: the landing page in the customer app. */
export const HOME_URL: string =
  (import.meta as { env?: Record<string, string> }).env?.VITE_HOME_URL ?? "http://localhost:5173";

export async function logout(): Promise<void> {
  try {
    await request("/auth/logout", { method: "POST", body: "{}" });
  } finally {
    useAuthStore.getState().clear();
  }
}

/** Current user; only runs once a session exists. */
export function useMe() {
  const status = useAuthStore((s) => s.status);
  return useQuery({
    queryKey: ["me"],
    queryFn: () => call(api.GET("/me")),
    enabled: status === "authenticated",
    staleTime: 60_000,
  });
}

export function hasRole(me: Me | undefined, role: string, approvedOnly = true): boolean {
  return !!me?.roles?.some((r) => r.role === role && (!approvedOnly || r.status === "approved"));
}

export type HomeApp = "admin" | "seller" | "rider" | "customer";

/**
 * Which app a person belongs in after signing in: staff first, then seller, rider, shopper.
 * Pending and paused sellers and riders count, because their own app shows the application status.
 */
export function homeApp(me: Me | undefined): HomeApp {
  if (["admin", "support", "finance"].some((r) => hasRole(me, r))) return "admin";
  if (hasRole(me, "seller", false)) return "seller";
  if (hasRole(me, "rider", false)) return "rider";
  return "customer";
}

/** Restores the session from the refresh cookie on first load. */
export function SessionBoundary({ children, fallback }: { children: ReactNode; fallback?: ReactNode }) {
  const status = useAuthStore((s) => s.status);
  const qc = useQueryClient();
  useEffect(() => {
    if (status === "unknown") {
      void refreshSession().then((ok) => {
        if (!ok) useAuthStore.getState().clear();
      });
    }
    if (status === "anonymous") qc.removeQueries({ queryKey: ["me"] });
  }, [status, qc]);
  if (status === "unknown") return <>{fallback ?? null}</>;
  return <>{children}</>;
}
