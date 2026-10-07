import vue from "@vitejs/plugin-vue";
import { defineConfig } from "vite-plus";

const backendProxy = {
  target: "http://127.0.0.1:8765",
  changeOrigin: true,
  headers: { origin: "http://127.0.0.1:8765" },
};

// https://vite.dev/config/
export default defineConfig({
  fmt: {},
  lint: {},
  plugins: [vue()],
  server: {
    proxy: {
      "/api": backendProxy,
      "/mcp": backendProxy,
    },
  },
});
