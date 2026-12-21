import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5175,
    proxy: {
      // Le frontend appelle /api/* -> proxifié vers le backend FastAPI (8020).
      "/api": "http://127.0.0.1:8020",
    },
  },
});
