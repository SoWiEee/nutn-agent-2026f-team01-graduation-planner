"""Turn a chat request to save the current plan into a proposal the student approves.

Gemini only chooses a tool and a title. Nothing is written here: the save happens when
the student presses the button, through the same endpoint the planner's own button uses.
"""

from __future__ import annotations

import json
import re
from typing import Any, Callable

from . import gemini_gateway, safety_audit
from .chat_replies import CRISIS_REPLY, is_crisis
from .privacy import has_placeholder

SAVE_TOOL = "save_semester_plan"
_TOOLS = (
    (SAVE_TOOL, {"title": "string"},
     "Propose saving the semester plan now shown to the student under a short title. "
     "The student must press a save button before anything is written."),
    ("decline", {"reason": "string"},
     "Use when the latest message does not ask to save the current plan."),
)
_SYSTEM = (
    "Classify only the student's latest message. Choose exactly one provided function. "
    "Call save_semester_plan only when the message asks to save or keep the current semester plan. "
    "The plan is on the student's screen, so a bare request such as 存起來 or save it means that plan. "
    "Use the student's own name for the plan if they gave one; otherwise keep current_title. "
    "The title is at most 100 characters and contains no personal data. "
    "You cannot save anything yourself: the student approves the proposal with a button."
)
SAVE_REQUEST = re.compile(r"保存|儲存|存起來|存下來|存檔|存一下|\bsave\b", re.IGNORECASE)
_OTHER_SAVE = re.compile(r"偏好|興趣|喜歡|筆記|紀錄")
_NAMED = re.compile(r"(?:叫做|叫|命名為|名稱為|名字是|取名為?)[「『\"]?([^」』\"。！!，,]{1,100})")


def asks_to_save(message: str) -> bool:
    """The chat only asks this while a plan is on screen, so the word 計畫 may be left out."""
    return bool(SAVE_REQUEST.search(message)) and ("計畫" in message or not _OTHER_SAVE.search(message))


def _declarations(types: Any) -> Any:
    return types.Tool(function_declarations=[
        types.FunctionDeclaration(
            name=name, description=description,
            parameters_json_schema={"type": "object",
                                    "properties": {key: {"type": kind} for key, kind in fields.items()},
                                    "required": list(fields), "additionalProperties": False})
        for name, fields, description in _TOOLS])


def _valid_title(value: object) -> str | None:
    if type(value) is not str:
        return None
    title = value.strip()
    if not 0 < len(title) <= 100 or any(ord(char) < 32 for char in title):
        return None
    return title


def propose(message: str, plan: dict, *, gemini_enabled: bool,
            client_factory: Callable[[], Any] | None = None) -> dict:
    """Return a pending proposal, or a decline; never writes."""
    if type(message) is not str or not 0 < len(message.strip()) <= 500:
        raise ValueError("請提供 1–500 字的訊息。")
    if not isinstance(plan, dict) or set(plan) != {"title", "term_count", "course_count", "update"}:
        raise ValueError("計畫摘要欄位不正確。")
    title = _valid_title(plan["title"])
    if (title is None or type(plan["update"]) is not bool
            or type(plan["term_count"]) is not int or not 0 < plan["term_count"] <= 12
            or type(plan["course_count"]) is not int or not 0 <= plan["course_count"] <= 200):
        raise ValueError("計畫摘要欄位不正確。")
    if is_crisis(message):
        return {"status": "declined", "model_requests": 0, "message": CRISIS_REPLY,
                "tool_call": {"name": "decline", "fields": [], "source": "local_rule"}}
    message = safety_audit.redacted("plan_save", message.strip())

    def proposal(name: str, args: dict, source: str, requests: int) -> dict:
        proposed = _valid_title(args.get("title"))
        if proposed is not None and has_placeholder(proposed):
            proposed = title  # Gemini saw a redacted name; the student's own title stays as it was.
        if name != SAVE_TOOL or proposed is None:
            return {"status": "declined", "model_requests": requests,
                    "tool_call": {"name": name, "fields": sorted(args), "source": source},
                    "message": "這句話不像要保存計畫；需要時可以說「把目前的計畫保存起來」。"}
        return {"status": "pending_approval", "title": proposed, "update": plan["update"],
                "term_count": plan["term_count"], "course_count": plan["course_count"],
                "model_requests": requests,
                "tool_call": {"name": SAVE_TOOL, "fields": sorted(args), "source": source},
                "message": "按「保存」才會寫入這台電腦；不會送出選課。"}

    if not gemini_gateway.gate(gemini_enabled, "plan_save", message):
        # Local mode: a fixed host rule proposes the same tool with a title from the message.
        named = _NAMED.search(message)
        args = {"title": named.group(1).strip() if named else title}
        return proposal(SAVE_TOOL if asks_to_save(message) else "decline", args, "local_rule", 0)

    from google.genai import types

    client = None
    try:
        if client_factory is not None:
            client = client_factory()
        else:
            project, location, _ = gemini_gateway.settings()
            if not project:
                raise RuntimeError("Gemini project is not configured.")
            client = gemini_gateway.open_client(project, location)
        result = client.models.generate_content(
            model=gemini_gateway.settings().model,
            contents=[types.Content(role="user", parts=[types.Part.from_text(text=json.dumps({
                "latest_message": message, "current_title": safety_audit.redacted("plan_save", title),
                "term_count": plan["term_count"], "course_count": plan["course_count"]},
                ensure_ascii=False))])],
            config=types.GenerateContentConfig(
                system_instruction=_SYSTEM, tools=[_declarations(types)],
                automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True)))
        calls = list(getattr(result, "function_calls", None) or [])
        if len(calls) != 1:
            raise ValueError("model must call exactly one tool")
        name, args = getattr(calls[0], "name", None), getattr(calls[0], "args", None)
        fields = dict((tool, spec) for tool, spec, _ in _TOOLS).get(name)
        if fields is None or not isinstance(name, str) or not isinstance(args, dict) or set(args) != set(fields):
            raise ValueError("model returned an unknown tool or arguments")
        safety_audit.record("plan_save", "clarify", "proposal_pending" if name == SAVE_TOOL
                            else "model_declined", message)
        return proposal(name, args, "gemini", 1)
    except Exception:
        return {"status": "failed", "model_requests": 1,
                "message": "Gemini 暫時無法判讀，計畫沒有保存；可以直接在修課計畫按「保存計畫」。"}
    finally:
        if client is not None:
            try:
                client.close()
            except Exception:
                pass
