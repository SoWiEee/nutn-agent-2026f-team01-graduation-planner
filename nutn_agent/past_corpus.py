"""Course-QA chunks built from the latest earlier syllabus of electives with no syllabus this term.

Each chunk states which term it is from, so the RAG answer and its citations never pass an
earlier term off as this one. Text is taken from the public syllabus as saved by
scripts/import_past_syllabi.py; nothing here is summarised or inferred.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from .past_offerings import past_elective_candidates

ROOT = Path(__file__).resolve().parents[1]


@lru_cache(maxsize=1)
def _syllabi() -> dict[str, dict]:
    path = ROOT / "data/planning/past_syllabi.json"
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return {row["title"]: row for row in data["courses"] if not row.get("error")}


def past_syllabus(title: str) -> dict | None:
    return _syllabi().get(title)


def _weeks(units: list[dict]) -> str:
    return "；".join(f"第 {row['week']} 週 {row['unit']}" + (f"（{'、'.join(row['notes'])}）" if row["notes"] else "")
                    for row in units)


def _course_chunks(course: dict, syllabus: dict, source_id: str) -> list[dict]:
    code = course["course_id"].removeprefix("past:").lower()
    term = syllabus["term"]
    identity = (f"{course['title']}是資訊工程學系的 {course['credits']} 學分系上選修，115-1 沒有開；"
                f"以下為它最近一次開課（{term}）的課綱。")
    chunks = [{
        "chunk_id": f"{code}-overview", "locator": f"{term} 課綱／課程目標",
        "text": identity + (f"課程目標：{syllabus['objectives']}" if syllabus["objectives"] else ""),
        "keywords": "教學方式 目標 學分 必修 選修",
        "supported_aspects": ["course_identity"] + (["course_approach"] if syllabus["objectives"] else []),
        "claims": {"course_identity": identity,
                   **({"course_approach": syllabus["objectives"]} if syllabus["objectives"] else {})},
    }]
    if syllabus["prerequisites"]:
        text = f"{term} 課綱列出的先修課程：{syllabus['prerequisites']}。"
        chunks.append({"chunk_id": f"{code}-prerequisites", "locator": f"{term} 課綱／先修課程",
                       "text": text, "keywords": "先備知識 先修 基礎 前置", "supported_aspects": ["prerequisites"],
                       "claims": {"prerequisites": text}})
    units = syllabus["units"]
    regular = [row for row in units if row["week"] < 17]
    final = [row for row in units if row["week"] >= 17]
    for part, rows in enumerate((regular[:len(regular) // 2 + len(regular) % 2], regular[len(regular) // 2 + len(regular) % 2:])):
        if not rows:
            continue
        text = f"{term} 課綱的每週進度：{_weeks(rows)}。"
        chunks.append({
            "chunk_id": f"{code}-weekly-{part + 1}",
            "locator": f"{term} 課綱／每週進度，第 {rows[0]['week']}–{rows[-1]['week']} 週",
            "text": text, "keywords": "每週 進度 順序 內容 主題 單元 學什麼 學到 技術 知識",
            "supported_aspects": ["weekly_sequence", "course_topics"],
            "claims": {"weekly_sequence": text, "course_topics": text},
        })
    if final:
        text = f"{term} 課綱的期末週次：{_weeks(final)}。"
        chunks.append({"chunk_id": f"{code}-final-weeks",
                       "locator": f"{term} 課綱／每週進度，第 {final[0]['week']}–{final[-1]['week']} 週",
                       "text": text, "keywords": "期末 成果 做出 專題 每週 進度",
                       "supported_aspects": ["final_outcome", "weekly_sequence"],
                       "claims": {"final_outcome": text, "weekly_sequence": text}})
    grading = "、".join(f"{row['item']} {row['percent']}%" for row in syllabus["grading"])
    note = syllabus["grading_note"]
    if grading or note:
        text = f"{term} 課綱的成績評量：" + "。".join(part for part in (grading, note and f"補充說明：{note}") if part) + "。"
        chunks.append({"chunk_id": f"{code}-assessment", "locator": f"{term} 課綱／成績評量方式",
                       "text": text, "keywords": "評分 成績 評量 比例 考試 期中考 期末考 各占",
                       "supported_aspects": ["assessment"], "claims": {"assessment": text}})
    return [{**chunk, "source_id": source_id, "source_version": term} for chunk in chunks]


@lru_cache(maxsize=1)
def past_sources() -> tuple[tuple[dict, ...], tuple[dict, ...]]:
    """(source cards, chunks) for every past elective whose earlier syllabus was saved."""
    cards, chunks = [], []
    for course in past_elective_candidates():
        syllabus = past_syllabus(course["title"])
        if not syllabus:
            continue
        source_id = f"nutn-csie-{course['course_id'].removeprefix('past:').lower()}-{syllabus['term']}"
        cards.append({
            "source_id": source_id, "course_id": course["course_id"], "course_title": course["title"],
            "course_code": course["course_id"].removeprefix("past:"),
            "course_title_en": course["title_en"], "credits": course["credits"], "category": "系上選修",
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
