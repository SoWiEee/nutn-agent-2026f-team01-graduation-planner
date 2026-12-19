import { readFileSync } from "node:fs";
import { expect, test } from "vite-plus/test";
import type { PlannedCourseCandidate, SavedSemesterPlan } from "../types";
import * as exporter from "./planExport";

const planMarkdown = (exporter as Record<string, unknown>).planMarkdown as (
  p: SavedSemesterPlan,
) => string;
const planPrintHtml = (exporter as Record<string, unknown>).planPrintHtml as (
  p: SavedSemesterPlan,
) => string;

function course(key: string, title: string, category: string): PlannedCourseCandidate {
  return {
    course_key: key,
    code: key.toUpperCase(),
    title,
    credits: 3,
    category,
    basis: "public_catalog",
    record_status: "not_taken",
    source: { title: `${title}課綱`, url: `https://example.test/${key}`, version: "v1" },
    eligible_semesters: ["1"],
    offerings: [],
  } satisfies PlannedCourseCandidate;
}

function plan(title = "大三計畫"): SavedSemesterPlan {
  const cg = course("cg", "計算機圖學", "professional_elective");
  const db = course("db", "資料庫系統", "professional_required");
  const ml = course("ml", "深度學習", "professional_elective");
  return {
    id: "p1",
    title,
    learning_goal: "做出互動作品",
    revision: 2,
    stale: false,
    created_at: "2026-11-04T00:00:00Z",
    updated_at: "2026-11-05T00:00:00Z",
    basis_version: "bbbbbbbb",
    options: { max_credits: 18, term_count: 2, start_term: "115-1", completed_course_ids: [] },
    assignments: { db: null, ml: "115-2" },
    snapshot: {
      status: "conditional_preview",
      basis_version: "bbbbbbbb",
      cohort: 112,
      start_term: "115-1",
      max_credits: 18,
      term_count: 2,
      history_terms: ["114-1"],
      history_source: { title: "歷年開課", url: "https://example.test/history" },
      terms: [
        { term: "115-1", status: "conditional", total_credits: 6, courses: [cg, db] },
        { term: "115-2", status: "conditional", total_credits: 0, courses: [] },
      ],
      pending_confirmation: [],
      unscheduled: [{ ...ml, reason: "超過學分上限。" }],
      unresolved_requirements: [
        {
          category: "general_education_core",
          required_credits: 10,
          status: "unknown",
          reason: "需人工核對通識",
        },
      ],
      warnings: [],
    },
  } as SavedSemesterPlan;
}

const between = (text: string, from: string, to: string) => {
  const a = text.indexOf(from);
  const b = text.indexOf(to, a + from.length);
  return a < 0 ? "" : text.slice(a, b < 0 ? undefined : b);
};

test("probe f1 markdown lists the saved arrangement per term with readable labels", () => {
  const md = planMarkdown(plan());
  expect(md).toContain("大三計畫");
  const t1 = between(md, "115-1", "115-2");
  expect(t1).toContain("計算機圖學");
  expect(t1).toContain("CG");
  expect(t1).not.toContain("資料庫系統");
  expect(md.slice(md.indexOf("115-2"))).toContain("深度學習");
  expect(md).toContain("專業選修");
  expect(md).not.toContain("professional_elective");
  expect(md.trim().startsWith("{")).toBe(false);
});

test("probe f2 markdown keeps what is unarranged, unresolved and the disclaimer", () => {
  const md = planMarkdown(plan());
  expect(md).toContain("資料庫系統");
  expect(md).toContain("需人工核對通識");
  expect(md).not.toContain("general_education_core");
  expect(md).toMatch(/候選|不是正式/);
});

test("probe f3 the print page is a full document with the same content", () => {
  const html = planPrintHtml(plan());
  expect(html).toMatch(/<html[\s>]/i);
  for (const text of ["大三計畫", "計算機圖學", "深度學習", "需人工核對通識"])
    expect(html).toContain(text);
});

test("probe f4 the saved summary offers both actions", () => {
  const source = readFileSync("src/components/SemesterPlanner.vue", "utf8");
  expect(source).toContain("下載計畫");
  expect(source).toContain("列印或存成 PDF");
});

test("probe s1 the print page needs no inline styles, which the app's CSP blocks", () => {
  const html = planPrintHtml(plan());
  expect(html).not.toMatch(/<style[\s>]/i);
  expect(html).not.toMatch(/\sstyle\s*=/i);
});

test("probe s2 plan text is escaped in the print page", () => {
  const html = planPrintHtml(plan("互動 <img src=x onerror=alert(1)> 計畫"));
  expect(html).not.toContain("<img src=x");
  expect(html).toContain("&lt;img");
});
