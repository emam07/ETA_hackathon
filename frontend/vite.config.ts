import path from "node:path";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
  server: {
    host: true,
    port: 3000,
    strictPort: true,
    watch: {
      // Reliable file watching inside Docker on Windows/macOS bind mounts.
      usePolling: true,
    },
    proxy: {
      // Fallback for local (non-Docker) dev; in Docker the app calls
      // VITE_API_BASE (http://localhost:8000) directly with CORS.
      "/api": {
        target: "http://localhost:8000",
        changeOrigin: true,
      },
    },
  },
});
