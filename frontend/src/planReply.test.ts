import { expect, it } from "vite-plus/test";
import { creditLimitReply, planReply, requestedCreditLimit, type PlanView } from "./planReply";
import { asksToDownloadPlan, asksToSavePlan } from "./stores/planSave";

const view: PlanView = {
  saved: false,
  maxCredits: 15,
  terms: [
    { term: "115-2", credits: 12 },
    { term: "116-1", credits: 6 },
    { term: "116-2", credits: 0 },
  ],
  courses: [
    { title: "演算法", credits: 3, term: "116-1", semesters: ["1"] },
    { title: "程式設計(二)", credits: 3, term: "115-2", semesters: ["2"] },
    {
      title: "書報討論",
      credits: 1,
      term: null,
      semesters: [],
      reason: "尚無可核對的歷年開課學期。",
    },
  ],
};

it("says where a course is and why, instead of previewing it again", () => {
  const reply = planReply("演算法勒 沒看到", view);
  expect(reply).toContain("「演算法」已經排在 116-1");
  expect(reply).toContain("只在上學期開過");
  expect(planReply("為什麼程式設計（二）不是排在下學期？", view)).toContain("移到 116-2");
  expect(planReply("書報討論怎麼沒排", view)).toContain("尚無可核對");
});

it("answers workload and one-term questions from the plan's own credits", () => {
  expect(planReply("這樣會不會太重？", view)).toContain("115-2 12 學分、116-1 6 學分");
  expect(planReply("排爆一點 我想一學期畢業", view)).toContain("最快還是要兩個學期");
  expect(planReply("排課我完全不會 可以教我嗎", null)).toContain("分三步");
});

it("leaves other messages to the router", () => {
  for (const text of ["演算法期中考佔多少？", "幫我排下學期的課", "這門課在教什麼"])
    expect(planReply(text, view)).toBeNull();
});

it("reads a credit limit and stays inside the planner's range", () => {
  expect(requestedCreditLimit("每學期25學分")).toBe(25);
  expect(requestedCreditLimit("一學期修 18 學分會太多嗎")).toBeNull();
  expect(requestedCreditLimit("還差 20 學分")).toBeNull();
  expect(creditLimitReply(25, view)).toContain("先用 24 學分");
});

it("takes a bare save or download for the plan only on the plan page", () => {
  expect(asksToSavePlan("好啦存起來", true)).toBe(true);
  expect(asksToSavePlan("好啦存起來", false)).toBe(false);
  expect(asksToSavePlan("把我喜歡畫畫存起來", true)).toBe(false);
  expect(asksToSavePlan("把計畫存檔", false)).toBe(true);
  expect(asksToDownloadPlan("下載給我", true)).toBe(true);
  expect(asksToDownloadPlan("下載課綱", true)).toBe(false);
});
