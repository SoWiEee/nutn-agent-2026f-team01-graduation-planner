// @vitest-environment happy-dom
import { createApp, h, nextTick, ref } from "vue";
import { createPinia } from "pinia";
import { afterEach, expect, test, vi } from "vite-plus/test";
import CourseComparison from "./CourseComparison.vue";
import { explorationGoal } from "../stores/planSelection";
import type { Course, CourseComparisonResponse } from "../types";

afterEach(() => {
  explorationGoal.value = null;
  vi.unstubAllGlobals();
});

test("comparison carries an edited goal and all compared courses to planning without saving", async () => {
  const courses = [
    { course_id: "a", title: "資料探勘" },
    { course_id: "b", title: "計算機圖學" },
  ] as Course[];
  const result: CourseComparisonResponse = {
    aspects: [],
    history_source: { title: "歷年開課", url: "https://example.test/history" },
    history_terms: [],
    history_basis: "title and credit",
    courses: courses.map((course) => ({
      course_id: course.course_id,
      title: course.title,
      title_en: "",
      offering_code: "",
      credits: 3,
      category: "系上選修",
      term: "115-1",
      rule_mapping: { status: "unresolved", cohort: 112 },
      historical_offerings: [],
      source: {
        source_id: course.course_id,
        title: "課綱",
        url: "https://example.test/course",
        version: "115-1",
      },
      evidence: [],
      aspect_coverage: {},
    })),
  };
  const requests: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string) => {
      requests.push(path);
      return Response.json(result);
    }),
  );
  explorationGoal.value = "想做互動作品";
  const handed: { ids: string[]; goal: string }[] = [];
  const root = document.createElement("div");
  document.body.append(root);
  const initialCourseIds = ref(["a", "b"]);
  const app = createApp({
    render: () =>
      h(CourseComparison, {
        courses,
        initialCourseIds: initialCourseIds.value,
        onAddCourses: (ids: string[], goal: string) => handed.push({ ids, goal }),
      }),
  }).use(createPinia());
  app.mount(root);
  try {
    root.querySelector<HTMLButtonElement>(".comparison-submit")!.click();
    await new Promise((resolve) => setTimeout(resolve, 0));
    await nextTick();
    const goal = root.querySelector<HTMLTextAreaElement>("#comparison-goal")!;
    expect(goal.value).toBe("想做互動作品");
    goal.value = "優先看有作品成果的課";
    goal.dispatchEvent(new Event("input"));
    await nextTick();
    [...root.querySelectorAll<HTMLButtonElement>(".comparison-next button")]
      .find((button) => button.textContent?.includes("2 門帶到"))!
      .click();
    expect(handed).toEqual([{ ids: ["a", "b"], goal: "優先看有作品成果的課" }]);
    expect(requests).toEqual(["/api/course-comparison"]);
    root.querySelector<HTMLButtonElement>(".comparison-toggle")!.click();
    await nextTick();
    root.querySelectorAll<HTMLButtonElement>('.comparison-options [role="checkbox"]')[1].click();
    await nextTick();
    expect(root.textContent).toContain("已選 1 / 4 門");
    expect(root.querySelector(".comparison-table-scroll")).toBeNull();
    root.querySelectorAll<HTMLButtonElement>('.comparison-options [role="checkbox"]')[1].click();
    await nextTick();
    root.querySelector<HTMLButtonElement>(".comparison-submit")!.click();
    await vi.waitFor(() => expect(root.querySelector(".comparison-next")).not.toBeNull());
    initialCourseIds.value = ["b"];
    await nextTick();
    root.querySelector<HTMLButtonElement>(".comparison-handoff button")!.click();
    await nextTick();
    expect(root.querySelector(".comparison-next")).toBeNull();
    expect(requests).toHaveLength(2);
  } finally {
    app.unmount();
    root.remove();
  }
});
