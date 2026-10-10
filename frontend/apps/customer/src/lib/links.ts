/** Addresses of the other Kleim apps (set per environment; the defaults are the local dev servers). */
export const SELLER_URL: string = import.meta.env.VITE_SELLER_URL ?? "http://localhost:5174";
export const RIDER_URL: string = import.meta.env.VITE_RIDER_URL ?? "http://localhost:5175";
export const ADMIN_URL: string = import.meta.env.VITE_ADMIN_URL ?? "http://localhost:5176";
