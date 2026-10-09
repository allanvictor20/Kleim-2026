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

export async function requestOtp(phone: string): Promise<void> {
  await call(api.POST("/auth/otp/request", { body: { phone } }));
}

export async function verifyOtp(phone: string, code: string): Promise<{ is_new_user?: boolean }> {
  const data = await call(api.POST("/auth/otp/verify", { body: { phone, code } }));
  if (data?.access_token) useAuthStore.getState().setToken(data.access_token);
  return data ?? {};
}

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
