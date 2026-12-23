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
  lint: {
    plugins: ["typescript", "unicorn", "oxc", "vitest", "vue"],
    // tsrs type-checks .ts files here; .vue files are checked by a second tsrs run in `vp run build`
    // (tsconfig.vue.json), since lint does not type-check them.
    options: { typeAware: true, typeCheck: true },
    rules: {
      "eslint/no-restricted-globals": [
        "error",
        { name: "fetch", message: "Use the shared request functions in src/api.ts." },
      ],
      "vue/no-import-compiler-macros": "error",
      "vitest/require-mock-type-parameters": "off",
    },
    overrides: [
      {
        files: ["src/api.ts"],
        rules: { "eslint/no-restricted-globals": "off" },
      },
      {
        files: ["**/*.test.ts"],
        rules: { "vitest/no-focused-tests": "error", "vitest/no-disabled-tests": "error" },
      },
      {
        files: ["src/components/StudyTaskBoard.test.ts"],
        // The mock asserts each request body in the corresponding method branch.
        rules: { "vitest/no-conditional-expect": "off" },
      },
    ],
  },
  plugins: [vue()],
  server: {
    proxy: {
      "/api": backendProxy,
      "/mcp": backendProxy,
    },
  },
});
