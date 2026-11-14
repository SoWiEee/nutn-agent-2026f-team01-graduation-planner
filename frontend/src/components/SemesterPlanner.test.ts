import { createSSRApp } from "vue";
import { renderToString } from "vue/server-renderer";
import { createPinia } from "pinia";
import { expect, test } from "vite-plus/test";
import SemesterPlanner from "./SemesterPlanner.vue";
import { countCandidatesWithoutRecords } from "./semesterPlanStatus";

test("semester planner offers explicit local saving and a clear empty library", async () => {
  const html = await renderToString(
    createSSRApp(SemesterPlanner, { courses: [] }).use(createPinia()),
  );
  expect(html).toContain("已保存的計畫");
  expect(html).toContain("尚未保存計畫");
  expect(html).toContain("不送至 Gemini");
  expect(html).toContain("建立候選規劃");
  expect(html).toContain("設定候選範圍");
  expect(html).toContain("留空時依最新歷年開課推算；未來實際開課待確認");
  expect(html).toContain('aria-describedby="default-start-term"');
  expect(html.indexOf('id="default-start-term"')).toBeLessThan(html.indexOf("建立候選規劃"));
  expect(html).not.toContain("計畫已保存在本機");
  expect(html).not.toContain("確認刪除這份計畫");
});

test("candidate record gaps count both arranged and unarranged courses, not failed reports", () => {
  expect(
    countCandidatesWithoutRecords([
      { record_status: "no_matching_record" },
      { record_status: "reported_failed" },
      { record_status: "no_matching_record" },
    ]),
  ).toBe(2);
});
