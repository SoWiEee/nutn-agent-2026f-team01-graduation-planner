"""Course-QA chunks built from full public syllabi: this term's, and the latest earlier one of other courses.

Each chunk states which term it is from, so the RAG answer and its citations never pass an
earlier term off as this one. Text is taken from the public syllabus as saved by
scripts/import_past_syllabi.py; nothing here is summarised or inferred.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path

from .past_offerings import past_courses

ROOT = Path(__file__).resolve().parents[1]


@lru_cache(maxsize=2)
def _syllabi(name: str = "past") -> dict[str, dict]:
    path = ROOT / f"data/planning/{name}_syllabi.json"
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return {row["title"]: row for row in data["courses"] if not row.get("error")}


def past_syllabus(title: str) -> dict | None:
    return _syllabi().get(title)


_WEEKLY_EXAM = re.compile(
    r"(?:期[中末]考|考試|小考|抽考|筆試|測驗)(?!報告)|\bquiz|\bexam(?:s|ination)?\b|\bmidterm\b(?!\s*project)", re.IGNORECASE)


def exam_free(title: str) -> bool:
    """True when neither the grading nor the weekly plan lists an exam; unknown grading is not exam free."""
    syllabus = _syllabi("current").get(title) or _syllabi().get(title) or {"units": []}
    # 資料探勘 grades a 「Midterm Project」 but its week 9 says written exam.
    if any(_WEEKLY_EXAM.search(" ".join(str(value) for value in unit.values())) for unit in syllabus["units"]):
        return False
    return _grading_without(title, r"考|quiz|exam|test|測驗|midterm|final(?! oral)")


def homework_free(title: str) -> bool:
    """True when the whole saved grading lists no homework or coursework handed in along the way."""
    return _grading_without(
        title, r"作業|平時|平常|homework|assignment|exercise|練習|自主學習|心得|reflection|實驗|程式|implementation", notes=True)


def _grading_without(title: str, pattern: str, notes: bool = False) -> bool:
    syllabus = _syllabi("current").get(title) or _syllabi().get(title)
    if not syllabus:
        return False
    # 「期中考 Midterm Project」 is handed in, not sat.
    graded = [row["item"] for row in syllabus["grading"] if not re.search("project", row["item"], re.IGNORECASE)]
    # Notes explain 平時成績 (作業…), but also talk about exams a course does not have (make-up rules).
    if notes or not syllabus["grading"]:
        graded.append(syllabus["grading_note"])
    text = " ".join(graded)
    return bool(syllabus["grading"] or text.strip()) and not re.search(pattern, text, re.IGNORECASE)


def grading_text(title: str) -> str:
    """The grading passage of the saved syllabus, or an empty string."""
    syllabus = _syllabi("current").get(title) or _syllabi().get(title)
    return next((chunk["text"] for chunk in _section_chunks("", syllabus)
                 if chunk["supported_aspects"] == ["assessment"]), "") if syllabus else ""


def brief_grading(title: str) -> str:
    """Only the graded items and their share, for comparing many courses at once."""
    syllabus = _syllabi("current").get(title) or _syllabi().get(title)
    return "、".join(f"{row['item']} {row['percent']}%" for row in syllabus["grading"]) if syllabus else ""


def _one_sentence(text: str) -> str:
    """Full stops become semicolons: a passage is quoted and cited as one sentence."""
    return re.sub(r"\s*[。！？!?]+\s*", "；", text).strip("；")


def _weeks(units: list[dict], usual: tuple[str, ...] = ()) -> str:
    def notes(row: dict) -> str:
        own = [_one_sentence(note) for note in row["notes"] if note not in usual]
        return f"（{'、'.join(own)}）" if own else ""
    return "；".join(f"第 {row['week']} 週 {_one_sentence(row['unit'])}{notes(row)}" for row in units)


def _usual_notes(units: list[dict]) -> tuple[str, ...]:
    """Notes printed for more than half of the weeks (課堂講授), said once instead of every week."""
    counts = Counter(note for row in units for note in dict.fromkeys(row["notes"]))
    return tuple(note for note, count in counts.items() if len(units) > 2 and count * 2 > len(units))


def _course_chunks(course: dict, syllabus: dict, source_id: str) -> list[dict]:
    code = course["course_id"].removeprefix("past:").lower()
    term = syllabus["term"]
    kind = "系上課程（是否採計請先問系辦）" if course["category"] == "unlisted" else course["label"]
    offered = ("" if syllabus["credits"] == course["credits"]
               else f"112 課程表列 {course['credits']} 學分，{term} 開成 {syllabus['credits']} 學分；")
    identity = (f"{course['title']}是資訊工程學系的 {course['credits']} 學分{kind}，115-1 沒有開；"
                f"{offered}以下為它最近一次開課（{term}）的課綱。")
    overview = {
        "chunk_id": f"{code}-overview", "locator": f"{term} 課綱／課程目標",
        "text": identity + (f"課程目標：{syllabus['objectives']}" if syllabus["objectives"] else ""),
        "keywords": "教學方式 目標 學分 必修 選修",
        "supported_aspects": ["course_identity"] + (["course_approach"] if syllabus["objectives"] else []),
        "claims": {"course_identity": identity,
                   **({"course_approach": syllabus["objectives"]} if syllabus["objectives"] else {})},
    }
    return [{**chunk, "source_id": source_id, "source_version": term}
            for chunk in (overview, *_section_chunks(code, syllabus))]


def _section_chunks(code: str, syllabus: dict) -> list[dict]:
    """Prerequisites, weekly plan, final weeks and grading of one saved syllabus."""
    term = syllabus["term"]
    chunks = []
    if syllabus["prerequisites"]:
        text = f"{term} 課綱列出的先修課程：{_one_sentence(syllabus['prerequisites'])}。"
        chunks.append({"chunk_id": f"{code}-prerequisites", "locator": f"{term} 課綱／先修課程",
                       "text": text, "keywords": "先備知識 先修 基礎 前置", "supported_aspects": ["prerequisites"],
                       "claims": {"prerequisites": text}})
    units = syllabus["units"]
    final = [row for row in units if row["week"] >= 17]
    if units:
        # One chunk for the whole term: two halves could be retrieved apart and answer with half a course.
        usual = _usual_notes(units)
        often = f"（多數週次：{'、'.join(_one_sentence(note) for note in usual)}）" if usual else ""
        text = f"{term} 課綱的每週進度{often}：{_weeks(units, usual)}。"
        chunks.append({
            "chunk_id": f"{code}-weekly",
            "locator": f"{term} 課綱／每週進度，第 {units[0]['week']}–{units[-1]['week']} 週",
            "text": text, "keywords": "每週 進度 順序 內容 主題 單元 教什麼 學什麼 學到 技術 知識",
            "supported_aspects": ["weekly_sequence", "course_topics"],
            "claims": {"weekly_sequence": text, "course_topics": text},
        })
    if final:
        text = f"{term} 課綱的期末週次：{_weeks(final)}。"
        chunks.append({"chunk_id": f"{code}-final-weeks",
                       "locator": f"{term} 課綱／每週進度，第 {final[0]['week']}–{final[-1]['week']} 週",
                       "text": text, "keywords": "期末 成果 做出 專題",
                       "supported_aspects": ["final_outcome"], "claims": {"final_outcome": text}})
    grading = "、".join(f"{row['item']} {row['percent']}%" for row in syllabus["grading"])
    note = _one_sentence(syllabus["grading_note"].removeprefix("評量方式補充說明："))
    if grading or note:
        text = f"{term} 課綱的成績評量：" + "；".join(part for part in (grading, note and f"補充說明：{note}") if part) + "。"
        chunks.append({"chunk_id": f"{code}-assessment", "locator": f"{term} 課綱／成績評量方式",
                       "text": text, "keywords": "評分 成績 評量 比例 考試 期中考 期末考 各占",
                       "supported_aspects": ["assessment"], "claims": {"assessment": text}})
    return chunks


def with_current(corpus: dict, registry: dict) -> dict:
    """The corpus with this term's full syllabi added to its short summaries.

    A summary keeps its place, except as the source for an aspect the full syllabus answers completely:
    half a term's schedule must not be retrieved instead of the whole one.
    """
    codes = {row["source_id"]: (row["course_id"], _syllabi("current")[row["course_title"]])
             for row in registry["sources"]
             if not row["course_id"].startswith("past:") and row["course_title"] in _syllabi("current")}
    added = []
    for source_id, (code, syllabus) in codes.items():
        chunks = _section_chunks(code, syllabus)
        if syllabus["objectives"]:
            chunks.insert(0, {
                "chunk_id": f"{code}-objectives", "locator": f"{syllabus['term']} 課綱／課程目標",
                "text": f"{syllabus['term']} 課綱的課程目標：{syllabus['objectives']}",
                "keywords": "教學方式 目標", "supported_aspects": ["course_approach"],
                "claims": {"course_approach": syllabus["objectives"]}})
        added += [{**chunk, "source_id": source_id, "source_version": syllabus["term"]} for chunk in chunks]
    complete = {(chunk["source_id"], aspect) for chunk in added for aspect in chunk["supported_aspects"]
                if aspect in ("weekly_sequence", "assessment")}
    kept = []
    for chunk in corpus["chunks"]:
        aspects = [aspect for aspect in chunk["supported_aspects"] if (chunk["source_id"], aspect) not in complete]
        if aspects:
            kept.append({**chunk, "supported_aspects": aspects,
                         "claims": {key: value for key, value in chunk["claims"].items() if key in aspects}})
    return {**corpus, "chunks": [*kept, *added]}


@lru_cache(maxsize=1)
def past_sources() -> tuple[tuple[dict, ...], tuple[dict, ...]]:
    """(source cards, chunks) for every past course whose earlier syllabus was saved."""
    cards, chunks = [], []
    for course in past_courses():
        syllabus = past_syllabus(course["title"])
        if not syllabus:
            continue
        source_id = f"nutn-csie-{course['course_id'].removeprefix('past:').lower()}-{syllabus['term']}"
        cards.append({
            "source_id": source_id, "course_id": course["course_id"], "course_title": course["title"],
            "course_code": course["course_id"].removeprefix("past:"),
            "course_title_en": course["title_en"], "credits": course["credits"],
            "offered_credits": syllabus["credits"], "category": course["label"],
            "term": syllabus["term"],
            "title": f"NUTN 資訊工程學系 {syllabus['term']} {course['title']}課綱（本學期未開）",
            "original_url": syllabus["url"], "authority": "official_course_syllabus",
            "owner": "國立臺南大學資訊工程學系／課程資訊系統",
            "permission_status": "public_page_license_unverified",
            "ingestion_policy": "minimal_fact_summary_only",
            "validity": f"只代表 {syllabus['term']}；不可推論 115-1 或之後的課程內容與開課狀態",
            "status": "active_for_fixture", "index_version": "past-syllabi-v1",
        })
        chunks.extend(_course_chunks(course, syllabus, source_id))
    return tuple(cards), tuple(chunks)


def with_past(corpus: dict, registry: dict) -> tuple[dict, dict]:
    cards, chunks = past_sources()
    return ({**corpus, "chunks": [*corpus["chunks"], *chunks]},
            {**registry, "sources": [*registry["sources"], *cards]})
