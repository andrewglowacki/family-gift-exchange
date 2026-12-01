import { defineConfig } from "vite";
import vue from "@vitejs/plugin-vue";

export default defineConfig({
  plugins: [vue()],
  // Relative asset paths, so the build works at https://<user>.github.io/<repo>/ or any other path.
  base: "./",
  server: {
    port: 8000,
    host: true, // listen on all interfaces
    // Dev only: /api is forwarded to backend/dev_server.py, so the page and API share one origin and port,
    // and the app works from any device that can reach port 8000.
    proxy: { "/api": { target: "http://127.0.0.1:8787", rewrite: (p) => p.replace(/^\/api/, "") } },
  },
  preview: { port: 8000, host: true },
});
