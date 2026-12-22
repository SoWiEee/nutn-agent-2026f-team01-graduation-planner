"""Department courses with no syllabus this term but a public record of earlier offerings.

`past_elective_candidates` are the electives of the 112 table and may be recommended.
`past_courses` also holds required courses and recent courses the table does not list: a student can
ask about them, but they are never offered as an elective that counts.
"""

import json
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


@lru_cache(maxsize=1)
def past_elective_candidates() -> tuple[dict, ...]:
    """Course name, credits and the terms it ran. No syllabus text, so no claims about content."""
    rules = json.loads((ROOT / "data/planning/graduation_rules_112.json").read_text(encoding="utf-8"))
    offerings = json.loads((ROOT / "data/planning/course_offerings_history.json").read_text(
        encoding="utf-8"))["offerings"]
    registry = json.loads((ROOT / "data/source_registry.json").read_text(encoding="utf-8"))["sources"]
    with_syllabus = {row["course_title"] for row in registry}
    candidates = []
    for course in rules.get("professional_elective_courses", []):
        if course["title_zh"] in with_syllabus:
            continue
        runs = sorted((row for row in offerings
                       if row["title"] == course["title_zh"] and row["credits"] == course["credits"]),
                      key=lambda row: row["term"])
        if not runs:
            continue
        candidates.append({
            "course_id": f"past:{course['code']}", "title": course["title_zh"],
            "title_en": course.get("title_en", ""), "credits": course["credits"],
            "term": runs[-1]["term"], "category": "professional_elective",
            "url": runs[-1]["detail_url"], "evidence": [],
            "past_terms": sorted({row["term"] for row in runs}),
        })
    return tuple(candidates)


def current_term() -> str:
    registry = json.loads((ROOT / "data/source_registry.json").read_text(encoding="utf-8"))["sources"]
    return max(row["term"] for row in registry)


@lru_cache(maxsize=1)
def _department_terms() -> dict[str, tuple[str, ...]]:
    offerings = json.loads((ROOT / "data/planning/course_offerings_history.json").read_text(
        encoding="utf-8"))["offerings"]
    terms: dict[str, set[str]] = {}
    for row in offerings:
        if "course_dep_code=5900" in row["detail_url"]:
            terms.setdefault(row["title"], set()).add(row["term"])
    return {title: tuple(sorted(values)) for title, values in terms.items()}


def offered_terms(title: str) -> tuple[str, ...]:
    """The terms the department ran this course in."""
    return _department_terms().get(title, ())


def usual_semester(title: str) -> str:
    """Which half of the year the department has run this course in; never a promise that it will."""
    terms = offered_terms(title)
    halves = {term[-1] for term in terms}
    if not halves:
        return "沒有開課紀錄"
    label = "上、下學期都開過" if halves == {"1", "2"} else "只在上學期開過" if halves == {"1"} else "只在下學期開過"
    return f"{label}（{'、'.join(terms)}）"


@lru_cache(maxsize=1)
def past_courses() -> tuple[dict, ...]:
    """Every earlier course a question can be about: electives, required ones and unlisted recent ones."""
    rules = json.loads((ROOT / "data/planning/graduation_rules_112.json").read_text(encoding="utf-8"))
    history = json.loads((ROOT / "data/planning/course_offerings_history.json").read_text(encoding="utf-8"))
    registry = json.loads((ROOT / "data/source_registry.json").read_text(encoding="utf-8"))["sources"]
    electives = [{**course, "label": "系上選修"} for course in past_elective_candidates()]
    runs: dict[str, list[dict]] = {}
    for row in history["offerings"]:
        if "course_dep_code=5900" in row["detail_url"]:
            runs.setdefault(row["title"], []).append(row)
    known = {row["course_title"] for row in registry} | {course["title"] for course in electives}
    others = []

    def add(title: str, code: str, title_en: str, category: str, label: str, credits: float | None = None) -> None:
        rows = sorted(runs[title], key=lambda row: row["term"])
        known.add(title)
        others.append({
            "course_id": f"past:{code}", "title": title, "title_en": title_en,
            # A required course counts for what this cohort's table says, even if a later run offered more.
            "credits": rows[-1]["credits"] if credits is None else credits, "offered_credits": rows[-1]["credits"],
            "term": rows[-1]["term"], "category": category, "label": label, "url": rows[-1]["detail_url"],
            "evidence": [], "past_terms": sorted({row["term"] for row in rows}),
        })

    # The school no longer lists the removed ones as required for this cohort.
    amended = json.loads((ROOT / "data/planning/cohort_amendments_112.json").read_text(encoding="utf-8"))
    removed = {item["code"] for item in amended["removed_required"]}
    overrides = {item["code"]: item["credits"] for item in amended["credit_overrides"]}
    for course in rules["required_professional_courses"]["courses"]:
        if course["code"] not in removed and course["title_zh"] in runs and course["title_zh"] not in known:
            add(course["title_zh"], course["code"], course.get("title_en", ""), "professional_required", "必修",
                overrides.get(course["code"], course["credits"]))
    # The last two terms also had courses that the 112 table does not list.
    recent = history["covered_terms"][-3:-1]
    for title, rows in runs.items():
        last = max(rows, key=lambda row: row["term"])
        if title not in known and last["term"] in recent:
            add(title, f"{last['term']}-{last['course_code']}", "", "unlisted", "採計待確認")
    return (*electives, *others)
