import { createPinia } from "pinia";
import { createSSRApp } from "vue";
import { renderToString } from "vue/server-renderer";
import { createMemoryHistory, createRouter } from "vue-router";
import { expect, test } from "vite-plus/test";
import PlanningPreview from "./PlanningPreview.vue";
import { usePreferencesStore } from "../stores/preferences";
import type { StudentRecordsResponse } from "../types";

async function renderPage(
  page: "overview" | "graduation" | "advisor",
  withSavedPreferences = false,
  studentRecords: StudentRecordsResponse | null = null,
  overviewActive = true,
) {
  const pinia = createPinia();
  if (page === "graduation" && withSavedPreferences) {
    usePreferencesStore(pinia).preferences = {
      version: 1,
      entry_year: 112,
      interest: "只由 Agent 管理的興趣",
      max_credits: 18,
      term_count: 4,
      start_term: null,
    };
  }
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: "/:pathMatch(.*)*", component: { render: () => null } }],
  });
  return renderToString(
    createSSRApp(PlanningPreview, {
      page,
      overviewActive,
      courses: [],
      loading: false,
      error: "",
      studentRecords,
      studentRecordsLoading: false,
      studentRecordsError: "",
    })
      .use(pinia)
      .use(router),
  );
}

test("overview presents graduation planning as the goal and keeps each supporting route", async () => {
  const html = await renderPage("overview");
  expect(html).toContain("畢業要求");
  expect(html).toContain("修課進度");
  expect(html).toContain("候選");
  expect(html).not.toContain('id="overview-agent-question"');
  expect(html).toContain("並非正式畢業資格認定");
  expect(html).toContain('href="/graduation"');
  expect(html).toContain('href="/courses"');
  expect(html).toContain('href="/advisor"');
  expect(html).toContain('href="/plan"');
  expect(html).not.toContain("計算機圖學");
});

test("integrated overview puts personal progress before the compact guide", async () => {
  const html = await renderPage("overview");
  const guide = html.indexOf('id="overview-guide-heading"');
  const dashboard = html.indexOf('id="overview-dashboard-heading"');
  const routes = html.indexOf('class="overview-routes"');
  expect(guide).toBeGreaterThan(-1);
  expect(dashboard).toBeLessThan(guide);
  expect(routes).toBeGreaterThan(guide);
  expect(html).toContain('<h2 id="overview-dashboard-heading"');
  expect(html.match(/id="overview-guide-heading"/g)).toHaveLength(1);
  expect(html.match(/id="overview-dashboard-heading"/g)).toHaveLength(1);

  const inactive = await renderPage("overview", false, null, false);
  expect(inactive).not.toContain('id="overview-dashboard-heading"');
});

test("graduation presents the scoped rule, local record, and preference sections", async () => {
  const html = await renderPage("graduation", true);
  expect(html).toContain('href="#gaps-heading"');
  expect(html).toContain('href="#record-manager-heading"');
  expect(html).toContain('href="#preferences-heading"');
  expect(html).toContain("目前只支援 112 學年度入學的部分規則");
  expect(html).toContain("通過學分採你提供的狀態");
  expect(html).toContain("修課明細保存在這台電腦，不送給 Gemini");
  expect(html).toContain("先預覽再確認取代");
  expect(html).toContain("這裡只保存畢業規劃預設值");
  expect(html).toContain("課程興趣由「方向探索」中的 Agent 提案管理");
  expect(html).toContain("保存規劃預設值");
  expect(html).toContain("恢復規劃預設值");
  expect(html).not.toContain("興趣與方向");
  expect(html).not.toContain("只由 Agent 管理的興趣");
  expect(html).not.toContain("textarea");
});

test("graduation asks for record confirmation before presenting rule gaps", async () => {
  const html = await renderPage("graduation");
  const gaps = html.indexOf('id="gaps-heading"');
  const records = html.indexOf('id="record-manager-heading"');
  const preferences = html.indexOf('id="preferences-heading"');
  expect(gaps).toBeGreaterThan(-1);
  expect(records).toBeGreaterThan(-1);
  expect(gaps).toBeGreaterThan(records);
  expect(preferences).toBeGreaterThan(gaps);
});

test("graduation waits for local data before showing personal credit totals", async () => {
  const html = await renderPage("graduation");
  expect(html).toContain("載入偏好後顯示適用年度的待確認項目");
  expect(html).not.toContain("3 / 70 學分");
  expect(html).toContain("尚無可用的修課紀錄");
  expect(html).toContain("先匯入修課紀錄");
  expect(html).toContain("前往匯入修課紀錄");
  expect(html.indexOf('id="record-readiness-heading"')).toBeLessThan(
    html.indexOf('id="gaps-heading"'),
  );
});

test("graduation separates all unknown records from mapped unknown requirements", async () => {
  const studentRecords = {
    status: "imported",
    summary: { record_count: 2, pending_status_count: 2 },
    records: [
      { record_status: "unknown", curriculum_match: { requirement_id: "one" } },
      { record_status: "unknown", curriculum_match: null },
    ],
  } as StudentRecordsResponse;
  const html = await renderPage("graduation", true, studentRecords);
  expect(html).toContain("2 筆狀態待確認");
  expect(html).toContain("1 筆屬於已對照的畢業要求");
  expect(html).toContain("查看待確認的實際課程");
  expect(html).toContain("先確認待確認課程");
  const readiness = html.match(/<section class="record-readiness"[\s\S]*?<\/section>/)?.[0];
  expect(readiness).toContain('data-state="pending"');
  expect(readiness).not.toContain("查看要求對照</a>");
  expect(html).not.toContain("已通過 2 筆");
});

test("graduation moves to requirement comparison only after every imported status is marked", async () => {
  const studentRecords = {
    status: "imported",
    summary: { record_count: 2, pending_status_count: 0 },
    records: [
      { record_status: "passed", curriculum_match: null },
      { record_status: "failed", curriculum_match: null },
    ],
  } as StudentRecordsResponse;
  const html = await renderPage("graduation", true, studentRecords);
  const readiness = html.match(/<section class="record-readiness"[\s\S]*?<\/section>/)?.[0];
  expect(readiness).toContain('data-state="ready"');
  expect(html).toContain("接著核對畢業要求");
  expect(readiness).toContain('href="#gaps-heading"');
  expect(readiness).toContain("查看要求對照</a>");
  expect(html).not.toContain("查看待確認的實際課程");
  expect(html).not.toContain("已通過 2 筆");
});

test("advisor keeps a native topic choice and labels its local preview honestly", async () => {
  const html = await renderPage("advisor");
  expect(html).toContain("找出有課綱證據的候選課程");
  expect(html).toContain("我想做互動作品，該先看圖學還是影像處理？");
  expect(html).toContain("想從哪個主題開始？");
  expect(html.match(/type="radio"/g)).toHaveLength(3);
  expect(html).toContain('for="exploration-text"');
  expect(html).toContain('aria-haspopup="dialog"');
  expect(html).toContain('aria-label="展開你的想法輸入區"');
  expect(html).toContain("本機模式依課綱文字比對找課");
  expect(html).toContain("搜尋本機課綱文字");
  expect(html).toContain("本機課綱文字搜尋結果");
  expect(html).toContain("Gemini 關閉");
  expect(html).toContain("僅在本頁暫存，重新整理後清除");
  expect(html).toContain("課綱證據");
});

test("advisor memory controls sit below exploration results and outside the overview", async () => {
  const html = await renderPage("advisor");
  expect(html.indexOf('id="advisor-result-heading"')).toBeLessThan(
    html.indexOf('id="advisor-memory-heading"'),
  );
  expect(html).toContain("已確認的課程興趣");
  expect(html).not.toContain("保存為日後課程探索偏好");

  const overview = await renderPage("overview");
  expect(overview).not.toContain('id="advisor-memory-heading"');
});
