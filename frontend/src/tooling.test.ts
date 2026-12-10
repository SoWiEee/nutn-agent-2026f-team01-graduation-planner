import { expect, test } from "vite-plus/test";
import pkg from "../package.json";

const code = import.meta.glob<string>(["./**/*.ts", "./**/*.vue", "../vite.config.ts"], {
  query: "?raw",
  import: "default",
  eager: true,
});

test("Vite+ wraps the test, lint and format tools instead of direct installs", () => {
  const deps = Object.keys({ ...pkg.dependencies, ...pkg.devDependencies });
  expect(deps.filter((d) => /^(vitest|oxlint|oxfmt|tsdown)$/.test(d))).toEqual([]);
});

test("code imports Vite and Vitest through vite-plus", () => {
  expect(Object.keys(code)).toContain("../vite.config.ts");
  const direct = Object.entries(code)
    .filter(([, text]) => /from\s+["'](vite|vitest)(\/[^"']*)?["']/.test(text))
    .map(([file]) => file);
  expect(direct).toEqual([]);
});
