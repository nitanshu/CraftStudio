import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  base: "/static/dist/",
  build: {
    outDir: "../static/dist",
    emptyOutDir: true,
    sourcemap: false,
  },
  server: {
    port: 5173,
    proxy: {
      "/api": "http://127.0.0.1:8090",
      "/projects": "http://127.0.0.1:8090",
      "/simple-videos": "http://127.0.0.1:8090",
      "/outputs": "http://127.0.0.1:8090",
      "/static": "http://127.0.0.1:8090",
    },
  },
});
