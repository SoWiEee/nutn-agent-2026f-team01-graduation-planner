import { afterEach, expect, test } from "vite-plus/test";
import {
  MAX_GOAL_LENGTH,
  MAX_PLAN_COURSES,
  agentComparisonCourseIds,
  agentHandoffMessage,
  agentHandoffPage,
  clearAgentHandoff,
  clearAgentHandoffMessage,
  clearPlanSelection,
  explorationGoal,
  loadStudyTaskSelection,
  queuePlanCourse,
  queuePlanCourses,
  removePlanCourse,
  selectedPlanCourses,
  setAgentComparisonCourseIds,
  setAgentHandoff,
  setExplorationGoal,
} from "./planSelection";

const ids = (n: number) => Array.from({ length: n }, (_, i) => `c${i}`);

afterEach(() => {
  clearPlanSelection();
  clearAgentHandoff();
});

test("single add dedupes and stops at the cap", () => {
  queuePlanCourse("a");
  queuePlanCourse("a");
  expect(selectedPlanCourses.value).toEqual(["a"]);
  ids(40).forEach(queuePlanCourse);
  expect(selectedPlanCourses.value).toHaveLength(MAX_PLAN_COURSES);
});

test("bulk add dedupes, caps, and trims and caps the goal", () => {
  queuePlanCourse("c0");
  queuePlanCourses([...ids(40), "c0"], `  ${"x".repeat(600)}  `);
  expect(selectedPlanCourses.value).toEqual(ids(MAX_PLAN_COURSES));
  expect(explorationGoal.value).toBe("x".repeat(MAX_GOAL_LENGTH));
  queuePlanCourses([], "  hi ");
  expect(explorationGoal.value).toBe("hi");
});

test("remove and clear", () => {
  queuePlanCourses(["a", "b"], "goal");
  removePlanCourse("a");
  expect(selectedPlanCourses.value).toEqual(["b"]);
  clearPlanSelection();
  expect(selectedPlanCourses.value).toEqual([]);
  expect(explorationGoal.value).toBeNull();
});

test("load from a study task applies the same caps", () => {
  loadStudyTaskSelection([...ids(30), "c1"], `${"y".repeat(501)}`);
  expect(selectedPlanCourses.value).toHaveLength(MAX_PLAN_COURSES);
  expect(explorationGoal.value).toHaveLength(MAX_GOAL_LENGTH);
  loadStudyTaskSelection(["z"], null);
  expect(selectedPlanCourses.value).toEqual(["z"]);
  expect(explorationGoal.value).toBeNull();
});

test("goal setter normalizes and clears", () => {
  setExplorationGoal("  g ");
  expect(explorationGoal.value).toBe("g");
  setExplorationGoal(null);
  expect(explorationGoal.value).toBeNull();
});

test("handoff set, partial clear, full clear", () => {
  setAgentComparisonCourseIds(["a", "b"]);
  setAgentHandoff("msg", "courses");
  expect(agentHandoffMessage.value).toBe("msg");
  expect(agentHandoffPage.value).toBe("courses");
  expect(agentComparisonCourseIds.value).toEqual(["a", "b"]);
  clearAgentHandoffMessage();
  expect(agentHandoffMessage.value).toBe("");
  expect(agentHandoffPage.value).toBe("courses");
  clearAgentHandoff();
  expect(agentHandoffPage.value).toBeNull();
  expect(agentComparisonCourseIds.value).toEqual([]);
});

test("exposed views are read-only", () => {
  queuePlanCourse("a");
  // @ts-expect-error computed views have no setter
  selectedPlanCourses.value = [];
  // @ts-expect-error computed views have no setter
  explorationGoal.value = "x";
  expect(selectedPlanCourses.value).toEqual(["a"]);
  expect(explorationGoal.value).toBeNull();
});
