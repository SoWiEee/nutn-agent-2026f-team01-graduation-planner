import { createSSRApp } from "vue";
import { renderToString } from "vue/server-renderer";
import { createPinia } from "pinia";
import { expect, test } from "vite-plus/test";
import CourseComparison from "./CourseComparison.vue";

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
  expect(html).toContain("選 2–4 門課");
  expect(html).toContain("計算機圖學");
  expect(html).toContain("資料探勘");
  expect(html).toContain("已選 2 / 4 門");
  expect(html).toContain("不影響單門課提問");
});
