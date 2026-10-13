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
    createSSRApp(PlanningPreview, { page, courses: [], loading: false, error: "" }).use(router),
  );
}

test("overview separates available work from preparation without claiming a fixed course", async () => {
  const html = await renderPage("overview");
  expect(html).toContain("現在可使用");
  expect(html).toContain("先整理，尚未核對");
  expect(html).toContain("為單門課記下學期與備註");
  expect(html).toContain("不含個人已修學分或畢業規則");
  expect(html).not.toContain("計算機圖學");
});

test("graduation shows native labelled inputs and no invented credit figures", async () => {
  const html = await renderPage("graduation");
  expect(html).toContain('for="entrance-year"');
  expect(html).toContain('pattern="[0-9]{3}"');
  expect(html).toContain('for="graduation-notes"');
  expect(html).toContain('aria-labelledby="graduation-notes-dialog-title"');
  expect(html.match(/<dd\b[^>]*>無資料<\/dd>/g)).toHaveLength(4);
  expect(html).not.toMatch(/<dd\b[^>]*>\d/);
  expect(html).toContain("無法計算學分或判定畢業資格");
  expect(html).toContain("個人已修紀錄");
  expect(html).toContain("畢業核對引擎");
});

test("advisor keeps a native topic choice and labels its local preview honestly", async () => {
  const html = await renderPage("advisor");
  expect(html).toContain("想從哪個主題開始？");
  expect(html.match(/type="radio"/g)).toHaveLength(3);
  expect(html).toContain('for="exploration-text"');
  expect(html).toContain('aria-labelledby="exploration-text-dialog-title"');
  expect(html).toContain("不提供 AI 回答或方向推薦");
  expect(html).toContain("僅在本頁暫存，重新整理後清除");
  expect(html).toContain("整理後，這裡會顯示你選的主題與原文");
});
