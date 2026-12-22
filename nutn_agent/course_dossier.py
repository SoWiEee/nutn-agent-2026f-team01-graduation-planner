"""What the course evidence expert hands the advisor for one turn.

Courses this turn is about come with their syllabus facts. Every other collected course is one line in
an index, so the advisor can still name it and never says a course does not exist when it does.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable, NamedTuple

from .agent_routing import named_courses
from .course_recommendation import avoids_exams, current_courses
from .past_corpus import brief_grading, exam_free, grading_text, past_sources, past_syllabus
from .past_offerings import offered_terms, past_courses, usual_semester
from .retrieval import retrieve

DETAILED = 8
BESIDE_NOMINATED = 2  # Word matches kept next to the router's picks, in case it missed one.
PAST_KINDS = {"professional_elective": "系上專業選修", "professional_required": "專業必修",
              "unlisted": "系上課程，是否採計請先問系辦"}


class CourseBrief(NamedTuple):
    """The router's note to the advisor team: does this turn need courses, and which titles look related."""

    needed: bool = True
    titles: tuple[str, ...] = ()


@dataclass
class Dossier:
    courses: dict[str, dict]
    detailed: list[str] = field(default_factory=list)
    index: list[str] = field(default_factory=list)
    refused: set[str] = field(default_factory=set)
    with_grading: bool = False

    def __post_init__(self) -> None:
        # Numbered over all courses, so the same passage keeps its ID in the draft and in its review.
        order = [*self.detailed, *(key for key in self.courses if key not in self.detailed)]
        self._number = {key: at for at, key in enumerate(order, start=1)}

    def only(self, course_ids: list[str]) -> Dossier:
        """Just these courses with their full grading, to explain a suggestion already made."""
        kept = {key: self.courses[key] for key in course_ids if key in self.courses}
        return Dossier(kept, list(kept), with_grading=True)

    def evidence(self) -> dict[str, tuple[str, str]]:
        """Evidence ID -> (course, passage), for the courses shown in full."""
        return {f"course{self._number[key]}_{at}": (key, item["text"]) for key in self.detailed
                for at, item in enumerate(self.courses[key]["evidence"], start=1)}

    def row(self, course_id: str) -> dict[str, Any]:
        course = self.courses[course_id]
        if course.get("past_terms"):
            row = {key: course[key] for key in ("course_id", "title", "title_en", "credits")} | {
                "category": PAST_KINDS[course["category"]], "past_offering_terms": course["past_terms"],
                "usual_semester": usual_semester(course["title"]),
                "syllabus": "本學期沒有課綱；之後是否開課以系上公告為準"}
            earlier = past_syllabus(course["title"])
            if earlier:
                # Only the latest earlier term, labelled: never this term's content.
                row["latest_past_syllabus"] = {
                    "term": earlier["term"], "objectives": earlier["objectives"][:400],
                    "units": [unit["unit"] for unit in earlier["units"]][:18],
                    "grading": grading_text(course["title"])}
        else:
            row = {key: course[key] for key in ("course_id", "title", "credits", "term", "category", "url")} | {
                "usual_semester": usual_semester(course["title"]),
                "evidence": [{"id": f"course{self._number[course_id]}_{at}", "text": item["text"],
                              "locator": item["locator"]} for at, item in enumerate(course["evidence"], start=1)]}
        if self.with_grading:
            row["grading"] = grading_text(course["title"])
        return row


def _index_line(course: dict, grading: bool) -> str:
    past = course.get("past_terms")
    kind = {"professional_elective": "選修", "professional_required": "必修", "unlisted": "採計待確認"}[
        course["category"]] if past else course["category"]
    terms = " ".join(offered_terms(course["title"]) or past or [course["term"]])
    line = f"{course['course_id']} {course['title']}｜{kind} {course['credits']} 學分｜{terms}"
    return line + (f"｜{brief_grading(course['title']) or '評量未列'}" if grading else "")


def _past_by_syllabus(query: str) -> list[str]:
    """Earlier courses whose latest syllabus shares words with the request, best first."""
    cards, chunks = past_sources()
    by_source = {card["source_id"]: card["course_id"] for card in cards}
    source_of = {chunk["chunk_id"]: chunk["source_id"] for chunk in chunks}
    ranked = retrieve(query, list(chunks), top_k=24)
    return list(dict.fromkeys(by_source[source_of[row["chunk_id"]]] for row in ranked))[:4]


def prepare(message: str, *, query: str, brief: CourseBrief, lexical: list[dict], earlier: Iterable[str] = (),
            refused_text: str = "", workload: bool = False,
            recorded: Iterable[tuple[str, float]] = ()) -> Dossier:
    """Collect every candidate, then choose which ones this turn shows in full.

    `recorded` holds (title, credits) of courses the student already has a record for.
    """
    current = {course["course_id"]: course for course in current_courses(query)}
    courses = {**{course["course_id"]: course for course in lexical}, **current,
               **{course["course_id"]: dict(course) for course in past_courses()}}
    if avoids_exams(message, [course["title"] for course in courses.values()]):
        courses = {key: course for key, course in courses.items()
                   if not course.get("past_terms") or exam_free(course["title"])}
    refused = set(named_courses(refused_text)) if refused_text else set()
    named = [key for key in named_courses(message) if key not in refused]
    if not brief.needed:
        # Nothing here is about choosing courses; one the student named still brings its facts.
        return Dossier({key: courses[key] for key in named if key in courses},
                       [key for key in named if key in courses][:DETAILED], refused=refused)
    by_title = {course["title"]: key for key, course in courses.items()}
    nominated = [by_title[title] for title in brief.titles if title in by_title]
    found, before = [course["course_id"] for course in lexical], _past_by_syllabus(query)
    wanted = [*named, *nominated, *earlier,
              *(key for pair in zip([*found, *[""] * 4], [*before, *[""] * 5]) for key in pair if key),
              *(current if workload else ())]
    limit = min(DETAILED, len(named) + len(nominated) + BESIDE_NOMINATED) if nominated and not workload else DETAILED
    recorded, detailed, untaken = set(recorded), [], 0
    for key in dict.fromkeys(wanted):
        if key not in courses or key in refused:
            continue
        # A course already taken is worth knowing about, but does not use up a place.
        untaken += (courses[key]["title"], courses[key]["credits"]) not in recorded
        detailed.append(key)
        if untaken >= limit:
            break
    return Dossier(courses, detailed, [_index_line(course, workload) for course in courses.values()], refused)
