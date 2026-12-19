import { expect, test } from "vite-plus/test";
import type { PlannedCourseCandidate, SavedSemesterPlan } from "../types";
import { planFileName, planMarkdown, planPrintHtml } from "./planExport";

function course(key: string, title: string, credits: number): PlannedCourseCandidate {
  return {
    course_key: key,
    code: key.toUpperCase(),
    title,
    credits,
    category: "專業選修",
    basis: "public_catalog",
    source: { title: `${title}課綱`, url: `https://example.test/${key}`, version: "v1" },
    record_status: "not_taken",
  } as PlannedCourseCandidate;
}

function plan(): SavedSemesterPlan {
  const graphics = course("cg", "計算機圖學", 3);
  const db = course("db", "資料庫系統", 3);
  const ml = course("ml", "深度學習", 3);
  return {
    id: "p1",
    title: "互動 <作品> 計畫",
    learning_goal: "做出互動作品",
    revision: 2,
    stale: false,
    created_at: "2026-11-04T00:00:00Z",
    updated_at: "2026-11-05T00:00:00Z",
    basis_version: "b".repeat(8),
    options: { max_credits: 18, term_count: 2, start_term: "115-1", completed_course_ids: [] },
    // The student moved 資料庫系統 out of the plan and pulled 深度學習 in.
    assignments: { db: null, ml: "115-2" },
    snapshot: {
      status: "conditional_preview",
      basis_version: "b".repeat(8),
      cohort: 112,
      start_term: "115-1",
      max_credits: 18,
      term_count: 2,
      history_terms: ["114-1"],
      history_source: { title: "歷年開課", url: "https://example.test/history" },
      terms: [
        { term: "115-1", status: "conditional", total_credits: 6, courses: [graphics, db] },
        { term: "115-2", status: "conditional", total_credits: 0, courses: [] },
      ],
      pending_confirmation: [],
      unscheduled: [{ ...ml, reason: "超過學分上限。" }],
      unresolved_requirements: [
        { category: "通識", required_credits: 10, status: "unknown", reason: "需人工核對" },
      ],
      warnings: [],
    },
  };
}

test("the readable plan follows the student's saved arrangement, not the first draft", () => {
  const markdown = planMarkdown(plan());
  expect(markdown).toContain("## 115-1 學期 · 3 學分\n\n- 計算機圖學（CG） · 3 學分 · 專業選修");
  expect(markdown).toContain("## 115-2 學期 · 3 學分\n\n- 深度學習（ML）");
  expect(markdown).toContain("## 暫不安排\n\n- 資料庫系統（DB）");
  expect(markdown).toContain("- 通識：需人工核對");
  expect(markdown).toContain("學習目標：做出互動作品");
  expect(markdown).toContain("不是正式選課或畢業資格認定");
  expect(markdown).toContain("計算機圖學課綱：https://example.test/cg");
});

test("the print page escapes plan text and file names stay safe", () => {
  const html = planPrintHtml(plan());
  expect(html).toContain("<h1>互動 &lt;作品&gt; 計畫</h1>");
  expect(html).not.toContain("<作品>");
  // The print window inherits the app's CSP, so styles come from a same-origin file, never inline.
  expect(html).not.toContain("<style");
  expect(html).toContain('<link rel="stylesheet" href="/plan-print.css">');
  expect(planFileName(plan(), "md")).toBe("互動-作品-計畫.md");
});
