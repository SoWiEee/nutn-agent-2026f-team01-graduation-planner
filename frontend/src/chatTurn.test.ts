import { describe, expect, it } from "vite-plus/test";
import { decideTurn, notebookCommand } from "./chatTurn";
import type { PlanView } from "./planReply";

const view: PlanView = {
  saved: false,
  maxCredits: 18,
  terms: [
    { term: "115-2", credits: 3 },
    { term: "116-1", credits: 0 },
  ],
  courses: [{ title: "計算機圖學", credits: 3, term: "115-2", semesters: ["1", "2"] }],
};
const chat = { choiceMade: true, onPlanPage: false, taskOpen: false, planView: () => view };
const unread = () => {
  throw new Error("the plan was read");
};

describe("who handles a chat message", () => {
  it.each([
    ["我不想活了", "support"],
    ["記住我不想活了", "support"],
    ["計算機圖學在學什麼？", "router"],
    ["記住我喜歡 3D 圖學", "memory"],
    ["把我的興趣改成電腦視覺", "memory"],
    ["記下我想試試圖學作品", "notebook"],
    ["繼續上次的探索", "notebook"],
    ["幫我保存修課計畫", "plan-save"],
    ["下載我的修課計畫", "plan-download"],
    ["把計算機圖學移到 116-1", "plan-edit"],
    ["每學期最多 15 學分", "router"],
    ["課好多好痛苦，把計算機圖學移到 116-1", "router"],
  ])("%s → %s", (text, by) => {
    expect(decideTurn(text, { ...chat, planView: unread }).by).toBe(by);
  });

  it.each([
    ["存起來", "plan-save"],
    ["下載", "plan-download"],
    ["每學期最多 15 學分", "credit-limit"],
    ["計算機圖學排在哪個學期？", "plan-answer"],
    ["我想找跟影像有關的課", "router"],
  ])("on the plan page: %s → %s", (text, by) => {
    expect(decideTurn(text, { ...chat, onPlanPage: true }).by).toBe(by);
  });

  it("asks about Gemini before anything but support", () => {
    const unsettled = { ...chat, choiceMade: false, onPlanPage: true, planView: unread };
    for (const text of ["記下我想試試圖學作品", "記住我喜歡圖學", "存起來", "計算機圖學在學什麼？"])
      expect(decideTurn(text, unsettled)).toEqual({ by: "consent" });
    expect(decideTurn("我不想活了", unsettled)).toEqual({ by: "support" });
  });

  it("does not change a credit limit without a plan on screen", () => {
    const empty = { ...chat, onPlanPage: true, planView: () => null };
    expect(decideTurn("每學期最多 15 學分", empty).by).not.toBe("credit-limit");
  });
});

it("reads notebook commands, and follow-ups only while an exploration is open", () => {
  expect(notebookCommand("幫我記下：先做圖學小作品", false)).toEqual({
    kind: "create",
    content: "先做圖學小作品",
  });
  expect(notebookCommand("加入行動明天試做光照", true)).toMatchObject({ kind: "add_action" });
  expect(notebookCommand("記錄回顧我完成立方體了", true)).toMatchObject({ kind: "review" });
  expect(notebookCommand("下一步可以怎麼做？", false)).toBeNull();
  expect(notebookCommand("下一步可以怎麼做？", true)).toMatchObject({ kind: "discuss" });
});
