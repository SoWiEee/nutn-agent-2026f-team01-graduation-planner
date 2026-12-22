"""Central coordinator assigns requests to existing specialist workflows."""

from __future__ import annotations

import json
from pathlib import Path
import re
from uuid import uuid4

from .chat_replies import fixed_reply, replied_route
from .course_facts import unlisted_required_course


MAX_QUESTION_LENGTH = 500
MAX_CONTEXT_LENGTH = 500
ROOT = Path(__file__).resolve().parents[1]
FOLLOW_UP = re.compile(
    r"那|它|這門|這些|剛才|前面|上一|接著|另外|也|then|that|it\b",
    re.IGNORECASE,
)
PROGRESS_TERMS = ("畢業", "已修", "剩餘學分", "延畢", "還差", "抵免", "graduation", "requirement", "transfer credit")
BRANCHES = {
    "course_question": {
        "destination": "/courses",
        "label": "課程問答",
        "description": "閱讀課綱、查看證據與回答。",
        "specialist_id": "course_research",
        "specialist_label": "課程資料專家",
    },
    "course_compare": {
        "destination": "/courses",
        "label": "課程比較",
        "description": "選擇課程並比較官方資料。",
        "specialist_id": "course_research",
        "specialist_label": "課程資料專家",
    },
    "graduation_progress": {
        "destination": "/graduation",
        "label": "畢業進度",
        "description": "對照本機修課紀錄與已整理規則。",
        "specialist_id": "degree_progress",
        "specialist_label": "畢業進度專家",
    },
    "semester_plan": {
        "destination": "/plan",
        "label": "修課規劃",
        "description": "補齊必要條件後產生候選學期計畫。",
        "specialist_id": "study_planner",
        "specialist_label": "修課規劃專家",
    },
    "interest_exploration": {
        "destination": "/advisor",
        "label": "方向探索",
        "description": "用本機課綱找出相關課程。",
        "specialist_id": "learning_advisor",
        "specialist_label": "學習方向顧問",
    },
}


# A question that points at "this course" can borrow the course the student has open.
PAGE_COURSE_HINT = re.compile(
    r"這門|這堂|這課|此課|本課|學到|學什麼|內容|主題|作業|考試|評量|期末|期中|先備|先修|課綱|教什麼|難不難",
)


# What students call these courses in chat.
_SHORT_NAMES = (
    (re.compile(r"(?<!計算機)圖學"), "計算機圖學"),
    (re.compile(r"資結"), "資料結構"),
    (re.compile(r"計概"), "計算機概論"),
    (re.compile(r"計組"), "計算機組織"),
    (re.compile(r"離散(?!數學|餘弦|傅立葉)"), "離散數學"),
)


def full_course_names(text: str) -> str:
    for pattern, title in _SHORT_NAMES:
        text = pattern.sub(title, text)
    return text


def _page_course(course_id: object) -> dict | None:
    if course_id is None:
        return None
    if not isinstance(course_id, str) or len(course_id) > 120:
        raise ValueError("current_course 必須是課程代碼。")
    registry = json.loads((ROOT / "data/source_registry.json").read_text(encoding="utf-8"))
    for source in registry["sources"]:
        if source["course_id"] == course_id:
            return {"course_id": source["course_id"], "title": source["course_title"]}
    from .past_offerings import past_elective_candidates
    for course in past_elective_candidates():
        if course["course_id"] == course_id:
            return {"course_id": course["course_id"], "title": course["title"]}
    raise ValueError("current_course 不在已收錄課程中。")


def _course_matches(question: str) -> list[dict]:
    question = full_course_names(question)
    matches = []
    registry = json.loads((ROOT / "data/source_registry.json").read_text(encoding="utf-8"))
    for source in registry["sources"]:
        course = {"course_id": source["course_id"], "title": source["course_title"]}
        names = (course["course_id"], course["title"], source.get("course_title_en", ""))
        if any(name and name.casefold() in question.casefold() for name in names):
            matches.append(course)
    return matches


def past_course(question: str) -> dict | None:
    """An elective the question names that ran in earlier terms but has no syllabus now."""
    from .past_offerings import past_elective_candidates
    named = [row for row in past_elective_candidates() if row["title"] in question]
    return max(named, key=lambda row: len(row["title"])) if named else None


def course_titles() -> dict[str, dict]:
    """Every course a question can be about: this term's syllabi and electives from earlier terms."""
    from .past_offerings import past_elective_candidates
    registry = json.loads((ROOT / "data/source_registry.json").read_text(encoding="utf-8"))
    titles = {source["course_title"]: {"course_id": source["course_id"], "title": source["course_title"]}
              for source in registry["sources"]}
    for course in past_elective_candidates():
        titles.setdefault(course["title"], {"course_id": course["course_id"], "title": course["title"]})
    return titles


def subject_course(question: str) -> dict | None:
    """The one course a question asks about, including electives that only ran in earlier terms.

    A name in 「」 wins; otherwise the course named last, which is where the question usually is.
    """
    from .past_offerings import past_elective_candidates
    question = full_course_names(question)
    registry = json.loads((ROOT / "data/source_registry.json").read_text(encoding="utf-8"))
    named = [{"course_id": source["course_id"], "title": source["course_title"]}
             for source in registry["sources"]]
    named += [{"course_id": course["course_id"], "title": course["title"]}
              for course in past_elective_candidates()]
    spans = []
    for course in named:
        start = question.find(course["title"])
        while start >= 0:
            spans.append((start, start + len(course["title"]), course))
            start = question.find(course["title"], start + 1)
    # A short name inside a longer one (演算法 in 遺傳演算法) is not a separate mention.
    spans = [span for span in spans if not any(
        other is not span and other[0] <= span[0] and span[1] <= other[1] and other[1] - other[0] > span[1] - span[0]
        for other in spans)]
    if not spans:
        return None
    quoted = [span for span in spans
              if question[:span[0]].endswith("「") and question[span[1]:].startswith("」")]
    return max(quoted or spans, key=lambda span: span[0])[2]


def request_context(question: object, context: object = "", current_course: object = None):
    if not isinstance(question, str) or not question.strip() or len(question) > MAX_QUESTION_LENGTH:
        raise ValueError("請輸入 1–500 個字元的需求。")
    if not isinstance(context, str) or len(context) > MAX_CONTEXT_LENGTH:
        raise ValueError("對話脈絡不得超過 500 個字元。")
    page_course = _page_course(current_course)

    text = question.casefold()
    follow_up = bool(context.strip() and FOLLOW_UP.search(text))
    effective_text = f"{context.strip()}\n{question}" if follow_up else question
    matches = _course_matches(effective_text)
    if (past_course(question) or unlisted_required_course(question)) and not _course_matches(question):
        # The question names a course with no syllabus this term: never answer for an earlier course.
        matches = []
    elif not matches and page_course and PAGE_COURSE_HINT.search(question):
        matches = [page_course]
    return matches, follow_up


def course_handoff(question: str, with_context: str, course: dict | None) -> str:
    """The course is passed separately, so the last request's topics must not need evidence too.

    Very short follow-ups (「那期末呢」) still carry the earlier request to make sense.
    """
    return question if course and len(question.strip()) >= 8 else with_context


def route_request(question: object, context: object = "", current_course: object = None) -> dict:
    matches, follow_up = request_context(question, context, current_course)
    assert isinstance(question, str) and isinstance(context, str)
    fixed = fixed_reply(question)
    if fixed:
        return replied_route(*fixed)
    text = question.casefold()
    intents = set()
    if any(term in text for term in PROGRESS_TERMS):
        intents.add("graduation_progress")
    if any(term in text for term in ("規劃", "安排", "修課計畫", "排課", "semester plan", "plan")):
        intents.add("semester_plan")
    if any(term in text for term in (
        "興趣", "想培養", "方向探索", "能力", "喜歡", "有興趣", "感興趣",
        "想學", "迷惘", "方向", "職涯", "interest", "career",
    )):
        intents.add("interest_exploration")
    compare_requested = any(term in text for term in ("比較", "並排", "compare"))
    if compare_requested:
        intents.add("course_compare")
    elif len(matches) > 1 and not intents:
        intents.update(("course_question", "course_compare"))
    elif any(
        term in text
        for term in ("課綱", "課程內容", "課程主題", "先備知識", "評量", "評分", "給分", "course syllabus")
    ) or (matches and not intents):
        intents.add("course_question")
    if not intents and follow_up:
        previous = context.casefold()
        if any(term in previous for term in PROGRESS_TERMS):
            intents.add("graduation_progress")
        elif any(term in previous for term in ("規劃", "安排", "修課計畫", "排課", "semester plan", "plan")):
            intents.add("semester_plan")
        elif any(term in previous for term in (
            "興趣", "想培養", "方向探索", "能力", "喜歡", "有興趣", "感興趣",
            "想學", "迷惘", "方向", "職涯", "interest", "career",
        )):
            intents.add("interest_exploration")
        elif matches:
            intents.add("course_question")

    context_budget = max(0, MAX_QUESTION_LENGTH - len(question) - 1)
    handoff_question = (
        f"{context.strip()[-context_budget:]}；{question}"
        if follow_up and context_budget
        else question
    )
    run_id = uuid4().hex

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
            "run_id": run_id,
            "choices": choices,
            "courses": [
                {"course_id": item["course_id"], "title": item["title"]}
                for item in matches[:4]
            ],
            "handoff_question": handoff_question,
            "message": (
                "這句話還不能對應到單一任務，請選擇要前往的功能。"
                if intents
                else "請選擇要處理的任務，或補充課程、畢業進度、興趣或規劃需求。"
            ),
            "trace": {
                "phase": "route",
                "result": "clarification_required",
                "stop_origin": "router",
                "orchestration": "central_assignment",
                "assigned_specialists": [choice["specialist_id"] for choice in choices],
                "assignment_status": "awaiting_user_choice",
                "source": "local_rule_router",
                "model_requests": 0,
                "private_data_read": False,
            },
        }

    choice = choices[0]
    course = matches[0] if choice["intent"] == "course_question" and len(matches) == 1 else None
    if choice["intent"] == "course_question":
        course = subject_course(question) or course
        handoff_question = course_handoff(question, handoff_question, course)
    elif choice["intent"] == "semester_plan":
        course = subject_course(question)
    return {
        "status": "routed",
        "run_id": run_id,
        "choice": choice,
        "course": {"course_id": course["course_id"], "title": course["title"]} if course else None,
        "courses": [
            {"course_id": item["course_id"], "title": item["title"]}
            for item in matches[:4]
        ] if choice["intent"] == "course_compare" else [],
        "handoff_question": handoff_question,
        "message": f"可以前往「{choice['label']}」：{choice['description']}",
        "trace": {
            "phase": "route",
            "result": choice["intent"],
            "stop_origin": "user_confirmation",
            "orchestration": "central_assignment",
            "assigned_specialists": [choice["specialist_id"]],
            "assignment_status": "awaiting_user_confirmation",
            "source": "local_rule_router",
            "model_requests": 0,
            "private_data_read": False,
        },
    }
