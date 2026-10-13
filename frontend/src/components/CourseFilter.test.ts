import { createSSRApp } from "vue";
import { renderToString } from "vue/server-renderer";
import { expect, test } from "vite-plus/test";
import CourseFilter from "./CourseFilter.vue";

test("course filter uses native radios with a named group and selected value", async () => {
  const html = await renderToString(createSSRApp(CourseFilter, { modelValue: "required" }));
  expect(html).toContain('role="radiogroup"');
  expect(html).toContain('aria-label="修課屬性"');
  expect(html.match(/type="radio"/g)).toHaveLength(3);
  expect(html.match(/checked/g)).toHaveLength(1);
  expect(html).toMatch(/<input(?=[^>]*value="required")(?=[^>]*checked)[^>]*>/);
  expect(html).toContain("全部課程");
  expect(html).toContain("必修課");
  expect(html).toContain("選修課");
});

test("course filter disables each option during a query", async () => {
  const html = await renderToString(
    createSSRApp(CourseFilter, { modelValue: "all", disabled: true }),
  );
  expect(html.match(/ disabled/g)).toHaveLength(3);
});
