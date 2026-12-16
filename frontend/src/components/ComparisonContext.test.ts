// @vitest-environment happy-dom
import { createApp, nextTick } from "vue";
import { createPinia } from "pinia";
import { expect, test } from "vite-plus/test";
import CourseComparison from "./CourseComparison.vue";
import { comparisonIds, comparisonTitles, setComparisonContext } from "../stores/comparisonContext";
import type { Course } from "../types";

test("comparison selections and the edited goal remain available after navigation", async () => {
  const courses = [
    { course_id: "a", title: "資料探勘" },
    { course_id: "b", title: "計算機圖學" },
  ] as Course[];
  const host = document.createElement("div");
  document.body.append(host);
  let app = createApp(CourseComparison, { courses, initialCourseIds: ["a", "b"] }).use(
    createPinia(),
  );
  app.mount(host);
  try {
    await nextTick();
    expect(comparisonTitles.value).toEqual(["資料探勘", "計算機圖學"]);
    expect(comparisonIds.value).toEqual(["a", "b"]);
    app.unmount();
    app = createApp(CourseComparison, { courses }).use(createPinia());
    app.mount(host);
    await nextTick();
    expect(host.textContent).toContain("已選 2 / 4 門");
    host.querySelector<HTMLButtonElement>(".comparison-toggle")!.click();
    await nextTick();
    host.querySelectorAll<HTMLButtonElement>('.comparison-options [role="checkbox"]')[1].click();
    await nextTick();
    expect(comparisonTitles.value).toEqual(["資料探勘"]);
  } finally {
    app.unmount();
    host.remove();
    setComparisonContext([], "", []);
  }
});
