import { createPinia } from "pinia";
import { createSSRApp } from "vue";
import { renderToString } from "vue/server-renderer";
import { createMemoryHistory, createRouter } from "vue-router";
import { expect, test } from "vite-plus/test";
import PlanningPreview from "./PlanningPreview.vue";

async function renderPage(page: "overview" | "graduation" | "advisor") {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: "/:pathMatch(.*)*", component: { render: () => null } }],
  });
  return renderToString(
    createSSRApp(PlanningPreview, {
      page,
      courses: [],
      loading: false,
      error: "",
      studentRecords: null,
      studentRecordsLoading: false,
      studentRecordsError: "",
    })
      .use(createPinia())
      .use(router),
  );
}

test("overview presents graduation planning as the goal and keeps each supporting route", async () => {
  const html = await renderPage("overview");
  expect(html).toContain("畢業要求");
  expect(html).toContain("修課進度");
  expect(html).toContain("候選");
  expect(html).toContain("用一句話開始");
  expect(html).toContain('id="overview-agent-question"');
  expect(html).toContain("不呼叫 Gemini，也不讀取修課紀錄");
  expect(html).toContain("不是正式畢業資格認定");
  expect(html).toContain('href="/graduation"');
  expect(html).toContain('href="/courses"');
  expect(html).toContain('href="/advisor"');
  expect(html).toContain('href="/plan"');
  expect(html).not.toContain("計算機圖學");
});

test("graduation presents the scoped rule, local record, and preference sections", async () => {
  const html = await renderPage("graduation");
  expect(html).toContain('href="#gaps-heading"');
  expect(html).toContain('href="#record-manager-heading"');
  expect(html).toContain('href="#preferences-heading"');
  expect(html).toContain("目前只支援 112 學年度入學的部分規則");
  expect(html).toContain("通過學分採你提供的狀態");
  expect(html).toContain("載入偏好後顯示適用年度的待確認項目");
  expect(html).toContain("僅從本機匯入並保存");
  expect(html).toContain("課程問答與 Gemini 不會收到修課明細");
  expect(html).toContain("保存後供後續候選計畫填入預設值");
});

test("graduation reads gaps before records and preferences", async () => {
  const html = await renderPage("graduation");
  const gaps = html.indexOf('id="gaps-heading"');
  const records = html.indexOf('id="record-manager-heading"');
  const preferences = html.indexOf('id="preferences-heading"');
  expect(gaps).toBeGreaterThan(-1);
  expect(records).toBeGreaterThan(gaps);
  expect(preferences).toBeGreaterThan(records);
});

test("graduation waits for local data before showing personal credit totals", async () => {
  const html = await renderPage("graduation");
  expect(html).toContain("載入偏好後顯示適用年度的待確認項目");
  expect(html).not.toContain("3 / 70 學分");
});

test("advisor keeps a native topic choice and labels its local preview honestly", async () => {
  const html = await renderPage("advisor");
  expect(html).toContain("想從哪個主題開始？");
  expect(html.match(/type="radio"/g)).toHaveLength(3);
  expect(html).toContain('for="exploration-text"');
  expect(html).toContain('aria-labelledby="exploration-text-dialog-title"');
  expect(html).toContain("本機詞彙比對");
  expect(html).toContain("不會附帶修課紀錄或成績");
  expect(html).toContain("Gemini 關閉");
  expect(html).toContain("僅在本頁暫存，重新整理後清除");
  expect(html).toContain("課綱證據");
});
