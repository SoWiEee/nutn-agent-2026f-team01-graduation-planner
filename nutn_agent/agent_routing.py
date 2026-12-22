"""Central coordinator assigns requests to existing specialist workflows."""

from __future__ import annotations

import json
from pathlib import Path
import re
from uuid import uuid4

from .chat_replies import fixed_reply, replied_route
from .course_facts import full_course_names, unlisted_required_course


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


COMPARING = re.compile(r"比較|並排|compare|哪一?[個門堂](?!學期)|差在哪|差別|差異")
MOVE_TO_TERM = re.compile(r"[排移](?:到|進|入|去)?(?:下|上|大[一二三四]|\d{3}-)")


def _page_course(course_id: object) -> dict | None:
    if course_id is None:
        return None
    if not isinstance(course_id, str) or len(course_id) > 120:
        raise ValueError("current_course 必須是課程代碼。")
    registry = json.loads((ROOT / "data/source_registry.json").read_text(encoding="utf-8"))
    for source in registry["sources"]:
        if source["course_id"] == course_id:
            return {"course_id": source["course_id"], "title": source["course_title"]}
    from .past_offerings import past_courses
    for course in past_courses():
        if course["course_id"] == course_id:
            return {"course_id": course["course_id"], "title": course["title"]}
    raise ValueError("current_course 不在已收錄課程中。")


def _means_course(title: str, text: str) -> bool:
    """機率 is also an everyday word, so it needs a hint that a course is meant."""
    return title != "機率" or bool(re.search(r"「機率」|機率(?:這[門堂]|課|在[教上學]|怎麼(?:評分|給分)|教什麼|難[嗎不]|的(?:課綱|內容|評分|評量|先修))", text))


def past_course(question: str) -> dict | None:
    """A course the question names that ran in earlier terms but has no syllabus now."""
    from .past_offerings import past_courses
    question = full_course_names(question)
    named = [row for row in past_courses() if row["title"] in question and _means_course(row["title"], question)]
    return max(named, key=lambda row: len(row["title"])) if named else None


def course_titles() -> dict[str, dict]:
    """Every course a question can be about: this term's syllabi and those from earlier terms."""
    from .past_offerings import past_courses
    registry = json.loads((ROOT / "data/source_registry.json").read_text(encoding="utf-8"))
    titles = {source["course_title"]: {"course_id": source["course_id"], "title": source["course_title"]}
              for source in registry["sources"]}
    for course in past_courses():
        titles.setdefault(course["title"], {"course_id": course["course_id"], "title": course["title"]})
    return titles


def without_course_names(question: str) -> str:
    """The question without course names, whose words (畢業專題實作) would read as what is asked."""
    text = full_course_names(question)
    for title in sorted(course_titles(), key=len, reverse=True):
        if _means_course(title, text):
            text = text.replace(title, "這門課")
    return text


def _mentions(question: str) -> tuple[str, list[tuple[int, int, dict]]]:
    """Where the question names a course, from this term's syllabi or earlier ones."""
    from .past_offerings import past_courses
    text = full_course_names(question)
    registry = json.loads((ROOT / "data/source_registry.json").read_text(encoding="utf-8"))
    names = [({"course_id": source["course_id"], "title": source["course_title"]}, name)
             for source in registry["sources"]
             for name in (source["course_title"], source["course_id"], source.get("course_title_en", "")) if name]
    names += [({"course_id": course["course_id"], "title": course["title"]}, name)
              for course in past_courses()
              for name in (course["title"], course["title_en"]) if name]
    text = text.casefold()
    spans = []
    for course, name in names:
        start = text.find(name.casefold())
        while start >= 0:
            spans.append((start, start + len(name), course))
            start = text.find(name.casefold(), start + 1)
    # A short name inside a longer one (邏輯設計 in 邏輯設計實驗) is not a separate mention.
    spans = [span for span in spans if not any(
        other[0] <= span[0] and span[1] <= other[1] and other[1] - other[0] > span[1] - span[0]
        for other in spans)]
    # Names that share characters (作業系統程式) read from the left: 作業系統, not 系統程式.
    spans = sorted((span for span in spans if not any(other[0] < span[0] < other[1] for other in spans)),
                   key=lambda span: span[0])

    def compared(index: int) -> bool:
        """「比較機率和線性代數」: joined to another course, unlike 「被當的機率和作業量」."""
        around = spans[max(0, index - 1):index + 2]
        return bool(COMPARING.search(text)) and any(
            re.fullmatch(r"\s*(?:[和跟與、]|and|vs\.?)\s*", text[left[1]:right[0]])
            for left, right in zip(around, around[1:]))
    return text, [span for index, span in enumerate(spans)
                  if _means_course(span[2]["title"], text) or compared(index)]


def _course_matches(question: str, *, earlier: bool = False) -> list[dict]:
    """Courses the question names, in that order; `earlier` adds those with only an earlier syllabus."""
    named = {course["course_id"]: course for _, _, course in _mentions(question)[1]}
    return [course for course_id, course in named.items() if earlier or not course_id.startswith("past:")]


def named_courses(text: str) -> list[str]:
    """IDs of every course the text names, in order; 機率 as an everyday word is not one."""
    return list(dict.fromkeys(course["course_id"] for _, _, course in _mentions(text)[1]))


def subject_course(question: str) -> dict | None:
    """The one course a question asks about, including ones that only ran in earlier terms.

    A name in 「」 wins; otherwise the course named last, which is where the question usually is.
    """
    text, spans = _mentions(question)
    quoted = [span for span in spans if text[:span[0]].endswith("「") and text[span[1]:].startswith("」")]
    return (quoted or spans)[-1][2] if spans else None


_INITIALS = {"OS": "作業系統", "DB": "資料庫", "AI": "人工智慧", "ML": "機器學習", "DL": "深度學習", "CG": "計算機圖學"}
# Parts of many titles, so they do not say which course is meant.
_COMMON_WORDS = {"系統", "程式", "學習", "計算", "設計", "課程", "資料", "實作", "應用", "原理", "與實", "專題", "實驗", "實習"}


def names_course(message: str, title: str) -> bool:
    """The message itself names this course: in full, by a part (「機器人」) or shortened (「人智」, 「OS」)."""
    text = full_course_names(message)
    if title in text:
        return True
    if any(name in title and re.search(rf"(?<![A-Za-z]){short}(?![A-Za-z])", text, re.IGNORECASE)
           for short, name in _INITIALS.items()):
        return True
    for other in course_titles():
        text = text.replace(other, "，")
    for at in range(len(text) - 1):
        part = text[at:at + 2]
        if part in _COMMON_WORDS or not re.fullmatch(r"[\u4e00-\u9fff]{2}", part):
            continue
        if part in title or (part[0] == title[0] and part[1] in title[1:]):
            return True
    return False


def request_context(question: object, context: object = "", current_course: object = None):
    if not isinstance(question, str) or not question.strip() or len(question) > MAX_QUESTION_LENGTH:
        raise ValueError("請輸入 1–500 個字元的需求。")
    if not isinstance(context, str) or len(context) > MAX_CONTEXT_LENGTH:
        raise ValueError("對話脈絡不得超過 500 個字元。")
    page_course = _page_course(current_course)

    text = question.casefold()
    follow_up = bool(context.strip() and FOLLOW_UP.search(text))
    effective_text = f"{context.strip()}\n{question}" if follow_up else question
    # Comparing puts syllabi side by side, whichever term each one is from.
    comparing = bool(COMPARING.search(text))
    matches = _course_matches(effective_text, earlier=comparing)
    earlier = past_course(question)
    if comparing and matches:
        pass
    elif (earlier or unlisted_required_course(question)) and not _course_matches(question):
        # The question names a course with no syllabus this term: never answer for another course.
        matches = [{"course_id": earlier["course_id"], "title": earlier["title"]}] if earlier else []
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
    if any(term in without_course_names(question).casefold() for term in PROGRESS_TERMS):
        intents.add("graduation_progress")
    if (any(term in text for term in ("規劃", "安排", "修課計畫", "排課", "semester plan", "plan"))
            or MOVE_TO_TERM.search(text)):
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
