import { expect, test } from "vite-plus/test";
import { decideSchedule, type ScheduleRequest } from "./scheduleRequest";

const graphics = { course_id: "computer-graphics", title: "計算機圖學" };
const mining = { course_id: "data-mining", title: "資料探勘" };
const chain = { course_id: "past:chain", title: "區塊鏈" };
const taken = { course_id: "algorithms", title: "演算法", taken: "已回報通過" };

const decide = (text: string, changes: Partial<ScheduleRequest> = {}) =>
  decideSchedule({
    text,
    route: {
      status: "routed",
      choice: { intent: "semester_plan" },
      message: "",
    } as ScheduleRequest["route"],
    gemini: true,
    developerMode: false,
    suggested: [graphics, mining],
    recent: [],
    blocked: [],
    references: [],
    catalog: [],
    view: () => null,
    ...changes,
  });

test("a course is previewed when the words point at exactly one", () => {
  expect(decide("第二門排進去")?.preview).toEqual(mining);
  expect(decide("把計算機圖學排進去，就這門")?.preview).toEqual(graphics);
  expect(decide("把它排進去", { discussed: chain })?.preview).toEqual(chain);
});

test("several possible courses are offered, and one that fits nothing is asked again", () => {
  expect(decide("那就直接排進下學期")?.options).toEqual([graphics, mining]);
  const missing = decide("第五門排進去");
  expect(missing?.text).toContain("找不到");
  expect(missing?.preview).toBeUndefined();
});

test("a course already taken is explained and never previewed", () => {
  const only = decide("把它排進去", { suggested: [taken] });
  expect(only?.text).toContain("你已經修過「演算法」，不重複排入。");
  expect(only?.preview).toBeUndefined();
  expect(decide("這兩門課都排進去", { suggested: [taken, mining] })?.options).toEqual([mining]);
});

test("a request for a whole plan is left to the planning page", () => {
  expect(decide("剩下的必修排進去")).toBeNull();
});
