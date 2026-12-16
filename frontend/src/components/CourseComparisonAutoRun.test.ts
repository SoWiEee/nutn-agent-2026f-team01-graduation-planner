// @vitest-environment happy-dom
import { createApp, h, nextTick, ref } from "vue";
import { createPinia } from "pinia";
import { expect, test, vi } from "vite-plus/test";
import CourseComparison from "./CourseComparison.vue";
import type { Course } from "../types";

test("explicit user handoffs compare once after catalog loads, with manual fallback for unknown IDs", async () => {
  const courses = ref<Course[]>([]);
  const ids = ref(["a", "b", "a"]);
  const fetchMock = vi.fn(async () =>
    Response.json({
      aspects: [],
      courses: [],
      history_terms: [],
      history_source: { title: "", url: "" },
    }),
  );
  vi.stubGlobal("fetch", fetchMock);
  const host = document.createElement("div");
  document.body.append(host);
  const app = createApp({
    render: () =>
      h(CourseComparison, { courses: courses.value, initialCourseIds: ids.value, autoRun: true }),
  }).use(createPinia());
  app.mount(host);
  try {
    expect(fetchMock).not.toHaveBeenCalled();
    courses.value = [
      { course_id: "a", title: "A" },
      { course_id: "b", title: "B" },
    ] as Course[];
    await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));
    await nextTick();
    courses.value = [...courses.value];
    await nextTick();
    expect(fetchMock).toHaveBeenCalledTimes(1);
    ids.value = ["a", "missing"];
    await nextTick();
    expect(fetchMock).toHaveBeenCalledTimes(1);
  } finally {
    app.unmount();
    host.remove();
    vi.unstubAllGlobals();
  }
});
