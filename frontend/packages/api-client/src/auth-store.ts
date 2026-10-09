import { create } from "zustand";

export type SessionStatus = "unknown" | "anonymous" | "authenticated";

interface AuthState {
  accessToken: string | null;
  status: SessionStatus;
  setToken: (token: string) => void;
  clear: () => void;
}

/** In-memory only: no tokens in localStorage (CONTRIBUTING §5). */
export const useAuthStore = create<AuthState>((set) => ({
  accessToken: null,
  status: "unknown",
  setToken: (token) => set({ accessToken: token, status: "authenticated" }),
  clear: () => set({ accessToken: null, status: "anonymous" }),
}));
