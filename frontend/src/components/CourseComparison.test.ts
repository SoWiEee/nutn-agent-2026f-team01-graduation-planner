// @vitest-environment happy-dom
import { createApp, createSSRApp, nextTick } from "vue";
import { renderToString } from "vue/server-renderer";
import { createPinia } from "pinia";
import { expect, test, vi } from "vite-plus/test";
import CourseComparison from "./CourseComparison.vue";
import { compareCourses } from "../api";
import type { Course, CourseComparisonResponse } from "../types";

vi.mock("../api", () => ({ compareCourses: vi.fn() }));

const longTitle =
  "跨域計算機圖學與互動媒體專題".repeat(12) + "AdvancedComputerGraphicsAndVisualization".repeat(5);
const longEvidence = "FinalProjectDemoPresentationAndRenderingPipelineWithoutSpaces".repeat(25);

function courses(): Course[] {
  return Array.from({ length: 5 }, (_, index) => ({
    course_id: `course-${index}`,
    title: index === 0 ? longTitle : `課程 ${index}`,
    title_en:
      index === 0 ? "AdvancedComputerGraphicsAndVisualization".repeat(5) : `Course ${index}`,
    course_code: `1590${index}`,
    credits: 3,
    category: "系上選修",
    term: "115-1",
    url: `https://example.test/course-${index}`,
  }));
}

function comparison(ids: string[]): CourseComparisonResponse {
  const catalog = courses();
  return {
    aspects: ["final_outcome"],
    history_source: { title: "歷年課表", url: "https://example.test/history" },
    history_terms: ["114-1"],
    history_basis: "exact title and credit; course codes remain distinct",
    courses: ids.map((id) => {
      const course = catalog.find((item) => item.course_id === id)!;
      return {
        course_id: id,
        title: course.title,
        title_en: course.title_en,
        offering_code: course.course_code,
        credits: 3,
        category: course.category,
        term: course.term,
        rule_mapping: { status: "unresolved", cohort: 112 },
        historical_offerings: [],
        source: { source_id: id, title: "官方課綱", url: course.url, version: "115-1" },
        evidence: [
          {
            chunk_id: `${id}-outcome`,
            source_id: id,
            locator: "第 18 週",
            text: longEvidence,
            supported_aspects: ["final_outcome"],
          },
        ],
        aspect_coverage: { final_outcome: true },
      };
    }),
  };
}

function mountComparison(initialCourseIds: string[]) {
  const host = document.createElement("div");
  document.body.append(host);
  const app = createApp(CourseComparison, { courses: courses(), initialCourseIds }).use(
    createPinia(),
  );
  app.mount(host);
  return {
    host,
    dispose: () => {
      app.unmount();
      host.remove();
      vi.clearAllMocks();
    },
  };
}

test("course comparison offers public offerings and bounds selection instructions", async () => {
  const html = await renderToString(
    createSSRApp(CourseComparison, {
      courses: [
        {
          course_id: "computer-graphics",
          title: "計算機圖學",
          title_en: "Computer Graphics",
          course_code: "159024",
          credits: 3,
          category: "系上選修",
          term: "115-1",
          url: "https://example.test/graphics",
        },
        {
          course_id: "data-mining",
          title: "資料探勘",
          title_en: "Data Mining",
          course_code: "159029",
          credits: 3,
          category: "系上選修",
          term: "115-1",
          url: "https://example.test/data-mining",
        },
      ],
      initialCourseIds: ["computer-graphics", "data-mining"],
    }).use(createPinia()),
  );
  expect(html).toContain("並排比較官方課綱");
  expect(html).toContain("選取 2–4 門課");
  expect(html).toContain("計算機圖學");
  expect(html).toContain("資料探勘");
  expect(html).toContain("已選 2 / 4 門");
  expect(html).toContain("最多選 4 門，至少選 2 門即可比較");
});

test("comparison limits checkbox selection to four and keeps long names and source evidence accessible", async () => {
  const { host, dispose } = mountComparison(["course-0", "course-1", "course-2", "course-3"]);
  try {
    const boxes = [
      ...host.querySelectorAll<HTMLButtonElement>('.comparison-options [role="checkbox"]'),
    ];
    expect(boxes).toHaveLength(5);
    expect(boxes.slice(0, 4).every((box) => box.getAttribute("aria-checked") === "true")).toBe(
      true,
    );
    expect(boxes[4].disabled).toBe(true);
    expect(host.textContent).toContain("已選 4 / 4 門");
    boxes[3].focus();
    expect(document.activeElement).toBe(boxes[3]);
    boxes[3].click();
    await nextTick();
    expect(boxes[3].getAttribute("aria-checked")).toBe("false");
    expect(boxes[4].disabled).toBe(false);
    boxes[4].closest("label")!.click();
    await nextTick();
    expect(boxes[4].getAttribute("aria-checked")).toBe("true");
    expect(host.textContent).toContain("已選 4 / 4 門");
    const ids = ["course-0", "course-1", "course-2", "course-4"];
    vi.mocked(compareCourses).mockResolvedValue(comparison(ids));
    host.querySelector<HTMLButtonElement>(".comparison-submit")!.click();
    await vi.waitFor(() => expect(compareCourses).toHaveBeenCalledWith(ids));
    await vi.waitFor(() =>
      expect(host.querySelectorAll(".comparison-table-scroll thead th")).toHaveLength(5),
    );
    expect(host.querySelector(".comparison-table-scroll table")?.getAttribute("style")).toContain(
      "992px",
    );
    expect(host.querySelector(".comparison-table-scroll thead")?.textContent).toContain(longTitle);
    expect(host.textContent).toContain(longEvidence);
    expect(
      host.querySelectorAll<HTMLAnchorElement>(
        ".comparison-table-scroll a[href^='https://example.test/course-']",
      ),
    ).toHaveLength(8);
    expect(host.textContent).toContain("涵蓋學期內沒有精確課名與學分紀錄");
    const trigger = host.querySelector(".comparison-toggle");
    expect(trigger?.getAttribute("aria-expanded")).toBe("false");
    const panel = host.querySelector(".comparison-picker");
    expect(!panel || panel.hasAttribute("inert") || panel.hasAttribute("hidden")).toBe(true);
  } finally {
    dispose();
  }
});

test("comparison renders an empty response without inventing a course or source", async () => {
  const { host, dispose } = mountComparison(["course-0", "course-1"]);
  try {
    vi.mocked(compareCourses).mockResolvedValue(comparison([]));
    host.querySelector<HTMLButtonElement>(".comparison-submit")!.click();
    await vi.waitFor(() => expect(host.textContent).toContain("0 門課"));
    expect(host.querySelectorAll(".comparison-table-scroll thead th")).toHaveLength(1);
    expect(
      host.querySelectorAll(".comparison-table-scroll a[href^='https://example.test/course-']"),
    ).toHaveLength(0);
    expect(host.textContent).not.toContain(longEvidence);
  } finally {
    dispose();
  }
});
