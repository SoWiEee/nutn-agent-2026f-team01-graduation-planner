import type { PlannedCourseCandidate, SemesterPlanResponse } from "./types";

/** Where each course sits: a term such as "116-1", or null when it is left unscheduled. */
export type Assignments = Record<string, string | null>;
type Plan = Pick<SemesterPlanResponse, "terms" | "unscheduled" | "max_credits">;
export type MoveBlock = "unknown_term" | "same_place" | "not_offered" | "over_limit";

export function planCandidates(plan: Plan) {
  return [...plan.terms.flatMap((term) => term.courses), ...plan.unscheduled];
}

/** Whether past offerings support this course in the term's semester. */
export function offeredIn(
  course: Pick<PlannedCourseCandidate, "eligible_semesters">,
  term: string,
) {
  return course.eligible_semesters.includes(term.split("-")[1]!);
}

/** The placement the planner itself suggested. */
export function suggestedAssignments(plan: Plan): Assignments {
  return {
    ...Object.fromEntries(
      plan.terms.flatMap((term) => term.courses.map((course) => [course.course_key, term.term])),
    ),
    ...Object.fromEntries(plan.unscheduled.map((course) => [course.course_key, null])),
  };
}

export function arrangeTerms(plan: SemesterPlanResponse, assignments: Assignments) {
  const candidates = planCandidates(plan);
  return plan.terms.map((term) => {
    const courses = candidates.filter((course) => assignments[course.course_key] === term.term);
    return {
      ...term,
      courses,
      total_credits: courses.reduce((total, course) => total + course.credits, 0),
    };
  });
}

function creditsIn(plan: Plan, assignments: Assignments, term: string) {
  return planCandidates(plan).reduce(
    (total, course) => total + (assignments[course.course_key] === term ? course.credits : 0),
    0,
  );
}

/** Why a course cannot go to a term, or null. Only the term it moves into has to have room. */
export function moveBlock(
  plan: Plan,
  assignments: Assignments,
  course: PlannedCourseCandidate,
  target: string | null,
): MoveBlock | null {
  if (target !== null && !plan.terms.some((term) => term.term === target)) return "unknown_term";
  if (target === (assignments[course.course_key] ?? null)) return "same_place";
  if (target === null) return null;
  if (!offeredIn(course, target)) return "not_offered";
  return creditsIn(plan, assignments, target) + course.credits > plan.max_credits
    ? "over_limit"
    : null;
}

/** What has to be corrected before the arrangement can be saved, or an empty string. */
export function arrangementError(plan: Plan, assignments: Assignments) {
  if (plan.terms.some((term) => creditsIn(plan, assignments, term.term) > plan.max_credits))
    return "有學期超過學分上限，請調整後再保存。";
  const misplaced = planCandidates(plan).some((course) => {
    const term = assignments[course.course_key];
    return term && !offeredIn(course, term);
  });
  return misplaced ? "有課程放在沒有開課的上或下學期，請調整後再保存。" : "";
}

/** Fit earlier placements into a rebuilt plan; they take their room before any new course does. */
export function keepPlacements(plan: Plan, previous: Assignments) {
  const suggested = suggestedAssignments(plan);
  const assignments: Assignments = {};
  const all = planCandidates(plan);
  const fits = (course: PlannedCourseCandidate, term: string) =>
    moveBlock(plan, assignments, course, term) === null;
  let conflicts = 0;
  for (const course of all.filter((item) => item.course_key in previous)) {
    const term = previous[course.course_key] ?? null;
    const kept = term !== null && fits(course, term);
    assignments[course.course_key] = kept ? term : null;
    if (term !== null && !kept) conflicts += 1;
  }
  for (const course of all.filter((item) => !(item.course_key in previous))) {
    const term = suggested[course.course_key];
    assignments[course.course_key] = term && fits(course, term) ? term : null;
  }
  return { assignments, conflicts };
}

function findCourse(plan: Plan, name: string) {
  const matches = planCandidates(plan).filter((course) => course.title.includes(name));
  const exact = matches.filter((course) => course.title === name);
  const found = exact.length === 1 ? exact : matches;
  if (!found.length)
    throw new Error(`這份計畫裡沒有「${name}」，可能已經修過、正在修，或還沒加進來。`);
  if (found.length > 1)
    throw new Error(
      `有好幾門課都像「${name}」：${found.map((course) => course.title).join("、")}。你要調整哪一門？`,
    );
  return found[0]!;
}

/** A move asked for in words. Returns the new arrangement, or throws an Error the student can read. */
export function moveByName(
  plan: Plan,
  assignments: Assignments,
  move: { course: string; target: string | null },
) {
  const course = findCourse(plan, move.course);
  const from = assignments[course.course_key] ?? null;
  let to = move.target;
  if (to === "下學期") {
    const index = plan.terms.findIndex((term) => term.term === from);
    to = index >= 0 ? (plan.terms[index + 1]?.term ?? "") : "";
  }
  const block = moveBlock(plan, assignments, course, to);
  if (block)
    throw new Error(
      {
        unknown_term: "目標學期不在目前計畫內，請指定計畫中的學期。",
        same_place: "這門課已在該位置，沒有需要保存的調整。",
        not_offered: "該學期缺少這門課的歷年開課依據，請改選其他學期。",
        over_limit: `${to} 將超過 ${plan.max_credits} 學分，請先調整其他課程。`,
      }[block],
    );
  const after: Assignments = { ...assignments, [course.course_key]: to };
  const credits = plan.terms
    .map(({ term }) => ({
      term,
      before: creditsIn(plan, assignments, term),
      after: creditsIn(plan, after, term),
    }))
    .filter((change) => change.before !== change.after)
    .map((change) => `${change.term} 從 ${change.before} 改為 ${change.after} 學分`);
  return { course, from, to, assignments: after, credits };
}
