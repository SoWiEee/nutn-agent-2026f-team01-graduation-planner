"""Deterministic local routing from the overview into existing task workflows."""

from __future__ import annotations

import json
from pathlib import Path


MAX_QUESTION_LENGTH = 500
ROOT = Path(__file__).resolve().parents[1]
BRANCHES = {
    "course_question": {
        "destination": "/courses",
        "label": "課程問答",
        "description": "閱讀課綱、查看證據與回答。",
    },
    "course_compare": {
        "destination": "/courses",
        "label": "課程比較",
        "description": "選擇課程並比較官方資料。",
    },
    "graduation_progress": {
        "destination": "/graduation",
        "label": "畢業進度",
        "description": "對照本機修課紀錄與已整理規則。",
    },
    "semester_plan": {
        "destination": "/plan",
        "label": "修課規劃",
        "description": "補齊必要條件後產生候選學期計畫。",
    },
    "interest_exploration": {
        "destination": "/advisor",
        "label": "興趣探索",
        "description": "用本機課綱找出相關課程。",
    },
}


def _course_matches(question: str) -> list[dict]:
    matches = []
    registry = json.loads((ROOT / "data/source_registry.json").read_text(encoding="utf-8"))
    for source in registry["sources"]:
        course = {"course_id": source["course_id"], "title": source["course_title"]}
        names = (course["course_id"], course["title"], source.get("course_title_en", ""))
        if any(name and name.casefold() in question.casefold() for name in names):
            matches.append(course)
    return matches


def route_request(question: object) -> dict:
    if not isinstance(question, str) or not question.strip() or len(question) > MAX_QUESTION_LENGTH:
        raise ValueError("請輸入 1–500 個字元的需求。")

    text = question.casefold()
    matches = _course_matches(question)
    intents = set()
    if any(term in text for term in ("畢業", "已修", "剩餘學分", "graduation", "requirement")):
        intents.add("graduation_progress")
    if any(term in text for term in ("規劃", "安排", "修課計畫", "排課", "semester plan", "plan")):
        intents.add("semester_plan")
    if any(term in text for term in ("興趣", "想培養", "方向探索", "能力", "interest", "career")):
        intents.add("interest_exploration")
    compare_requested = any(term in text for term in ("比較", "並排", "compare"))
    if compare_requested:
        intents.add("course_compare")
    elif len(matches) > 1:
        intents.update(("course_question", "course_compare"))
    elif matches or any(term in text for term in ("課綱", "課程內容", "課程主題", "先備知識", "評量", "course syllabus")):
        intents.add("course_question")

    choices = [
        {"intent": intent, **BRANCHES[intent]}
        for intent in BRANCHES
        if intent in intents
    ]
    if len(choices) != 1:
        if not choices:
            choices = [{"intent": intent, **branch} for intent, branch in BRANCHES.items()]
        return {
            "status": "needs_clarification",
            "choices": choices,
            "courses": [
                {"course_id": item["course_id"], "title": item["title"]}
                for item in matches[:4]
            ],
            "message": (
                "這句話還不能對應到單一任務，請選擇要前往的功能。"
                if intents
                else "請選擇要處理的任務，或補充課程、畢業進度、興趣或規劃需求。"
            ),
            "trace": {
                "phase": "route",
                "result": "clarification_required",
                "stop_origin": "router",
                "model_requests": 0,
                "private_data_read": False,
            },
        }

    choice = choices[0]
    course = matches[0] if choice["intent"] == "course_question" and len(matches) == 1 else None
    return {
        "status": "routed",
        "choice": choice,
        "course": {"course_id": course["course_id"], "title": course["title"]} if course else None,
        "courses": [
            {"course_id": item["course_id"], "title": item["title"]}
            for item in matches[:4]
        ] if choice["intent"] == "course_compare" else [],
        "message": f"已分流至「{choice['label']}」。{choice['description']}",
        "trace": {
            "phase": "route",
            "result": choice["intent"],
            "stop_origin": "user_confirmation",
            "model_requests": 0,
            "private_data_read": False,
        },
    }
