import { createPinia } from "pinia";
import { createSSRApp } from "vue";
import { renderToString } from "vue/server-renderer";
import { createMemoryHistory, createRouter } from "vue-router";
import { expect, test, vi } from "vite-plus/test";
import App from "./App.vue";
import { routes } from "./router";
import { useDisplayModeStore } from "./stores/displayMode";

test("course exploration keeps single-course choice and comparison near the question workspace", async () => {
  vi.stubGlobal("document", { title: "" });
  const router = createRouter({ history: createMemoryHistory(), routes });
  await router.push("/courses");
  await router.isReady();
  let html: string;
  try {
    html = await renderToString(createSSRApp(App).use(createPinia()).use(router));
  } finally {
    vi.unstubAllGlobals();
  }

  const choice = html.indexOf('id="course-catalog"');
  const comparison = html.indexOf('id="course-comparison-heading"');
  const question = html.indexOf('id="course-workspace"');
  expect(choice).toBeGreaterThan(-1);
  expect(comparison).toBeGreaterThan(choice);
  expect(question).toBeGreaterThan(comparison);
  expect(html).toContain("比較 2–4 門課");
  expect(html).toContain("選擇單門課提問");
});

test("User hides execution controls while Dev keeps them beside the course question", async () => {
  vi.stubGlobal("document", { title: "" });
  try {
    for (const developerMode of [false, true]) {
      const router = createRouter({ history: createMemoryHistory(), routes });
      await router.push("/courses");
      await router.isReady();
      const pinia = createPinia();
      useDisplayModeStore(pinia).developerMode = developerMode;
      const html = await renderToString(createSSRApp(App).use(pinia).use(router));
      expect(html).not.toContain("開發工作台");
      expect(html.includes("下一次提問的執行方式")).toBe(developerMode);
      expect(html).not.toContain("候選片段與排序分數");
    }
  } finally {
    vi.unstubAllGlobals();
  }
});
