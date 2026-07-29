import { defineConfig } from "vite";
import vue from "@vitejs/plugin-vue";

// In production the SPA is served by nginx, which also proxies /api, /admin
// and /casdoor. For local `npm run dev` we proxy the API to the app container.
export default defineConfig({
  plugins: [vue()],
  server: {
    port: 5173,
    proxy: {
      "/api": { target: "http://localhost:8000", changeOrigin: true },
      "/admin": { target: "http://localhost:8000", changeOrigin: true },
    },
  },
  build: {
    outDir: "dist",
  },
});
