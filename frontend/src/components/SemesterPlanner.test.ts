// @vitest-environment happy-dom
import { createSSRApp } from "vue";
import { renderToString } from "vue/server-renderer";
import { createPinia } from "pinia";
import { createMemoryHistory, createRouter } from "vue-router";
import { expect, test } from "vite-plus/test";
import SemesterPlanner from "./SemesterPlanner.vue";
import { countCandidatesWithoutRecords } from "./semesterPlanStatus";
import { usePreferencesStore } from "../stores/preferences";

test("semester planner offers explicit local saving and a clear empty library", async () => {
  const html = await renderToString(
    createSSRApp(SemesterPlanner, { courses: [] }).use(createPinia()),
  );
  expect(html).toContain("已保存的計畫");
  expect(html).toContain("尚未保存計畫");
  // Data scope lives on the Sources page now, not repeated on every page.
  expect(html).not.toContain("不送至 Gemini");
  expect(html).toContain("建立候選規劃");
  expect(html).toContain("想安排幾個學期？");
  expect(html).toContain("留空時依最新歷年開課推算；未來實際開課待確認");
  expect(html).toMatch(/aria-describedby="[^"]*\bdefault-start-term\b[^"]*"/);
  expect(html).toContain('<p id="default-start-term"');
  expect(html).not.toContain("計畫已保存在本機");
  expect(html).not.toContain("確認刪除這份計畫");
});

test("candidate record gaps count both arranged and unarranged courses, not failed reports", () => {
  expect(
    countCandidatesWithoutRecords([
      { record_status: "no_matching_record" },
      { record_status: "reported_failed" },
      { record_status: "no_matching_record" },
    ]),
  ).toBe(2);
});

test("unsupported entry year blocks planning before submission and points to preferences", async () => {
  const pinia = createPinia();
  usePreferencesStore(pinia).preferences = {
    version: 1,
    entry_year: 113,
    interest: "",
    max_credits: 18,
    term_count: 4,
    start_term: null,
  };
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: "/:pathMatch(.*)*", component: { render: () => null } }],
  });
  const html = await renderToString(
    createSSRApp(SemesterPlanner, { courses: [] }).use(pinia).use(router),
  );
  const host = document.createElement("div");
  host.innerHTML = html;
  expect(host.querySelector<HTMLButtonElement>('button[type="submit"]')?.disabled).toBe(true);
  expect(host.querySelector(".planner-cohort-note")?.textContent).toContain("113 入學");
  expect(
    host.querySelector<HTMLAnchorElement>(".planner-cohort-note a")?.getAttribute("href"),
  ).toBe("/graduation#preferences-heading");
});
