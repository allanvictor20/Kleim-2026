/**
 * Typed API client generated from docs/api/openapi.yaml (openapi-typescript + openapi-fetch).
 *
 * Access tokens live in memory only. The refresh token is an httpOnly cookie set by the API, so a
 * 401 triggers one silent refresh and a retry (API Specification §2.1).
 */
import createClient, { type Middleware } from "openapi-fetch";
import type { paths } from "./schema";
import { useAuthStore } from "./auth-store";

export const API_BASE = "/api/v1";

export interface ApiErrorBody {
  error: { code: string; message: string; details?: Record<string, unknown>; request_id: string };
}

export class ApiError extends Error {
  code: string;
  status: number;
  details: Record<string, unknown>;
  requestId: string;

  constructor(status: number, body: Partial<ApiErrorBody> | null) {
    const err = body?.error;
    super(err?.message ?? (status === 0 ? "You’re offline. Check your connection." : "Something went wrong"));
    this.code = err?.code ?? (status === 0 ? "NETWORK" : "INTERNAL_ERROR");
    this.status = status;
    this.details = err?.details ?? {};
    this.requestId = err?.request_id ?? "";
  }

  /** Field messages from VALIDATION_ERROR details. */
  fieldErrors(): Record<string, string> {
    const fields = (this.details.fields as { field: string; message: string }[] | undefined) ?? [];
    return Object.fromEntries(fields.map((f) => [f.field, f.message]));
  }
}

/** Pseudonymous per-tab id for interaction events (SDD §16.4); not personal data. */
export function sessionId(): string {
  try {
    let id = sessionStorage.getItem("kleim_sid");
    if (!id) {
      id = crypto.randomUUID();
      sessionStorage.setItem("kleim_sid", id);
    }
    return id;
  } catch {
    return "no-storage";
  }
}

let refreshing: Promise<boolean> | null = null;

/** Exchange the refresh cookie for a new access token. Concurrent callers share one request. */
export function refreshSession(): Promise<boolean> {
  if (!refreshing) {
    refreshing = (async () => {
      try {
        const res = await fetch(`${API_BASE}/auth/refresh`, {
          method: "POST",
          credentials: "include",
          headers: { "Content-Type": "application/json" },
          body: "{}",
        });
        if (!res.ok) {
          useAuthStore.getState().clear();
          return false;
        }
        const data = (await res.json()) as { access_token: string };
        useAuthStore.getState().setToken(data.access_token);
        return true;
      } catch {
        return false;
      } finally {
        setTimeout(() => {
          refreshing = null;
        }, 0);
      }
    })();
  }
  return refreshing;
}

const pending = new Map<string, Request>();

const authMiddleware: Middleware = {
  async onRequest({ request, id }) {
    const token = useAuthStore.getState().accessToken;
    if (token) request.headers.set("Authorization", `Bearer ${token}`);
    request.headers.set("X-Session-Id", sessionId());
    if (!request.url.includes("/auth/")) pending.set(id, request.clone());
    return request;
  },
  async onResponse({ response, id }) {
    const original = pending.get(id);
    pending.delete(id);
    if (response.status !== 401 || !original) return response;
    if (!(await refreshSession())) return response;
    const retry = original.clone();
    retry.headers.set("Authorization", `Bearer ${useAuthStore.getState().accessToken}`);
    return fetch(retry);
  },
};

export const api = createClient<paths>({ baseUrl: API_BASE, credentials: "include" });
api.use(authMiddleware);

/** Unwrap an openapi-fetch result: return data or throw ApiError. */
export async function call<T>(
  promise: Promise<{ data?: T; error?: unknown; response: Response }>,
): Promise<T> {
  let result: { data?: T; error?: unknown; response: Response };
  try {
    result = await promise;
  } catch {
    throw new ApiError(0, null);
  }
  if (!result.response.ok) throw new ApiError(result.response.status, result.error as ApiErrorBody);
  return result.data as T;
}

/** Plain fetch with auth and refresh, for multipart uploads and endpoints outside the schema. */
export async function request<T = unknown>(path: string, init: RequestInit = {}): Promise<T> {
  const doFetch = () => {
    const headers = new Headers(init.headers);
    const token = useAuthStore.getState().accessToken;
    if (token) headers.set("Authorization", `Bearer ${token}`);
    headers.set("X-Session-Id", sessionId());
    if (init.body && typeof init.body === "string" && !headers.has("Content-Type")) {
      headers.set("Content-Type", "application/json");
    }
    return fetch(path.startsWith("http") ? path : `${API_BASE}${path}`, {
      ...init,
      headers,
      credentials: "include",
    });
  };
  let res: Response;
  try {
    res = await doFetch();
    if (res.status === 401 && (await refreshSession())) res = await doFetch();
  } catch {
    throw new ApiError(0, null);
  }
  if (res.status === 204) return undefined as T;
  const body = res.headers.get("content-type")?.includes("json") ? await res.json() : null;
  if (!res.ok) throw new ApiError(res.status, body as ApiErrorBody);
  return body as T;
}

/** New UUID for Idempotency-Key headers (one per user action, reused on retry). */
export function newIdempotencyKey(): string {
  return crypto.randomUUID();
}
