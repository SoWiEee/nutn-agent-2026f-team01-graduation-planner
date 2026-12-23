"""What the student finally reads: a chat answer completed on this machine from their own course records.

Routing and the advisor never see the records unless the student shares them, so whatever depends on
them is added here, after the model has answered. `read_records` is called only when it is needed.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from time import perf_counter

from .graduation_gaps import gaps_payload, graduation_answer
from .preferences import get_preferences
from .semester_planner import record_reasons, taken_reason

ReadRecords = Callable[[], dict]


def finish_route(route: dict, question: str, read_records: ReadRecords) -> dict:
    """Complete a routing answer: the named course's own status and a graduation progress reply."""
    _mark_taken(route, read_records)
    answer = _progress_answer(route, question, read_records)
    return {**route, "answer": answer} if answer else route


def finish_team(result: dict, message: str, read_records: ReadRecords) -> dict:
    """Complete a coordinated answer, and list the local progress check among the assignments."""
    route = result.get("route") or {}
    if _mark_taken(route, read_records) and "trace" in result:
        result["trace"]["student_records_read"] = True
    started = perf_counter()
    answer = _progress_answer(route, message, read_records)
    if answer:
        checked = {"agent_id": "degree_progress", "label": "畢業進度專家", "status": "completed",
                   "model_requests": 0, "elapsed_ms": round((perf_counter() - started) * 1000, 2)}
        assignments = [*result["assignments"], checked]
        trace = {**result["trace"], "assignments": assignments, "student_records_read": True,
                 "elapsed_ms": round(result["trace"]["elapsed_ms"] + checked["elapsed_ms"], 2)}
        return {**result, "answer": answer, "assignments": assignments, "trace": trace}
    return finish_advice(result, read_records)


def finish_advice(result: dict, read_records: ReadRecords) -> dict:
    """Course cards and sentences never offer a course already taken."""
    container = result if isinstance(result.get("matches"), list) else result.get("matches") or {}
    if not container.get("matches"):
        return result
    if "trace" in result:
        result["trace"]["student_records_read"] = True
    reasons = record_reasons(read_records())
    available, excluded = [], []
    for course in container["matches"]:
        reason = reasons.get((course["title"], course["credits"]))
        if reason:
            excluded.append({"title": course["title"], "reason": reason})
        else:
            available.append(course)
    container["matches"] = available
    if excluded:
        result["excluded"] = excluded
        summary = "、".join(f"「{item['title']}」{item['reason']}" for item in excluded)
        container["notice"] = "已在本機核對修課紀錄，課程卡片略過 " + summary + "。"
        if not result.get("records_shared"):
            _drop_taken_clauses(result, excluded, bool(available))
    return result


def _drop_taken_clauses(result: dict, excluded: list[dict], others: bool) -> None:
    """Gemini did not know the statuses: drop only the clauses that point at a course already taken."""
    # Clauses end at 。！？ or ；, so a taken course drops only its own clause.
    clauses = re.findall(r"[^。！？!?；;\n]+[。！？!?；;]?\n?", result.get("answer") or "")
    kept = "".join(part for part in clauses if not any(item["title"] in part for item in excluded)).strip()
    kept = re.sub(r"[；;]$", "。", kept)
    if not kept or kept != (result.get("answer") or "").strip():
        said = {"已回報通過": "你已經修過", "正在修習": "你這學期正在修", "修課狀態待確認": "你的修課狀態還待確認："}
        taken = "；".join(f"{said.get(item['reason'], item['reason'])}「{item['title']}」" for item in excluded)
        result["answer"] = kept or (f"{taken}，" + ("下面還有其他相關課程可以參考。" if others else
                                                    "要不要換個角度說說你想做到什麼？我再幫你找。"))


def _mark_taken(route: dict, read_records: ReadRecords) -> bool:
    """Say whether the course asked about or to schedule was already taken; True when records were read."""
    course = route.get("course")
    if not course or (route.get("choice") or {}).get("intent") not in {"course_question", "semester_plan"}:
        return False
    reason = taken_reason(read_records(), course["course_id"])
    route["trace"]["private_data_read"] = True
    if reason:
        course["taken"] = reason
    return True


def _progress_answer(route: dict, question: str, read_records: ReadRecords) -> str | None:
    if route.get("status") != "routed" or route.get("choice", {}).get("intent") != "graduation_progress":
        return None
    return graduation_answer(gaps_payload(read_records(), get_preferences()["entry_year"]), question)
