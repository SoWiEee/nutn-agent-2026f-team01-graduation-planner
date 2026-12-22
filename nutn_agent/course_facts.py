"""Answers about 112 required courses from the course table and the public offering history.

Most required courses have no syllabus here, so a question about one cannot go to the syllabus Q&A.
When a course runs, its credits and whether it is required are known, and need no model.
"""

from __future__ import annotations

from functools import lru_cache
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
SEASONS = {"上": "1", "下": "2"}
# Scheduling, comparing and exam questions belong to other parts of the app.
_OTHER_TASK = re.compile(r"排|移|安排|比較|加進|放進|計畫|規劃|畢業|成績|幾分")
_TIMING = re.compile(
    r"(?:什麼時候|何時|哪(?:個|一)?(?:個)?學期|幾年級|多久).{0,8}(?:開|修)|(?:開|修).{0,4}(?:什麼時候|何時|哪(?:個)?學期)"
    r"|還會(?:再)?開|(?:有|會)開(?:課)?嗎|開在哪|上學期還是下學期|when.{0,30}(?:offered|open|take)", re.IGNORECASE)
_PROPERTY = re.compile(r"必修|選修|學分|難|內容|教什麼|學什麼|考試|評量|評分|作業|先修|重修|課綱|在(?:上|教|學)什麼")


@lru_cache(maxsize=1)
def required_courses() -> dict[str, dict]:
    """Current 112 required courses by title, with their table term and the terms each one ran."""
    planning = ROOT / "data/planning"
    rules = json.loads((planning / "graduation_rules_112.json").read_text(encoding="utf-8"))
    amended = json.loads((planning / "cohort_amendments_112.json").read_text(encoding="utf-8"))
    history = json.loads((planning / "course_offerings_history.json").read_text(encoding="utf-8"))
    registry = json.loads((ROOT / "data/source_registry.json").read_text(encoding="utf-8"))
    removed = {item["code"] for item in amended["removed_required"]}
    credits = {item["code"]: item["credits"] for item in amended["credit_overrides"]}
    syllabi = {row["course_title"] for row in registry["sources"]}
    return {
        course["title_zh"]: {
            "title": course["title_zh"],
            "credits": credits.get(course["code"], course["credits"]),
            "table_term": course["term"],
            "past_terms": sorted({row["term"] for row in history["offerings"]
                                  if row["title"] == course["title_zh"]}),
            "covered_terms": history["covered_terms"],
            "has_syllabus": course["title_zh"] in syllabi,
        }
        for course in rules["required_professional_courses"]["courses"] if course["code"] not in removed
    }


def _named(text: str) -> dict | None:
    plain = text.replace("（", "(").replace("）", ")")
    named = [course for title, course in required_courses().items() if title in plain]
    return max(named, key=lambda course: len(course["title"])) if named else None


def unlisted_required_course(text: str) -> bool:
    """The message names a required course that has no syllabus here."""
    course = _named(text)
    return course is not None and not course["has_syllabus"]


def next_chance(course: dict) -> str:
    """The first term after the known ones that falls in the course's usual semester."""
    year, semester = (int(part) for part in course["covered_terms"][-1].split("-"))
    season = int(SEASONS.get(course["table_term"][-1:], "1"))
    return f"{year}-2" if season == 2 and semester == 1 else f"{year + 1}-{season}"


def next_chance_text(course: dict) -> str:
    """The usual next term, plus an earlier one when the course has also run in that semester."""
    chance = next_chance(course)
    year, semester = (int(part) for part in course["covered_terms"][-1].split("-"))
    following = f"{year}-2" if semester == 1 else f"{year + 1}-1"
    if following == chance:
        return chance
    off_season = [term for term in course["past_terms"] if term[-1] == following[-1]]
    return f"{chance}，但 {off_season[-1]} 也開過，{following} 可以先留意" if off_season else chance


def course_fact_reply(text: str) -> str | None:
    """Reply to a question about one required course, or None when another part should answer."""
    course = _named(text)
    if course is None or _OTHER_TASK.search(text):
        return None
    timing = bool(_TIMING.search(text))
    if not timing and (course["has_syllabus"] or not _PROPERTY.search(text)):
        return None
    covered = course["covered_terms"]
    lines = [f"「{course['title']}」是 112 入學的專業必修，{course['credits']} 學分，"
             f"課程表排在{course['table_term']}。"]
    if course["past_terms"]:
        lines.append(f"開課紀錄（{covered[0]} 到 {covered[-1]}）裡，它在 {'、'.join(course['past_terms'])} 開過。")
    else:
        lines.append(f"開課紀錄（{covered[0]} 到 {covered[-1]}）裡沒看到同名的課。")
    chance = next_chance(course)
    lines.append(f"依課程表，下次通常在 {next_chance_text(course)}。能不能開成以當期課表為準。")
    season = chance[-1]
    recent = [term for term in covered if term[-1] == season][-2:]
    if not set(recent) & set(course["past_terms"]):
        lines.append(f"不過 {'、'.join(recent)} 都沒看到同名的課，可能改了課名，重修或抵免前請先問系辦。")
    if re.search(r"難|內容|教什麼|學什麼|考試|評量|評分|作業|課綱", text) and not course["has_syllabus"]:
        lines.append("這門課的課綱沒有收錄，難度和評量方式我沒有依據，建議問授課老師或修過的同學。")
    return "".join(lines)
