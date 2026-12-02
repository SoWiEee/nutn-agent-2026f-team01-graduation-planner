"""Disposable synthetic comparison of global vs per-course ordering.

Run: uv run --locked python scripts/compare_course_priorities.py
This is not a product planner mode and never reads private student files.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import TypedDict

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nutn_agent.semester_planner import build_semester_plan


RECORDS = {
    "status": "imported", "source": "synthetic", "progress": {"professional_elective": {"completed_credits": 10}},
    "requirement_checklist": [
        {"code": "NN1001", "title": "微積分(一)", "credits": 3,
         "category": "professional_required", "status": "no_matching_record"},
    ],
    "unresolved_requirements": [],
}
HISTORY = {
    "source": {"title": "Synthetic offering history", "url": "https://example.test/history"},
    "covered_terms": ["115-1"],
    "offerings": [
        {"term": "115-1", "course_code": "159001", "title": "微積分(一)", "credits": 3,
         "detail_url": "https://example.test/required"},
        {"term": "115-1", "course_code": "159024", "title": "計算機圖學", "credits": 3,
         "detail_url": "https://example.test/graphics"},
        {"term": "115-1", "course_code": "159025", "title": "資料結構", "credits": 3,
         "detail_url": "https://example.test/data-structures"},
    ],
}
class PlanOptions(TypedDict):
    history: dict
    start_term: str
    term_count: int
    max_credits: int
    selected_course_ids: list[str]


OPTIONS: PlanOptions = {"history": HISTORY, "start_term": "116-1", "term_count": 1, "max_credits": 3,
                        "selected_course_ids": ["computer-graphics", "data-structures"]}


def summarize(plan: dict) -> dict:
    return {
        "scheduled": [course["course_key"] for term in plan["terms"] for course in term["courses"]],
        "unscheduled": [{"course_key": course["course_key"], "reason": course["reason"]}
                        for course in plan["unscheduled"]],
    }


def per_course_prototype(plan: dict) -> dict:
    """Reorder the same verified candidate pool; keep exact term/credit constraints."""
    candidates = [course for term in plan["terms"] for course in term["courses"]] + plan["unscheduled"]
    requested = ["public:data-structures", "public:computer-graphics"]
    rank = {key: index for index, key in enumerate(requested)}
    candidates.sort(key=lambda course: rank.get(course["course_key"], len(rank)))
    term = plan["terms"][0]["term"]
    semester = term.split("-")[1]
    scheduled = []
    unscheduled = []
    total = 0
    for course in candidates:
        if semester in course["eligible_semesters"] and total + course["credits"] <= plan["max_credits"]:
            scheduled.append(course["course_key"])
            total += course["credits"]
        else:
            reason = ("無相同學期的歷年開課依據。" if semester not in course["eligible_semesters"]
                      else "合成的單學期學分上限不足。")
            unscheduled.append({"course_key": course["course_key"], "reason": reason})
    return {"requested_order": requested, "scheduled": scheduled, "unscheduled": unscheduled}


def main() -> None:
    required = build_semester_plan(RECORDS, **OPTIONS)
    selected = build_semester_plan(RECORDS, **OPTIONS, priority_policy="selected_first")
    prototype = per_course_prototype(selected)
    assert summarize(required)["scheduled"] == ["professional_required:NN1001"]
    assert summarize(selected)["scheduled"] == ["public:computer-graphics"]
    assert prototype["scheduled"] == ["public:data-structures"]
    print(json.dumps({
        "status": "SIMULATED_PASS", "scope": "disposable per-course ordering prototype; not a product mode",
        "fixture": {"student": "synthetic", "term": "116-1", "max_credits": 3,
                    "same_public_history": "115-1 for all three courses", "selected_course_ids": OPTIONS["selected_course_ids"]},
        "global_required_first": summarize(required),
        "global_selected_first": summarize(selected),
        "per_course_prototype": prototype,
        "limits": ["One synthetic semester and three courses; no student records or Gemini calls.",
                   "Priority changes order only; it cannot verify future offerings, prerequisites, or graduation credit."],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
