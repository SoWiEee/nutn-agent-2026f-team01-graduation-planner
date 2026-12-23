"""Bounded, read-only course and graduation planning workflow."""

from __future__ import annotations

import json
import re
from importlib.metadata import version
from pathlib import Path
from time import perf_counter
from typing import TypedDict, cast
from uuid import UUID, uuid4

from .short_lived import Full, ShortLived
from .tool_use import COURSE_IDS, ToolError, load_tool_host
from .student_records import student_records_payload
from .preferences import get_saved_preferences


ROOT = Path(__file__).resolve().parents[1]
TTL_SECONDS = 15 * 60
MAX_SESSIONS = 64
MAX_RESUMES = 3
_SAVER = None


class PlanningState(TypedDict, total=False):
    question: str
    intent: str | None
    inputs: dict
    status: str
    questions: list[dict]
    result: dict | None
    message: str
    sources: dict


class PlanningSession(TypedDict):
    executor: str
    run_id: str
    trace: list[dict]
    inputs: dict
    state: PlanningState
    pause_count: int
    resume_count: int
    pending_fields: tuple[str, ...]
    elapsed_ms: float


def _forget_checkpoint(session_id: str) -> None:
    if _SAVER is not None:
        _SAVER.delete_thread(session_id)


# One request runs at a time: the whole step holds SESSIONS.lock, and the time limit counts from the start.
SESSIONS: ShortLived[PlanningSession] = ShortLived(ttl=TTL_SECONDS, cap=MAX_SESSIONS, drop_oldest=False,
                                                   on_drop=_forget_checkpoint)


def _source(source: dict, locator: str | None = None) -> dict:
    item = {key: source[key] for key in ("title", "url", "version")}
    if locator:
        item["locator"] = locator
    return item


def _validate_supplements(value: object) -> dict:
    if not isinstance(value, dict):
        raise ValueError("supplements 必須是物件，請重新填寫補充資料。")
    unknown = set(value) - {"entry_year", "completed_course_ids", "max_credits", "course_id"}
    if unknown:
        raise ValueError("補充資料包含不支援的欄位，請檢查欄位名稱。")
    for key, item in value.items():
        if key == "entry_year" and (type(item) is not int or not 100 <= item <= 199):
            raise ValueError("entry_year 請填 100 至 199 的整數入學學年度。")
        if key == "max_credits" and (type(item) is not int or not 3 <= item <= 24):
            raise ValueError("max_credits 請填 3 至 24 的整數學分。")
        if key == "course_id" and (not isinstance(item, str) or item not in COURSE_IDS):
            raise ValueError("course_id 請選擇已索引的課程。")
        if key == "completed_course_ids" and (
            not isinstance(item, list)
            or len(item) > len(COURSE_IDS)
            or any(not isinstance(course, str) or course not in COURSE_IDS for course in item)
            or len(item) != len(set(item))
        ):
            raise ValueError("completed_course_ids 請填不重複的已索引課程；可用空清單表示本次不排除任何課程。")
    return {key: item.copy() if isinstance(item, list) else item for key, item in value.items()}


def _route(state: PlanningState) -> PlanningState:
    question = state["question"]
    lower = question.lower()
    inputs = state.get("inputs", {}).copy()
    cohort = re.search(r"(?<!\d)(1\d\d)\s*(?:學年度\s*)?入學", question)
    if cohort:
        inputs["entry_year"] = int(cohort.group(1))
    if any(term in lower for term in ("plan", "安排", "規劃")):
        intent = "plan"
    elif any(term in lower for term in ("畢業", "規則", "學分要求", "graduation", "requirement")):
        intent = "rules"
    else:
        titles = {}
        try:
            for source in load_tool_host().registry["sources"]:
                titles[source["course_id"]] = (source["course_title"], source.get("course_title_en", ""))
        except (OSError, ValueError, KeyError):
            pass
        matches = [course_id for course_id in COURSE_IDS if course_id in lower or any(title and title.lower() in lower for title in titles.get(course_id, ())) ]
        if len(matches) == 1:
            inputs["course_id"] = matches[0]
        intent = "course" if matches or "課綱" in question or "course" in lower else None
    if intent is None:
        return {"intent": None, "inputs": inputs, "status": "unsupported", "message": "目前只支援課綱、畢業規則與候選修課規劃。"}
    if intent in {"rules", "plan"}:
        saved = get_saved_preferences()
        if saved is not None:
            inputs.setdefault("entry_year", saved["entry_year"])
            if intent == "plan":
                inputs.setdefault("max_credits", saved["max_credits"])
    if intent == "plan":
        try:
            if student_records_payload().get("status") == "imported":
                inputs.setdefault("completed_course_ids", [])
        except (OSError, ValueError, KeyError):
            pass
    return {"intent": intent, "inputs": inputs}


def _collect_inputs(state: PlanningState) -> PlanningState:
    intent = state["intent"]
    assert intent is not None
    inputs = state.get("inputs", {})
    fields = {"course": ("course_id",), "rules": ("entry_year",), "plan": ("entry_year", "completed_course_ids", "max_credits")}[intent]
    questions = []
    for field in fields:
        if field in inputs:
            continue
        if field == "entry_year":
            questions.append({"field": field, "label": "你的入學學年度是？", "kind": "year", "options": [{"value": 112, "label": "112 學年度"}]})
        elif field == "completed_course_ids":
            questions.append({"field": field, "label": "本次要排除哪些已索引課程？可留空表示「本次不排除任何課程」；此處不代表已修課紀錄。", "kind": "courses", "options": _course_options()})
        elif field == "max_credits":
            questions.append({"field": field, "label": "候選課程的學分上限？", "kind": "credits"})
        else:
            questions.append({"field": field, "label": "要查看哪門課的課綱？", "kind": "course", "options": _course_options()})
    return {"questions": questions}


def _course_options() -> list[dict]:
    try:
        titles = {item["course_id"]: item["course_title"] for item in load_tool_host().registry["sources"]}
    except (OSError, ValueError, KeyError):
        titles = {}
    return [{"value": course_id, "label": titles.get(course_id, course_id)} for course_id in COURSE_IDS]


def _read_sources(state: PlanningState) -> PlanningState:
    intent = state["intent"]
    inputs = state["inputs"]
    sources = {}
    try:
        if intent in ("rules", "plan"):
            if inputs["entry_year"] != 112:
                return {"status": "unsupported", "message": "目前僅有 112 學年度的部分已核實規則。"}
            rules = json.loads((ROOT / "data/planning/graduation_rules_112.json").read_text(encoding="utf-8"))
            if rules["status"] != "partial_verified" or rules["entry_academic_year"] != 112:
                raise ValueError("graduation rules unavailable")
            sources["rules"] = rules
        if intent in ("course", "plan"):
            host = load_tool_host()
            course_ids = (inputs["course_id"],) if intent == "course" else COURSE_IDS
            sources["courses"] = [host.call("read_course_data", {"course_id": course_id}) for course_id in course_ids]
    except (OSError, KeyError, ValueError, ToolError, json.JSONDecodeError):
        return {"status": "source_unavailable", "message": "公開來源暫時無法讀取，請稍後再試。"}
    return {"sources": sources}


def _build_result(state: PlanningState) -> PlanningState:
    intent = state["intent"]
    data = state["sources"]
    if intent == "course":
        item = data["courses"][0]
        course = item["course"]
        source = item["source"]
        result = {
            "summary": [f'{course["title"]}：{course["credits"]} 學分，{course["category"]}。'] + [chunk["text"] for chunk in course["chunks"]],
            "sources": [_source({"title": source["title"], "url": source["url"], "version": source["source_version"]}, course["chunks"][0]["locator"] if course["chunks"] else None)],
            "warnings": ["課綱屬所標示學期；不能推定未來開課或個人先修資格。"],
        }
    else:
        rules = data["rules"]
        credit = rules["credit_requirements"]
        curriculum = _source(rules["sources"]["curriculum"], credit["minimum_total"]["locator"])
        if intent == "rules":
            locators = {
                "general_education": credit["general_education"]["locator"],
                "school_rules": rules["noncredit_conditions"]["conduct"]["locator"],
                "english": rules["noncredit_conditions"]["english_proficiency"]["locator"],
                "passport": rules["noncredit_conditions"]["general_education_passport"]["locator"],
                "academic_ethics": rules["noncredit_conditions"]["academic_ethics"]["locator"],
            }
            result = {
                "summary": [
                    f'112 學年度入學資工系日間學士班最低畢業學分為 {credit["minimum_total"]["credits"]}。',
                    f'通識 {credit["general_education"]["minimum_credits"]}、院核心 {credit["college_core"]["minimum_credits"]}、專業必修 {credit["professional_required"]["minimum_credits"]}、專業選修 {credit["professional_elective"]["minimum_credits"]}、自由選修 {credit["free_elective"]["minimum_credits"]} 學分。',
                    "另有英語能力、通識護照、學術倫理及每學期操行等非學分條件。",
                ],
                "sources": [curriculum] + [_source(source, locators.get(key)) for key, source in rules["sources"].items() if key != "curriculum"],
                "warnings": list(rules["unresolved"]),
                "rule_status": "partial_verified",
            }
        else:
            completed = set(state["inputs"]["completed_course_ids"])
            limit = state["inputs"]["max_credits"]
            ordered = sorted(data["courses"], key=lambda item: (item["course"]["category"] != "必修", COURSE_IDS.index(item["course"]["course_id"])))
            records = student_records_payload()
            indexed = {}
            for item in ordered:
                course = item["course"]
                indexed.setdefault((course["title"], course["credits"]), set()).add(course["course_id"])
            pending_by_id = {}
            for row in records["requirement_checklist"]:
                course_ids = indexed.get((row["title"], row["credits"]), ())
                if row["status"] == "reported_passed":
                    completed.update(course_ids)
                elif row["status"] in {"in_progress", "awaiting_confirmation"}:
                    completed.update(course_ids)
                    for course_id in course_ids:
                        pending_by_id[course_id] = {"course_id": course_id, "title": row["title"], "status": row["status"]}
            pending = [pending_by_id[course_id] for course_id in COURSE_IDS if course_id in pending_by_id]
            selected = []
            total = 0
            for item in ordered:
                course = item["course"]
                if course["course_id"] in completed or total + course["credits"] > limit:
                    continue
                source = item["source"]
                selected.append({
                    "course_id": course["course_id"], "title": course["title"], "credits": course["credits"],
                    "reason": f'公開課綱列為{course["category"]}；僅作候選參考，未核對 112 課程表對應。',
                    "source": _source({"title": source["title"], "url": source["url"], "version": source["source_version"]}, course["chunks"][0]["locator"] if course["chunks"] else None),
                })
                total += course["credits"]
            warnings = list(rules["unresolved"])
            warnings.append("候選課程未核實 112 課程表對應、先修資格或未來開課；不能據此判定剩餘學分或畢業資格。")
            if pending:
                warnings.append("已匯入的在修或狀態待確認課程暫不列入候選，請先確認修課狀態。")
            if not selected:
                warnings.append("本次排除所有已索引課程，或目前學分上限內沒有可列入的候選課程。")
            result = {
                "courses": selected, "total_credits": total, "credit_limit": limit,
                "pending_confirmation": pending,
                "warnings": warnings, "sources": [curriculum] + [course["source"] for course in selected],
                "rule_status": "partial_verified",
            }
    return {"result": result}


def _execute(state: PlanningState) -> PlanningState:
    update = _read_sources(state)
    if update.get("status"):
        return update
    sources: PlanningState = {**state, **update}
    return {**update, **_build_result(sources)}


def _verify_result(state: PlanningState) -> PlanningState:
    result = state.get("result")

    def failed() -> PlanningState:
        return {"status": "verification_failed", "message": "結果未通過來源與條件核對，請重新查詢。", "result": None}

    if not isinstance(result, dict):
        return failed()
    sources = result.get("sources")
    if not isinstance(sources, list) or not sources or any(
        not isinstance(source, dict)
        or any(not isinstance(source.get(key), str) or not source[key].strip() for key in ("title", "url", "version"))
        for source in sources
    ):
        return failed()
    if state.get("intent") == "plan":
        courses = result.get("courses")
        limit = state.get("inputs", {}).get("max_credits")
        if not isinstance(courses, list) or type(limit) is not int or result.get("credit_limit") != limit:
            return failed()
        ids = [course.get("course_id") for course in courses if isinstance(course, dict)]
        credits = [course.get("credits") for course in courses if isinstance(course, dict)]
        if (
            len(ids) != len(courses)
            or any(not isinstance(course_id, str) or course_id not in COURSE_IDS for course_id in ids)
            or len(ids) != len(set(ids))
            or set(ids) & set(state.get("inputs", {}).get("completed_course_ids", []))
            or any(type(value) not in (int, float) or value < 0 for value in credits)
            or result.get("total_credits") != sum(credits)
            or result["total_credits"] > limit
            or any(not isinstance(course.get("source"), dict) for course in courses)
        ):
            return failed()
        records = student_records_payload()
        blocked = {(row["title"], row["credits"]) for row in records["requirement_checklist"]
                   if row["status"] in {"reported_passed", "in_progress", "awaiting_confirmation"}}
        if any((course.get("title"), course.get("credits")) in blocked for course in courses):
            return failed()
    elif state.get("intent") == "course":
        if not isinstance(result.get("summary"), list) or not result["summary"]:
            return failed()
    elif state.get("intent") == "rules" and result.get("rule_status") != "partial_verified":
        return failed()
    return {"status": "completed", "message": "結果已通過來源與條件核對。"}


def _graph_instance(trace: list[dict]):
    global _SAVER
    from langgraph.checkpoint.memory import InMemorySaver
    from langgraph.errors import GraphInterrupt
    from langgraph.graph import END, START, StateGraph
    from langgraph.types import interrupt

    if _SAVER is None:
        _SAVER = InMemorySaver()
    # LangGraph accepts TypedDict classes, but its structural bound cannot express this schema.
    graph = StateGraph(PlanningState)  # ty: ignore[invalid-argument-type]

    def measured(name, action):
        def node(state):
            tick = perf_counter()
            try:
                update = action(state)
            except GraphInterrupt:
                trace.append({"name": name, "status": "paused", "elapsed_ms": round((perf_counter() - tick) * 1000, 3)})
                raise
            trace.append({"name": name, "status": update.get("status", "passed"), "elapsed_ms": round((perf_counter() - tick) * 1000, 3)})
            return update
        return node

    def collect(state):
        inputs = state.get("inputs", {}).copy()
        while True:
            pending = _collect_inputs({**state, "inputs": inputs})["questions"]
            if not pending:
                return {"inputs": inputs, "questions": []}
            inputs.update(interrupt({"questions": pending}))

    graph.add_node("plan", measured("plan", _route))
    graph.add_node("collect_inputs", measured("collect_inputs", collect))
    graph.add_node("execute", measured("execute", _execute))
    graph.add_node("verify", measured("verify", _verify_result))
    graph.add_edge(START, "plan")
    graph.add_conditional_edges("plan", lambda state: END if state.get("status") else "collect_inputs")
    graph.add_edge("collect_inputs", "execute")
    graph.add_conditional_edges("execute", lambda state: END if state.get("status") else "verify")
    graph.add_edge("verify", END)
    return graph.compile(checkpointer=_SAVER)


def _advance(session_id: str, session: PlanningSession, question: str | None) -> tuple[PlanningState, bool]:
    """Run until the workflow finishes or needs an answer; question is None when resuming."""
    trace = session["trace"]
    if session["executor"] == "manual":
        def measured(name, action, state):
            tick = perf_counter()
            update = action(state)
            trace.append({"name": name, "status": update.get("status", "passed"), "elapsed_ms": round((perf_counter() - tick) * 1000, 3)})
            return update

        state = session["state"]
        if question is not None:
            state.update(measured("plan", _route, state))
        if not state.get("status"):
            state["inputs"].update(session["inputs"])
            update = measured("collect_inputs", _collect_inputs, state)
            state.update(update)
            if update["questions"]:
                trace[-1]["status"] = "paused"
            else:
                state.update(measured("execute", _execute, state))
                if not state.get("status"):
                    state.update(measured("verify", _verify_result, state))
        return state, bool(state.get("questions")) and not state.get("status")

    from langgraph.types import Command
    from langsmith import tracing_context

    graph = _graph_instance(trace)
    config = {"configurable": {"thread_id": session_id}}
    command = {"question": question, "inputs": {}} if question is not None else Command(resume=session["inputs"].copy())
    with tracing_context(enabled=False):
        output = graph.invoke(command, config)
        snapshot = graph.get_state(config)
    if output.get("__interrupt__"):
        questions = output["__interrupt__"][0].value["questions"]
        return cast(PlanningState, {**snapshot.values, "questions": questions}), True
    return cast(PlanningState, output), False


def planning_workflow(payload: dict) -> dict:
    """Start or resume one local, read-only workflow; invalid requests raise ValueError."""
    if not isinstance(payload, dict):
        raise ValueError("請提供有效的規劃請求物件。")
    resume = "session_id" in payload
    if resume:
        if set(payload) != {"session_id", "supplements"}:
            raise ValueError("繼續規劃時只能提供 session_id 與 supplements，請移除其他欄位。")
        session_id = payload["session_id"]
        if not isinstance(session_id, str):
            raise ValueError("session_id 格式無效，請重新開始規劃。")
        try:
            if str(UUID(session_id)) != session_id:
                raise ValueError
        except ValueError as exc:
            raise ValueError("session_id 格式無效，請重新開始規劃。") from exc
        supplements = _validate_supplements(payload["supplements"])
    else:
        if set(payload) - {"question", "executor"} or "question" not in payload:
            raise ValueError("開始規劃時請提供 question，且只能使用 question 與 executor 欄位。")
        question = payload["question"]
        if not isinstance(question, str) or not 1 <= len(question.strip()) <= 500:
            raise ValueError("question 請輸入 1 至 500 個字的問題。")
        executor = payload.get("executor", "manual")
        if executor not in ("manual", "langgraph"):
            raise ValueError("executor 請選擇 manual 或 langgraph。")

    started = perf_counter()
    with SESSIONS.lock:
        if resume:
            session = SESSIONS.get(session_id)
            if session is None:
                raise ValueError("規劃工作階段已過期或不存在，請重新開始規劃。")
            if not supplements or not set(supplements) <= set(session["pending_fields"]):
                raise ValueError("請只補充目前詢問的欄位，且至少填寫一項。")
            if session["resume_count"] >= MAX_RESUMES:
                SESSIONS.pop(session_id)
                raise ValueError("補充資料次數已達三次上限，請重新開始規劃。")
            executor = session["executor"]
            session["inputs"].update(supplements)
            session["resume_count"] += 1
        else:
            session_id = str(uuid4())
            session: PlanningSession = {"executor": executor, "run_id": str(uuid4()), "trace": [], "inputs": {}, "state": {"question": question.strip(), "inputs": {}}, "pause_count": 0, "resume_count": 0, "pending_fields": (), "elapsed_ms": 0.0}
            try:
                SESSIONS.add(session, session_id)
            except Full:
                raise ValueError("目前進行中的規劃工作階段已滿，請稍後再試。") from None
        try:
            state, paused = _advance(session_id, session, None if resume else question.strip())
        except Exception:
            # A failed graph run cannot be resumed; a hand-written step may be tried again.
            if executor == "langgraph" or not resume:
                SESSIONS.pop(session_id)
            raise
        if paused and session["resume_count"] >= MAX_RESUMES:
            status = "unsupported"
            message = "補充次數已達上限，請重新開始。"
            questions = []
            result = None
            SESSIONS.pop(session_id)
            session_id = None
        elif paused:
            session["pause_count"] += 1
            session["pending_fields"] = tuple(question["field"] for question in state["questions"])
            status = "needs_input"
            message = "請補充以下資料後繼續。"
            questions = state["questions"]
            result = None
        else:
            status = state["status"]
            message = state["message"]
            questions = []
            result = state.get("result")
            SESSIONS.pop(session_id)
            session_id = None
        session["elapsed_ms"] = round(session.get("elapsed_ms", 0) + (perf_counter() - started) * 1000, 3)
        return {
            "status": status, "session_id": session_id, "intent": state.get("intent"),
            "message": message, "questions": questions, "result": result,
            "orchestration": {
                "executor": executor, "run_id": session["run_id"], "framework_version": version("langgraph") if executor == "langgraph" else None,
                "elapsed_ms": session["elapsed_ms"], "nodes": [node.copy() for node in session["trace"]],
                "stop_reason": status, "model_requests": 0, "retries": 0,
                "pause_count": session["pause_count"], "resume_count": session["resume_count"],
            },
        }
