import type { PlannedCourseCandidate } from "../types";

export function countCandidatesWithoutRecords(
  courses: Pick<PlannedCourseCandidate, "record_status">[],
): number {
  return courses.filter((course) => course.record_status === "no_matching_record").length;
}
