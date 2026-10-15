import { createSSRApp } from "vue";
import { renderToString } from "vue/server-renderer";
import { createMemoryHistory, createRouter } from "vue-router";
import type { StudentRecordsResponse } from "../types";
import { expect, test } from "vite-plus/test";
import PlanningPreview from "./PlanningPreview.vue";

async function renderPage(
  page: "overview" | "graduation" | "advisor",
  studentRecords: StudentRecordsResponse = {
    status: "not_imported",
    source: null,
    captured_at: null,
    records: [],
    summary: {
      record_count: 0,
      mapped_count: 0,
      unmatched_count: 0,
      pending_status_count: 0,
      reported_passed_count: 0,
    },
    progress: {
      professional_required: { completed_credits: 0, completed_courses: 0, required_credits: 70 },
      professional_elective: { completed_credits: 0, completed_courses: 0, required_credits: 10 },
      college_core: { completed_credits: 0, completed_courses: 0, required_credits: 4 },
      general_education_core: { completed_credits: 0, completed_courses: 0, required_credits: 10 },
    },
    requirement_checklist: [],
    unresolved_requirements: [],
    storage: "local_only",
  },
) {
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
      studentRecords,
      studentRecordsLoading: false,
      studentRecordsError: "",
    }).use(router),
  );
}

test("overview presents graduation planning as the goal and keeps each supporting route", async () => {
  const html = await renderPage("overview");
  expect(html).toContain("畢業要求");
  expect(html).toContain("修課進度");
  expect(html).toContain("候選");
  expect(html).toContain("不是正式畢業資格認定");
  expect(html).toContain('href="/graduation"');
  expect(html).toContain('href="/courses"');
  expect(html).toContain('href="/advisor"');
  expect(html).toContain('href="/plan"');
  expect(html).not.toContain("計算機圖學");
});

test("graduation scopes progress to the partially verified 112 named rules", async () => {
  const html = await renderPage("graduation");
  expect(html).toContain('for="entrance-year"');
  expect(html).toContain('pattern="[0-9]{3}"');
  expect(html).toContain('for="graduation-notes"');
  expect(html).toContain('aria-labelledby="graduation-notes-dialog-title"');
  expect(html).toContain("以精確課名與學分對照具名專業課程、院核心與通識核心");
  expect(html).toContain("通識領域選修、自由選修、領域學程與非學分條件尚待分類或人工確認");
  expect(html).toContain("專業必修（使用者標示通過）");
  expect(html).toContain("個人已修紀錄");
  expect(html).toContain("畢業核對引擎");
});

test("graduation maps local iSTU rows without treating identity as a passed course", async () => {
  const html = await renderPage("graduation", {
    status: "imported",
    source: "iSTU_student_page",
    captured_at: "2026-10-14T00:00:00+00:00",
    records: [
      {
        term: "115-1",
        title: "資料結構",
        credits: 3,
        record_status: "unknown",
        match_status: "matched",
        curriculum_match: {
          code: "NN1018",
          title: "資料結構",
          category: "professional_required",
          requirement_id: "NN1018",
          basis: "exact_title_and_credits",
        },
        credit_mismatch_candidates: [],
      },
      {
        term: "115-1",
        title: "未列入課程表",
        credits: 2,
        record_status: "unknown",
        match_status: "unmatched",
        curriculum_match: null,
        credit_mismatch_candidates: [],
      },
    ],
    summary: {
      record_count: 2,
      mapped_count: 1,
      unmatched_count: 1,
      pending_status_count: 2,
      reported_passed_count: 0,
    },
    progress: {
      professional_required: { completed_credits: 0, completed_courses: 0, required_credits: 70 },
      professional_elective: { completed_credits: 0, completed_courses: 0, required_credits: 10 },
      college_core: { completed_credits: 0, completed_courses: 0, required_credits: 4 },
      general_education_core: { completed_credits: 0, completed_courses: 0, required_credits: 10 },
    },
    requirement_checklist: [
      {
        code: "NN1018",
        title: "資料結構",
        credits: 3,
        category: "professional_required",
        status: "awaiting_confirmation",
      },
    ],
    unresolved_requirements: [],
    storage: "local_only",
  });
  expect(html).toContain("個人修課紀錄與課程規則對照");
  expect(html).toContain("資料結構");
  expect(html).toContain("NN1018 資料結構 · 專業必修");
  expect(html).toContain("115-1 · 2 門 · 清單學分合計 5");
  expect(html).toContain("來源未提供，待確認");
  expect(html).toContain("待確認通過狀態");
});

test("graduation uses only user-supplied passed statuses for scoped professional totals", async () => {
  const html = await renderPage("graduation", {
    status: "imported",
    source: "iSTU_user_export",
    captured_at: "2026-10-14T00:00:00+00:00",
    records: [],
    summary: {
      record_count: 1,
      mapped_count: 1,
      unmatched_count: 0,
      pending_status_count: 0,
      reported_passed_count: 1,
    },
    progress: {
      professional_required: { completed_credits: 3, completed_courses: 1, required_credits: 70 },
      professional_elective: { completed_credits: 0, completed_courses: 0, required_credits: 10 },
      college_core: { completed_credits: 0, completed_courses: 0, required_credits: 4 },
      general_education_core: { completed_credits: 0, completed_courses: 0, required_credits: 10 },
    },
    requirement_checklist: [],
    unresolved_requirements: [],
    storage: "local_only",
  });
  expect(html).toContain("使用者標示通過");
  expect(html).toContain("3 / 70 學分");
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
