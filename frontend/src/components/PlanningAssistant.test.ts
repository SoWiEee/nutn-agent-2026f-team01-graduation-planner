import { createSSRApp } from "vue";
import { renderToString } from "vue/server-renderer";
import { expect, test } from "vite-plus/test";
import PlanningAssistant from "./PlanningAssistant.vue";

test("normal mode starts with a labelled question and examples without Dev controls or quota copy", async () => {
  const html = await renderToString(
    createSSRApp(PlanningAssistant, { developerMode: false, courses: [] }),
  );

  expect(html).toContain('for="planning-question"');
  expect(html).toContain("幫我規劃下一學期的候選課程");
  expect(html).toContain("查詢112入學的畢業規則");
  expect(html).toContain("計算機圖學的課綱內容");
  expect(html).toContain("開始查詢");
  expect(html).not.toContain("執行方式（Dev）");
  expect(html).not.toContain("Gemini");
});

test("Dev mode exposes a manual-default executor choice", async () => {
  const html = await renderToString(
    createSSRApp(PlanningAssistant, { developerMode: true, courses: [] }),
  );

  expect(html).toContain("執行方式（Dev）");
  expect(html).toMatch(
    /<input data-slot="radio-input" type="radio" name="planning-executor" value="manual" checked/,
  );
  expect(html).toContain('value="langgraph"');
  expect(html).not.toContain("LIVE");
});
