import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const api = process.env.VITE_API_PROXY ?? "http://localhost:8000";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5174,
    proxy: {
      "/api": { target: api, changeOrigin: true, ws: true },
      "/uploads": { target: api, changeOrigin: true },
    },
  },
  build: { target: "es2020", sourcemap: false, chunkSizeWarningLimit: 400 },
});
