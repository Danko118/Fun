import { defineConfig } from "vite";
const target = process.env.FUN_BACKEND || "http://127.0.0.1:8080";
export default defineConfig({
  build: { assetsInlineLimit: 0 },
  server: {
    proxy: { "/tv": { target, ws: true }, "/shared": target, "/api": target, "/avatars": target, "/ws": { target, ws: true } },
  },
});
