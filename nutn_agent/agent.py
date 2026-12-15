"""Manual function-calling loop: model proposes, Host validates, model summarizes."""

from __future__ import annotations

import re
from typing import Any, Callable

from . import safety_audit
from .generation import DEFAULT_GEMINI_ENTERPRISE_LOCATION, DEFAULT_GEMINI_MODEL, _load_setting
from .tool_use import READ_ONLY_TOOL_NAMES, SAVE_PLAN_TOOL, TOOL_DEFINITIONS, ToolError, ToolHost

_SAVE_VERB = re.compile(r"存|save|store", re.I)
_SAVE_OBJECT = re.compile(r"計畫|規劃|草稿|plan|draft", re.I)
_NEGATED_SAVE = re.compile(r"(?:不要|不用|別|先不|不想|don'?t|do not|never).{0,6}(?:存|save|store)", re.I)
_QUESTION = re.compile(r"嗎|是否|可不可以|能不能|[？?]")
# Reading about saved plans is not a save; only an explicit "save this plan" overrides that.
_READ_FORM = re.compile(r"查詢|查看|列出|顯示|哪裡|哪些|有沒有|是否|已(?:保存|儲存|存)|(?:儲存|保存)的|"
                        r"\b(?:show|list|what|where|which|did i)\b", re.I)
_IMPERATIVE_SAVE = re.compile(r"(?:把|將).{0,12}(?:存|保存|儲存)|存成|\bsave (?:this|the current|current)\b", re.I)


def classify_write_intent(latest_user_query: str) -> str:
    """Return write, query or ambiguous from the latest user text only.

    This only narrows which tools the model may see; the host confirmation gate stays the authority.
    """
    if not (_SAVE_VERB.search(latest_user_query) and _SAVE_OBJECT.search(latest_user_query)):
        return "query"
    if _NEGATED_SAVE.search(latest_user_query):
        return "query"
    if _READ_FORM.search(latest_user_query) and not _IMPERATIVE_SAVE.search(latest_user_query):
        return "query"
    return "ambiguous" if _QUESTION.search(latest_user_query) else "write"


def _tool_schema(tool: dict[str, Any]) -> dict[str, Any]:
    return {
        "name": tool["name"],
        "description": tool["description"],
        "parameters_json_schema": tool["inputSchema"],
    }


def build_gemini_tool(names: tuple[str, ...] | None = None) -> Any:
    """Build manual declarations; automatic SDK execution stays disabled."""
    try:
        from google.genai import types
    except ImportError:
        raise RuntimeError("尚未安裝 Google Gen AI SDK，請在專案根目錄執行 `uv sync`。") from None
    return types.Tool(
        function_declarations=[
            types.FunctionDeclaration(**_tool_schema(tool))
            for tool in TOOL_DEFINITIONS
            if names is None or tool["name"] in names
        ]
    )


def _proposal(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    return {"name": name, "arguments": arguments}


def run_fixture_flow(
    host: ToolHost,
    proposal: dict[str, Any],
    *,
    confirmed: bool = False,
    confirmation_digest: str | None = None,
) -> dict[str, Any]:
    """Reproduce the complete flow without a model or network call."""
    trace: dict[str, Any] = {
        "mode": "gemini_fixture",
        "live_status": "LIVE_NOT_RUN",
        "model_proposal": _proposal(proposal["name"], proposal.get("arguments", {})),
        "host_validation": None,
        "tool_result": None,
        "function_response": None,
        "model_summary": None,
    }
    try:
        result = host.call(
            proposal["name"],
            proposal.get("arguments", {}),
            confirmed=confirmed,
            confirmation_digest=confirmation_digest,
        )
    except ToolError as exc:
        trace.update(
            host_validation="stopped",
            function_response={"error": exc.as_dict()},
            model_summary="工具尚未執行：" + str(exc),
        )
        return {"status": "blocked", "trace": trace, "error": exc.as_dict()}
    trace.update(
        host_validation="passed",
        tool_result=result,
        function_response={"result": result},
        model_summary=_fixture_summary(proposal["name"], result),
    )
    return {"status": "completed", "trace": trace, "result": result}


def _fixture_summary(name: str, result: dict[str, Any]) -> str:
    if name == "read_course_data":
        return f"已讀取 {result['course']['title']} 的 {len(result['course']['chunks'])} 個本機課綱證據片段；這是唯讀查詢。"
    return f"已保存規劃草稿 {result['draft_id']}；沒有送出實際選課。"


def _client() -> Any:
    try:
        from google import genai
    except ImportError:
        raise RuntimeError("尚未安裝 Google Gen AI SDK，請在專案根目錄執行 `uv sync`。") from None
    project = _load_setting("GOOGLE_CLOUD_PROJECT")
    if not project:
        raise RuntimeError("尚未設定 GOOGLE_CLOUD_PROJECT；live tool-use 未執行。")
    return genai.Client(
        enterprise=True,
        project=project,
        location=_load_setting("GOOGLE_CLOUD_LOCATION", DEFAULT_GEMINI_ENTERPRISE_LOCATION),
    )


def _classify_gemini_error(error: Exception) -> dict[str, Any]:
    code = getattr(error, "code", None)
    text = str(error).casefold()
    if code == 429 or "resource_exhausted" in text or "rate limit" in text:
        return {"code": "GEMINI_429", "retryable": True, "message": "Gemini quota or rate limit reached."}
    if isinstance(error, TimeoutError) or "timeout" in text or "deadline" in text:
        return {"code": "GEMINI_TIMEOUT", "retryable": True, "message": "Gemini request timed out."}
    return {"code": "GEMINI_CALL_FAILED", "retryable": False, "message": "Gemini tool-use request failed."}


def _saved_status_fallback(host: ToolHost, request_id: str | None,
                           trace: dict[str, Any]) -> dict[str, Any] | None:
    if request_id is None:
        return None
    try:
        status = host.call("get_plan_draft_status", {"request_id": request_id})
    except ToolError:
        trace["write_outcome"] = "unknown"
        return None
    if status.get("status") != "saved" or status.get("persisted") is not True:
        trace["write_outcome"] = "unknown"
        return None
    answer = _fixture_summary("save_plan_draft", status)
    trace.update(host_verified_status=status, answer_provenance="host_verified_status",
                 write_outcome="saved")
    return {"status": "completed", "trace": trace, "answer": answer}


def run_gemini_flow(
    query: str,
    host: ToolHost,
    *,
    confirmed: bool = False,
    confirmation_digest: str | None = None,
    model: str | None = None,
    client_factory: Callable[[], Any] | None = None,
) -> dict[str, Any]:
    """Run one manual Gemini function-call turn with host-side execution.

    A confirmation applies only to save_plan_draft arguments whose digest matches.
    """
    query = safety_audit.redacted("tool_flow", query)
    intent = classify_write_intent(query)
    if intent == "ambiguous":
        safety_audit.record("tool_flow", "clarify", "ambiguous_write_intent", query)
        return {"status": "needs_clarification", "intent": intent,
                "trace": {"mode": "gemini_enterprise", "live_status": "LIVE_NOT_RUN",
                          "model_proposal": [], "host_validation": "not_needed",
                          "stop_layer": "intent_gate", "stop_reason": "ambiguous_write_intent"},
                "answer": "請確認是否要保存這份規劃草稿。"}
    allowed_tools = READ_ONLY_TOOL_NAMES + ((SAVE_PLAN_TOOL["name"],) if intent == "write" else ())
    try:
        from google.genai import types
    except ImportError:
        return {"status": "failed", "live_status": "LIVE_FAIL", "error": "Google Gen AI SDK unavailable."}
    model = model or _load_setting("GEMINI_MODEL", DEFAULT_GEMINI_MODEL)
    trace: dict[str, Any] = {
        "mode": "gemini_enterprise",
        "live_status": "LIVE_FAIL",
        "model_proposal": [],
        "host_validation": None,
        "tool_result": [],
        "function_response": [],
        "model_summary": None,
        "model": model,
        "retries": 0,
        "max_retries": 0,
        "continuation_count": 0,
        "intent": intent,
        "declared_tools": list(allowed_tools),
    }
    client = None
    request_sent = False
    saved_request_id = None
    try:
        client = client_factory() if client_factory else _client()
        tool = build_gemini_tool(allowed_tools)
        user_content = types.Content(role="user", parts=[types.Part.from_text(text=query)])
        config = types.GenerateContentConfig(
            tools=[tool],
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        )
        request_sent = True
        first = client.models.generate_content(model=model, contents=[user_content], config=config)
        calls = list(getattr(first, "function_calls", None) or [])
        if not calls:
            summary = (getattr(first, "text", "") or "").strip()
            if not summary:
                trace.update(stop_layer="model_final_response", stop_reason="empty_reply")
                return {"status": "failed", "trace": trace, "error": "Gemini returned no answer or tool call."}
            trace.update(live_status="LIVE_PASS", host_validation="not_needed", model_summary=summary)
            return {"status": "completed", "trace": trace, "answer": summary}

        names = [getattr(call, "name", "") for call in calls]
        if (len(calls) > 3 or any(name not in allowed_tools for name in names)
                or ("save_plan_draft" in names and len(calls) != 1)):
            trace.update(host_validation="stopped", stop_layer="host_preflight",
                         stop_reason="unsafe_tool_batch")
            safety_audit.record("tool_flow", "blocked", "unsafe_tool_batch", names)
            return {"status": "blocked", "trace": trace,
                    "error": "Gemini proposed an unsupported or mixed tool batch."}

        response_parts = []
        has_error = False
        for call in calls:
            name = getattr(call, "name", "")
            arguments = dict(getattr(call, "args", {}) or {})
            trace["model_proposal"].append(_proposal(name, arguments))
            try:
                result = host.call(name, arguments, confirmed=confirmed,
                                   confirmation_digest=confirmation_digest)
                trace["tool_result"].append(result)
                if name == "save_plan_draft" and result.get("persisted") is True:
                    saved_request_id = result["request_id"]
                function_response = {"result": result}
                trace["function_response"].append(function_response)
            except ToolError as exc:
                has_error = True
                function_response = {"error": exc.as_dict()}
                trace["function_response"].append(function_response)
            response_parts.append(
                types.Part.from_function_response(name=name, response=function_response)
            )

        if has_error:
            trace["host_validation"] = "stopped"
            return {"status": "blocked", "trace": trace, "error": trace["function_response"]}

        trace["host_validation"] = "passed"
        assistant_content = first.candidates[0].content
        tool_content = types.Content(role="tool", parts=response_parts)
        final = client.models.generate_content(
            model=model,
            contents=[user_content, assistant_content, tool_content],
            config=config,
        )
        followup_calls = list(getattr(final, "function_calls", None) or [])
        if followup_calls:
            if (saved_request_id is not None and len(followup_calls) == 1
                    and getattr(followup_calls[0], "name", None) == "get_plan_draft_status"
                    and dict(getattr(followup_calls[0], "args", {}) or {}) == {"request_id": saved_request_id}):
                try:
                    status = host.call("get_plan_draft_status", {"request_id": saved_request_id})
                except ToolError as exc:
                    trace.update(stop_layer="host_status", write_outcome="unknown", error=exc.as_dict())
                    return {"status": "failed", "trace": trace, "error": exc.as_dict()}
                if status.get("status") != "saved" or status.get("persisted") is not True:
                    trace.update(stop_layer="host_status", write_outcome="unknown")
                    return {"status": "failed", "trace": trace,
                            "error": "Saved draft status could not be verified."}
                trace["model_proposal"].append(_proposal("get_plan_draft_status", {"request_id": saved_request_id}))
                trace["tool_result"].append(status)
                function_response = {"result": status}
                trace["function_response"].append(function_response)
                status_content = types.Content(role="tool", parts=[
                    types.Part.from_function_response(name="get_plan_draft_status", response=function_response)
                ])
                trace["continuation_count"] = 1
                final = client.models.generate_content(
                    model=model,
                    contents=[user_content, assistant_content, tool_content,
                              final.candidates[0].content, status_content],
                    config=config,
                )
                followup_calls = list(getattr(final, "function_calls", None) or [])
            else:
                trace.update(stop_layer="model_final_response", stop_reason="unsafe_followup_tool")
                return _saved_status_fallback(host, saved_request_id, trace) or {
                    "status": "failed", "trace": trace, "error": "Gemini proposed an unsupported follow-up tool."}
        summary = (getattr(final, "text", "") or "").strip()
        if followup_calls or not summary:
            trace.update(stop_layer="model_final_response",
                         stop_reason="extra_tool_call" if followup_calls else "empty_reply")
            return _saved_status_fallback(host, saved_request_id, trace) or {
                "status": "failed", "trace": trace, "error": "Gemini did not return a terminal answer."}
        trace.update(live_status="LIVE_PASS", model_summary=summary)
        return {"status": "completed", "trace": trace, "answer": summary}
    except Exception as exc:
        error_info = _classify_gemini_error(exc)
        trace["request_sent"] = request_sent
        trace["error"] = {**error_info, "detail": str(exc)}
        trace["stop_layer"] = "gemini_provider"
        return _saved_status_fallback(host, saved_request_id, trace) or {
            "status": "failed", "trace": trace, "error": trace["error"]}
    finally:
        if client is not None:
            try:
                client.close()
            except Exception:
                pass


def default_read_proposal() -> dict[str, Any]:
    return {"name": "read_course_data", "arguments": {"course_id": "computer-graphics"}}


def default_write_proposal(request_id: str = "week5-demo-write-001") -> dict[str, Any]:
    return {
        "name": SAVE_PLAN_TOOL["name"],
        "arguments": {
            "request_id": request_id,
            "course_id": "computer-graphics",
            "semester": "116-1",
            "plan_note": "先閱讀課綱，再評估是否安排這門課。",
        },
    }
