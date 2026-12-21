"""Department electives with no syllabus this term but a public record of earlier offerings."""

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
