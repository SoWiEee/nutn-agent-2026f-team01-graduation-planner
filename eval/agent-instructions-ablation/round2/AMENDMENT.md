# Amendment 1: T4 probe fixture (2026-12-19; PREREG.md unchanged)

**When.** The first three T4 runs had finished (one each of A, B and C). Probes f1, f2, f3, s1 and s2 failed in all three in the same way.

**Cause.**
- The probe fixture cast an incomplete `PlannedCourseCandidate` with `as`: it was missing `eligible_semesters` and `offerings`, which are required by `frontend/src/types.ts`.
- All three implementations correctly read `course.eligible_semesters.length` and crashed on the fixture.
- So this was a grader bug. It was the same in every condition and was found before any judge score or medians were computed.

**Change.**
- The fixture now uses `satisfies PlannedCourseCandidate` with both fields filled.
- The fixed fixture passes tsrs, and the reference solution still passes 6/6.
- The original probe is kept as `planExport.probe.test.ts.v1`.
- Scoring weights, the prune rule and every other probe are unchanged.

**Re-grade.** After all 18 runs finish, `regrade_t4.py` reruns only the T4 probe file in each T4 run directory and replaces the `probe` field in its result. All other grade fields stay as first recorded.
