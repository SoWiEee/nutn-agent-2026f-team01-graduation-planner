import { describe, expect, it } from "vite-plus/test";
import {
  arrangementError,
  keepPlacements,
  moveBlock,
  moveByName,
  suggestedAssignments,
} from "./planArrangement";
import type { PlannedCourseCandidate } from "./types";

const course = (title: string, credits = 3, semesters = ["1", "2"]) =>
  ({
    course_key: title,
    title,
    credits,
    eligible_semesters: semesters,
  }) as PlannedCourseCandidate;
const graphics = course("計算機圖學");
const vision = course("電腦視覺", 3, ["2"]);
const mining = course("資料探勘");
const project = course("專題製作", 6);
const term = (name: string, courses: PlannedCourseCandidate[]) => ({
  term: name,
  status: "conditional" as const,
  total_credits: 0,
  courses,
});
const plan = {
  max_credits: 6,
  terms: [term("115-1", [graphics]), term("115-2", [vision]), term("116-1", [])],
  unscheduled: [
    { ...mining, reason: "" },
    { ...project, reason: "" },
  ],
};
const start = suggestedAssignments(plan);

describe("plan arrangement", () => {
  it.each([
    ["to a term with room", graphics, "115-2", null],
    ["out of the plan", graphics, null, null],
    ["to where it already is", graphics, "115-1", "same_place"],
    ["when it is already unscheduled", mining, null, "same_place"],
    ["to a semester without past offerings", vision, "116-1", "not_offered"],
    ["to a term outside the plan", graphics, "117-1", "unknown_term"],
    ["past the credit limit", project, "115-1", "over_limit"],
  ])("judges a move %s", (_label, item, target, expected) => {
    expect(moveBlock(plan, start, item, target)).toBe(expected);
  });

  it("only asks the term a course moves into to have room", () => {
    const crowded = { ...start, 專題製作: "115-1" };
    expect(arrangementError(plan, crowded)).toContain("超過學分上限");
    // Moving something else, or easing the crowded term, stays possible.
    expect(moveByName(plan, crowded, { course: "資料探勘", target: "116-1" }).to).toBe("116-1");
    const eased = moveByName(plan, crowded, { course: "計算機圖學", target: null });
    expect(arrangementError(plan, eased.assignments)).toBe("");
    expect(eased.credits).toEqual(["115-1 從 9 改為 6 學分"]);
    expect(() => moveByName(plan, crowded, { course: "資料探勘", target: "115-1" })).toThrow(
      "115-1 將超過 6 學分",
    );
  });

  it("reads 下學期 as the term after the course's own", () => {
    expect(moveByName(plan, start, { course: "圖學", target: "下學期" })).toMatchObject({
      from: "115-1",
      to: "115-2",
      credits: ["115-1 從 3 改為 0 學分", "115-2 從 3 改為 6 學分"],
    });
    expect(() => moveByName(plan, start, { course: "資料探勘", target: "下學期" })).toThrow(
      "目標學期不在目前計畫內",
    );
  });

  it("asks which course when a name fits several, and prefers the exact title", () => {
    const similar = {
      ...plan,
      terms: [term("115-1", [course("程式設計"), course("程式設計實習")]), term("115-2", [])],
      unscheduled: [],
    };
    const placed = suggestedAssignments(similar);
    expect(moveByName(similar, placed, { course: "程式設計", target: "115-2" }).course.title).toBe(
      "程式設計",
    );
    expect(() => moveByName(similar, placed, { course: "程式", target: "115-2" })).toThrow(
      "程式設計、程式設計實習",
    );
    expect(() => moveByName(similar, placed, { course: "微積分", target: "115-2" })).toThrow(
      "沒有「微積分」",
    );
  });

  it("keeps earlier placements first and counts the ones that no longer fit", () => {
    const kept = keepPlacements(plan, { 計算機圖學: "115-2", 專題製作: "115-2", 資料探勘: null });
    expect(kept).toEqual({
      assignments: { 計算機圖學: "115-2", 專題製作: null, 資料探勘: null, 電腦視覺: "115-2" },
      conflicts: 1,
    });
  });
});
